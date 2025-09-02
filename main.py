#!/usr/bin/env python3
"""
Main script for company email scraper
Sử dụng Google Places API để tìm công ty và scrape emails từ trang impressum
"""
import argparse
import sys
import os
from email_scraper import EmailScraper
from config import DEFAULT_SEARCH_QUERY, DEFAULT_LOCATION, MAX_RESULTS, MAX_THREADS

def main():
    parser = argparse.ArgumentParser(
        description='Scrape emails from company impressum pages using Google Places API'
    )
    
    parser.add_argument(
        '--query', '-q',
        default=DEFAULT_SEARCH_QUERY,
        help=f'Search query for companies (default: {DEFAULT_SEARCH_QUERY})'
    )
    
    parser.add_argument(
        '--location', '-l',
        default=DEFAULT_LOCATION,
        help=f'Location to search in (default: {DEFAULT_LOCATION})'
    )
    
    parser.add_argument(
        '--max-results', '-r',
        type=int,
        default=MAX_RESULTS,
        help=f'Maximum number of companies to process (default: {MAX_RESULTS})'
    )
    
    parser.add_argument(
        '--max-threads', '-t',
        type=int,
        default=MAX_THREADS,
        help=f'Maximum number of threads for parallel processing (default: {MAX_THREADS})'
    )
    
    parser.add_argument(
        '--output', '-o',
        default='company_emails.csv',
        help='Output CSV file name (default: company_emails.csv)'
    )
    
    parser.add_argument(
        '--json-output',
        help='Also save results to JSON file'
    )
    
    parser.add_argument(
        '--api-key',
        help='Google Places API key (can also be set via GOOGLE_PLACES_API_KEY env var)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    parser.add_argument(
        '--fast-mode',
        action='store_true',
        help='Enable fast mode (only scrape main page, no impressum search) - inspired by Google Maps scraper'
    )
    
    parser.add_argument(
        '--enhanced-mode',
        action='store_true',
        help='Enable enhanced mode with fallback strategies and improved email patterns (recommended for higher success rate)'
    )
    
    args = parser.parse_args()
    
    # Kiểm tra API key
    api_key = args.api_key or os.getenv('GOOGLE_PLACES_API_KEY')
    if not api_key:
        print("Error: Google Places API key is required!")
        print("Set it via --api-key argument or GOOGLE_PLACES_API_KEY environment variable")
        sys.exit(1)
    
    # Tạo scraper instance
    try:
        # Enhanced mode overrides fast mode
        if args.enhanced_mode:
            scraper = EmailScraper(api_key=api_key, fast_mode=False, enhanced_mode=True)
        else:
            scraper = EmailScraper(api_key=api_key, fast_mode=args.fast_mode, enhanced_mode=False)
    except Exception as e:
        print(f"Error initializing scraper: {e}")
        sys.exit(1)
    
    # Thực hiện scraping
    print(f"Starting email scraping...")
    print(f"Query: {args.query}")
    print(f"Location: {args.location}")
    print(f"Max results: {args.max_results}")
    print(f"Max threads: {args.max_threads}")
    print(f"Fast mode: {'Enabled' if args.fast_mode and not args.enhanced_mode else 'Disabled'}")
    print(f"Enhanced mode: {'Enabled' if args.enhanced_mode else 'Disabled'}")
    print("-" * 50)
    
    try:
        results = scraper.search_and_scrape(
            query=args.query,
            location=args.location,
            max_results=args.max_results,
            max_threads=args.max_threads
        )
        
        if results:
            # Lưu kết quả
            scraper.save_results_to_csv(results, args.output)
            
            if args.json_output:
                scraper.save_results_to_json(results, args.json_output)
            
            # In thống kê
            scraper.print_statistics(results)
            
            print(f"\nResults saved to: {args.output}")
            if args.json_output:
                print(f"JSON results saved to: {args.json_output}")
        else:
            print("No results found!")
    
    except KeyboardInterrupt:
        print("\nScraping interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"Error during scraping: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
