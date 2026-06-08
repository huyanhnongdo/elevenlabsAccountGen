"""
Config loader — reads config.toml, falls back to defaults.
Write config back to config.toml via save_config().
"""

from __future__ import annotations

import sys
from pathlib import Path

CONFIG_PATH = Path(__file__).parent / "config.toml"

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib  # pip install tomli

# ---- Load ----

def _load() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "rb") as f:
            return tomllib.load(f)
    return {}

_cfg = _load()


def _get(table: str, key: str, default=None):
    t = _cfg.get(table, {})
    return t.get(key, default)


# ---- Captcha ----
CAPTCHA_PROVIDER = _get("captcha", "provider", "ezcaptcha")
CAPTCHA_API_KEY  = _get("captcha", "api_key", "")

# ---- DongVanFB ----
DONGVANFB_API_KEY = _get("dongvanfb", "api_key", "")
DONGVANFB_ACCOUNT_TYPE = _get("dongvanfb", "account_type", "outlook_new")

# ---- Generator ----
DEFAULT_PASSWORD = _get("generator", "default_password", "")
MAX_WORKERS      = _get("generator", "max_workers", 3)
EMAIL_VERIFY_MODE = _get("generator", "email_verify_mode", "manual")
LOG_LEVEL         = _get("generator", "log_level", "INFO")
PROXY_LIST        = _get("generator", "proxies", [])

# ---- Graph API (global) ----
GRAPH_EMAIL        = _get("graph", "email", "")
GRAPH_CLIENT_ID    = _get("graph", "client_id", "")
GRAPH_REFRESH_TOKEN = _get("graph", "refresh_token", "")


# ---- Save ----

def save_config(cfg: dict):
    """Write config dict to config.toml. cfg is nested like the loaded structure."""
    lines = [
        "# ElevenLabs Account Generator — Configuration",
        "",
    ]

    for table in ["captcha", "dongvanfb", "graph", "generator"]:
        t = cfg.get(table, {})
        if not t:
            continue
        lines.append(f"[{table}]")
        for key, val in t.items():
            if isinstance(val, list):
                # TOML array of strings
                items = ", ".join(f'"{v}"' for v in val)
                lines.append(f"{key} = [{items}]")
            elif isinstance(val, int):
                lines.append(f"{key} = {val}")
            elif isinstance(val, bool):
                lines.append(f"{key} = {str(val).lower()}")
            else:
                lines.append(f'{key} = "{val}"')
        lines.append("")

    with open(CONFIG_PATH, "w") as f:
        f.write("\n".join(lines) + "\n")
