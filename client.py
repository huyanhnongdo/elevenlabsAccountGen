"""
ElevenLabs Account Generator — Multithreaded Client

DISCLAIMER: This software is for EDUCATIONAL PURPOSES ONLY.
The author assumes no liability for misuse. Use at your own risk.

Python 3.10+ | pip install curl_cffi

Registration flow (10 steps):
  1. solve-captcha                    EzCaptcha HCaptcha token
  2. pre-sign-up                      POST /v1/user/pre-sign-up
  3. signUp (Firebase)                POST /v1/accounts:signUp
  4. send-verification-email          POST /v1/user/send-verification-email
  5. [manual/auto] verify-email       Extract oobCode + internalCode from email link
  6. accounts:update (Firebase)       POST /v1/accounts:update
  7. prepare-internal-verification    POST /v1/user/prepare-internal-verification
  8. signInWithPassword (Firebase)    POST /v1/accounts:signInWithPassword
  9. post-login-rituals               GET user/subscription, auth-account, etc.
 10. create-api-key                   POST /v1/user/generate-name + /v1/user/create-api-key
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import string
import os
import queue
import random
import re
import signal
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Config loader — reads config.toml
# ---------------------------------------------------------------------------

from config import (
    CAPTCHA_PROVIDER, CAPTCHA_API_KEY,
    DEFAULT_PASSWORD, MAX_WORKERS,
    EMAIL_VERIFY_MODE, LOG_LEVEL, PROXY_LIST,
    DONGVANFB_API_KEY, DONGVANFB_ACCOUNT_TYPE,
    GRAPH_EMAIL, GRAPH_CLIENT_ID, GRAPH_REFRESH_TOKEN,
)

# ---- ElevenLabs app constants ----
FIREBASE_API_KEY = "AIzaSyBSsRE_1Os04-bxpd5JTLIniy3UK4OqKys"
HCAPTCHA_SITE_KEY = "3aad1500-7e79-4051-aac5-6852324dab76"
HCAPTCHA_PAGE_URL = "https://elevenlabs.io/app/sign-up"

# Thread-safe counters
COUNTER_LOCK = threading.Lock()
SUCCESS_COUNT = 0
FAIL_COUNT = 0
TOTAL_ATTEMPTED = 0

# Graceful shutdown flag
SHUTDOWN = threading.Event()

# Logger
log = logging.getLogger("elevenlabs")
log.setLevel(logging.DEBUG)

# File handler — debug log (redacts sensitive fields)
fh = logging.FileHandler("elevenlabs_debug.log", encoding="utf-8")
fh.setLevel(logging.DEBUG)
fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
log.addHandler(fh)

# Console handler — info only
ch = logging.StreamHandler()
ch.setLevel(logging.INFO)
ch.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
log.addHandler(ch)

REDACT_KEYS = {"password", "idToken", "refreshToken", "oobCode", "verification_code",
               "internalCode", "apiKey", "Authorization", "authorization"}


def redact(s: str) -> str:
    """Naive redaction of sensitive fields from log strings."""
    for key in REDACT_KEYS:
        s = re.sub(rf'("{key}"\s*[:=]\s*")[^"]+', rf'\1***REDACTED***', s, flags=re.I)
    return s


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class AccountResult:
    email: str
    password: str
    id_token: str = ""
    refresh_token: str = ""
    local_id: str = ""
    success: bool = False
    error: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Proxy:
    url: str  # http://user:pass@host:port or socks5://user:pass@host:port
    protocol: str = "http"

    def as_dict(self) -> dict:
        return {"http": self.url, "https": self.url}


# ---------------------------------------------------------------------------
# TLS-impersonated session
# ---------------------------------------------------------------------------
import requests
try:
    import curl_cffi
    import curl_cffi.requests as curl_requests
    CURL_CFFI_AVAILABLE = True
    log.info("curl_cffi available — TLS fingerprint impersonation enabled")
except ImportError:
    import requests as curl_requests
    CURL_CFFI_AVAILABLE = False
    log.warning("curl_cffi NOT installed — falling back to requests (no TLS impersonation)")
    log.warning("Install: pip install curl_cffi")


CHROME_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
)

BASE_HEADERS_ELEVENLABS = {
    "Sec-Ch-Ua-Platform": '"macOS"',
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Not-A.Brand";v="24", "Chromium";v="146"',
    "Sec-Ch-Ua-Mobile": "?0",
    "User-Agent": CHROME_UA,
    "Accept": "*/*",
    "Origin": "https://elevenlabs.io",
    "Sec-Fetch-Site": "same-site",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
    "Referer": "https://elevenlabs.io/",
    "Priority": "u=1, i",
}

BASE_HEADERS_FIREBASE = {
    "Sec-Ch-Ua-Platform": '"macOS"',
    "Accept-Language": "en-US,en;q=0.9",
    "Sec-Ch-Ua": '"Not-A.Brand";v="24", "Chromium";v="146"',
    "Sec-Ch-Ua-Mobile": "?0",
    "X-Firebase-Gmpid": "1:265222077342:web:3acce90d1596672570348f",
    "User-Agent": CHROME_UA,
    "X-Client-Version": "Chrome/JsCore/11.2.0/FirebaseCore-web",
    "Content-Type": "application/json",
    "Accept": "*/*",
    "Origin": "https://elevenlabs.io",
    "X-Client-Data": "CPyDywE=",
    "Sec-Fetch-Site": "cross-site",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Dest": "empty",
    "Priority": "u=1, i",
}


def create_session(proxy: Optional[Proxy] = None):
    """Create a curl_cffi session impersonating Chrome, with optional proxy."""
    if CURL_CFFI_AVAILABLE:
        s = curl_requests.Session(impersonate="chrome146")
    else:
        s = curl_requests.Session()

    s.headers.update({"User-Agent": CHROME_UA})

    if proxy:
        s.proxies = proxy.as_dict()

    return s


# ---------------------------------------------------------------------------
# Captcha solver — abstract base + providers
# ---------------------------------------------------------------------------

class BaseCaptchaSolver:
    """Abstract captcha solver. Subclass per provider."""

    provider: str = "base"
    _lock: threading.Lock

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._lock = threading.Lock()

    def solve(self) -> str:
        """Blocking solve — returns HCaptcha token."""
        raise NotImplementedError


class EzCaptchaSolver(BaseCaptchaSolver):
    """EzCaptcha (ez-captcha.com) — HCaptcha token provider."""

    provider = "ezcaptcha"

    def __init__(self, api_key: str):
        super().__init__(api_key)
        self.base_url = "https://api.ez-captcha.com"

    def _create_task(self) -> str:
        resp = curl_requests.post(
            f"{self.base_url}/createTask",
            json={
                "clientKey": self.api_key,
                "task": {
                    "websiteURL": HCAPTCHA_PAGE_URL,
                    "websiteKey": HCAPTCHA_SITE_KEY,
                    "type": "HCaptcha",
                    "invisible": True,
                    "lang": "en-US",
                },
            },
            timeout=30,
        )
        data = resp.json()
        if data.get("errorId") != 0:
            raise RuntimeError(f"EzCaptcha createTask failed: {data}")
        return data["taskId"]

    def _get_result(self, task_id: str, timeout: float = 120) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if SHUTDOWN.is_set():
                raise InterruptedError("Shutdown requested")
            resp = curl_requests.post(
                f"{self.base_url}/getTaskResult",
                json={"clientKey": self.api_key, "taskId": task_id},
                timeout=30,
            )
            data = resp.json()
            if data.get("status") == "ready":
                return data["solution"]["generated_pass_UUID"]
            if data.get("errorId") == 1:
                raise RuntimeError(f"EzCaptcha error: {data.get('errorCode')}")
            time.sleep(2 + random.uniform(0, 1))
        raise TimeoutError(f"Captcha solve timed out after {timeout}s")

    def solve(self) -> str:
        with self._lock:
            task_id = self._create_task()
        return self._get_result(task_id)


# Registry for --captcha-provider CLI arg
CAPTCHA_PROVIDERS: dict[str, type[BaseCaptchaSolver]] = {
    "ezcaptcha": EzCaptchaSolver,
}


def create_captcha_solver(provider: str, api_key: str) -> BaseCaptchaSolver:
    """Factory: create a captcha solver by provider name."""
    cls = CAPTCHA_PROVIDERS.get(provider.lower())
    if cls is None:
        raise ValueError(
            f"Unknown captcha provider: {provider!r}. "
            f"Available: {list(CAPTCHA_PROVIDERS)}"
        )
    return cls(api_key)


# ---------------------------------------------------------------------------
# Email verification handler
# ---------------------------------------------------------------------------

VERIFY_URL_RE = re.compile(
    r"https://elevenlabs\.io/app/action\?mode=verifyEmail"
    r".*?oobCode=([^&\s]+)"
    r".*?internalCode=([^&\s]+)"
)


def _extract_codes(text: str) -> tuple[str, str] | None:
    """Extract (oobCode, internalCode) from a verification URL in text."""
    m = VERIFY_URL_RE.search(text)
    if m:
        return m.group(1), m.group(2)
    return None


class BaseEmailVerifier:
    """Abstract email verifier. Subclass per mode."""

    def get_codes(self, email: str, timeout: float = 300) -> tuple[str, str]:
        """Returns (oobCode, internalCode)."""
        raise NotImplementedError


class ManualEmailVerifier(BaseEmailVerifier):
    """User pastes the verification URL from the email."""

    def get_codes(self, email: str, timeout: float = 300) -> tuple[str, str]:
        print(f"\n{'='*60}")
        print(f"Waiting for verification email for: {email}")
        print(f"Paste the full verification URL from the email:")
        url = input("> ").strip()
        codes = _extract_codes(url)
        if not codes:
            raise ValueError(f"Could not extract oobCode/internalCode from URL: {url[:120]}...")
        return codes


class Hotmail(BaseEmailVerifier):
    """
    Microsoft Graph API — read Outlook/Hotmail inbox.
    Works with personal accounts and DongVanFB-bought accounts.

    Usage:
        h = Hotmail(email, password, refresh_token, client_id)
        h.get_access_token()
        messages = h.get_messages()
        codes = h.get_verify_codes(target_email="reg@kazuto.qzz.io", timeout=300)
    """

    TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
    GRAPH_URL = "https://graph.microsoft.com/v1.0"
    SCOPE = "https://graph.microsoft.com/.default offline_access"

    def __init__(self, mail: str, password: str, refresh_token: str, client_id: str):
        super().__init__()
        self.mail = mail
        self.password = password
        self.client_id = client_id
        self.refresh_token = refresh_token
        self.access_token = None

    def get_access_token(self):
        data = {
            "client_id": self.client_id,
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
            "scope": self.SCOPE,
        }
        res = requests.post(self.TOKEN_URL, data=data).json()
        self.access_token = res["access_token"]

    def get_messages(self):
        headers = {"Authorization": f"Bearer {self.access_token}"}
        url = f"{self.GRAPH_URL}/me/mailFolders/inbox/messages"
        response = requests.get(url, headers=headers)
        return response.json()["value"]

    def get_codes(self, target_email: str, timeout: float = 300) -> tuple[str, str]:
        """Alias for get_verify_codes — implements BaseEmailVerifier interface."""
        return self.get_verify_codes(target_email, timeout)

    def get_verify_codes(self, target_email: str, timeout: float = 300) -> tuple[str, str]:
        """Poll inbox for ElevenLabs verification email sent to target_email.
        Returns (oobCode, internalCode)."""
        deadline = time.time() + timeout

        while time.time() < deadline:
            if SHUTDOWN.is_set():
                raise InterruptedError("Shutdown requested")

            try:
                self.get_access_token()
                for msg in self.get_messages():
                    # Check mail to — recipient phải khớp target_email
                    for r in msg.get("toRecipients", []):
                        addr = r.get("emailAddress", {}).get("address", "")
                        if addr.lower() == target_email.lower():
                            body = msg.get("body", {}).get("content", "")
                            codes = _extract_codes(body)
                            if codes:
                                log.info(
                                    f"[{target_email}] Found verify email "
                                    f"(from: {msg.get('from', {}).get('emailAddress', {}).get('address', '?')})"
                                )
                                return codes

            except Exception as e:
                log.warning(f"[{target_email}] Hotmail error: {e}")

            time.sleep(5 + random.uniform(0, 2))

        raise TimeoutError(
            f"No verification email for {target_email} within {timeout}s"
        )


# Keep alias for backward compat
GraphApiEmailVerifier = Hotmail


# Email verifier factory
def create_email_verifier(mode: str) -> BaseEmailVerifier:
    if mode == "manual":
        return ManualEmailVerifier()
    if mode == "graph":
        if not GRAPH_EMAIL or not GRAPH_CLIENT_ID or not GRAPH_REFRESH_TOKEN:
            raise ValueError(
                "graph.email, graph.client_id, and graph.refresh_token "
                "must be set in config.toml for Graph API mode"
            )
        return Hotmail(
            mail=GRAPH_EMAIL,
            password="",
            client_id=GRAPH_CLIENT_ID,
            refresh_token=GRAPH_REFRESH_TOKEN,
        )
    raise ValueError(f"Unknown email verify mode: {mode!r}. Use 'manual' or 'graph'.")


# ---------------------------------------------------------------------------
# Core registration logic (stateless — receives session & config)
# ---------------------------------------------------------------------------

def _request(session, method: str, url: str, *,
             headers: Optional[dict] = None,
             json_data: Optional[dict] = None,
             params: Optional[dict] = None,
             retries: int = 3,
             label: str = "") -> Any:
    """HTTP request with exponential backoff + jitter on 429/5xx."""
    for attempt in range(retries):
        if SHUTDOWN.is_set():
            raise InterruptedError("Shutdown requested")
        try:
            resp = session.request(
                method, url,
                headers=headers,
                json=json_data,
                params=params,
                timeout=30,
            )
            log.debug(redact(f"{label} → {resp.status_code} [{len(resp.content)}b]"))

            if resp.status_code == 429:
                wait = (2 ** attempt) * 5 + random.uniform(0, 3)
                log.warning(f"{label} rate-limited (429), retrying in {wait:.1f}s...")
                time.sleep(wait)
                continue

            if resp.status_code >= 500:
                wait = (2 ** attempt) + random.uniform(0, 1)
                log.warning(f"{label} server error ({resp.status_code}), retrying in {wait:.1f}s...")
                time.sleep(wait)
                continue

            return resp

        except (curl_requests.exceptions.ConnectionError,
                curl_requests.exceptions.Timeout) as e:
            wait = (2 ** attempt) + random.uniform(0, 1)
            log.warning(f"{label} connection error: {e}, retrying in {wait:.1f}s...")
            time.sleep(wait)
        except Exception:
            raise

    raise RuntimeError(f"{label} failed after {retries} retries")


def _get_required_json(resp, label: str) -> dict:
    """Parse JSON response, raise if not 2xx."""
    try:
        data = resp.json()
    except Exception:
        resp.raise_for_status()
        raise
    if resp.status_code >= 400:
        raise RuntimeError(f"{label} HTTP {resp.status_code}: {json.dumps(data, indent=2)[:500]}")
    return data


def check_login(email: str, password: str, proxy: Optional[Proxy] = None) -> dict:
    """
    Kiểm tra xem account ElevenLabs còn sống không.
    Dùng Firebase signInWithPassword để verify.

    Returns: {"status": "OK"|"FAIL", "id_token": "...", "error": "..."}
    """
    session = create_session(proxy)
    try:
        resp = _request(session, "POST",
                        "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword",
                        headers=BASE_HEADERS_FIREBASE,
                        params={"key": FIREBASE_API_KEY},
                        json_data={
                            "returnSecureToken": True,
                            "email": email,
                            "password": password,
                            "clientType": "CLIENT_TYPE_WEB",
                        },
                        label=f"[check] {email}")
        data = resp.json()
        if resp.status_code == 200 and "idToken" in data:
            return {"status": "OK", "id_token": data.get("idToken", ""),
                    "refresh_token": data.get("refreshToken", ""),
                    "local_id": data.get("localId", ""), "error": ""}
        else:
            msg = data.get("error", {}).get("message", resp.text[:200])
            return {"status": "FAIL", "id_token": "", "error": msg}
    except Exception as e:
        return {"status": "FAIL", "id_token": "", "error": str(e)}
    finally:
        session.close()


def random_password(length: int = 16) -> str:
    """Tạo mật khẩu ngẫu nhiên an toàn."""
    chars = string.ascii_letters + string.digits + "!@#$%^&*"
    password = "".join(secrets.choice(chars) for _ in range(length))
    # Đảm bảo có ít nhất 1 ký tự đặc biệt, 1 chữ hoa, 1 chữ thường, 1 số
    while not (any(c.isupper() for c in password)
               and any(c.islower() for c in password)
               and any(c.isdigit() for c in password)
               and any(c in "!@#$%^&*" for c in password)):
        password = "".join(secrets.choice(chars) for _ in range(length))
    return password


def register_account(
    email: str,
    password: str,
    captcha_solver: BaseCaptchaSolver,
    email_verifier: BaseEmailVerifier,
    proxy: Optional[Proxy] = None,
    mail_supplier: Optional[MailSupplier] = None,
) -> AccountResult:
    """
    Full ElevenLabs registration flow for a single account.

    When mail_supplier is provided (auto-buy mode):
      - Buys an Outlook account from the supplier
      - Uses bought email/password/refresh_token/client_id
      - Creates per-account Hotmail verifier for Graph API email verification
      - email and password params are ignored

    Returns AccountResult with success flag and tokens.
    """
    # ---- Auto-buy mode: purchase Outlook account ----
    if not password:
        password = random_password()
    if mail_supplier is not None:
        bought = mail_supplier.buy_one()
        email = bought.email
        password = bought.password  # use bought account's password
        result = AccountResult(email=email, password=password)
        if bought.refresh_token and bought.client_id:
            email_verifier = Hotmail(
                mail=bought.email,
                password=bought.password,
                client_id=bought.client_id,
                refresh_token=bought.refresh_token,
            )
        result.extra["bought_from"] = mail_supplier.provider
    else:
        result = AccountResult(email=email, password=password)

    session = create_session(proxy)
    posthog_session_id = str(uuid.uuid4())

    try:
        # ---- Step 1: Captcha ----
        log.info(f"[{email}] Solving captcha...")
        captcha_token = captcha_solver.solve()
        log.info(f"[{email}] Captcha solved")

        # ---- Step 2: pre-sign-up ----
        headers = {**BASE_HEADERS_ELEVENLABS, "Content-Type": "application/json"}
        resp = _request(session, "POST",
                        "https://api.us.elevenlabs.io/v1/user/pre-sign-up",
                        headers=headers,
                        json_data={
                            "email": email,
                            "account_metadata": {
                                "agrees_to_product_updates": False,
                                "geo_location": {"region": "unknown", "country": "unknown", "city": "unknown"},
                            },
                            "recaptcha_token": captcha_token,
                        },
                        label=f"[{email}] pre-sign-up")
        data = _get_required_json(resp, f"[{email}] pre-sign-up")
        log.info(f"[{email}] pre-sign-up → {data}")

        # ---- Step 3: Firebase signUp ----
        # NOTE: Firebase returns 400 when account is created but email not yet verified.
        # This is EXPECTED. The response body contains "has not been verified".
        # A different error (e.g. INVALID_ID_TOKEN) means the captcha was rejected.
        resp = _request(session, "POST",
                        "https://identitytoolkit.googleapis.com/v1/accounts:signUp",
                        headers=BASE_HEADERS_FIREBASE,
                        params={"key": FIREBASE_API_KEY},
                        json_data={
                            "returnSecureToken": True,
                            "email": email,
                            "password": password,
                            "clientType": "CLIENT_TYPE_WEB",
                        },
                        label=f"[{email}] signUp")

        try:
            signup_data = resp.json()
        except Exception:
            signup_data = {}
        log.info(f"[{email}] signUp → {resp.status_code}: {redact(resp.text[:300])}")

        # 400 with "has not been verified" = captcha OK, account created pending verification
        if "has not been verified" in resp.text:
            log.info(f"[{email}] signUp OK — account created, email verification pending")
        elif resp.status_code == 200 and "idToken" in signup_data:
            log.warning(f"[{email}] signUp returned idToken directly (email pre-verified?)")
        else:
            # Captcha likely rejected or other error
            raise RuntimeError(
                f"signUp captcha/error — status={resp.status_code}, "
                f"body={resp.text[:300]}"
            )

        # ---- Step 4: send-verification-email ----
        headers = {
            **BASE_HEADERS_ELEVENLABS,
            "Content-Type": "application/json",
            "X-Posthog-Session-Id": posthog_session_id,
        }
        resp = _request(session, "POST",
                        "https://api.us.elevenlabs.io/v1/user/send-verification-email",
                        headers=headers,
                        json_data={"email": email},
                        label=f"[{email}] send-verification-email")
        data = _get_required_json(resp, f"[{email}] send-verification-email")
        if data.get("status") != "ok":
            result.error = f"send-verification-email failed: {data}"
            return result
        log.info(f"[{email}] send-verification-email → ok")

        # ---- Step 5: Get email verification codes ----
        oob_code, internal_code = email_verifier.get_codes(email)
        log.info(f"[{email}] Got codes — oobCode={oob_code[:20]}..., internalCode={internal_code[:20]}...")

        # Also hit the verification URL to confirm in browser flow
        verify_url = (
            f"https://elevenlabs.io/app/action"
            f"?mode=verifyEmail&oobCode={oob_code}"
            f"&apiKey={FIREBASE_API_KEY}&lang=en"
            f"&internalCode={internal_code}&newUser=true"
        )
        _request(session, "GET", verify_url,
                 headers={**BASE_HEADERS_ELEVENLABS, "Content-Type": None},
                 label=f"[{email}] verify-email-GET")

        # ---- Step 6: Firebase accounts:update (verify email) ----
        resp = _request(session, "POST",
                        "https://identitytoolkit.googleapis.com/v1/accounts:update",
                        headers=BASE_HEADERS_FIREBASE,
                        params={"key": FIREBASE_API_KEY},
                        json_data={"oobCode": oob_code},
                        label=f"[{email}] accounts:update")
        update_data = _get_required_json(resp, f"[{email}] accounts:update")
        log.info(f"[{email}] accounts:update → emailVerified={update_data.get('emailVerified')}")

        # ---- Step 7: prepare-internal-verification ----
        headers = {
            **BASE_HEADERS_ELEVENLABS,
            "Content-Type": "application/json",
            "X-Posthog-Session-Id": posthog_session_id,
        }
        resp = _request(session, "POST",
                        "https://api.us.elevenlabs.io/v1/user/prepare-internal-verification",
                        headers=headers,
                        json_data={
                            "email": email,
                            "verification_code": internal_code,
                        },
                        label=f"[{email}] prepare-internal-verification")
        data = _get_required_json(resp, f"[{email}] prepare-internal-verification")
        if data.get("status") != "ok":
            result.error = f"prepare-internal-verification failed: {data}"
            return result
        log.info(f"[{email}] prepare-internal-verification → ok")

        # ---- Step 8: Firebase signInWithPassword ----
        resp = _request(session, "POST",
                        "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword",
                        headers=BASE_HEADERS_FIREBASE,
                        params={"key": FIREBASE_API_KEY},
                        json_data={
                            "returnSecureToken": True,
                            "email": email,
                            "password": password,
                            "clientType": "CLIENT_TYPE_WEB",
                        },
                        label=f"[{email}] signInWithPassword")
        signin_data = _get_required_json(resp, f"[{email}] signInWithPassword")

        result.id_token = signin_data.get("idToken", "")
        result.refresh_token = signin_data.get("refreshToken", "")
        result.local_id = signin_data.get("localId", "")
        log.info(f"[{email}] signInWithPassword → got idToken ({len(result.id_token)} chars)")

        # ---- Step 9: Post-login rituals (fetch account state) ----
        auth_headers = {
            **BASE_HEADERS_ELEVENLABS,
            "Authorization": f"Bearer {result.id_token}",
            "X-Posthog-Session-Id": posthog_session_id,
        }

        # Fetch user info in parallel-like sequence
        for label, path in [
            ("subscription", "/v1/user/subscription"),
            ("internal", "/v1/user/internal"),
            ("auth-account", "/v1/auth-account"),
        ]:
            _request(session, "GET", f"https://api.us.elevenlabs.io{path}",
                     headers=auth_headers,
                     label=f"[{email}] GET {label}")

        # Post user metadata
        _request(session, "POST", "https://api.us.elevenlabs.io/v1/user/conversion",
                 headers={**auth_headers, "Content-Type": "application/json"},
                 json_data={},
                 label=f"[{email}] POST conversion")

        _request(session, "POST", "https://api.us.elevenlabs.io/v1/user/record-device-fingerprint",
                 headers={**auth_headers, "Content-Type": "application/json"},
                 json_data={"device_fingerprint": hashlib.sha256(email.encode()).hexdigest()},
                 label=f"[{email}] POST record-device-fingerprint")

        # ---- Step 10: Create API key ----
        # Generate a random name first, then create the key
        name_resp = _request(session, "POST",
                             "https://api.us.elevenlabs.io/v1/user/generate-name",
                             headers={**auth_headers, "Content-Type": "application/json"},
                             json_data={},
                             label=f"[{email}] POST generate-name")
        try:
            key_name = name_resp.json().get("name", "Default Key")
        except Exception:
            key_name = "Default Key"

        key_resp = _request(session, "POST",
                            "https://api.us.elevenlabs.io/v1/user/create-api-key",
                            headers={**auth_headers, "Content-Type": "application/json"},
                            json_data={"name": key_name, "allowed_ips": None},
                            label=f"[{email}] POST create-api-key")
        try:
            key_data = key_resp.json()
            result.extra["api_key"] = key_data.get("xi_api_key", "")
            result.extra["api_key_hashed"] = key_data.get("metadata", {}).get("xi_api_key", "")
            log.info(f"[{email}] API key created: {key_data.get('xi_api_key', '?')[:30]}...")
        except Exception:
            log.warning(f"[{email}] Failed to parse API key response")

        # ---- Done ----
        result.success = True
        log.info(f"[{email}] REGISTRATION COMPLETE — localId={result.local_id}")

    except InterruptedError:
        log.info(f"[{email}] Interrupted by shutdown signal")
        result.error = "Shutdown"
    except Exception as e:
        log.error(f"[{email}] Registration failed: {type(e).__name__}: {e}")
        result.error = f"{type(e).__name__}: {e}"

    finally:
        session.close()

    return result


# ---------------------------------------------------------------------------
# Mail supplier — auto-buy Outlook/Hotmail accounts
# ---------------------------------------------------------------------------

class MailSupplier:
    """Abstract mail account supplier. Subclass per provider."""

    provider: str = "base"

    def buy_one(self) -> MailAccount:
        """Buy a single mail account. Returns MailAccount."""
        raise NotImplementedError


class DongVanFBSupplier(MailSupplier):
    """DongVanFB mail supplier — buys Outlook NEW (50đ/acc)."""

    provider = "dongvanfb"

    def __init__(self, api_key: str, account_type: int = 2):
        from dongvanfb import DongVanFB as DVF
        self._api = DVF(api_key)
        self._account_type = account_type  # 2 = OutLook NEW

    def buy_one(self) -> MailAccount:
        result = self._api.buy(self._account_type, quantity=1)
        if not result.accounts:
            raise RuntimeError("DongVanFB buy returned no accounts")
        acc = result.accounts[0]
        log.info(
            f"[MailSupplier] Bought {acc.email} ({result.account_type}) "
            f"for {result.price_per_unit}đ — balance: {result.balance_remaining:,}đ"
        )
        return acc


# Account data class for auto-buy flow
@dataclass
class MailAccount:
    email: str
    password: str
    refresh_token: str = ""
    client_id: str = ""


# ---------------------------------------------------------------------------
# Account generator — multithreaded orchestrator
# ---------------------------------------------------------------------------

class AccountGenerator:
    """
    Multithreaded ElevenLabs account generator.

    Static emails:
        gen = AccountGenerator(captcha_solver=..., email_verifier=...)
        gen.generate(emails=["user1@x.com", "user2@x.com"])

    Auto-buy Outlook:
        supplier = DongVanFBSupplier(api_key="...")
        gen = AccountGenerator(captcha_solver=..., mail_supplier=supplier)
        gen.generate(count=5)
    """

    def __init__(
        self,
        captcha_solver: BaseCaptchaSolver,
        max_workers: int = 4,
        proxy_list: Optional[list[str]] = None,
        email_verifier: Optional[BaseEmailVerifier] = None,
        mail_supplier: Optional[MailSupplier] = None,
        requests_per_minute: int = 10,
    ):
        self.captcha_solver = captcha_solver
        self.max_workers = max_workers
        self.email_verifier = email_verifier or ManualEmailVerifier()
        self.mail_supplier = mail_supplier

        # Proxy pool (round-robin)
        self._proxies: list[Optional[Proxy]] = [None]
        if proxy_list:
            self._proxies = [Proxy(url=p) for p in proxy_list] + self._proxies
        self._proxy_idx = 0
        self._proxy_lock = threading.Lock()

        # Rate limiter
        self._min_interval = 60.0 / requests_per_minute
        self._last_request = 0.0
        self._rate_lock = threading.Lock()

        signal.signal(signal.SIGINT, self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

    def _shutdown(self, signum, frame):
        log.info("Shutdown signal received, waiting for in-flight tasks...")
        SHUTDOWN.set()

    def _next_proxy(self) -> Optional[Proxy]:
        with self._proxy_lock:
            p = self._proxies[self._proxy_idx % len(self._proxies)]
            self._proxy_idx += 1
            return p

    def _rate_wait(self):
        with self._rate_lock:
            elapsed = time.time() - self._last_request
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed + random.uniform(0, 0.5))
            self._last_request = time.time()

    def generate(self,
                 emails: list[str] | None = None,
                 count: int = 0,
                 password: str = "") -> list[AccountResult]:
        """
        Register accounts in parallel.

        Args:
            emails: Static email list (ignored if mail_supplier is set).
            count: Number of accounts to auto-buy (requires mail_supplier).
            password: Password for ElevenLabs account (used in static mode or
                      as fallback in auto-buy mode).

        Returns:
            List of AccountResult.
        """
        global SUCCESS_COUNT, FAIL_COUNT, TOTAL_ATTEMPTED, SHUTDOWN
        SHUTDOWN.clear()

        # Determine mode
        if self.mail_supplier is not None:
            if count <= 0:
                raise ValueError("count is required when using auto-buy mode")
            task_ids = list(range(count))
            mode = "auto-buy"
        elif emails:
            task_ids = list(emails)
            mode = "static"
        else:
            raise ValueError("Provide emails (static mode) or set mail_supplier + count (auto-buy)")

        total = len(task_ids)
        log.info(f"Starting generation: {total} accounts ({mode}), {self.max_workers} workers")
        start_time = time.time()

        results: list[AccountResult] = []
        task_queue = queue.Queue()
        for tid in task_ids:
            task_queue.put(tid)

        if not password and mode == "static":
            password = random_password()
            log.info(f"Generated random password: {password}")

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}

            for _ in range(min(self.max_workers, total)):
                if task_queue.empty():
                    break
                task_id = task_queue.get()
                self._rate_wait()
                proxy = self._next_proxy()

                if mode == "auto-buy":
                    future = executor.submit(
                        register_account,
                        email="", password=password,
                        captcha_solver=self.captcha_solver,
                        email_verifier=self.email_verifier,
                        proxy=proxy,
                        mail_supplier=self.mail_supplier,
                    )
                else:
                    future = executor.submit(
                        register_account,
                        email=task_id, password=password,
                        captcha_solver=self.captcha_solver,
                        email_verifier=self.email_verifier,
                        proxy=proxy,
                    )
                futures[future] = task_id

            while futures and not SHUTDOWN.is_set():
                done_futures = []
                try:
                    for future in as_completed(list(futures.keys()), timeout=10):
                        done_futures.append(future)
                        break
                except TimeoutError:
                    continue

                for future in done_futures:
                    task_id = futures.pop(future)
                    try:
                        result = future.result()
                        results.append(result)
                        with COUNTER_LOCK:
                            TOTAL_ATTEMPTED += 1
                            if result.success:
                                SUCCESS_COUNT += 1
                                _save_account(result)
                            else:
                                FAIL_COUNT += 1
                    except Exception as e:
                        log.error(f"Unexpected error for task {task_id}: {e}")
                        results.append(AccountResult(email=str(task_id), password=password, error=str(e)))
                        with COUNTER_LOCK:
                            TOTAL_ATTEMPTED += 1
                            FAIL_COUNT += 1

                if not task_queue.empty() and not SHUTDOWN.is_set():
                    task_id = task_queue.get()
                    self._rate_wait()
                    proxy = self._next_proxy()

                    if mode == "auto-buy":
                        future = executor.submit(
                            register_account,
                            email="", password=password,
                            captcha_solver=self.captcha_solver,
                            email_verifier=self.email_verifier,
                            proxy=proxy,
                            mail_supplier=self.mail_supplier,
                        )
                    else:
                        future = executor.submit(
                            register_account,
                            email=task_id, password=password,
                            captcha_solver=self.captcha_solver,
                            email_verifier=self.email_verifier,
                            proxy=proxy,
                        )
                    futures[future] = task_id

        elapsed = time.time() - start_time
        log.info(f"Generation complete: {SUCCESS_COUNT}/{TOTAL_ATTEMPTED} success in {elapsed:.1f}s "
                 f"({elapsed/max(1,TOTAL_ATTEMPTED):.1f}s per account)")

        return results


def _save_account(result: AccountResult):
    """Append successful account to accounts.json."""
    record = {
        "email": result.email,
        "password": result.password,
        "idToken": result.id_token,
        "refreshToken": result.refresh_token,
        "localId": result.local_id,
        "apiKey": result.extra.get("api_key", ""),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "extra": result.extra,
    }
    accounts_file = Path("accounts.json")
    try:
        if accounts_file.exists():
            with open(accounts_file, "r") as f:
                accounts = json.load(f)
        else:
            accounts = []
        accounts.append(record)
        with open(accounts_file, "w") as f:
            json.dump(accounts, f, indent=2)
        log.info(f"Saved account {result.email} to accounts.json")
    except Exception as e:
        log.error(f"Failed to save account {result.email}: {e}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    from dongvanfb import ACCOUNT_TYPES

    parser = argparse.ArgumentParser(
        description="ElevenLabs Account Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Static emails, manual verify
  python3 client.py user1@x.com user2@x.com

  # Auto-buy Outlook from DongVanFB + auto verify via Graph API
  python3 client.py --auto-buy --count 5

Config via config.toml:
  dongvanfb.api_key     DongVanFB API key (for --auto-buy)
  captcha.api_key       Captcha provider API key
  All other options below.
        """,
    )
    parser.add_argument("--auto-buy", action="store_true",
                        help="Auto-buy Outlook accounts from DongVanFB")
    parser.add_argument("--count", type=int, default=0,
                        help="Number of accounts to auto-buy (requires --auto-buy)")
    parser.add_argument("--dongvanfb-key", type=str, default=DONGVANFB_API_KEY,
                        help="DongVanFB API key (config: dongvanfb.api_key)")
    parser.add_argument("--outlook-type", type=str, default="outlook_new",
                        choices=["outlook_new", "hotmail_new", "outlook_domain_new",
                                 "outlook_trusted", "hotmail_trusted"],
                        help="Outlook account type to buy (default: outlook_new = 50đ)")
    parser.add_argument("--captcha-key", type=str, default=CAPTCHA_API_KEY,
                        help="Captcha API key (config: captcha.api_key)")
    parser.add_argument("--captcha-provider", type=str, default=CAPTCHA_PROVIDER,
                        choices=list(CAPTCHA_PROVIDERS),
                        help=f"Captcha provider (config: captcha.provider)")
    parser.add_argument("--workers", type=int, default=MAX_WORKERS,
                        help=f"Max concurrent workers (config: generator.max_workers)")
    parser.add_argument("--password", default=DEFAULT_PASSWORD,
                        help="Account password (config: generator.default_password)")
    parser.add_argument("--proxy", action="append", default=PROXY_LIST[:] if PROXY_LIST else None,
                        help="Proxy URL, repeatable (config: generator.proxies)")
    parser.add_argument("--no-proxy", action="store_true",
                        help="Ignore proxies from config.toml")
    parser.add_argument("emails", nargs="*", help="Email addresses to register (ignored with --auto-buy)")

    args = parser.parse_args()

    if not args.captcha_key:
        parser.error("--captcha-key is required (or set captcha.api_key in config.toml)")

    if args.auto_buy:
        if args.count <= 0:
            parser.error("--count is required with --auto-buy")
        if not args.dongvanfb_key:
            parser.error("--dongvanfb-key is required for auto-buy (or set dongvanfb.api_key in config.toml)")
    elif not args.emails:
        parser.error("Provide email addresses or use --auto-buy --count N")

    proxies = [] if args.no_proxy else (args.proxy if args.proxy else PROXY_LIST)

    captcha = create_captcha_solver(args.captcha_provider, args.captcha_key)

    # Setup mail supplier or email verifier
    if args.auto_buy:
        type_id = ACCOUNT_TYPES.get(args.outlook_type, 2)
        supplier = DongVanFBSupplier(api_key=args.dongvanfb_key, account_type=type_id)
        verifier = ManualEmailVerifier()  # not used — per-account GraphApi is created
        mode_label = f"auto-buy ({args.outlook_type}, {args.count} accs)"
    else:
        supplier = None
        verifier = create_email_verifier(EMAIL_VERIFY_MODE)
        mode_label = f"static ({len(args.emails)} emails, {EMAIL_VERIFY_MODE})"

    gen = AccountGenerator(
        captcha_solver=captcha,
        max_workers=args.workers,
        proxy_list=proxies if proxies else None,
        email_verifier=verifier,
        mail_supplier=supplier,
        requests_per_minute=args.rpm,
    )

    print(f"""
{'='*60}
  ElevenLabs Account Generator
  Mode:       {mode_label}
  Workers:    {args.workers}
  Captcha:    {captcha.provider}
  Proxies:    {len(proxies) if proxies else 'none (direct)'}
  RPM limit:  {args.rpm}
{'='*60}
    """)

    if args.auto_buy:
        results = gen.generate(count=args.count, password=args.password)
    else:
        results = gen.generate(emails=args.emails, password=args.password)

    # Summary
    print(f"\n{'='*60}")
    print("RESULTS")
    print(f"{'='*60}")
    for r in results:
        status = "OK" if r.success else f"FAIL: {r.error}"
        print(f"  {r.email:40s} → {status}")
        if r.success:
            print(f"    localId: {r.local_id}")
            print(f"    idToken: {r.id_token[:60]}...")
    print(f"\nTotal: {SUCCESS_COUNT}/{TOTAL_ATTEMPTED} success, {FAIL_COUNT} failed")
