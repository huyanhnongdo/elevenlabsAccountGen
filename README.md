# ElevenLabs Account Generator

> **DISCLAIMER**: This software is for **educational purposes only**. The author assumes no liability for misuse. Use at your own risk.

Tự động đăng ký tài khoản ElevenLabs — hỗ trợ mua Outlook từ DongVanFB, verify email qua Microsoft Graph API, và tạo API key.

## Tính năng

- **Auto-buy Outlook** — mua Outlook/Hotmail tự động từ DongVanFB (50đ/acc)
- **Auto verify email** — đọc inbox qua Microsoft Graph API, tự động trích xuất link xác nhận
- **Tạo API key** — tự động tạo ElevenLabs API key sau khi đăng ký
- **Đa luồng** — ThreadPoolExecutor, config số worker
- **Check login** — import danh sách account, kiểm tra còn sống hay không
- **Export** — JSON, CSV, TXT (email----password----apikey)
- **TLS fingerprint** — curl_cffi impersonate Chrome 146
- **GUI** — PySide6 dark theme, 4 tabs

## Cài đặt

```bash
git clone https://github.com/your-username/elevenlabs-account-gen.git
cd elevenlabs-account-gen

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

## Cấu hình

```bash
cp config.example.toml config.toml
# Sửa config.toml với API key của bạn
```

| Section | Key | Mô tả |
|---------|-----|-------|
| `[captcha]` | `api_key` | EzCaptcha API key |
| `[dongvanfb]` | `api_key` | DongVanFB API key (mua Outlook) |
| `[generator]` | `max_workers` | Số luồng đăng ký song song |

## Sử dụng

### GUI

```bash
python3 gui.py
```

4 tabs:
- **Cấu hình** — settings, save/load config, test reg 1 account
- **Generator & Log** — auto-buy + reg hàng loạt, log real-time
- **Accounts** — bảng kết quả, export JSON/CSV/TXT
- **Check Login** — import account, kiểm tra sống/chết

### CLI

```bash
# Auto-buy 5 Outlook + reg ElevenLabs
python3 client.py --auto-buy --count 5

# Reg với email có sẵn
python3 client.py email1@x.com email2@x.com

# Check login
python3 client.py --check-login accounts.json
```

## Luồng đăng ký

```
1. EzCaptcha giải HCaptcha
2. POST /v1/user/pre-sign-up
3. Firebase signUp (tạo account)
4. POST /v1/user/send-verification-email
5. Đọc inbox (manual paste hoặc Graph API auto)
6. Firebase accounts:update (xác nhận email)
7. POST /v1/user/prepare-internal-verification
8. Firebase signInWithPassword (lấy JWT)
9. GET user info + conversion + fingerprint
10. POST /v1/user/create-api-key (tạo API key)
```

## API bên thứ ba

| Dịch vụ | Dùng cho | Link |
|---------|----------|------|
| DongVanFB | Mua Outlook/Hotmail | [docs.dongvanfb.net](https://docs.dongvanfb.net) |
| EzCaptcha | Giải HCaptcha | [ez-captcha.com](https://ez-captcha.com) |
| Microsoft Graph | Đọc inbox Outlook | [graph.microsoft.com](https://graph.microsoft.com) |
| Firebase Auth | Đăng ký/đăng nhập ElevenLabs | identitytoolkit.googleapis.com |

## Cấu trúc thư mục

```
client.py          # Core: registration flow, captcha, mail supplier
config.py          # TOML config loader
dongvanfb.py       # DongVanFB API client
gui.py             # PySide6 GUI
requirements.txt   # Python dependencies
config.example.toml # Template config
```

## Security

- `config.toml` chứa API keys — đã có trong `.gitignore`
- Dùng `config.example.toml` làm template, không commit key thật
- Debug log (`elevenlabs_debug.log`) tự động redact sensitive fields

## License

MIT
