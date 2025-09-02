import re
import logging
from typing import Set, List
from bs4 import BeautifulSoup
import requests
from urllib.parse import urljoin
import time
import random

class EnhancedEmailFinder:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        
    def find_emails_in_text(self, text: str) -> Set[str]:
        """Find emails using regex pattern"""
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        return set(re.findall(email_pattern, text))
    
    def find_mailto_links(self, soup: BeautifulSoup) -> Set[str]:
        """Find emails from mailto: links"""
        emails = set()
        mailto_links = soup.select('a[href^="mailto:"]')
        for link in mailto_links:
            email = link['href'].replace('mailto:', '').split('?')[0].strip()
            if self._is_valid_email(email):
                emails.add(email)
        return emails
    
    def find_meta_emails(self, soup: BeautifulSoup) -> Set[str]:
        """Find emails from meta tags"""
        emails = set()
        meta_tags = soup.find_all('meta')
        for tag in meta_tags:
            content = tag.get('content', '')
            if '@' in content:
                found_emails = self.find_emails_in_text(content)
                emails.update(found_emails)
        return emails
    
    def find_contact_page_links(self, soup: BeautifulSoup, base_url: str) -> List[str]:
        """Find potential contact page links"""
        contact_keywords = [
            'contact', 'kontakt', 'impressum', 'imprint', 
            'about', 'about-us', 'uber-uns', 'ueber-uns'
        ]
        
        contact_links = set()
        for link in soup.find_all('a', href=True):
            href = link['href'].lower()
            text = link.text.lower()
            
            # Check if link or text contains contact keywords
            if any(keyword in href or keyword in text for keyword in contact_keywords):
                full_url = urljoin(base_url, href)
                contact_links.add(full_url)
                
        return list(contact_links)
    
    def _is_valid_email(self, email: str) -> bool:
        """Validate email format"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(pattern, email))
    
    def _random_delay(self):
        """Add random delay between requests"""
        time.sleep(random.uniform(1, 3))
    
    def scrape_url(self, url: str, max_retries: int = 3) -> Set[str]:
        """Scrape emails from a URL with retry mechanism"""
        emails = set()
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                response = self.session.get(url, timeout=10)
                response.raise_for_status()
                
                # Parse HTML
                soup = BeautifulSoup(response.text, 'html.parser')
                
                # Find emails from different sources
                emails.update(self.find_emails_in_text(response.text))
                emails.update(self.find_mailto_links(soup))
                emails.update(self.find_meta_emails(soup))
                
                # Find and scrape contact pages
                contact_links = self.find_contact_page_links(soup, url)
                for contact_url in contact_links[:2]:  # Limit to first 2 contact pages
                    self._random_delay()
                    try:
                        contact_response = self.session.get(contact_url, timeout=10)
                        contact_soup = BeautifulSoup(contact_response.text, 'html.parser')
                        emails.update(self.find_emails_in_text(contact_response.text))
                        emails.update(self.find_mailto_links(contact_soup))
                    except Exception as e:
                        self.logger.warning(f"Error scraping contact page {contact_url}: {e}")
                
                break  # Success, exit retry loop
                
            except Exception as e:
                retry_count += 1
                if retry_count == max_retries:
                    self.logger.error(f"Failed to scrape {url} after {max_retries} retries: {e}")
                else:
                    self.logger.warning(f"Retry {retry_count}/{max_retries} for {url}: {e}")
                    time.sleep(random.uniform(2, 5))  # Increasing delay between retries
        
        return emails

    def extract_emails(self, url: str) -> Set[str]:
        """Main method to extract emails from a website"""
        all_emails = set()
        
        try:
            # Scrape main page
            main_page_emails = self.scrape_url(url)
            all_emails.update(main_page_emails)
            
            # Clean and validate emails
            valid_emails = {email for email in all_emails if self._is_valid_email(email)}
            
            return valid_emails
            
        except Exception as e:
            self.logger.error(f"Error extracting emails from {url}: {e}")
            return set()
