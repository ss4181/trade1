"""Frozen G1 DEMO execution guard; not fitted thresholds or financial advice."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import hashlib
import json
import re

import g1_entry
from qc_export import canonical_event_id


def number(value):
    if isinstance(value, bool):
        raise ValueError("invalid_number")
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("invalid_number")
    return result


def stamp(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone_required")
    return int(dt.timestamp() * 1000)


def rounded(value, step, up=False):
    value, step = number(value), number(step)
    if step <= 0:
        raise ValueError("invalid_step")
    return (value / step).to_integral_value(rounding=ROUND_UP if up else ROUND_DOWN) * step


def text(value):
    return format(number(value), "f")


@dataclass(frozen=True)
class Policy:
    version: str = "g1-testnet-pilot-v1"
    capital_cap: str = "50"
    notional_cap: str = "25"
    loss_budget: str = "0.50"
    daily_loss_cap: str = "1.50"
    stop_pct: str = "2"
    target_pct: str = "3"
    cost_reserve_pct: str = "0.2"
    gap_reserve_pct: str = "0.5"
    max_spread_bps: str = "10"
    max_entry_deviation_pct: str = "0.5"
    max_signal_age_ms: int = 30_000
    max_book_age_ms: int = 5000
    max_entries_per_day: int = 3
    horizon_ms: int = 4 * 3_600_000
    leverage: int = 1

    def fingerprint(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


def eligible(record, *, started_ms, now_ms, policy=Policy()):
    try:
        if (not isinstance(record, dict) or record.get("strategy") != "G1"
                or record.get("direction") != "LONG"
                or record.get("delivery_confirmed") is not True
                or record.get("push_allowed") is not True
                or record.get("suppressed", False) is not False
                or record.get("performance_market") != "um_perp"
                or record.get("universe") != "all_active_usdm_perpetuals"
                or record.get("config_version") != g1_entry.CONFIG_VERSION
                or record.get("price_target_measurement_version") != g1_entry.MEASUREMENT
                or record.get("horizon_hours") != 4
                or record.get("price_reference_status") != "fresh"):
            return False
        symbol = record.get("performance_symbol") or record.get("symbol")
        if symbol != record.get("symbol") or not re.fullmatch(r"[A-Z0-9]{2,24}USDT", str(symbol)):
            return False  # no implicit 1000-token or renamed-contract mapping
        delivered = stamp(record["delivered_at"])
        quoted = record["entry_quote"]["exchange_time_ms"]
        eid = record.get("event_id")
        return (type(quoted) is int and 0 <= delivered - quoted <= 30_000
                and started_ms <= delivered <= now_ms
                and now_ms - delivered <= policy.max_signal_age_ms
                and number(record["price"]) > 0
                and isinstance(eid, str) and eid == canonical_event_id(record))
    except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError):
        return False


def rules(info, symbol):
    if not isinstance(info, dict) or not isinstance(info.get("symbols"), list):
        raise ValueError("invalid_contract_metadata")
    row = next((r for r in info["symbols"] if isinstance(r, dict) and r.get("symbol") == symbol), None)
    if (not row or row.get("status") != "TRADING" or row.get("contractType") != "PERPETUAL"
            or row.get("marginAsset") != "USDT" or row.get("quoteAsset") != "USDT"):
        raise ValueError("symbol_not_available_on_testnet")
    filters = {r["filterType"]: r for r in row["filters"]}
    return dict(tick=filters["PRICE_FILTER"]["tickSize"],
                min_price=filters["PRICE_FILTER"]["minPrice"], max_price=filters["PRICE_FILTER"]["maxPrice"],
                step=filters["LOT_SIZE"]["stepSize"], min_qty=filters["LOT_SIZE"]["minQty"],
                max_qty=filters["LOT_SIZE"]["maxQty"], min_notional=filters["MIN_NOTIONAL"]["notional"],
                market_step=filters["MARKET_LOT_SIZE"]["stepSize"],
                market_min_qty=filters["MARKET_LOT_SIZE"]["minQty"],
                market_max_qty=filters["MARKET_LOT_SIZE"]["maxQty"])


def plan(record, book, limits, *, now_ms, available, policy=Policy()):
    symbol = record["symbol"]
    if book.get("symbol") != symbol or type(book.get("time")) is not int or not 0 <= now_ms - book["time"] <= policy.max_book_age_ms:
        raise ValueError("stale_or_mismatched_book")
    bid, ask = number(book["bidPrice"]), number(book["askPrice"])
    if not 0 < bid <= ask or (ask / bid - 1) * 10_000 > number(policy.max_spread_bps):
        raise ValueError("invalid_or_wide_book")
    if abs(ask / number(record["price"]) - 1) * 100 > number(policy.max_entry_deviation_pct):
        raise ValueError("testnet_reference_price_mismatch")
    cap = min(number(policy.capital_cap), number(available), number(policy.notional_cap))
    risk_fraction = (number(policy.stop_pct) + number(policy.cost_reserve_pct) + number(policy.gap_reserve_pct)) / 100
    cap = min(cap, number(policy.loss_budget) / risk_fraction)
    limit_price = rounded(ask, limits["tick"], up=True)
    qty = rounded(cap / limit_price, limits["step"])
    if (qty < number(limits["min_qty"]) or qty > number(limits["max_qty"])
            or qty * limit_price < number(limits["min_notional"])
            or qty > number(book["askQty"]) / 10
            or not number(limits["min_price"]) <= limit_price <= number(limits["max_price"])):
        raise ValueError("size_or_depth_or_exchange_minimum")
    if (not number(limits["market_min_qty"]) <= qty <= number(limits["market_max_qty"])
            or rounded(qty, limits["market_step"]) != qty):
        raise ValueError("unrepresentable_market_exit")
    stop, target = exits(limit_price, limits, policy)
    return dict(symbol=symbol, quantity=text(qty), limit_price=text(limit_price),
                stop_price=stop, target_price=target, notional=text(qty * limit_price),
                modeled_risk=text(qty * limit_price * risk_fraction), policy_hash=policy.fingerprint(),
                environment="BINANCE_TESTNET", validated=False)


def exits(fill_price, limits, policy=Policy()):
    entry = number(fill_price)
    stop = rounded(entry * (1 - number(policy.stop_pct) / 100), limits["tick"], up=True)
    target = rounded(entry * (1 + number(policy.target_pct) / 100), limits["tick"], up=True)
    if not number(limits["min_price"]) <= stop < entry < target <= number(limits["max_price"]):
        raise ValueError("unrepresentable_tp_sl")
    return text(stop), text(target)
