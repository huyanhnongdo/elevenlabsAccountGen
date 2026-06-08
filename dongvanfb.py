"""
DongVanFB API Client — Buy Outlook/Hotmail accounts.
Base URL: https://api.dongvanfb.net
Docs: https://docs.dongvanfb.net

Outlook loại 50đ:
  - ID 2: OutLook NEW (50đ/acc) — email|password|refresh_token|client_id
  - ID 1: HotMail NEW (50đ/acc)
  - ID 3: OutLook DOMAIN NEW (50đ/acc)
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import requests

log = logging.getLogger("dongvanfb")
log.addHandler(logging.NullHandler())

BASE_URL = "https://api.dongvanfb.net"

# Account type IDs
ACCOUNT_TYPES = {
    # 50đ tier
    "hotmail_new": 1,
    "outlook_new": 2,
    "outlook_domain_new": 3,
    # 450đ tier (trusted)
    "hotmail_trusted": 5,
    "outlook_trusted": 6,
    "outlook_domain_trusted": 8,
    # 10đ tier (phone-locked)
    "hotmail_phone_locked": 38,
    "outlook_phone_locked": 54,
}


@dataclass
class MailAccount:
    email: str
    password: str
    refresh_token: str = ""
    client_id: str = ""


@dataclass
class BuyResult:
    order_code: str
    account_type: str
    quantity: int
    price_per_unit: int
    total_amount: int
    balance_remaining: int
    accounts: list[MailAccount] = field(default_factory=list)


class DongVanFB:
    """DongVanFB API client."""

    def __init__(self, api_key: str, base_url: str = BASE_URL):
        self.api_key = api_key
        self.base_url = base_url

    def _get(self, path: str, params: dict | None = None) -> dict:
        params = dict(params or {})
        params["apikey"] = self.api_key
        resp = requests.get(f"{self.base_url}{path}", params=params, timeout=30)
        data = resp.json()
        if data.get("error_code") != 200 and not data.get("status"):
            raise RuntimeError(f"DongVanFB {path}: {data.get('message', resp.text[:200])}")
        return data

    def balance(self) -> int:
        """Check account balance."""
        data = self._get("/user/balance")
        return data.get("balance", 0)

    def account_types(self) -> list[dict]:
        """Get all available account types with pricing."""
        data = self._get("/user/account_type")
        return data.get("data", [])

    def buy(
        self,
        account_type: int | str,
        quantity: int = 1,
        output_type: str = "full",
    ) -> BuyResult:
        """
        Buy mail accounts.

        Args:
            account_type: Numeric ID (e.g. 2 for OutLook NEW) or name key.
            quantity: Number of accounts to buy.
            output_type: 'full' (email|pass|refresh_token|client_id),
                         'null' (email|password),
                         'text' (plain text).

        Returns:
            BuyResult with parsed accounts.
        """
        if isinstance(account_type, str):
            type_id = ACCOUNT_TYPES.get(account_type.lower())
            if type_id is None:
                raise ValueError(f"Unknown account type: {account_type!r}. Known: {list(ACCOUNT_TYPES)}")
            account_type = type_id

        data = self._get("/user/buy", params={
            "account_type": account_type,
            "quality": quantity,
            "type": output_type,
        })

        d = data.get("data", {})
        accounts = []
        for item in d.get("list_data", []):
            parts = item.strip().split("|")
            if len(parts) >= 4:
                accounts.append(MailAccount(
                    email=parts[0],
                    password=parts[1],
                    refresh_token=parts[2],
                    client_id=parts[3],
                ))
            elif len(parts) >= 2:
                accounts.append(MailAccount(
                    email=parts[0],
                    password=parts[1],
                ))

        return BuyResult(
            order_code=d.get("order_code", ""),
            account_type=d.get("account_type", ""),
            quantity=d.get("quality", quantity),
            price_per_unit=d.get("price", 0),
            total_amount=d.get("total_amount", 0),
            balance_remaining=d.get("balance", 0),
            accounts=accounts,
        )


# ---------------------------------------------------------------------------
# CLI — quick test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    load_dotenv()

    logging.basicConfig(level=logging.INFO)

    api_key = os.getenv("DONGVANFB_API_KEY", "")
    if not api_key:
        print("Set DONGVANFB_API_KEY in .env")
        exit(1)

    api = DongVanFB(api_key)

    # Show balance
    bal = api.balance()
    print(f"Balance: {bal:,}đ")

    # Show available types
    print("\nAccount types:")
    for t in api.account_types():
        print(f"  ID={t['id']:>3}  {t['name']:<40}  {t['price']:>6}đ  quality={t['quality']}")

    # Buy 1 Outlook NEW (50đ)
    print("\nBuying 1 OutLook NEW (50đ)...")
    result = api.buy("outlook_new", quantity=1)
    print(f"Order: {result.order_code}")
    print(f"Price: {result.price_per_unit}đ x {result.quantity} = {result.total_amount}đ")
    print(f"Balance remaining: {result.balance_remaining:,}đ")
    for acc in result.accounts:
        print(f"  {acc.email} | {acc.password}")
        print(f"    refresh_token: {acc.refresh_token[:50]}...")
        print(f"    client_id: {acc.client_id}")
