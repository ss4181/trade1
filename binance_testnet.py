"""Pinned Binance USD-M DEMO transport. Never loads Trade1's production secrets.

No redirects, automatic retry, response logging or configurable trading host.
An ambiguous write must be reconciled by its durable client ID, not resent.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import requests

BASE = "https://demo-fapi.binance.com"
READ = {"/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker",
        "/fapi/v1/premiumIndex", "/fapi/v1/order", "/fapi/v1/algoOrder",
        "/fapi/v1/openOrders", "/fapi/v1/openAlgoOrders", "/fapi/v2/positionRisk",
        "/fapi/v2/balance", "/fapi/v1/positionSide/dual", "/fapi/v1/multiAssetsMargin",
        "/fapi/v1/symbolConfig", "/fapi/v1/income", "/fapi/v1/userTrades"}
WRITE = {"/fapi/v1/order", "/fapi/v1/algoOrder", "/fapi/v1/leverage",
         "/fapi/v1/marginType"}
DELETE = {"/fapi/v1/order", "/fapi/v1/algoOrder"}
PUBLIC = {"/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker",
          "/fapi/v1/premiumIndex"}
ARRAY_READ = {"/fapi/v2/positionRisk", "/fapi/v2/balance", "/fapi/v1/income",
              "/fapi/v1/userTrades", "/fapi/v1/openOrders", "/fapi/v1/symbolConfig"}


class DemoError(RuntimeError):
    def __init__(self, code=None, *, ambiguous=False):
        self.code = code if type(code) is int else None
        self.ambiguous = ambiguous
        super().__init__("testnet_request_uncertain" if ambiguous else "testnet_request_rejected")


class DemoClient:
    def __init__(self, key="", secret="", *, orders_enabled=False, session=None, clock=None):
        self._key, self._secret = key, secret
        self.orders_enabled = orders_enabled
        self._session = session or requests.Session()
        self._session.trust_env = False
        self._clock = clock or (lambda: int(time.time() * 1000))
        self._offset = 0
        self._blocked_until = 0

    def sync_clock(self):
        started = self._clock()
        remote = self.request("GET", "/fapi/v1/time")
        ended = self._clock()
        if type(remote.get("serverTime")) is not int or ended - started > 5000:
            raise DemoError()
        self._offset = remote["serverTime"] - (started + ended) // 2

    def request(self, method, path, params=None):
        if path not in {"GET": READ, "POST": WRITE, "DELETE": DELETE}.get(method, set()):
            raise DemoError()
        if method != "GET" and self.orders_enabled is not True:
            raise DemoError()
        if self._clock() < self._blocked_until:
            raise DemoError()
        values = dict(params or {})
        headers = {}
        if path not in PUBLIC:
            if not self._key or not self._secret:
                raise DemoError()
            values.update(timestamp=self._clock() + self._offset, recvWindow=5000)
            signature = hmac.new(self._secret.encode(), urlencode(values).encode(), hashlib.sha256).hexdigest()
            values["signature"] = signature
            headers["X-MBX-APIKEY"] = self._key
        try:
            response = self._session.request(
                method, BASE + path, params=values if method == "GET" else None,
                data=urlencode(values) if method != "GET" else None,
                headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
                timeout=(3, 5), allow_redirects=False)
            payload = response.json()
        except (requests.RequestException, ValueError):
            raise DemoError(ambiguous=method != "GET") from None
        if response.status_code in (418, 429):
            self._blocked_until = self._clock() + 60_000
        if not 200 <= response.status_code < 300:
            code = payload.get("code") if isinstance(payload, dict) else None
            raise DemoError(code, ambiguous=method != "GET" and response.status_code >= 500)
        if not isinstance(payload, (dict, list)):
            raise DemoError(ambiguous=method != "GET")
        if isinstance(payload, dict) and type(payload.get("code")) is int and payload["code"] < 0:
            raise DemoError(payload["code"])
        expected = (list if method == "GET" and path in ARRAY_READ else
                    (dict, list) if method == "GET" and path == "/fapi/v1/openAlgoOrders" else dict)
        if not isinstance(payload, expected):
            raise DemoError(ambiguous=method != "GET")
        return payload

    def close(self):
        self._session.close()


def load_testnet_credentials(path):
    """Read exactly three dedicated keys; never evaluate dotenv expressions."""
    from pathlib import Path
    allowed = {"BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET", "BINANCE_TESTNET_ORDERS_ENABLED"}
    result = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or key.strip() not in allowed or key.strip() in result:
            raise ValueError("invalid_testnet_credentials_file")
        result[key.strip()] = value.strip().strip('"').strip("'")
    return result
