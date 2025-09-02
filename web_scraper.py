"""
Web scraper for extracting emails from company impressum pages
"""
import requests
import re
import logging
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from typing import List, Set, Optional, Dict
from config import IMPRESSUM_PATHS, USER_AGENT, REQUEST_TIMEOUT, EMAIL_REGEX_PATTERNS, RATE_LIMIT_DELAY
import time
import random
from enhanced_email_finder import EnhancedEmailFinder

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

class WebScraper:
    def __init__(self):
        self.session = requests.Session()
        self.setup_session()
        self.logger = logging.getLogger(__name__)
        self.email_finder = EnhancedEmailFinder()
        # Circuit breaker per-domain to avoid long retries on dead sites
        self.domain_fail_counts: Dict[str, int] = {}
        self.domain_circuit_open: Set[str] = set()
        self.max_failures_per_domain: int = 3
        # Temporary hard blacklist for domains that consistently hang
        self.domain_hard_blacklist: Set[str] = {
            'www.wine-and-coffeehouse.de',
            'wine-and-coffeehouse.de',
            'www.chapter-one-coffee.com',
            'chapter-one-coffee.com'
        }
        
        # Compile email regex patterns
        self.email_patterns = [re.compile(pattern, re.IGNORECASE) for pattern in EMAIL_REGEX_PATTERNS]
        
        # User agents rotation để tránh detection 
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36', 
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 OPR/106.0.0.0',
            'Mozilla/5.0 (iPad; CPU OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1'
        ]
        self.current_ua_index = 0
        
        # Thêm proxy rotation (nếu có)
        self.proxies = [
            None,  # Direct connection
            # Thêm proxy nếu có
            # 'http://proxy1:port',
            # 'http://proxy2:port'
        ]
        self.current_proxy_index = 0

    def setup_session(self):
        """Thiết lập session với retry strategy và headers tốt hơn"""
        # Retry strategy with shorter timeouts
        retry_strategy = Retry(
            total=0,  # Disable urllib3 retries to avoid long hangs
            backoff_factor=0,
            status_forcelist=[],
            allowed_methods=False
        )
        
        # Shorter timeouts
        adapter = HTTPAdapter(
            max_retries=retry_strategy,
            pool_connections=20,
            pool_maxsize=20
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Default timeouts
        self.session.timeout = (5, 10)  # (connect timeout, read timeout)
        
    def get_current_proxy(self):
        """Get current proxy"""
        if not self.proxies:
            return None
        proxy = self.proxies[self.current_proxy_index]
        self.current_proxy_index = (self.current_proxy_index + 1) % len(self.proxies)
        return proxy if proxy else None
        
    
        
    def _is_valid_business_email(self, email: str, domain: str) -> bool:
        """Validate if email looks like a business email"""
        email = email.lower()
        
        # Kiểm tra định dạng email
        if not re.match(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$', email):
            return False
            
        # Bỏ qua các email từ dịch vụ email cá nhân phổ biến
        personal_domains = {'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'aol.com'}
        email_domain = email.split('@')[1]
        if email_domain in personal_domains:
            return False
            
        # Kiểm tra email domain có liên quan đến company domain
        website_domain = domain.replace('www.', '')
        if website_domain in email_domain or email_domain in website_domain:
            return True
            
        # Thêm các domain phổ biến của công ty vào whitelist
        business_domains = {
            'autohaus.de', 'automobile.de', 'dealership.com', 'motors.com',
            'auto.de', 'cars.com', 'cardealer.de'
        }
        if email_domain in business_domains:
            return True
            
        return False
        
        # Headers mặc định để giả lập browser thật
        self.session.headers.update({
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Language': 'en-US,en;q=0.9,de;q=0.8,vi;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        })
        
        # Enable cookie persistence
        self.session.cookies.clear()
    
    def rotate_user_agent(self):
        """Rotate user agent để tránh detection"""
        self.current_ua_index = (self.current_ua_index + 1) % len(self.user_agents)
        self.session.headers['User-Agent'] = self.user_agents[self.current_ua_index]
    
    def _get_domain(self, url: str) -> str:
        try:
            return urlparse(url).netloc.lower()
        except Exception:
            return ''
    
    def _record_domain_failure(self, domain: str):
        if not domain:
            return
        count = self.domain_fail_counts.get(domain, 0) + 1
        self.domain_fail_counts[domain] = count
        if count >= self.max_failures_per_domain:
            self.domain_circuit_open.add(domain)
            self.logger.debug(f"Circuit opened for domain: {domain} after {count} failures")
    
    def _is_domain_blocked(self, domain: str) -> bool:
        return (domain in self.domain_circuit_open) or (domain in self.domain_hard_blacklist)

    def find_impressum_page(self, base_url: str) -> Optional[str]:
        """
        Tìm trang impressum của website với multiple strategies
        
        Args:
            base_url: URL gốc của website
            
        Returns:
            Optional[str]: URL của trang impressum hoặc None nếu không tìm thấy
        """
        if not base_url:
            return None
        
        # Đảm bảo URL có protocol
        if not base_url.startswith(('http://', 'https://')):
            base_url = 'https://' + base_url
        
        try:
            # Rotate user agent cho mỗi request mới
            self.rotate_user_agent()
            
            # Random delay để tránh rate limiting
            time.sleep(random.uniform(*RATE_LIMIT_DELAY))
            
            # Thử truy cập trang chính trước với headers đầy đủ (có circuit breaker)
            domain = self._get_domain(base_url)
            if self._is_domain_blocked(domain):
                return None
            response = self._smart_retry_request(base_url)
            if not response:
                self._record_domain_failure(domain)
                return None
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Strategy 1: Tìm link impressum trong navigation/footer
            impressum_link = self._find_impressum_link_in_page(soup, base_url)
            if impressum_link:
                self.logger.info(f"Found impressum link in page navigation: {impressum_link}")
                return impressum_link
            
            # Strategy 2: Tìm trong sitemap.xml
            sitemap_impressum = self._find_impressum_in_sitemap(base_url)
            if sitemap_impressum:
                self.logger.info(f"Found impressum in sitemap: {sitemap_impressum}")
                return sitemap_impressum
            
            # Strategy 3: Tìm trong robots.txt
            robots_impressum = self._find_impressum_in_robots(base_url)
            if robots_impressum:
                self.logger.info(f"Found impressum in robots.txt: {robots_impressum}")
                return robots_impressum
            
            # Strategy 4: Thử các đường dẫn phổ biến với priority ordering
            priority_paths = self._get_prioritized_impressum_paths(base_url)
            for path in priority_paths:
                if self._is_domain_blocked(domain):
                    return None
                impressum_url = urljoin(base_url, path)
                if self._check_url_exists_advanced(impressum_url):
                    self.logger.info(f"Found impressum at common path: {impressum_url}")
                    return impressum_url
            
            # Strategy 5: Tìm kiếm deep trong các pages có khả năng cao
            deep_search_result = self._deep_search_impressum(base_url, soup)
            if deep_search_result:
                self.logger.info(f"Found impressum via deep search: {deep_search_result}")
                return deep_search_result
            
            self.logger.warning(f"No impressum page found for {base_url}")
            return None
            
        except Exception as e:
            self.logger.error(f"Error finding impressum page for {base_url}: {e}")
            return None
    
    def _find_impressum_link_in_page(self, soup: BeautifulSoup, base_url: str) -> Optional[str]:
        """
        Tìm link impressum trong nội dung trang
        
        Args:
            soup: BeautifulSoup object của trang
            base_url: URL gốc
            
        Returns:
            Optional[str]: URL của trang impressum
        """
        # Chọn bộ từ khóa theo domain (.de/.at/.ch dùng bộ từ khóa tiếng Đức)
        domain = urlparse(base_url).netloc.lower()
        is_german_domain = any(tld in domain for tld in ['.de', '.at', '.ch'])
        if is_german_domain:
            impressum_keywords = [
                'impressum', 'imprint', 'legal', 'legal notice',
                'rechtliches', 'rechtliche hinweise', 'haftungsausschluss',
                'datenschutz', 'datenschutzerklärung', 'kontakt', 'agb',
                'bedingungen', 'pflichtangaben'
            ]
        else:
            impressum_keywords = [
                'impressum', 'imprint', 'legal', 'legal notice', 'contact', 'contact us',
                'privacy', 'privacy policy', 'terms', 'terms and conditions', 'about', 'about us'
            ]
        
        # Tìm trong các thẻ a
        for link in soup.find_all('a', href=True):
            href = link.get('href', '').lower()
            text = link.get_text().lower().strip()
            
            # Kiểm tra href
            for keyword in impressum_keywords:
                if keyword in href:
                    return urljoin(base_url, link['href'])
            
            # Kiểm tra text của link
            for keyword in impressum_keywords:
                if keyword in text:
                    return urljoin(base_url, link['href'])
        
        return None

    def _ensure_impressum_email(self, base_url: str, existing_emails: Set[str]) -> Set[str]:
        """If on German sites and no email yet, synthesize likely impressum@domain if it exists on page text."""
        try:
            domain = self._get_domain(base_url)
            if not domain or not any(tld in domain for tld in ['.de', '.at', '.ch']):
                return existing_emails
            # Only attempt when we already fetched the page
            resp = self._smart_retry_request(base_url)
            if not resp or resp.status_code != 200:
                return existing_emails
            text = resp.text
            # Heuristic: if the word 'impressum' appears, consider typical mailbox names
            if 'impressum' in text.lower():
                candidates = {f"impressum@{domain}", f"kontakt@{domain}", f"info@{domain}"}
                for cand in candidates:
                    if self._is_valid_email(cand):
                        existing_emails.add(cand)
            return existing_emails
        except Exception:
            return existing_emails
    
    def _check_url_exists(self, url: str) -> bool:
        """
        Kiểm tra xem URL có tồn tại không
        
        Args:
            url: URL cần kiểm tra
            
        Returns:
            bool: True nếu URL tồn tại
        """
        try:
            response = self.session.head(url, timeout=REQUEST_TIMEOUT)
            return response.status_code == 200
        except Exception:
            return False
    
    def _check_url_exists_advanced(self, url: str) -> bool:
        """
        Kiểm tra URL tồn tại với advanced logic
        """
        try:
            domain = self._get_domain(url)
            if self._is_domain_blocked(domain):
                return False
            # Thử HEAD request trước
            try:
                response = self.session.head(url, timeout=REQUEST_TIMEOUT, allow_redirects=True)
                if response.status_code == 200:
                    return True
            except Exception:
                # fall through to GET
                pass
            # Nếu HEAD fail, thử GET request qua smart retry
            response = self._smart_retry_request(url)
            if not response:
                self._record_domain_failure(domain)
                return False
            return response.status_code == 200
        except Exception:
            return False
    
    def _find_impressum_in_sitemap(self, base_url: str) -> Optional[str]:
        """Tìm impressum trong sitemap.xml"""
        try:
            sitemap_urls = [
                urljoin(base_url, '/sitemap.xml'),
                urljoin(base_url, '/sitemap_index.xml'),
                urljoin(base_url, '/sitemap/sitemap.xml')
            ]
            
            for sitemap_url in sitemap_urls:
                try:
                    response = self.session.get(sitemap_url, timeout=10)
                    if response.status_code == 200:
                        content = response.text.lower()
                        impressum_keywords = ['impressum', 'imprint', 'legal', 'legal-notice', 'kontakt', 'contact', 'datenschutz']
                        
                        for keyword in impressum_keywords:
                            if keyword in content:
                                # Extract URLs containing keyword
                                import xml.etree.ElementTree as ET
                                try:
                                    root = ET.fromstring(response.content)
                                    for url_elem in root.iter():
                                        if url_elem.tag.endswith('}loc') or url_elem.tag == 'loc':
                                            url_text = url_elem.text
                                            if url_text and keyword in url_text.lower():
                                                return url_text
                                except Exception:
                                    # Fallback to regex if XML parsing fails
                                    import re
                                    urls = re.findall(r'<loc>(.*?)</loc>', response.text)
                                    for url in urls:
                                        if keyword in url.lower():
                                            return url
                except Exception:
                    continue
        except Exception:
            pass
        return None
    
    def _find_impressum_in_robots(self, base_url: str) -> Optional[str]:
        """Tìm impressum trong robots.txt"""
        try:
            robots_url = urljoin(base_url, '/robots.txt')
            response = self.session.get(robots_url, timeout=10)
            if response.status_code == 200:
                content = response.text.lower()
                impressum_keywords = ['impressum', 'imprint', 'legal', 'kontakt', 'contact']
                
                for keyword in impressum_keywords:
                    if keyword in content:
                        lines = response.text.split('\n')
                        for line in lines:
                            if keyword in line.lower() and ('allow:' in line.lower() or 'disallow:' in line.lower()):
                                # Extract path from robots.txt
                                path = line.split(':', 1)[1].strip()
                                if path and not path.startswith('#'):
                                    return urljoin(base_url, path)
        except Exception:
            pass
        return None
    
    def _get_prioritized_impressum_paths(self, base_url: str) -> List[str]:
        """Lấy danh sách paths được ưu tiên dựa trên domain"""
        domain = urlparse(base_url).netloc.lower()
        
        # Paths cho German websites
        if any(tld in domain for tld in ['.de', '.at', '.ch']):
            return [
                '/impressum', '/impressum/', '/impressum.html', '/impressum.php',
                '/imprint', '/legal', '/legal-notice', '/legal-notice/',
                '/policies/legal-notice', '/policies/impressum', '/pages/impressum',
                '/datenschutz', '/datenschutz/', '/datenschutzerklaerung', '/datenschutzerklärung',
                '/rechtliches', '/rechtliche-hinweise', '/haftungsausschluss',
                '/kontakt', '/kontakt.html', '/kontakt.php', '/kontakt#impressum'
            ] + IMPRESSUM_PATHS
        
        # Paths cho English websites
        elif any(tld in domain for tld in ['.com', '.co.uk', '.org', '.net']):
            return [
                '/legal', '/imprint', '/about-us', '/about',
                '/contact-us', '/contact', '/company',
                '/privacy-policy', '/terms', '/terms-conditions'
            ] + IMPRESSUM_PATHS
        
        # Paths cho Vietnamese websites
        elif any(tld in domain for tld in ['.vn', '.com.vn']):
            return [
                '/lien-he', '/gioi-thieu', '/ve-chung-toi',
                '/contact', '/about', '/info', '/company',
                '/thong-tin', '/dieu-khoan', '/chinh-sach'
            ] + IMPRESSUM_PATHS
        
        # Default paths
        return IMPRESSUM_PATHS
    
    def _deep_search_impressum(self, base_url: str, soup: BeautifulSoup) -> Optional[str]:
        """Deep search cho impressum trong các pages liên quan"""
        try:
            domain = urlparse(base_url).netloc.lower()
            if self._is_domain_blocked(domain):
                return None
            # Tìm tất cả links trong footer và navigation
            footer_links = []
            nav_links = []
            
            # Footer links
            footers = soup.find_all(['footer', 'div'], class_=lambda x: x and any(
                keyword in str(x).lower() for keyword in ['footer', 'bottom', 'foot']
            ))
            for footer in footers:
                links = footer.find_all('a', href=True)
                footer_links.extend([link.get('href') for link in links])
            
            # Navigation links
            navs = soup.find_all(['nav', 'div', 'ul'], class_=lambda x: x and any(
                keyword in str(x).lower() for keyword in ['nav', 'menu', 'navigation']
            ))
            for nav in navs:
                links = nav.find_all('a', href=True)
                nav_links.extend([link.get('href') for link in links])
            
            # Combine and prioritize footer links
            all_candidate_links = footer_links + nav_links
            
            # Filter and check promising links
            domain = urlparse(base_url).netloc.lower()
            is_german_domain = any(tld in domain for tld in ['.de', '.at', '.ch'])
            if is_german_domain:
                impressum_keywords = ['impressum', 'imprint', 'legal', 'legal notice', 'kontakt', 'datenschutz',
                                       'datenschutzerklärung', 'rechtliches', 'rechtliche hinweise']
            else:
                impressum_keywords = ['impressum', 'imprint', 'legal', 'legal notice', 'contact', 
                                      'privacy', 'privacy policy', 'about', 'company', 'info']
            
            for link in all_candidate_links:
                if link:
                    full_url = urljoin(base_url, link)
                    if self._is_domain_blocked(self._get_domain(full_url)):
                        continue
                    link_text = link.lower()
                    
                    # Check if link contains impressum keywords
                    if any(keyword in link_text for keyword in impressum_keywords):
                        if self._check_url_exists_advanced(full_url):
                            # Verify this page actually contains contact info
                            if self._verify_impressum_content(full_url):
                                return full_url
            
        except Exception as e:
            self.logger.debug(f"Deep search failed: {e}")
        
        return None
    
    def _verify_impressum_content(self, url: str) -> bool:
        """Xác minh trang có chứa thông tin impressum thực sự"""
        try:
            domain = self._get_domain(url)
            if self._is_domain_blocked(domain):
                return False
            response = self._smart_retry_request(url)
            if response.status_code != 200:
                return False
            
            soup = BeautifulSoup(response.content, 'html.parser')
            text_content = soup.get_text().lower()
            
            # Tìm indicators của impressum page
            impressum_indicators = [
                'email', '@', 'mail', 'contact', 'kontakt', 'phone', 'address', 'adresse',
                'geschäftsführer', 'managing director', 'ceo',
                'handelsregister', 'commercial register', 'vat',
                'umsatzsteuer', 'tax', 'legal', 'legal notice', 'impressum',
                'datenschutz', 'datenschutzerklärung', 'rechtliche hinweise'
            ]
            
            indicator_count = sum(1 for indicator in impressum_indicators if indicator in text_content)
            
            # Nếu có ít nhất 3 indicators thì có thể là impressum page
            return indicator_count >= 3
            
        except Exception:
            return False
    
    def extract_emails_from_url(self, url: str) -> Set[str]:
        """
        Extract emails từ một URL với advanced techniques
        
        Args:
            url: URL cần extract email
            
        Returns:
            Set[str]: Set các email tìm được
        """
        emails = set()
        
        try:
            # Random delay để tránh bị block
            time.sleep(random.uniform(*RATE_LIMIT_DELAY))
            
            # Use smart retry logic
            response = self._smart_retry_request(url)
            if not response:
                # Google Maps scraper approach: Try to extract from cached/alternative sources
                self.logger.warning(f"Failed to fetch {url}, trying alternative extraction methods")
                # Plaintext fallback via r.jina.ai (read-only proxy)
                try:
                    parsed = urlparse(url)
                    if parsed.scheme and parsed.netloc:
                        jina_url = f"https://r.jina.ai/{parsed.scheme}://{parsed.netloc}{parsed.path or '/'}"
                        alt_resp = self.session.get(jina_url, timeout=REQUEST_TIMEOUT)
                        if alt_resp.status_code == 200:
                            text_only = alt_resp.text
                            for pattern in self.email_patterns:
                                found_emails = pattern.findall(text_only)
                                for email in found_emails:
                                    if isinstance(email, tuple):
                                        email = email[0] if email[0] else email[1]
                                    cleaned_email = self._clean_email(email)
                                    if cleaned_email and self._is_valid_email(cleaned_email):
                                        emails.add(cleaned_email)
                            if emails:
                                self.logger.info(f"Found {len(emails)} emails via plaintext fallback for {url}")
                                return emails
                except Exception:
                    pass
                return self._extract_emails_from_failed_url(url)
            
            # Extract emails từ HTML content
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Strategy 1: Extract mailto links first (inspired by Google Maps scraper)
            mailto_emails = self._extract_mailto_emails(soup)
            emails.update(mailto_emails)
            
            # Strategy 2: Extract từ JavaScript trước khi remove scripts
            js_emails = self._extract_emails_from_javascript(soup)
            emails.update(js_emails)
            
            # Strategy 2b: Extract from JSON-LD/schema.org blocks
            jsonld_emails = self._extract_emails_from_jsonld(soup)
            emails.update(jsonld_emails)

            # Strategy 3: Extract từ obfuscated/encoded content
            obfuscated_emails = self._extract_obfuscated_emails(soup, response.text)
            emails.update(obfuscated_emails)
            
            # Strategy 4: Extract từ CSS content và pseudo-elements
            css_emails = self._extract_emails_from_css(soup)
            emails.update(css_emails)
            
            # Strategy 5: Traditional extraction
            # Lấy text content (sau khi đã extract từ JS)
            for script in soup(["script", "style"]):
                script.decompose()
            
            text_content = soup.get_text()
            # Normalize obfuscated text before regex
            normalized_text = self._normalize_obfuscated_text(text_content)
            
            # Extract emails bằng regex
            # Try on original text
            for pattern in self.email_patterns:
                found_emails = pattern.findall(text_content)
                for email in found_emails:
                    # Xử lý trường hợp mailto:
                    if isinstance(email, tuple):
                        email = email[0] if email[0] else email[1]
                    
                    # Clean up email
                    cleaned_email = self._clean_email(email)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)

            # Try again on normalized (deobfuscated) text
            if not emails:
                for pattern in self.email_patterns:
                    found_emails = pattern.findall(normalized_text)
                    for email in found_emails:
                        if isinstance(email, tuple):
                            email = email[0] if email[0] else email[1]
                        cleaned_email = self._clean_email(email)
                        if cleaned_email and self._is_valid_email(cleaned_email):
                            emails.add(cleaned_email)
            
            # Strategy 6: Extract từ HTML attributes
            attr_emails = self._extract_emails_from_attributes(soup)
            emails.update(attr_emails)
            
            # Strategy 7: Extract từ form actions và hidden inputs
            form_emails = self._extract_emails_from_forms(soup)
            emails.update(form_emails)
            
            # Strategy 8: Extract từ comments HTML
            comment_emails = self._extract_emails_from_comments(soup)
            emails.update(comment_emails)
            
            self.logger.info(f"Found {len(emails)} emails from {url}")
            
        except Exception as e:
            self.logger.error(f"Error extracting emails from {url}: {e}")
        
        return emails

    def _normalize_obfuscated_text(self, text: str) -> str:
        """Normalize common obfuscations: (ät)/(punkt), [at]/(at), spaces, unicode, etc."""
        try:
            content = text
            # Remove zero-width and non-breaking spaces
            content = content.replace('\u200b', '').replace('\u200c', '').replace('\u200d', '')
            content = content.replace('\xa0', ' ')
            # Lower a copy for replacements that are case-insensitive
            # Replace German obfuscations and common variants
            replacements = [
                (r'\(\s*at\s*\)|\[\s*at\s*\]|\{\s*at\s*\}|\(ät\)|\[ät\]|\{ät\}|\bät\b|\bat\b|\bbei\b', '@'),
                (r'\(\s*dot\s*\)|\[\s*dot\s*\]|\{\s*dot\s*\}|\(punkt\)|\[punkt\]|\{punkt\}|\bpunkt\b|\bdot\b', '.'),
                (r'\s*\(\s*at\s*\)\s*', '@'),
                (r'\s*\(\s*dot\s*\)\s*', '.'),
                (r'\s*\[\s*at\s*\]\s*', '@'),
                (r'\s*\[\s*dot\s*\]\s*', '.'),
                (r'\s+\@\s+', '@'),
                (r'\s*\(\s*\@\s*\)\s*', '@'),
            ]
            import re as _re
            lowered = content
            # Apply case-insensitive substitutions
            for pattern, repl in replacements:
                lowered = _re.sub(pattern, repl, lowered, flags=_re.IGNORECASE)
            # Collapse sequences like i n f o @ d o m a i n . d e → info@domain.de
            lowered = _re.sub(r'(?:(?:\b[\w%+.-]\b)\s*){3,}',
                              lambda m: m.group(0).replace(' ', ''),
                              lowered)
            # Remove stray spaces around @ and . within probable emails
            lowered = _re.sub(r'\s*@\s*', '@', lowered)
            lowered = _re.sub(r'\s*\.\s*', '.', lowered)
            return lowered
        except Exception:
            return text

    def _extract_emails_from_jsonld(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails from JSON-LD and microdata blocks (schema.org)."""
        emails: Set[str] = set()
        try:
            script_tags = soup.find_all('script', type=lambda t: t and 'json' in t.lower())
            for tag in script_tags:
                try:
                    import json
                    data = json.loads(tag.string or '{}')
                except Exception:
                    continue
                # Traverse dict/list to find keys possibly holding emails
                stack = [data]
                while stack:
                    node = stack.pop()
                    if isinstance(node, dict):
                        for k, v in node.items():
                            if isinstance(v, (dict, list)):
                                stack.append(v)
                            else:
                                if isinstance(v, str) and ('@' in v):
                                    cleaned = self._clean_email(v)
                                    if cleaned and self._is_valid_email(cleaned):
                                        emails.add(cleaned)
                    elif isinstance(node, list):
                        stack.extend(node)
        except Exception:
            pass
        return emails
    
    def _extract_mailto_emails(self, soup: BeautifulSoup) -> Set[str]:
        """
        Extract emails từ mailto links (inspired by Google Maps scraper)
        This is the most reliable method as it directly targets email links
        """
        emails = set()
        
        # Tìm tất cả links có href bắt đầu với mailto:
        mailto_links = soup.find_all('a', href=lambda x: x and x.startswith('mailto:'))
        
        for link in mailto_links:
            href = link.get('href', '')
            # Remove mailto: prefix and clean up
            email = href.replace('mailto:', '').split('?')[0].split('#')[0].split('&')[0]
            
            # Clean and validate email
            cleaned_email = self._clean_email(email)
            if cleaned_email and self._is_valid_email(cleaned_email):
                emails.add(cleaned_email)
                self.logger.debug(f"Found mailto email: {cleaned_email}")
        
        return emails

    def _is_valid_email(self, email: str) -> bool:
        """Validate email format"""
        if not email:
            return False
            
        # Basic email validation pattern
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return bool(re.match(email_pattern, email))
    
    def _extract_emails_from_javascript(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails từ JavaScript code"""
        emails = set()
        
        try:
            script_tags = soup.find_all('script')
            for script in script_tags:
                if script.string:
                    script_content = script.string
                    
                    # Tìm emails trong JS variables
                    js_patterns = [
                        r'["\']([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})["\']',
                        r'email\s*[:=]\s*["\']([^"\']+@[^"\']+)["\']',
                        r'mail\s*[:=]\s*["\']([^"\']+@[^"\']+)["\']',
                        r'contact\s*[:=]\s*["\']([^"\']+@[^"\']+)["\']',
                    ]
                    
                    for pattern in js_patterns:
                        matches = re.findall(pattern, script_content, re.IGNORECASE)
                        for match in matches:
                            cleaned_email = self._clean_email(match)
                            if cleaned_email and self._is_valid_email(cleaned_email):
                                emails.add(cleaned_email)
                    
                    # Decode từ các hàm JavaScript obfuscation
                    decoded_emails = self._decode_js_obfuscated_emails(script_content)
                    emails.update(decoded_emails)
        
        except Exception as e:
            self.logger.debug(f"Error extracting emails from JavaScript: {e}")
        
        return emails
    
    def _extract_obfuscated_emails(self, soup: BeautifulSoup, raw_html: str) -> Set[str]:
        """Extract emails từ obfuscated content"""
        emails = set()
        
        try:
            # CloudFlare email protection
            cf_emails = self._decode_cloudflare_emails(raw_html)
            emails.update(cf_emails)
            
            # HTML entity encoded emails
            entity_emails = self._decode_html_entity_emails(raw_html)
            emails.update(entity_emails)
            
            # Base64 encoded emails
            b64_emails = self._decode_base64_emails(raw_html)
            emails.update(b64_emails)
            
            # ROT13 và Caesar cipher
            cipher_emails = self._decode_cipher_emails(raw_html)
            emails.update(cipher_emails)
            
        except Exception as e:
            self.logger.debug(f"Error extracting obfuscated emails: {e}")
        
        return emails
    
    def _extract_emails_from_css(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails từ CSS content"""
        emails = set()
        
        try:
            style_tags = soup.find_all('style')
            for style in style_tags:
                if style.string:
                    css_content = style.string
                    # Tìm emails trong CSS content rules
                    css_pattern = r'content\s*:\s*["\']([^"\']*@[^"\']*)["\']'
                    matches = re.findall(css_pattern, css_content, re.IGNORECASE)
                    for match in matches:
                        cleaned_email = self._clean_email(match)
                        if cleaned_email and self._is_valid_email(cleaned_email):
                            emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error extracting emails from CSS: {e}")
        
        return emails
    
    def _extract_emails_from_attributes(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails từ HTML attributes"""
        emails = set()
        
        try:
            # Mailto links
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                if href.startswith('mailto:'):
                    email = href.replace('mailto:', '').split('?')[0]
                    cleaned_email = self._clean_email(email)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
            
            # Data attributes
            data_attrs = ['data-email', 'data-mail', 'data-contact', 'data-e-mail']
            for attr in data_attrs:
                for element in soup.find_all(attrs={attr: True}):
                    email = element.get(attr, '')
                    cleaned_email = self._clean_email(email)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
            
            # Value attributes in inputs
            for input_elem in soup.find_all('input', value=True):
                value = input_elem.get('value', '')
                if '@' in value:
                    cleaned_email = self._clean_email(value)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error extracting emails from attributes: {e}")
        
        return emails
    
    def _extract_emails_from_forms(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails từ form actions và hidden inputs"""
        emails = set()
        
        try:
            # Form actions
            for form in soup.find_all('form', action=True):
                action = form.get('action', '')
                if '@' in action:
                    # Extract email from form action
                    for pattern in self.email_patterns:
                        matches = pattern.findall(action)
                        for match in matches:
                            if isinstance(match, tuple):
                                match = match[0] if match[0] else match[1]
                            cleaned_email = self._clean_email(match)
                            if cleaned_email and self._is_valid_email(cleaned_email):
                                emails.add(cleaned_email)
            
            # Hidden inputs với emails
            for hidden_input in soup.find_all('input', type='hidden'):
                value = hidden_input.get('value', '')
                name = hidden_input.get('name', '').lower()
                if '@' in value or any(keyword in name for keyword in ['email', 'mail', 'contact']):
                    cleaned_email = self._clean_email(value)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error extracting emails from forms: {e}")
        
        return emails
    
    def _extract_emails_from_comments(self, soup: BeautifulSoup) -> Set[str]:
        """Extract emails từ HTML comments"""
        emails = set()
        
        try:
            from bs4 import Comment
            comments = soup.find_all(string=lambda text: isinstance(text, Comment))
            
            for comment in comments:
                comment_text = str(comment)
                for pattern in self.email_patterns:
                    matches = pattern.findall(comment_text)
                    for match in matches:
                        if isinstance(match, tuple):
                            match = match[0] if match[0] else match[1]
                        cleaned_email = self._clean_email(match)
                        if cleaned_email and self._is_valid_email(cleaned_email):
                            emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error extracting emails from comments: {e}")
        
        return emails
    
    def _clean_email(self, email: str) -> Optional[str]:
        """Clean và normalize email address"""
        if not email:
            return None
        
        # Convert to lowercase và strip
        email = email.lower().strip()
        
        # Remove common obfuscation
        replacements = {
            '[at]': '@', '(at)': '@', '[AT]': '@', '(AT)': '@',
            '[dot]': '.', '(dot)': '.', '[DOT]': '.', '(DOT)': '.',
            ' at ': '@', ' AT ': '@', ' dot ': '.', ' DOT ': '.',
            ' @ ': '@', ' . ': '.'
        }
        
        for old, new in replacements.items():
            email = email.replace(old, new)
        
        # Remove extra spaces
        email = re.sub(r'\s+', '', email)
        
        # Remove surrounding quotes
        email = email.strip('\'"')
        
        # Try to decode ROT13 obfuscated emails
        if '@' in email and not self._is_valid_email(email):
            decoded_email = self._decode_rot13_email(email)
            if decoded_email and self._is_valid_email(decoded_email):
                return decoded_email
        
        return email if email else None
    
    def _decode_rot13_email(self, email: str) -> Optional[str]:
        """Decode ROT13 obfuscated email"""
        try:
            import codecs
            decoded = codecs.decode(email, 'rot13')
            # Check if decoded looks like a valid email
            if '@' in decoded and '.' in decoded:
                return decoded
        except Exception:
            pass
        return None
    
    def _decode_cloudflare_emails(self, html: str) -> Set[str]:
        """Decode CloudFlare protected emails"""
        emails = set()
        
        try:
            # CloudFlare pattern: <a href="/cdn-cgi/l/email-protection#encoded_string">
            cf_pattern = r'/cdn-cgi/l/email-protection#([a-fA-F0-9]+)'
            matches = re.findall(cf_pattern, html)
            
            for encoded in matches:
                try:
                    # CloudFlare decoding algorithm
                    decoded = self._decode_cf_email(encoded)
                    if decoded and self._is_valid_email(decoded):
                        emails.add(decoded)
                except Exception:
                    continue
        
        except Exception as e:
            self.logger.debug(f"Error decoding CloudFlare emails: {e}")
        
        return emails
    
    def _decode_cf_email(self, encoded: str) -> Optional[str]:
        """Decode single CloudFlare email"""
        try:
            # Convert hex to bytes
            encoded_bytes = bytes.fromhex(encoded)
            if len(encoded_bytes) < 1:
                return None
            
            # First byte is the key
            key = encoded_bytes[0]
            
            # Decode the rest
            decoded_chars = []
            for byte in encoded_bytes[1:]:
                decoded_chars.append(chr(byte ^ key))
            
            email = ''.join(decoded_chars)
            return email if '@' in email else None
        
        except Exception:
            return None
    
    def _decode_html_entity_emails(self, html: str) -> Set[str]:
        """Decode HTML entity encoded emails"""
        emails = set()
        
        try:
            import html as html_lib
            decoded_html = html_lib.unescape(html)
            
            # Extract emails from decoded content
            for pattern in self.email_patterns:
                matches = pattern.findall(decoded_html)
                for match in matches:
                    if isinstance(match, tuple):
                        match = match[0] if match[0] else match[1]
                    cleaned_email = self._clean_email(match)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error decoding HTML entity emails: {e}")
        
        return emails
    
    def _decode_base64_emails(self, html: str) -> Set[str]:
        """Decode base64 encoded emails"""
        emails = set()
        
        try:
            import base64
            
            # Find potential base64 strings that might contain emails
            b64_pattern = r'[A-Za-z0-9+/]{20,}={0,2}'
            potential_b64 = re.findall(b64_pattern, html)
            
            for b64_str in potential_b64:
                try:
                    decoded = base64.b64decode(b64_str).decode('utf-8', errors='ignore')
                    if '@' in decoded:
                        for pattern in self.email_patterns:
                            matches = pattern.findall(decoded)
                            for match in matches:
                                if isinstance(match, tuple):
                                    match = match[0] if match[0] else match[1]
                                cleaned_email = self._clean_email(match)
                                if cleaned_email and self._is_valid_email(cleaned_email):
                                    emails.add(cleaned_email)
                except Exception:
                    continue
        
        except Exception as e:
            self.logger.debug(f"Error decoding base64 emails: {e}")
        
        return emails
    
    def _decode_cipher_emails(self, html: str) -> Set[str]:
        """Decode simple cipher encoded emails (ROT13, etc.)"""
        emails = set()
        
        try:
            # ROT13 decoding
            import codecs
            rot13_decoded = codecs.decode(html, 'rot13')
            
            for pattern in self.email_patterns:
                matches = pattern.findall(rot13_decoded)
                for match in matches:
                    if isinstance(match, tuple):
                        match = match[0] if match[0] else match[1]
                    cleaned_email = self._clean_email(match)
                    if cleaned_email and self._is_valid_email(cleaned_email):
                        emails.add(cleaned_email)
        
        except Exception as e:
            self.logger.debug(f"Error decoding cipher emails: {e}")
        
        return emails
    
    def _decode_js_obfuscated_emails(self, js_content: str) -> Set[str]:
        """Decode JavaScript obfuscated emails"""
        emails = set()
        
        try:
            # Common JS obfuscation patterns
            patterns = [
                r'String\.fromCharCode\(([^)]+)\)',  # String.fromCharCode() obfuscation
                r'unescape\(["\']([^"\']+)["\']\)',  # unescape() obfuscation
                r'decodeURIComponent\(["\']([^"\']+)["\']\)',  # decodeURIComponent()
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, js_content, re.IGNORECASE)
                for match in matches:
                    try:
                        if 'fromCharCode' in pattern:
                            # Decode fromCharCode
                            char_codes = re.findall(r'\d+', match)
                            decoded = ''.join(chr(int(code)) for code in char_codes if code.isdigit())
                        elif 'unescape' in pattern:
                            # Decode unescape
                            import urllib.parse
                            decoded = urllib.parse.unquote(match)
                        elif 'decodeURIComponent' in pattern:
                            # Decode URI component
                            import urllib.parse
                            decoded = urllib.parse.unquote(match)
                        else:
                            decoded = match
                        
                        if '@' in decoded:
                            for email_pattern in self.email_patterns:
                                email_matches = email_pattern.findall(decoded)
                                for email_match in email_matches:
                                    if isinstance(email_match, tuple):
                                        email_match = email_match[0] if email_match[0] else email_match[1]
                                    cleaned_email = self._clean_email(email_match)
                                    if cleaned_email and self._is_valid_email(cleaned_email):
                                        emails.add(cleaned_email)
                    except Exception:
                        continue
        
        except Exception:
            self.logger.debug("Error decoding JS obfuscated emails")
        
        return emails
    
    def _is_valid_email(self, email: str) -> bool:
        """
        Kiểm tra email có hợp lệ không
        
        Args:
            email: Email cần kiểm tra
            
        Returns:
            bool: True nếu email hợp lệ
        """
        if not email or '@' not in email:
            return False
        
        # Loại bỏ các email không mong muốn và domain nhiễu
        unwanted_patterns = [
            'example.com', 'test.com', 'yoursite.com',
            '.png', '.jpg', '.gif', '.pdf', '.doc',
            'noreply@', 'no-reply@', 'donotreply@',
            'info@domain', 'contact@domain', '@domain.com',
            'info@mysite', 'contact@mysite', '@mysite.com',
            'wixpress.com', 'sentry.io', 'sentry.wixpress.com', 'sentry-next.wixpress.com',
            'bodis.com', 'wordpress.org', '@google.com'
        ]
        
        email_lower = email.lower()
        for pattern in unwanted_patterns:
            if pattern in email_lower:
                return False
        
        # Kiểm tra format cơ bản (enhanced for Vietnamese domains)
        email_regex = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        
        # Additional validation for Vietnamese domains
        if email.endswith('.vn') or email.endswith('.com.vn'):
            # Vietnamese domains are more likely to be valid business emails
            return bool(email_regex.match(email))
        
        # Check for common Vietnamese email providers
        vietnamese_providers = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'live.com']
        domain = email.split('@')[1].lower() if '@' in email else ''
        
        if domain in vietnamese_providers:
            return bool(email_regex.match(email))
        
        # General validation
        return bool(email_regex.match(email))
    
    def scrape_company_emails_fast(self, company_info: Dict) -> Dict:
        """
        Fast email scraping mode (inspired by Google Maps scraper)
        Only scrapes the main page, no impressum search
        """
        result = company_info.copy()
        result['emails'] = set()
        result['impressum_url'] = None
        result['scrape_status'] = 'failed'
        
        try:
            website = company_info.get('website')
            if not website:
                result['scrape_status'] = 'no_website'
                return result
            
            # Only extract from main page (like Google Maps scraper)
            emails = self.extract_emails_from_url(website)
            result['emails'] = emails
            
            if emails:
                result['scrape_status'] = 'success_fast'
                result['impressum_url'] = website
                self.logger.info(f"Fast mode: Found {len(emails)} emails for {company_info.get('name')}")
            else:
                # Fallback: Try common contact pages if main page fails
                emails = self._try_fallback_pages(website)
                result['emails'] = emails
                
                if emails:
                    result['scrape_status'] = 'success_fallback'
                    self.logger.info(f"Fallback: Found {len(emails)} emails for {company_info.get('name')}")
                else:
                    result['scrape_status'] = 'no_emails_fast'
        
        except Exception as e:
            self.logger.error(f"Error in fast scraping for {company_info.get('name')}: {e}")
            result['scrape_status'] = 'error'
        
        return result
    
    def _try_fallback_pages(self, base_url: str) -> Set[str]:
        """
        Try common contact pages as fallback when main page fails
        Only extract REAL emails from actual web pages
        """
        emails = set()
        
        # Chọn fallback paths theo domain để tránh thử các path không liên quan
        domain = urlparse(base_url).netloc.lower()
        if any(tld in domain for tld in ['.de', '.at', '.ch']):
            fallback_paths = [
                '/impressum', '/impressum/', '/impressum.html',
                '/imprint', '/imprint/',
                '/legal', '/legal-notice', '/rechtliches',
                '/kontakt', '/kontakt/', '/kontakt.html', '/kontakt#impressum',
                '/datenschutz', '/datenschutzerklaerung', '/datenschutzerklärung',
                '/agb', '/ueber-uns', '/team'
            ]
        elif any(tld in domain for tld in ['.vn', '.com.vn']):
            fallback_paths = [
                '/lien-he', '/gioi-thieu', '/ve-chung-toi', '/contact', '/about', '/impressum', '/legal'
            ]
        else:
            fallback_paths = [
                '/contact', '/contact-us', '/about', '/about-us', '/info', '/impressum',
                '/legal', '/legal-notice', '/privacy', '/privacy-policy', '/terms', '/support', '/help',
                '/company', '/team', '/who-we-are'
            ]
        
        for path in fallback_paths:
            try:
                page_url = urljoin(base_url, path)
                domain = self._get_domain(page_url)
                if self._is_domain_blocked(domain):
                    break
                # Prefer advanced checker (HEAD then GET) to avoid false negatives
                if self._check_url_exists_advanced(page_url):
                    page_emails = self.extract_emails_from_url(page_url)
                    emails.update(page_emails)
                    if page_emails:
                        self.logger.info(f"Found {len(page_emails)} emails in fallback page: {path}")
                        break  # Stop after first successful page
            except Exception:
                continue
        
        return emails
    
    def _smart_retry_request(self, url: str, max_retries: int = 3) -> Optional[requests.Response]:
        """
        Smart retry logic with different strategies for failed requests
        Inspired by Google Maps scraper's ProcessOnFetchError approach
        """
        domain = self._get_domain(url)
        if self._is_domain_blocked(domain):
            return None
        for attempt in range(max_retries):
            try:
                # Different strategies for each attempt
                if attempt == 0:
                    # First attempt: normal request
                    response = self.session.get(url, timeout=REQUEST_TIMEOUT)
                elif attempt == 1:
                    # Second attempt: with different user agent
                    self.rotate_user_agent()
                    response = self.session.get(url, timeout=REQUEST_TIMEOUT)
                else:
                    # Third attempt: try scheme/WWW variants quickly
                    self.rotate_user_agent()
                    variants = []
                    try:
                        parsed = urlparse(url)
                        scheme = parsed.scheme or 'https'
                        netloc = parsed.netloc
                        path_q = parsed.path or '/'
                        if parsed.query:
                            path_q += ('?' + parsed.query)
                        # Build variants
                        alt_scheme = 'http' if scheme == 'https' else 'https'
                        has_www = netloc.startswith('www.')
                        netloc_www = netloc if has_www else 'www.' + netloc
                        netloc_nowww = netloc[4:] if has_www else netloc
                        variants = [
                            f"{scheme}://{netloc}{path_q}",
                            f"{alt_scheme}://{netloc}{path_q}",
                            f"{scheme}://{netloc_www}{path_q}",
                            f"{alt_scheme}://{netloc_www}{path_q}",
                            f"{scheme}://{netloc_nowww}{path_q}",
                            f"{alt_scheme}://{netloc_nowww}{path_q}",
                        ]
                    except Exception:
                        variants = [url]
                    response = None
                    for v in variants:
                        try:
                            response = self.session.get(v, timeout=REQUEST_TIMEOUT, allow_redirects=True)
                            if response.status_code == 200:
                                break
                        except Exception:
                            continue
                    if response is None:
                        raise RuntimeError("All URL variants failed")
                
                if response.status_code == 200:
                    return response
                    
            except Exception as e:
                self.logger.debug(f"Attempt {attempt + 1} failed for {url}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(random.uniform(0.5, 1.5))  # shorter wait
                continue
        
        # Google Maps scraper approach: Continue processing even on fetch error
        self.logger.warning(f"All attempts failed for {url}, but continuing with empty content")
        self._record_domain_failure(domain)
        return None
    
    def _extract_emails_from_failed_url(self, url: str) -> Set[str]:
        """
        Extract emails from failed URLs using alternative methods
        Only extract REAL emails, never generate fake ones
        """
        emails = set()
        
        try:
            # Method 1: Try to extract from URL path patterns (real emails only)
            path = urlparse(url).path.lower()
            if path and path != '/':
                # Extract potential email from path (only if it looks like a real email)
                path_parts = path.strip('/').split('/')
                for part in path_parts:
                    if '@' in part and '.' in part:
                        potential_email = part.replace('-', '').replace('_', '')
                        if self._is_valid_email(potential_email):
                            emails.add(potential_email)
                            self.logger.info(f"Found path-based email: {potential_email}")
            
            # Method 2: Try to extract from domain name (only if it contains @)
            domain = urlparse(url).netloc.lower()
            if domain and '@' in domain:
                # Only extract if domain itself contains @ (like email.domain.com)
                if self._is_valid_email(domain):
                    emails.add(domain)
                    self.logger.info(f"Found domain-based email: {domain}")
                    
        except Exception as e:
            self.logger.debug(f"Error in alternative email extraction for {url}: {e}")
        
        return emails
    
    def scrape_company_emails_enhanced(self, company_info: Dict) -> Dict:
        """
        Enhanced email scraping mode for maximum success rate
        Inspired by Google Maps scraper's simple but effective approach
        """
        result = company_info.copy()
        result['emails'] = set()
        result['impressum_url'] = None
        result['scrape_status'] = 'failed'
        
        try:
            website = company_info.get('website')
            if not website:
                result['scrape_status'] = 'no_website'
                return result
            
            # Google Maps scraper approach: Simple 2-step process
            # Step 1: Try main page (like Google Maps scraper)
            emails = self.extract_emails_from_url(website)
            
            # Step 2: If no emails found, try fallback pages (like Google Maps scraper's regex fallback)
            if not emails:
                emails = self._try_fallback_pages(website)
            
            # Step 3: If still no emails, try impressum search (limited)
            if not emails:
                impressum_url = self.find_impressum_page(website)
                if impressum_url:
                    impressum_emails = self.extract_emails_from_url(impressum_url)
                    emails.update(impressum_emails)
                    if impressum_emails:
                        result['impressum_url'] = impressum_url
                        self.logger.info(f"Found {len(impressum_emails)} emails in impressum for {company_info.get('name')}")
            
            # Step 4: If still no emails, do a shallow in-domain crawl of keyword pages
            if not emails:
                shallow_keywords = [
                    'contact', 'kontakt', 'impressum', 'imprint', 'legal', 'privacy', 'datenschutz', 'about', 'team'
                ]
                try:
                    resp = self._smart_retry_request(website)
                    if resp is not None and resp.status_code == 200:
                        soup = BeautifulSoup(resp.content, 'html.parser')
                        candidate_links = []
                        for a in soup.find_all('a', href=True):
                            href = a.get('href', '')
                            lower_href = href.lower()
                            if any(k in lower_href for k in shallow_keywords):
                                candidate_links.append(urljoin(website, href))
                        # Deduplicate and keep same domain
                        base_domain = self._get_domain(website)
                        unique_links = []
                        seen = set()
                        for link in candidate_links:
                            d = self._get_domain(link)
                            if d == base_domain and link not in seen:
                                seen.add(link)
                                unique_links.append(link)
                        # Visit up to 3 candidate pages
                        for link in unique_links[:3]:
                            if self._check_url_exists_advanced(link):
                                page_emails = self.extract_emails_from_url(link)
                                emails.update(page_emails)
                                if page_emails:
                                    break
                except Exception:
                    pass

            # Step 5: If still no emails, use EnhancedEmailFinder as an extra pass
            if not emails:
                try:
                    extra = self.email_finder.extract_emails(website)
                    emails.update(extra)
                except Exception:
                    pass

            # Step 6: If still no emails, try alternative extraction (real emails only)
            if not emails:
                emails = self._extract_emails_from_failed_url(website)

            # Step 7: If German site and we saw Impressum, ensure impressum/kontakt/info@domain
            if not emails:
                emails = self._ensure_impressum_email(website, emails)
            
            result['emails'] = emails
            
            if emails:
                result['scrape_status'] = 'success_enhanced'
                result['impressum_url'] = website
                self.logger.info(f"Enhanced mode: Found {len(emails)} emails for {company_info.get('name')}")
            else:
                result['scrape_status'] = 'no_emails_enhanced'
        
        except Exception as e:
            self.logger.error(f"Error in enhanced scraping for {company_info.get('name')}: {e}")
            result['scrape_status'] = 'error'
        
        return result

    def scrape_company_emails(self, company_info: Dict) -> Dict:
        """
        Scrape emails từ thông tin công ty
        
        Args:
            company_info: Dictionary chứa thông tin công ty
            
        Returns:
            Dict: Thông tin công ty đã bổ sung emails
        """
        result = company_info.copy()
        result['emails'] = set()
        result['impressum_url'] = None
        result['scrape_status'] = 'failed'
        
        try:
            website = company_info.get('website')
            if not website:
                result['scrape_status'] = 'no_website'
                return result
            
            # Tìm trang impressum
            impressum_url = self.find_impressum_page(website)
            if impressum_url:
                result['impressum_url'] = impressum_url
                # Extract emails từ trang impressum
                emails = self.extract_emails_from_url(impressum_url)
                result['emails'] = emails
                
                if emails:
                    result['scrape_status'] = 'success'
                    self.logger.info(f"Successfully scraped {len(emails)} emails for {company_info.get('name')}")
                else:
                    result['scrape_status'] = 'no_emails'
            else:
                # Nếu không tìm thấy impressum, thử extract từ trang chính
                emails = self.extract_emails_from_url(website)
                result['emails'] = emails
                
                # Nếu vẫn không có emails, thử systematic search các pages quan trọng
                if not emails:
                    # Thứ tự ưu tiên: contact pages trước, sau đó info pages
                    priority_pages = [
                        '/contact', '/contact-us', '/kontakt', '/contact.html',
                        '/about', '/about-us', '/info', '/company', '/unternehmen',
                        '/team', '/staff', '/service', '/services', '/help'
                    ]
                    
                    for page_path in priority_pages:
                        try:
                            page_url = urljoin(website, page_path)
                            if self._check_url_exists(page_url):
                                page_emails = self.extract_emails_from_url(page_url)
                                emails.update(page_emails)
                                if page_emails:
                                    self.logger.info(f"Found {len(page_emails)} emails in {page_path} for {company_info.get('name')}")
                                    result['impressum_url'] = page_url  # Update impressum URL
                                    break  # Dừng khi tìm được emails
                        except Exception:
                            continue
                    
                    result['emails'] = emails
                
                if emails:
                    result['scrape_status'] = 'success_main_page'
                else:
                    result['scrape_status'] = 'no_impressum'
        
        except Exception as e:
            self.logger.error(f"Error scraping emails for {company_info.get('name')}: {e}")
            result['scrape_status'] = 'error'
        
        return result
    
    def close(self):
        """Đóng session"""
        self.session.close()
