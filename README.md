## Email Scraper - Hướng dẫn chạy nhanh

### Yêu cầu
- Python 3.9+
- API key Google Places (bắt buộc)

### Cài đặt
```bash
python -m venv .venv
.\n+venv\Scripts\activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Cấu hình API Key
- Cách 1: Truyền trực tiếp qua tham số `--api-key` khi chạy.
- Cách 2: Đặt biến môi trường `GOOGLE_PLACES_API_KEY`.

Windows PowerShell:
```powershell
$env:GOOGLE_PLACES_API_KEY = "YOUR_API_KEY_HERE"
```

CMD:
```bat
set GOOGLE_PLACES_API_KEY=YOUR_API_KEY_HERE
```

### Chạy cơ bản (khuyến nghị dùng Enhanced Mode)
```bash
python main.py --query "coffee" --location "Berlin, Germany" --enhanced-mode --max-results 500 --max-threads 8 --verbose
```

Các tham số chính:
- `--query`: Từ khóa ngành/nghề (ví dụ: "coffee", "auto dealer", "spa").
- `--location`: Thành phố/khu vực (ví dụ: "Berlin, Germany").
- `--api-key`: API key Google Places (nếu không dùng biến môi trường).
- `--max-results`: Số kết quả tối đa cần tìm từ Google Places (mặc định xem `config.py`).
- `--max-threads`: Số thread song song khi scrape website.
- `--verbose`: Bật log chi tiết.
- `--fast-mode`: Chế độ nhanh (chỉ trang chủ, không fallback nâng cao).
- `--enhanced-mode`: Chế độ nâng cao (nên dùng để tăng tỉ lệ tìm email).

### Ví dụ chạy
- Enhanced mode (đề xuất):
```bash
python main.py --query "coffee" --location "Berlin, Germany" --enhanced-mode --max-results 500 --max-threads 8 --verbose
```

- Fast mode (nhanh hơn nhưng tỉ lệ thấp hơn):
```bash
python main.py --query "coffee" --location "Berlin, Germany" --fast-mode --max-results 200
```

### Kết quả đầu ra
- File CSV: `company_emails.csv`
  - Cột `emails` chứa danh sách email; `email_count` là số lượng; `scrape_status` cho biết trạng thái.
- Log: `scraper.log`

### Mẹo/nâng cao
- Nếu cần tăng thêm tỉ lệ trên các site chặn/403, chuẩn bị proxy rồi cấu hình trong `web_scraper.py` (mục `self.proxies`).
- Có thể tăng `--max-threads` nếu băng thông/CPU đủ; giảm nếu bị rate‑limit.

### Sự cố thường gặp
- `Error: Google Places API key is required!`: Chưa cung cấp API key. Thêm `--api-key` hoặc đặt biến môi trường.
- Bị 403/503: Dùng `--enhanced-mode` (đã có fallback), hoặc cấu hình proxy và thử lại.


