"""
Configuration file for company email scraper
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Google Places API Configuration
GOOGLE_PLACES_API_KEY = os.getenv('GOOGLE_PLACES_API_KEY', '')

# Search Configuration
DEFAULT_SEARCH_QUERY = "companies"
DEFAULT_LOCATION = "Germany"  # Có thể thay đổi theo nhu cầu
DEFAULT_RADIUS = 50000  # Bán kính tìm kiếm (mét)
MAX_RESULTS = 100  # Số lượng kết quả tối đa

# Threading Configuration
MAX_THREADS = 8  # Số thread tối đa cho multi-threading (giảm để tránh rate limiting)
REQUEST_TIMEOUT = 10  # Timeout cho HTTP requests (giây) - reduced to avoid long hangs
RETRY_ATTEMPTS = 1  # Số lần retry khi request fail (minimize long-tail timeouts)
RETRY_BACKOFF = 0.5  # Backoff factor cho retry (faster failover)
RATE_LIMIT_DELAY = (0.3, 1.5)  # Random delay range giữa các requests (giây) - reduced for speed

# Per-company total time budget (seconds) to prevent end-of-run stalls
COMPANY_MAX_SECONDS = 35

# Email Extraction Configuration (enhanced patterns for higher success rate)
EMAIL_REGEX_PATTERNS = [
    # Standard email patterns
    r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
    r'mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',
    
    # Obfuscated email patterns (common in Vietnamese websites)
    r'[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}',  # Với spaces
    r'[A-Za-z0-9._%+-]+\[at\][A-Za-z0-9.-]+\.[A-Z|a-z]{2,}',   # [at] thay @
    r'[A-Za-z0-9._%+-]+\(at\)[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}',   # (at) thay @
    r'[A-Za-z0-9._%+-]+\s*\[AT\]\s*[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # [AT] thay @
    r'[A-Za-z0-9._%+-]+\s*\(AT\)\s*[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # (AT) thay @
    r'[A-Za-z0-9._%+-]+\s*\[dot\]\s*[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # [dot] thay .
    r'[A-Za-z0-9._%+-]+\s*\(dot\)\s*[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # (dot) thay .
    
    # Vietnamese specific patterns
    r'[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*chấm\s*[A-Za-z]{2,}', # "chấm" thay .
    r'[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Za-z]{2,}', # dot with spaces
    
    # Labeled email patterns
    r'Email:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',  # "Email: xxx@yyy.com"
    r'E-mail:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', # "E-mail: xxx@yyy.com"
    r'Mail:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',   # "Mail: xxx@yyy.com"
    r'Contact:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', # "Contact: xxx@yyy.com"
    r'Liên hệ:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', # "Liên hệ: xxx@yyy.com"
    r'Gmail:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',   # "Gmail: xxx@yyy.com"
    r'Hotmail:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', # "Hotmail: xxx@yyy.com"
    r'Yahoo:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',   # "Yahoo: xxx@yyy.com"
    
    # Social media patterns (common in Vietnamese businesses)
    r'Facebook:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})', # "Facebook: xxx@yyy.com"
    r'Zalo:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',     # "Zalo: xxx@yyy.com"
    
    # Phone number patterns that might contain emails
    r'Tel:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',     # "Tel: xxx@yyy.com"
    r'Phone:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})',   # "Phone: xxx@yyy.com"
    
    # JSON/JavaScript patterns
    r'"email":\s*"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})"', # JSON format
    r"'email':\s*'([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})'", # JSON format
    r'email\s*=\s*["\']([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,})["\']', # JS assignment
    
    # Google Maps scraper inspired patterns (simple but effective)
    r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # Basic email pattern (most common)
    r'[A-Za-z0-9._%+-]+\s*@\s*[A-Za-z0-9.-]+\s*\.\s*[A-Z|a-z]{2,}', # With spaces around @ and .
    
    # Vietnamese business specific patterns
    r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.vn\b', # Vietnamese domains
    r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.com\.vn\b', # Vietnamese commercial domains
    
    # Common business email patterns
    r'info@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # info@domain.com
    r'contact@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # contact@domain.com
    r'sales@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # sales@domain.com
    r'support@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # support@domain.com
    r'admin@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}', # admin@domain.com
]

# Common impressum page paths (mở rộng)
IMPRESSUM_PATHS = [
    '/impressum', '/imprint', '/impressum.html', '/impressum.php',
    '/legal', '/kontakt', '/contact', '/about', '/datenschutz',
    '/contact-us', '/contact-us.html', '/contact.html', '/contact.php',
    '/about-us', '/about-us.html', '/about.html', '/about.php',
    '/privacy', '/privacy-policy', '/terms', '/terms-conditions',
    '/info', '/information', '/company', '/unternehmen', '/firma',
    '/service', '/services', '/help', '/support', '/agb',
    '/rechtliches', '/rechtliche-hinweise', '/disclaimer',
    '/anfahrt', '/standort', '/adresse', '/location',
    '/team', '/staff', '/mitarbeiter', '/personal'
]

# User Agent for web scraping
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'

# Output Configuration
OUTPUT_FILE = 'company_emails.csv'
LOG_FILE = 'scraper.log'
