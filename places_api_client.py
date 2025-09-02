"""
Google Places API (New) client for fetching company information
"""
import requests
import logging
import json
from typing import List, Dict, Optional
from config import GOOGLE_PLACES_API_KEY, DEFAULT_LOCATION, DEFAULT_RADIUS, MAX_RESULTS

class PlacesAPIClient:
    def __init__(self, api_key: str = GOOGLE_PLACES_API_KEY):
        if not api_key:
            raise ValueError("Google Places API key is required")
        
        self.api_key = api_key
        self.base_url = "https://places.googleapis.com/v1"
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'X-Goog-Api-Key': self.api_key,
            'X-Goog-FieldMask': 'places.id,places.displayName,places.formattedAddress,places.websiteUri,places.nationalPhoneNumber,places.rating,places.userRatingCount,places.businessStatus,places.types,places.location'
        })
        self.logger = logging.getLogger(__name__)
    
    def search_companies(self, query: str = "companies", location: str = DEFAULT_LOCATION, 
                        radius: int = DEFAULT_RADIUS, max_results: int = MAX_RESULTS) -> List[Dict]:
        """
        Tìm kiếm công ty sử dụng Google Places API (New)
        
        Args:
            query: Từ khóa tìm kiếm
            location: Địa điểm tìm kiếm
            radius: Bán kính tìm kiếm (mét)
            max_results: Số lượng kết quả tối đa
            
        Returns:
            List[Dict]: Danh sách thông tin công ty
        """
        companies = []
        
        try:
            # Strategy: Combination of Text Search + Nearby Search để có coverage tối đa
            all_companies = []
            seen_places = set()  # Tránh duplicates
            
            # Số lượng searches dựa trên max_results (tăng mạnh)
            if max_results <= 20:
                num_searches = 2
            elif max_results <= 50:
                num_searches = 6
            elif max_results <= 100:
                num_searches = 10
            elif max_results <= 200:
                num_searches = 15
            else:
                num_searches = 25  # Tăng mạnh cho requests lớn hơn 200
            
            self.logger.info(f"Performing {num_searches} comprehensive searches to get {max_results} results")
            
            # Search 1: Main location với original query (toàn khu vực)
            main_results = self.text_search(query, 20, location, None, 50000)  # Max 50km
            for company in main_results:
                identifier = company.get('place_id') or f"{company.get('name')}_{company.get('address')}"
                if identifier not in seen_places:
                    seen_places.add(identifier)
                    all_companies.append(company)
            
            self.logger.info(f"Main search (50km): Found {len(all_companies)} companies")
            
            # Searches 2+: Mở rộng toàn khu vực với multiple strategies
            for search_num in range(2, num_searches + 1):
                if len(all_companies) >= max_results:
                    break
                
                try:
                    # Strategy: Kết hợp Text Search + Nearby Search + Geographic expansion với nhiều radius và queries khác nhau
                    if search_num == 2:
                        # Nearby Search với radius nhỏ (2km) - tìm gần trước
                        location_coords = self._geocode_location(location)
                        if location_coords:
                            search_results = self.nearby_search(
                                location_coords["lat"], 
                                location_coords["lng"], 
                                radius=2000, 
                                query=query
                            )
                        else:
                            search_results = []
                    elif search_num == 3:
                        # Text search với từ khóa tea/coffee cụ thể
                        search_results = self.text_search(
                            f"{query} cafe tea coffee", 
                            20, 
                            location, 
                            None, 
                            10000
                        )
                    elif search_num == 4:
                        # Nearby search với radius trung bình (5km)
                        location_coords = self._geocode_location(location)
                        if location_coords:
                            search_results = self.nearby_search(
                                location_coords["lat"], 
                                location_coords["lng"], 
                                radius=5000, 
                                query=f"{query} cafe"
                            )
                        else:
                            search_results = []
                    elif search_num == 5:
                        # Text search với từ khóa tiếng Việt
                        search_results = self.text_search("quán trà bánh " + query, 20, location, None, 10000)
                    elif search_num == 6:
                        # Text search với từ khóa tiếng Việt khác
                        search_results = self.text_search("tiệc trà " + query, 20, location, None, 10000)
                    elif search_num == 7:
                        # Search với country-wide
                        country = self._extract_country_from_location(location)
                        search_results = self.text_search(f"{query} {country}", 20, None, None, None)
                    elif search_num == 8:
                        # Search với business suffix
                        search_results = self.text_search(f"{query} business", 20, location, None, 50000)
                    elif search_num == 9:
                        # Nearby search với large radius
                        location_coords = self._geocode_location(location)
                        if location_coords:
                            search_results = self.nearby_search(
                                location_coords["lat"], 
                                location_coords["lng"], 
                                radius=40000, 
                                query=f"{query} store"
                            )
                        else:
                            search_results = []
                    elif search_num == 10:
                        # Text search với generic terms
                        search_results = self.text_search(f"{query} company", 20, location, None, 50000)
                    else:
                        # Additional searches với variations
                        variations = [f"{query} center", f"{query} service", f"{query} place", f"{query} outlet", f"{query} market"]
                        variation_query = variations[(search_num - 11) % len(variations)]
                        search_results = self.text_search(variation_query, 20, location, None, 50000)
                    
                    if not search_results:
                        self.logger.info(f"Search {search_num}: No new results")
                        continue
                    
                    # Filter duplicates
                    new_companies = 0
                    for company in search_results:
                        identifier = company.get('place_id') or f"{company.get('name')}_{company.get('address')}"
                        
                        if identifier not in seen_places:
                            seen_places.add(identifier)
                            all_companies.append(company)
                            new_companies += 1
                            
                            if len(all_companies) >= max_results:
                                break
                    
                    self.logger.info(f"Search {search_num}: +{new_companies} companies (total: {len(all_companies)})")
                    
                    if len(all_companies) >= max_results:
                        break
                    
                    # Delay giữa các searches
                    import time
                    time.sleep(1)
                        
                except Exception as e:
                    self.logger.error(f"Error in search {search_num}: {e}")
                    continue
            
            self.logger.info(f"Found {len(all_companies)} unique companies from {num_searches} different searches")
            return all_companies[:max_results]
            
        except Exception as e:
            self.logger.error(f"Error searching companies: {e}")
            return companies
    
    def text_search(self, query: str, max_results: int = MAX_RESULTS, location: str = None, page_token: str = None, radius: int = None) -> List[Dict]:
        """
        Tìm kiếm bằng Text Search API (New)
        
        Args:
            query: Truy vấn tìm kiếm
            max_results: Số kết quả tối đa
            location: Địa điểm giới hạn tìm kiếm
            page_token: Token cho trang tiếp theo
            radius: Bán kính tìm kiếm (mét)
            
        Returns:
            List[Dict]: Danh sách công ty
        """
        companies = []
        total_results = 0
        max_pages = 3  # Số trang tối đa để tránh quá nhiều requests
        
        try:
            url = f"{self.base_url}/places:searchText"
            
            # Nếu có page_token, sử dụng nó thay vì tạo query mới
            if page_token:
                payload = {
                    "pageToken": page_token,
                    "maxResultCount": min(max_results, 20)
                }
            else:
                # Tạo query có location để tìm kiếm chính xác hơn
                if location:
                    full_query = f"{query} in {location}"
                else:
                    full_query = query
                    
                payload = {
                    "textQuery": full_query,
                    "maxResultCount": min(max_results, 20),  # API giới hạn tối đa 20 per request
                    "languageCode": "vi"
                }
            
            # Chỉ thêm location bias cho request đầu tiên (không có page_token)
            if location and not page_token:
                location_coords = self._geocode_location(location)
                if location_coords and radius is not None:
                    # Có radius limit
                    payload["locationBias"] = {
                        "circle": {
                            "center": {
                                "latitude": location_coords["lat"],
                                "longitude": location_coords["lng"]
                            },
                            "radius": float(radius)
                        }
                    }
                    self.logger.info(f"Using geocoded coordinates for {location} with radius {radius}m: {location_coords}")
                elif location_coords and radius is None:
                    # Không có radius limit - search với max radius
                    payload["locationBias"] = {
                        "circle": {
                            "center": {
                                "latitude": location_coords["lat"],
                                "longitude": location_coords["lng"]
                            },
                            "radius": 50000.0  # Max API limit
                        }
                    }
                    self.logger.info(f"Using geocoded coordinates for {location} with max radius (50km): {location_coords}")
                else:
                    self.logger.warning(f"Could not geocode location: {location}, using text search only")
            
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            
            data = response.json()
            places = data.get('places', [])
            
            for place in places:
                company_info = self._process_place_data(place)
                if company_info:
                    companies.append(company_info)
            
            # Lưu next page token để sử dụng trong lần gọi tiếp theo
            if 'nextPageToken' in data:
                self._last_next_page_token = data['nextPageToken']
            else:
                self._last_next_page_token = None
            
            return companies
            
        except requests.exceptions.RequestException as e:
            if hasattr(e, 'response') and e.response is not None:
                if e.response.status_code == 403:
                    raise ValueError("Invalid API key provided.")
                elif e.response.status_code == 400:
                    try:
                        error_details = e.response.json()
                        self.logger.error(f"Bad request in text search: {error_details}")
                    except:
                        self.logger.error(f"Bad request in text search: {e}")
                else:
                    self.logger.error(f"HTTP error in text search: {e}")
            else:
                self.logger.error(f"Request error in text search: {e}")
            return []
        except Exception as e:
            self.logger.error(f"Error in text search: {e}")
            return []
    
    def _geocode_location(self, location: str) -> Optional[Dict]:
        """
        Geocode location để lấy tọa độ
        
        Args:
            location: Tên địa điểm
            
        Returns:
            Optional[Dict]: Tọa độ {"lat": float, "lng": float} hoặc None
        """
        try:
            # Sử dụng Geocoding API để lấy tọa độ
            geocode_url = "https://maps.googleapis.com/maps/api/geocode/json"
            params = {
                "address": location,
                "key": self.api_key
            }
            
            response = requests.get(geocode_url, params=params)
            response.raise_for_status()
            
            data = response.json()
            
            if data.get("status") == "OK" and data.get("results"):
                location_data = data["results"][0]["geometry"]["location"]
                return {
                    "lat": location_data["lat"],
                    "lng": location_data["lng"]
                }
            
            self.logger.warning(f"Could not geocode location: {location}")
            return None
            
        except Exception as e:
            self.logger.error(f"Error geocoding location {location}: {e}")
            return None
    
    def _get_city_coordinates(self, location: str) -> Optional[Dict]:
        """
        Lấy tọa độ của các thành phố lớn (hardcoded để tránh phụ thuộc Geocoding API)
        
        Args:
            location: Tên thành phố
            
        Returns:
            Optional[Dict]: Tọa độ {"lat": float, "lng": float} hoặc None
        """
        if not location:
            return None
            
        location_lower = location.lower()
        
        # Tọa độ các thành phố lớn trên thế giới (fallback khi Geocoding API không hoạt động)
        city_coordinates = {
            # Việt Nam
            "ho chi minh": {"lat": 10.8231, "lng": 106.6297},
            "ho chi minh city": {"lat": 10.8231, "lng": 106.6297},
            "saigon": {"lat": 10.8231, "lng": 106.6297},
            "tp hcm": {"lat": 10.8231, "lng": 106.6297},
            "tphcm": {"lat": 10.8231, "lng": 106.6297},
            "hanoi": {"lat": 21.0285, "lng": 105.8542},
            "hà nội": {"lat": 21.0285, "lng": 105.8542},
            "ha noi": {"lat": 21.0285, "lng": 105.8542},
            "da nang": {"lat": 16.0471, "lng": 108.2068},
            "đà nẵng": {"lat": 16.0471, "lng": 108.2068},
            "danang": {"lat": 16.0471, "lng": 108.2068},
            "can tho": {"lat": 10.0452, "lng": 105.7469},
            "cần thơ": {"lat": 10.0452, "lng": 105.7469},
            
            # Châu Á
            "tokyo": {"lat": 35.6762, "lng": 139.6503},
            "seoul": {"lat": 37.5665, "lng": 126.9780},
            "bangkok": {"lat": 13.7563, "lng": 100.5018},
            "singapore": {"lat": 1.3521, "lng": 103.8198},
            "kuala lumpur": {"lat": 3.1390, "lng": 101.6869},
            "jakarta": {"lat": -6.2088, "lng": 106.8456},
            "manila": {"lat": 14.5995, "lng": 120.9842},
            "beijing": {"lat": 39.9042, "lng": 116.4074},
            "shanghai": {"lat": 31.2304, "lng": 121.4737},
            "hong kong": {"lat": 22.3193, "lng": 114.1694},
            
            # Châu Âu
            "london": {"lat": 51.5074, "lng": -0.1278},
            "paris": {"lat": 48.8566, "lng": 2.3522},
            "berlin": {"lat": 52.5200, "lng": 13.4050},
            "rome": {"lat": 41.9028, "lng": 12.4964},
            "madrid": {"lat": 40.4168, "lng": -3.7038},
            "amsterdam": {"lat": 52.3676, "lng": 4.9041},
            "vienna": {"lat": 48.2082, "lng": 16.3738},
            "zurich": {"lat": 47.3769, "lng": 8.5417},
            "munich": {"lat": 48.1351, "lng": 11.5820},
            "frankfurt": {"lat": 50.1109, "lng": 8.6821},
            
            # Bắc Mỹ
            "new york": {"lat": 40.7128, "lng": -74.0060},
            "los angeles": {"lat": 34.0522, "lng": -118.2437},
            "chicago": {"lat": 41.8781, "lng": -87.6298},
            "san francisco": {"lat": 37.7749, "lng": -122.4194},
            "toronto": {"lat": 43.6532, "lng": -79.3832},
            "vancouver": {"lat": 49.2827, "lng": -123.1207},
            "mexico city": {"lat": 19.4326, "lng": -99.1332},
            
            # Châu Úc
            "sydney": {"lat": -33.8688, "lng": 151.2093},
            "melbourne": {"lat": -37.8136, "lng": 144.9631},
            "brisbane": {"lat": -27.4698, "lng": 153.0251},
            
            # Trung Đông & Châu Phi
            "dubai": {"lat": 25.2048, "lng": 55.2708},
            "cairo": {"lat": 30.0444, "lng": 31.2357},
            "johannesburg": {"lat": -26.2041, "lng": 28.0473},
            
            # Nam Mỹ
            "sao paulo": {"lat": -23.5505, "lng": -46.6333},
            "rio de janeiro": {"lat": -22.9068, "lng": -43.1729},
            "buenos aires": {"lat": -34.6037, "lng": -58.3816},
        }
        
        # Tìm thành phố phù hợp
        for city_name, coords in city_coordinates.items():
            if city_name in location_lower:
                self.logger.info(f"Using coordinates for {city_name}: {coords}")
                return coords
        
        self.logger.warning(f"No predefined coordinates for location: {location}")
        return None
    
    def _get_broader_location(self, location: str) -> str:
        """
        Mở rộng location lên cấp tỉnh/bang/quốc gia
        
        Args:
            location: Location gốc
            
        Returns:
            str: Broader location
        """
        if not location:
            return location
        
        location_lower = location.lower()
        
        # Mapping từ thành phố lên tỉnh/bang/vùng
        city_to_region = {
            # Việt Nam
            "ho chi minh": "Vietnam",
            "saigon": "Vietnam", 
            "hanoi": "Vietnam",
            "da nang": "Vietnam",
            "can tho": "Vietnam",
            
            # Đức
            "berlin": "Germany",
            "munich": "Bavaria, Germany",
            "hamburg": "Germany", 
            "frankfurt": "Germany",
            
            # Pháp
            "paris": "France",
            "lyon": "France",
            "marseille": "France",
            
            # Anh
            "london": "United Kingdom",
            "manchester": "United Kingdom",
            "birmingham": "United Kingdom",
            
            # Nhật
            "tokyo": "Japan",
            "osaka": "Japan",
            "kyoto": "Japan",
            
            # Thái Lan
            "bangkok": "Thailand",
            "phuket": "Thailand",
            "chiang mai": "Thailand"
        }
        
        # Tìm broader location
        for city, region in city_to_region.items():
            if city in location_lower:
                return region
        
        # Nếu không tìm thấy, trả về location gốc
        return location
    
    def _extract_country_from_location(self, location: str) -> str:
        """
        Extract country từ location string
        
        Args:
            location: Location string
            
        Returns:
            str: Country name
        """
        if not location:
            return ""
        
        location_lower = location.lower()
        
        # Common country patterns
        if any(word in location_lower for word in ["vietnam", "việt nam", "vn"]):
            return "Vietnam"
        elif any(word in location_lower for word in ["germany", "deutschland", "de"]):
            return "Germany"  
        elif any(word in location_lower for word in ["france", "fr"]):
            return "France"
        elif any(word in location_lower for word in ["japan", "jp"]):
            return "Japan"
        elif any(word in location_lower for word in ["thailand", "th"]):
            return "Thailand"
        elif any(word in location_lower for word in ["uk", "united kingdom", "england"]):
            return "United Kingdom"
        elif any(word in location_lower for word in ["usa", "united states", "america"]):
            return "United States"
        elif any(word in location_lower for word in ["australia", "au"]):
            return "Australia"
        else:
            # Extract từ cuối location string
            parts = location.split(',')
            if len(parts) > 1:
                return parts[-1].strip()
            return location
    
    def _get_place_types_for_query(self, query: str) -> list:
        """
        Map query to Google Place types để tăng accuracy
        
        Args:
            query: Search query
            
        Returns:
            list: Danh sách place types
        """
        if not query:
            return ["establishment"]
        
        query_lower = query.lower()
        
        # Mapping query to place types
        if any(word in query_lower for word in ["trà sữa", "tea", "bubble tea", "milk tea"]):
            return ["cafe", "meal_takeaway", "food", "restaurant", "establishment"]
        elif any(word in query_lower for word in ["coffee", "cafe", "espresso"]):
            return ["cafe", "meal_takeaway", "food", "establishment"]
        elif any(word in query_lower for word in ["restaurant", "dining", "food"]):
            return ["restaurant", "meal_takeaway", "food", "establishment"]
        elif any(word in query_lower for word in ["bakery", "bread", "cake", "pastry"]):
            return ["bakery", "meal_takeaway", "food", "establishment"]
        else:
            # Default: tìm tất cả business types
            return ["establishment", "store", "restaurant", "cafe", "point_of_interest"]

    def _get_next_page(self, page_token: str, remaining_results: int) -> List[Dict]:
        """
        Lấy trang kết quả tiếp theo
        
        Args:
            page_token: Token của trang tiếp theo
            remaining_results: Số kết quả còn cần
            
        Returns:
            List[Dict]: Danh sách công ty từ trang tiếp theo
        """
        companies = []
        
        try:
            url = f"{self.base_url}/places:searchText"
            
            payload = {
                "pageToken": page_token,
                "maxResultCount": min(remaining_results, 20)
            }
            
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            
            data = response.json()
            places = data.get('places', [])
            
            for place in places:
                company_info = self._process_place_data(place)
                if company_info:
                    companies.append(company_info)
            
            return companies
            
        except Exception as e:
            self.logger.error(f"Error getting next page: {e}")
            return []
    
    def _process_place_data(self, place: Dict) -> Optional[Dict]:
        """
        Xử lý dữ liệu place từ API response
        
        Args:
            place: Dữ liệu place từ API
            
        Returns:
            Optional[Dict]: Thông tin công ty đã được xử lý
        """
        try:
            # Extract basic information
            company_info = {
                'place_id': place.get('id'),
                'name': place.get('displayName', {}).get('text', ''),
                'address': place.get('formattedAddress', ''),
                'full_address': place.get('formattedAddress', ''),
                'website': place.get('websiteUri', ''),
                'phone': place.get('nationalPhoneNumber', ''),
                'rating': place.get('rating', 0),
                'total_ratings': place.get('userRatingCount', 0),
                'business_status': place.get('businessStatus', ''),
                'types': place.get('types', []),
                'location': place.get('location', {})
            }
            
            # Only return if we have essential information
            if company_info['name']:
                return company_info
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error processing place data: {e}")
            return None
    
    def get_place_details(self, place_id: str) -> Optional[Dict]:
        """
        Lấy thông tin chi tiết của một địa điểm (New API)
        
        Args:
            place_id: ID của địa điểm
            
        Returns:
            Optional[Dict]: Thông tin chi tiết hoặc None nếu có lỗi
        """
        try:
            url = f"{self.base_url}/places/{place_id}"
            
            response = self.session.get(url)
            response.raise_for_status()
            
            place = response.json()
            
            return {
                'website': place.get('websiteUri', ''),
                'phone': place.get('nationalPhoneNumber', ''),
                'full_address': place.get('formattedAddress', ''),
                'business_status': place.get('businessStatus', ''),
                'total_ratings': place.get('userRatingCount', 0),
                'rating': place.get('rating', 0)
            }
            
        except Exception as e:
            self.logger.error(f"Error getting place details for {place_id}: {e}")
            return None
    
    def nearby_search(self, location_lat: float, location_lng: float, 
                     radius: int = DEFAULT_RADIUS, query: str = "") -> List[Dict]:
        """
        Tìm kiếm nearby sử dụng Places API (New)
        
        Args:
            location_lat: Latitude
            location_lng: Longitude  
            radius: Bán kính tìm kiếm (mét)
            query: Từ khóa tìm kiếm
            
        Returns:
            List[Dict]: Danh sách công ty
        """
        companies = []
        
        try:
            url = f"{self.base_url}/places:searchNearby"
            
            payload = {
                "locationRestriction": {
                    "circle": {
                        "center": {
                            "latitude": location_lat,
                            "longitude": location_lng
                        },
                        "radius": radius
                    }
                },
                "maxResultCount": 20,
                "languageCode": "vi"
            }
            
            # Thêm place types dựa trên query
            if query:
                place_types = self._get_place_types_for_query(query)
                payload["includedTypes"] = place_types
                if query.strip():  # Nếu có query cụ thể
                    payload["textQuery"] = query
            else:
                # Tìm tất cả establishments
                payload["includedTypes"] = [
                    "establishment", "store", "restaurant", "cafe", "food", 
                    "meal_takeaway", "bakery", "shopping_mall", "point_of_interest"
                ]
            
            response = self.session.post(url, json=payload)
            response.raise_for_status()
            
            data = response.json()
            places = data.get('places', [])
            
            for place in places:
                company_info = self._process_place_data(place)
                if company_info:
                    companies.append(company_info)
            
            return companies
            
        except Exception as e:
            self.logger.error(f"Error in nearby search: {e}")
            return []
    
    def search_by_text(self, query: str, location: str = DEFAULT_LOCATION) -> List[Dict]:
        """
        Tìm kiếm bằng text search với location
        
        Args:
            query: Truy vấn tìm kiếm
            location: Địa điểm
            
        Returns:
            List[Dict]: Danh sách công ty
        """
        return self.text_search(query, location=location)