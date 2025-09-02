"""
Multi-threaded email scraper orchestrator
"""
import logging
import csv
import json
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict
import threading
from places_api_client import PlacesAPIClient
from web_scraper import WebScraper
from config import MAX_THREADS, OUTPUT_FILE, LOG_FILE

class EmailScraper:
    def __init__(self, api_key: str = None, fast_mode: bool = False, enhanced_mode: bool = False):
        self.places_client = PlacesAPIClient(api_key) if api_key else PlacesAPIClient()
        self.fast_mode = fast_mode  # Fast mode inspired by Google Maps scraper
        self.enhanced_mode = enhanced_mode  # Enhanced mode for higher success rate
        self.setup_logging()
        self.results = []
        self.results_lock = threading.Lock()
        
    def setup_logging(self):
        """Thiết lập logging"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(LOG_FILE, encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def scrape_single_company(self, company_info: Dict) -> Dict:
        """
        Scrape emails từ một công ty (được gọi trong thread)
        
        Args:
            company_info: Thông tin công ty
            
        Returns:
            Dict: Kết quả scraping
        """
        scraper = WebScraper()
        try:
            # Use enhanced mode if enabled (highest success rate)
            if self.enhanced_mode:
                result = scraper.scrape_company_emails_enhanced(company_info)
            elif self.fast_mode:
                result = scraper.scrape_company_emails_fast(company_info)
            else:
                result = scraper.scrape_company_emails(company_info)
            
            # Thread-safe thêm kết quả vào list
            with self.results_lock:
                self.results.append(result)
            
            # Log progress
            company_name = company_info.get('name', 'Unknown')
            email_count = len(result.get('emails', set()))
            status = result.get('scrape_status', 'unknown')
            
            self.logger.info(f"Processed: {company_name} - Status: {status} - Emails: {email_count}")
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error processing company {company_info.get('name')}: {e}")
            return {**company_info, 'emails': set(), 'scrape_status': 'error', 'error': str(e)}
        finally:
            scraper.close()
    
    def scrape_companies_parallel(self, companies: List[Dict], max_threads: int = MAX_THREADS) -> List[Dict]:
        """
        Scrape emails từ danh sách công ty sử dụng multi-threading
        
        Args:
            companies: Danh sách thông tin công ty
            max_threads: Số thread tối đa
            
        Returns:
            List[Dict]: Kết quả scraping
        """
        self.logger.info(f"Starting to scrape {len(companies)} companies with {max_threads} threads")
        
        # Reset results
        with self.results_lock:
            self.results = []
        
        # Sử dụng ThreadPoolExecutor để xử lý song song
        with ThreadPoolExecutor(max_workers=max_threads) as executor:
            # Submit tất cả tasks
            future_to_company = {
                executor.submit(self.scrape_single_company, company): company 
                for company in companies
            }
            
            # Xử lý kết quả khi hoàn thành
            completed_count = 0
            for future in as_completed(future_to_company):
                completed_count += 1
                company = future_to_company[future]
                
                try:
                    result = future.result()
                    self.logger.info(f"Progress: {completed_count}/{len(companies)} completed")
                    
                except Exception as e:
                    self.logger.error(f"Error processing {company.get('name')}: {e}")
        
        self.logger.info(f"Completed scraping all {len(companies)} companies")
        return self.results.copy()
    
    def search_and_scrape(self, query: str = "companies", location: str = "Germany", 
                         max_results: int = 50, max_threads: int = MAX_THREADS) -> List[Dict]:
        """
        Tìm kiếm công ty và scrape emails
        
        Args:
            query: Từ khóa tìm kiếm
            location: Địa điểm
            max_results: Số kết quả tối đa
            max_threads: Số thread tối đa
            
        Returns:
            List[Dict]: Kết quả scraping
        """
        self.logger.info(f"Searching for companies: {query} in {location}")
        
        # Tìm kiếm công ty qua Places API
        companies = self.places_client.search_companies(
            query=query, 
            location=location, 
            max_results=max_results
        )
        
        if not companies:
            self.logger.warning("No companies found")
            return []
        
        # Lọc CHẶT CHẼ chỉ lấy website thực sự có khả năng có impressum
        companies_with_real_website = []
        
        # Danh sách domains bị loại bỏ hoàn toàn
        excluded_domains = [
            'facebook.com', 'instagram.com', 'twitter.com', 'linkedin.com', 
            'youtube.com', 'tiktok.com', 'zalo.me', 'shopee.vn', 'lazada.vn',
            'grab.com', 'gojek.com', 'foursquare.com', 'yelp.com',
            'tripadvisor.com', 'booking.com', 'agoda.com', 'expedia.com',
            'google.com', 'maps.google.com', 'plus.google.com'
        ]
        
        # Danh sách domains ưu tiên (có khả năng cao có impressum)
        priority_domains = [
            '.de', '.com', '.net', '.org', '.co.uk', '.fr', '.it', 
            '.es', '.nl', '.at', '.ch', '.vn', '.com.vn', '.co.jp'
        ]
        
        for company in companies:
            website = company.get('website', '').strip()
            if website:
                website_lower = website.lower()
                
                # Loại bỏ hoàn toàn social media và marketplace
                is_excluded = any(domain in website_lower for domain in excluded_domains)
                
                if not is_excluded:
                    # Ưu tiên websites có domain extensions phù hợp
                    has_priority_domain = any(domain in website_lower for domain in priority_domains)
                    
                    # Chỉ lấy nếu:
                    # 1. Có priority domain HOẶC
                    # 2. Là proper URL (có http/https và domain name)
                    if has_priority_domain or (website.startswith(('http://', 'https://')) and '.' in website):
                        companies_with_real_website.append(company)
                        self.logger.debug(f"Selected website: {website} for {company.get('name')}")
                    else:
                        self.logger.debug(f"Skipping non-priority website: {website}")
                else:
                    self.logger.debug(f"Excluded social/marketplace: {website} for {company.get('name')}")
        
        companies_with_website = companies_with_real_website
        
        self.logger.info(f"Found {len(companies_with_website)} companies with websites out of {len(companies)} total")
        
        if not companies_with_website:
            self.logger.warning("No companies with websites found")
            return []
        
        # Scrape emails từ các công ty
        results = self.scrape_companies_parallel(companies_with_website, max_threads)
        
        return results
    
    def save_results_to_csv(self, results: List[Dict], filename: str = OUTPUT_FILE):
        """
        Lưu kết quả ra file CSV
        
        Args:
            results: Kết quả scraping
            filename: Tên file output
        """
        if not results:
            self.logger.warning("No results to save")
            return
        
        try:
            with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                fieldnames = [
                    'name', 'address', 'full_address', 'website', 'phone',
                    'rating', 'total_ratings', 'business_status', 'types',
                    'emails', 'email_count', 'impressum_url', 'scrape_status'
                ]
                
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                writer.writeheader()
                
                for result in results:
                    # Chuyển đổi set emails thành string
                    emails = result.get('emails', set())
                    if isinstance(emails, set):
                        emails_str = '; '.join(sorted(emails))
                    else:
                        emails_str = str(emails)
                    
                    # Chuyển đổi types list thành string
                    types = result.get('types', [])
                    if isinstance(types, list):
                        types_str = '; '.join(types)
                    else:
                        types_str = str(types)
                    
                    row = {
                        'name': result.get('name', ''),
                        'address': result.get('address', ''),
                        'full_address': result.get('full_address', ''),
                        'website': result.get('website', ''),
                        'phone': result.get('phone', ''),
                        'rating': result.get('rating', ''),
                        'total_ratings': result.get('total_ratings', ''),
                        'business_status': result.get('business_status', ''),
                        'types': types_str,
                        'emails': emails_str,
                        'email_count': len(emails) if isinstance(emails, (set, list)) else 0,
                        'impressum_url': result.get('impressum_url', ''),
                        'scrape_status': result.get('scrape_status', '')
                    }
                    
                    writer.writerow(row)
            
            self.logger.info(f"Results saved to {filename}")
            
        except Exception as e:
            self.logger.error(f"Error saving results to CSV: {e}")
    
    def save_results_to_json(self, results: List[Dict], filename: str = None):
        """
        Lưu kết quả ra file JSON
        
        Args:
            results: Kết quả scraping
            filename: Tên file output
        """
        if filename is None:
            filename = OUTPUT_FILE.replace('.csv', '.json')
        
        try:
            # Chuyển đổi sets thành lists để serialize JSON
            json_results = []
            for result in results:
                json_result = result.copy()
                if 'emails' in json_result and isinstance(json_result['emails'], set):
                    json_result['emails'] = list(json_result['emails'])
                json_results.append(json_result)
            
            with open(filename, 'w', encoding='utf-8') as jsonfile:
                json.dump(json_results, jsonfile, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Results saved to {filename}")
            
        except Exception as e:
            self.logger.error(f"Error saving results to JSON: {e}")
    
    def get_statistics(self, results: List[Dict]) -> Dict:
        """
        Tính toán thống kê kết quả
        
        Args:
            results: Kết quả scraping
            
        Returns:
            Dict: Thống kê
        """
        if not results:
            return {}
        
        total_companies = len(results)
        companies_with_emails = len([r for r in results if r.get('emails') and len(r['emails']) > 0])
        total_emails = sum(len(r.get('emails', set())) for r in results)
        
        status_counts = {}
        for result in results:
            status = result.get('scrape_status', 'unknown')
            status_counts[status] = status_counts.get(status, 0) + 1
        
        stats = {
            'total_companies': total_companies,
            'companies_with_emails': companies_with_emails,
            'success_rate': (companies_with_emails / total_companies * 100) if total_companies > 0 else 0,
            'total_emails_found': total_emails,
            'average_emails_per_company': (total_emails / companies_with_emails) if companies_with_emails > 0 else 0,
            'status_breakdown': status_counts,
            'timestamp': datetime.now().isoformat()
        }
        
        return stats
    
    def print_statistics(self, results: List[Dict]):
        """
        In thống kê ra console
        
        Args:
            results: Kết quả scraping
        """
        stats = self.get_statistics(results)
        
        print("\n" + "="*50)
        print("SCRAPING STATISTICS")
        print("="*50)
        print(f"Total companies processed: {stats.get('total_companies', 0)}")
        print(f"Companies with emails found: {stats.get('companies_with_emails', 0)}")
        print(f"Success rate: {stats.get('success_rate', 0):.2f}%")
        print(f"Average emails per successful company: {stats.get('average_emails_per_company', 0):.2f}")
        
        print(f"\nStatus breakdown:")
        for status, count in stats.get('status_breakdown', {}).items():
            print(f"  {status}: {count}")
        
        print("="*50)
