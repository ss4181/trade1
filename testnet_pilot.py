"""Explicitly armed, separate G1 Binance DEMO worker. NO MAINNET mode.

Default CLI is read-only status. This module never imports signal_bot, starts
Telegram, changes the signal ledger, or adopts an existing real/demo position.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import time

from atomic_state import replace_state
from binance_testnet import DemoClient, DemoError, load_testnet_credentials
from notification_delivery import _validate_events, public_delivery
from testnet_risk import Policy, eligible, exits, number, plan, rules, stamp

ROOT = Path(__file__).resolve().parent
ACTIVE = {"SUBMITTING", "OPEN", "CLOSING", "UNCERTAIN"}
TERMINAL = {"CLOSED", "NO_FILL", "REJECTED"}
HALTS = {"entry_submission_uncertain", "entry_status_unknown", "close_status_unknown",
         "protection_failed", "fill_or_exit_levels_invalid", "state_write_failed_after_fill",
         "reconciliation_or_admission_error", "delivery_ledger_unreadable", "unexpected_partial_fill"}
REJECTIONS = {"symbol_not_available_on_testnet", "stale_or_mismatched_book", "invalid_or_wide_book",
              "testnet_reference_price_mismatch", "size_or_depth_or_exchange_minimum", "unrepresentable_tp_sl",
              "unrepresentable_market_exit"}
BLOCKS = {"one_way_mode_required", "single_asset_mode_required", "dedicated_empty_demo_account_required",
          "demo_balance_unavailable", "invalid_testnet_state", "invalid_testnet_credentials_file",
          "two_explicit_testnet_confirmations_required", "another_testnet_pilot_is_running"}
FIELDS = ("event_id", "strategy", "symbol", "direction", "performance_symbol",
          "performance_market", "universe", "bar_time", "horizon_hours", "price",
          "config_version", "price_target_measurement_version", "price_reference_status",
          "push_allowed", "suppressed")


def now_ms():
    return int(time.time() * 1000)


def read_signals(path):
    """Read only the delivery ledger; strip routing, text, raw quotes and secrets."""
    items = _validate_events(json.loads(Path(path).read_bytes()))
    result = []
    for item in items.values():
        row = {key: item["record"][key] for key in FIELDS if key in item["record"]}
        quote = item["record"].get("entry_quote") or {}
        row["entry_quote"] = {"exchange_time_ms": quote.get("exchange_time_ms")} if isinstance(quote, dict) else {}
        row.update(public_delivery(item))
        result.append(row)
    return result


def orders(payload):
    values = payload.get("orders") if isinstance(payload, dict) else payload
    if not isinstance(values, list):
        raise ValueError("invalid_open_orders")
    return values


def client_id(event_id, role):
    return "t1demo-" + hashlib.sha256((event_id + ":" + role).encode()).hexdigest()[:28]


@contextmanager
def leader(path):
    handle = Path(path).open("a+b")
    try:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise ValueError("another_testnet_pilot_is_running") from None
    try:
        yield
    finally:
        handle.close()


class Pilot:
    def __init__(self, client, state_path, *, policy=Policy(), clock=now_ms):
        self.client, self.path, self.policy, self.clock = client, Path(state_path), policy, clock
        self.state = None

    def load(self, create=False):
        if self.state is not None:
            return
        if not self.path.exists():
            if not create:
                return
            self.state = dict(version=self.policy.version, policy_hash=self.policy.fingerprint(),
                              started_ms=self.clock(), environment="BINANCE_TESTNET", events={}, halted=None)
            self.save()
            return
        data = json.loads(self.path.read_bytes())
        if (not isinstance(data, dict) or data.get("version") != self.policy.version
                or data.get("policy_hash") != self.policy.fingerprint()
                or data.get("environment") != "BINANCE_TESTNET"
                or type(data.get("started_ms")) is not int or not isinstance(data.get("events"), dict)):
            raise ValueError("invalid_testnet_state")
        for eid, event in data["events"].items():
            if (not isinstance(event, dict) or event.get("event_id") != eid
                    or not re.fullmatch(r"[a-f0-9]{32}", str(eid))
                    or not re.fullmatch(r"[A-Z0-9]{2,24}USDT", str(event.get("symbol")))
                    or event.get("status") not in ACTIVE | TERMINAL
                    or event.get("entry_id") != client_id(eid, "entry")):
                raise ValueError("invalid_testnet_state")
        self.state = data

    def save(self):
        tmp = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.state, sort_keys=True, allow_nan=False), encoding="utf-8")
        replace_state(tmp, self.path)

    def halt(self, reason):
        self.state["halted"] = reason
        self.save()

    def preflight(self):
        self.client.sync_clock()
        if self.client.request("GET", "/fapi/v1/positionSide/dual").get("dualSidePosition") is not False:
            raise ValueError("one_way_mode_required")
        if self.client.request("GET", "/fapi/v1/multiAssetsMargin").get("multiAssetsMargin") is not False:
            raise ValueError("single_asset_mode_required")
        positions = self.client.request("GET", "/fapi/v2/positionRisk")
        if (not isinstance(positions, list) or not positions
                or any(not isinstance(p, dict) or number(p["positionAmt"]) != 0 for p in positions)):
            raise ValueError("dedicated_empty_demo_account_required")
        if orders(self.client.request("GET", "/fapi/v1/openOrders")) or orders(self.client.request("GET", "/fapi/v1/openAlgoOrders")):
            raise ValueError("dedicated_empty_demo_account_required")
        balance = self.client.request("GET", "/fapi/v2/balance")
        if not isinstance(balance, list) or any(not isinstance(r, dict) for r in balance):
            raise ValueError("demo_balance_unavailable")
        row = next((r for r in balance if r.get("asset") == "USDT"), None)
        if not row or number(row["availableBalance"]) <= 0:
            raise ValueError("demo_balance_unavailable")
        return number(row["availableBalance"])

    def daily_ok(self, at):
        day = at // 86_400_000 * 86_400_000
        admitted = sum(e["submitted_ms"] >= day and e["status"] != "REJECTED" for e in self.state["events"].values())
        if admitted >= self.policy.max_entries_per_day:
            return False
        values = self.client.request("GET", "/fapi/v1/income", {"startTime": day, "limit": 1000})
        if not isinstance(values, list) or len(values) >= 1000:
            raise ValueError("income_coverage_unknown")
        net = sum((number(row["income"]) for row in values
                   if row.get("asset") == "USDT" and row.get("incomeType") in
                   {"REALIZED_PNL", "COMMISSION", "FUNDING_FEE"}), number(0))
        return net > -number(self.policy.daily_loss_cap)

    def configure_symbol(self, symbol):
        leverage = self.client.request("POST", "/fapi/v1/leverage", {"symbol": symbol, "leverage": 1})
        if type(leverage.get("leverage")) is not int or leverage["leverage"] != 1:
            raise ValueError("leverage_not_confirmed")
        try:
            self.client.request("POST", "/fapi/v1/marginType", {"symbol": symbol, "marginType": "ISOLATED"})
        except DemoError as exc:
            if exc.code != -4046 or exc.ambiguous:
                raise
        rows = self.client.request("GET", "/fapi/v1/symbolConfig", {"symbol": symbol})
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("symbol") != symbol or rows[0].get("marginType") != "ISOLATED"
                or rows[0].get("isAutoAddMargin") is not False
                or type(rows[0].get("leverage")) is not int or rows[0]["leverage"] != 1):
            raise ValueError("isolated_configuration_not_confirmed")

    def query_entry(self, event):
        return self.client.request("GET", "/fapi/v1/order",
                                   {"symbol": event["symbol"], "origClientOrderId": event["entry_id"]})

    def position(self, event):
        rows = self.client.request("GET", "/fapi/v2/positionRisk", {"symbol": event["symbol"]})
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("symbol") != event["symbol"] or rows[0].get("positionSide") != "BOTH"):
            raise ValueError("position_state_unknown")
        qty = number(rows[0]["positionAmt"])
        if qty < 0 or qty > number(event["filled_qty"]):
            raise ValueError("external_position_change")
        return qty

    def protection(self, event, role):
        identifier = client_id(event["event_id"], role)
        params = dict(symbol=event["symbol"], side="SELL", positionSide="BOTH",
                      algoType="CONDITIONAL", type="STOP_MARKET" if role == "sl" else "TAKE_PROFIT_MARKET",
                      triggerPrice=event["stop_price"] if role == "sl" else event["target_price"],
                      quantity=event["filled_qty"], reduceOnly="true", workingType="MARK_PRICE",
                      priceProtect="false", clientAlgoId=identifier)
        if not event.get(role + "_submitted"):
            event[role + "_submitted"] = True
            self.save()  # intent BEFORE side effect; any uncertainty fails closed
            self.client.request("POST", "/fapi/v1/algoOrder", params)
        response = self.client.request("GET", "/fapi/v1/algoOrder", {"clientAlgoId": identifier})
        if (response.get("clientAlgoId") != identifier or response.get("symbol") != event["symbol"]
                or response.get("algoStatus") != "NEW" or response.get("side") != "SELL"
                or response.get("positionSide") != "BOTH" or response.get("reduceOnly") is not True
                or response.get("workingType") != "MARK_PRICE" or response.get("orderType") != params["type"]
                or number(response.get("triggerPrice")) != number(params["triggerPrice"])
                or number(response.get("quantity")) != number(event["filled_qty"])):
            raise ValueError("protection_not_confirmed")
        event[role + "_confirmed"] = True
        self.save()

    def emergency_close(self, event, reason, *, halt=True):
        """One durable reduce-only close intent. Never resend a timed-out close."""
        if halt:
            self.state["halted"] = reason
        event["status"] = "CLOSING"
        if not event.get("close_submitted"):
            event["close_submitted"] = True
            try:
                self.save()
            except OSError:
                # A confirmed fill must not stay naked just because disk failed.
                # Reduce-only cannot create a reverse position; resume will query
                # the persisted entry intent and reconcile the exchange position.
                pass
            self.client.request("POST", "/fapi/v1/order", {
                "symbol": event["symbol"], "side": "SELL", "positionSide": "BOTH",
                "type": "MARKET", "quantity": event["filled_qty"], "reduceOnly": "true",
                "newClientOrderId": client_id(event["event_id"], "close"), "newOrderRespType": "RESULT"})
        self.save()

    def cleanup(self, event):
        # Retain linked execution IDs BEFORE cancellation; some APIs later hide
        # canceled algo records. Missing IDs never imply a target-price fill.
        for role in ("sl", "tp"):
            if event.get(role + "_submitted"):
                try:
                    self.capture_exit_id(event, role)
                except (DemoError, ValueError, TypeError, KeyError, ArithmeticError):
                    pass
        for role in ("sl", "tp"):
            if event.get(role + "_submitted"):
                try:
                    self.client.request("DELETE", "/fapi/v1/algoOrder",
                                        {"clientAlgoId": client_id(event["event_id"], role)})
                except DemoError as exc:
                    if exc.ambiguous or exc.code not in (-2011, -2013):
                        raise
        event.update(status="CLOSED", flat_observed_ms=self.clock(),
                     exit_price=None, net_pnl=None, outcome="UNAVAILABLE_UNTIL_TRADE_RECONCILIATION")
        try:
            self.settle(event)
        except (DemoError, ValueError, TypeError, KeyError, ArithmeticError):
            pass  # Unknown actual trade/income coverage is never a fabricated PnL.
        self.save()

    def capture_exit_id(self, event, role):
        identifier = client_id(event["event_id"], role)
        algo = self.client.request("GET", "/fapi/v1/algoOrder", {"clientAlgoId": identifier})
        if (algo.get("clientAlgoId") != identifier or algo.get("symbol") != event["symbol"]
                or algo.get("side") != "SELL" or algo.get("positionSide") != "BOTH"
                or algo.get("reduceOnly") is not True):
            raise ValueError("exit_identity_mismatch")
        actual = algo.get("actualOrderId")
        if actual not in (None, "", 0, "0"):
            if isinstance(actual, bool) or not str(actual).isdigit() or int(actual) <= 0:
                raise ValueError("exit_identity_mismatch")
            event[role + "_actual_order_id"] = int(actual)

    def settle(self, event):
        """Only demo fills and actual USDT fees/funding, never target-price PnL."""
        rows = self.client.request("GET", "/fapi/v1/userTrades", {
            "symbol": event["symbol"], "startTime": event["submitted_ms"],
            "endTime": event["flat_observed_ms"], "limit": 1000})
        if not isinstance(rows, list) or not rows or len(rows) >= 1000:
            return
        buys = [r for r in rows if r.get("orderId") == event["entry_order_id"] and r.get("side") == "BUY"]
        sells = [r for r in rows if r.get("side") == "SELL"]
        exit_ids = set()
        if event.get("close_submitted"):
            close = self.client.request("GET", "/fapi/v1/order", {
                "symbol": event["symbol"], "origClientOrderId": client_id(event["event_id"], "close")})
            if (close.get("status") == "FILLED" and close.get("symbol") == event["symbol"]
                    and close.get("clientOrderId") == client_id(event["event_id"], "close")
                    and close.get("side") == "SELL" and close.get("positionSide") == "BOTH"
                    and close.get("reduceOnly") is True):
                exit_ids.add(close["orderId"])
        for role in ("sl", "tp"):
            if event.get(role + "_submitted"):
                if not event.get(role + "_actual_order_id"):
                    try:
                        self.capture_exit_id(event, role)
                    except DemoError as exc:
                        if exc.ambiguous or exc.code not in (-2011, -2013):
                            raise
                if event.get(role + "_actual_order_id"):
                    exit_ids.add(event[role + "_actual_order_id"])
        if not buys or not sells or any(r.get("orderId") not in exit_ids for r in sells):
            return
        required = buys + sells
        qty = number(event["filled_qty"])
        if (sum((number(r["qty"]) for r in buys), number(0)) != qty
                or sum((number(r["qty"]) for r in sells), number(0)) != qty
                or len(required) != len(rows) or any(r.get("commissionAsset") != "USDT" for r in required)
                or any(r.get("symbol") != event["symbol"] or number(r["qty"]) <= 0 or number(r["price"]) <= 0
                       or type(r.get("time")) is not int or r["time"] < event["submitted_ms"] for r in required)):
            return
        entry_time, exit_time = min(r["time"] for r in buys), max(r["time"] for r in sells)
        if exit_time > event["flat_observed_ms"]:
            return
        income = self.client.request("GET", "/fapi/v1/income", {
            "symbol": event["symbol"], "startTime": entry_time, "endTime": exit_time,
            "incomeType": "FUNDING_FEE", "limit": 1000})
        if not isinstance(income, list) or len(income) >= 1000 or any(
                r.get("symbol") != event["symbol"] or r.get("asset") != "USDT"
                or r.get("incomeType") != "FUNDING_FEE" for r in income):
            return
        gross = sum((number(r["realizedPnl"]) for r in required), number(0))
        fees = sum((number(r["commission"]) for r in required), number(0))
        funding = sum((number(r["income"]) for r in income), number(0))
        exit_price = sum((number(r["price"]) * number(r["qty"]) for r in sells), number(0)) / qty
        event.update(exit_price=str(exit_price), exit_time_ms=exit_time, net_pnl=str(gross - fees + funding),
                     gross_pnl=str(gross), commission=str(fees), funding_pnl=str(funding),
                     outcome="DEMO_FILL_AND_INCOME_RECONCILED")

    def retry_settlement(self):
        """Bounded, read-only retries for lagging fills; no trading on this path."""
        at = self.clock()
        for event in self.state["events"].values():
            if (event["status"] != "CLOSED" or event.get("outcome") == "DEMO_FILL_AND_INCOME_RECONCILED"
                    or at - event["flat_observed_ms"] > 86_400_000
                    or at - event.get("settlement_attempt_ms", event["flat_observed_ms"]) < 60_000):
                continue
            event["settlement_attempt_ms"] = at
            try:
                self.settle(event)
            except (DemoError, ValueError, TypeError, KeyError, ArithmeticError):
                pass
            self.save()
            return  # At most one historical reconciliation per tick.

    def reconcile(self, event):
        if event["status"] in {"SUBMITTING", "UNCERTAIN"}:
            response = self.query_entry(event)
            if response.get("clientOrderId") != event["entry_id"] or response.get("symbol") != event["symbol"]:
                raise ValueError("entry_identity_mismatch")
            filled = number(response["executedQty"])
            if filled == 0 and response.get("status") in {"EXPIRED", "CANCELED", "REJECTED"}:
                event["status"] = "NO_FILL"
                self.save()
                return
            if response.get("status") != "FILLED" and filled > 0:
                event.update(filled_qty=str(filled), entry_price=str(number(response["avgPrice"])),
                             entry_order_id=response["orderId"], status="OPEN")
                self.save()
                try:
                    self.client.request("DELETE", "/fapi/v1/order", {
                        "symbol": event["symbol"], "origClientOrderId": event["entry_id"]})
                finally:
                    self.emergency_close(event, "unexpected_partial_fill")
                return
            if response.get("status") != "FILLED" or filled <= 0:
                if self.clock() - event["submitted_ms"] > 5000:
                    self.client.request("DELETE", "/fapi/v1/order", {
                        "symbol": event["symbol"], "origClientOrderId": event["entry_id"]})
                self.halt("entry_status_unknown")
                return
            event.update(filled_qty=str(filled), status="OPEN")
            price = number(response["avgPrice"])
            event.update(entry_price=str(price), entry_order_id=response["orderId"], filled_observed_ms=self.clock(),
                         expires_ms=event["submitted_ms"] + self.policy.horizon_ms)
            self.save()
            try:
                stop, target = exits(price, event["limits"], self.policy)
                if filled > number(event["quantity"]) or price > number(event["limit_price"]):
                    raise ValueError("unexpected_fill")
                event.update(stop_price=stop, target_price=target)
                self.save()
            except (ValueError, ArithmeticError):
                self.emergency_close(event, "fill_or_exit_levels_invalid")
                return
        quantity = self.position(event)
        if quantity == 0:
            self.cleanup(event)
            return
        if event["status"] == "CLOSING":
            try:
                close = self.client.request("GET", "/fapi/v1/order", {
                    "symbol": event["symbol"], "origClientOrderId": client_id(event["event_id"], "close")})
            except DemoError as exc:
                if exc.code != -2013 or exc.ambiguous:
                    raise
                # Explicit NOT_FOUND + a nonzero owned position allows another
                # REDUCE-ONLY exit attempt. Never repeat BUY or infer flatness.
                event["close_submitted"] = False
                self.emergency_close(event, "close_status_unknown")
                return
            if close.get("status") not in {"NEW", "PARTIALLY_FILLED", "FILLED"}:
                self.halt("close_status_unknown")
            return
        try:
            self.protection(event, "sl")  # STOP always first; no success based on POST ACK alone
            self.protection(event, "tp")
        except (DemoError, ValueError, TypeError, KeyError, ArithmeticError):
            self.emergency_close(event, "protection_failed")
            return
        if self.clock() >= event["expires_ms"]:
            self.emergency_close(event, "horizon_expired", halt=False)

    def tick(self, records, *, stop_new=False):
        self.load(create=True)
        try:
            for event in self.state["events"].values():
                if event["status"] in ACTIVE:
                    self.reconcile(event)
            self.retry_settlement()
            if stop_new or self.state["halted"] or any(e["status"] in ACTIVE for e in self.state["events"].values()):
                return
            for record in sorted(records, key=lambda r: r.get("delivered_at", "")):
                at = self.clock()
                if record.get("event_id") in self.state["events"] or not eligible(record, started_ms=self.state["started_ms"], now_ms=at, policy=self.policy):
                    continue
                available = self.preflight()
                if not self.daily_ok(at):
                    return
                eid = record["event_id"]
                try:
                    limits = rules(self.client.request("GET", "/fapi/v1/exchangeInfo"), record["symbol"])
                except ValueError as exc:
                    self.state["events"][eid] = dict(event_id=eid, symbol=record["symbol"], status="REJECTED",
                        entry_id=client_id(eid, "entry"), submitted_ms=at,
                        reason=str(exc) if str(exc) in REJECTIONS else "invalid_candidate")
                    self.save()
                    continue
                self.configure_symbol(record["symbol"])
                try:
                    # Fetch the tradable quote AFTER account configuration, not
                    # before several slow signed round-trips that age it out.
                    book = self.client.request("GET", "/fapi/v1/ticker/bookTicker", {"symbol": record["symbol"]})
                    at = self.clock()
                    if not eligible(record, started_ms=self.state["started_ms"], now_ms=at, policy=self.policy):
                        continue
                    prepared = plan(record, book, limits, now_ms=at, available=available, policy=self.policy)
                except ValueError as exc:
                    self.state["events"][eid] = dict(event_id=eid, symbol=record["symbol"], status="REJECTED",
                        entry_id=client_id(eid, "entry"), submitted_ms=at,
                        reason=str(exc) if str(exc) in REJECTIONS else "invalid_candidate")
                    self.save()
                    continue
                event = {**prepared, "event_id": eid, "status": "SUBMITTING", "submitted_ms": at,
                         "entry_id": client_id(eid, "entry"), "limits": limits,
                         "signal_reference": str(number(record["price"]))}
                at = self.clock()
                if (not eligible(record, started_ms=self.state["started_ms"], now_ms=at, policy=self.policy)
                        or not 0 <= at - book["time"] <= self.policy.max_book_age_ms):
                    return
                event["submitted_ms"] = at
                self.state["events"][eid] = event
                self.save()
                try:
                    self.client.request("POST", "/fapi/v1/order", {
                        "symbol": event["symbol"], "side": "BUY", "positionSide": "BOTH", "type": "LIMIT",
                        "quantity": event["quantity"], "price": event["limit_price"], "timeInForce": "FOK",
                        "newClientOrderId": event["entry_id"], "newOrderRespType": "RESULT"})
                except DemoError:
                    event["status"] = "UNCERTAIN"
                    self.halt("entry_submission_uncertain")
                self.reconcile(event)
                return  # at most ONE new entry per tick
        except OSError:
            for event in self.state["events"].values():
                if event["status"] in ACTIVE and event.get("filled_qty"):
                    try:
                        self.emergency_close(event, "state_write_failed_after_fill")
                    except (OSError, DemoError):
                        pass
            raise
        except (DemoError, ValueError, TypeError, KeyError, ArithmeticError):
            # A failed position/price read immediately after a known fill must
            # not leave it naked merely because protection was never attempted.
            for event in self.state["events"].values():
                if event["status"] in ACTIVE and event.get("filled_qty") and not event.get("sl_confirmed"):
                    try:
                        self.emergency_close(event, "reconciliation_or_admission_error")
                    except DemoError:
                        pass
            self.halt("reconciliation_or_admission_error")

    def status(self):
        self.load()
        if self.state is None:
            return dict(environment="BINANCE_TESTNET", started=False, validated=False, live_orders_possible=False)
        positions = []
        for event in self.state["events"].values():
            if event["status"] in ACTIVE:
                positions.append({"symbol": event["symbol"], "status": event["status"],
                                  **{key: str(number(event[key])) if key in event else None
                                     for key in ("entry_price", "filled_qty", "stop_price", "target_price")}})
        measured = [number(e["net_pnl"]) for e in self.state["events"].values()
                    if e.get("outcome") == "DEMO_FILL_AND_INCOME_RECONCILED" and e.get("net_pnl") is not None]
        return dict(environment="BINANCE_TESTNET", started=True, validated=False, live_orders_possible=False,
                    new_entries_halted=bool(self.state["halted"]),
                    halt_reason=self.state["halted"] if self.state["halted"] in HALTS else "state_requires_review" if self.state["halted"] else None,
                    counts=dict(Counter(e["status"] for e in self.state["events"].values())),
                    rejection_counts=dict(Counter(e.get("reason", "invalid_candidate") if e.get("reason") in REJECTIONS else "invalid_candidate"
                                                  for e in self.state["events"].values() if e["status"] == "REJECTED")),
                    filled_entries=sum("filled_qty" in e for e in self.state["events"].values()),
                    active_demo_positions=positions,
                    confirmed_stop_count=sum(bool(e.get("sl_confirmed")) and e["status"] == "OPEN" for e in self.state["events"].values()),
                    policy_hash=self.policy.fingerprint(),
                    reconciled_demo_outcomes=sum(e.get("outcome") == "DEMO_FILL_AND_INCOME_RECONCILED" for e in self.state["events"].values()),
                    observed_demo_net_total=str(sum(measured, number(0))) if measured else None,
                    observed_demo_positive_rate_pct=100 * sum(v > 0 for v in measured) / len(measured) if measured else None,
                    sample_warning="small_sample" if len(measured) < 30 else "demo_not_live_validation",
                    pnl_status="DEMO_ONLY_NOT_LIVE_PROFITABILITY")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--run-testnet", action="store_true")
    parser.add_argument("--confirm-testnet-orders", action="store_true")
    parser.add_argument("--credentials", type=Path, default=ROOT / ".env.testnet")
    parser.add_argument("--outbox", type=Path, default=ROOT / ".notification_outbox.json")
    parser.add_argument("--state", type=Path, default=ROOT / ".testnet_pilot_state.json")
    args = parser.parse_args(argv)
    client = None
    try:
        if not args.preflight and not args.run_testnet:
            print(json.dumps(Pilot(None, args.state).status(), indent=2))
            return 0
        settings = load_testnet_credentials(args.credentials)
        armed = args.confirm_testnet_orders and settings.get("BINANCE_TESTNET_ORDERS_ENABLED") == "true"
        if args.run_testnet and not armed:
            raise ValueError("two_explicit_testnet_confirmations_required")
        client = DemoClient(settings.get("BINANCE_TESTNET_API_KEY", ""),
                            settings.get("BINANCE_TESTNET_API_SECRET", ""), orders_enabled=bool(armed))
        pilot = Pilot(client, args.state)
        if args.preflight:
            pilot.preflight()
            print("TESTNET preflight OK; no orders placed; profitability NOT validated")
            return 0
        with leader(args.state.with_suffix(".lock")):
            pilot.load(create=True)
            print("BINANCE TESTNET ONLY — G1 pilot; 1x; TP3/SL2; NOT VALIDATED", flush=True)
            while True:
                # Bad outbox must not prevent reconciliation of an existing position.
                try:
                    records = read_signals(args.outbox)
                except (OSError, ValueError, TypeError, KeyError):
                    records = []
                    pilot.halt("delivery_ledger_unreadable")
                pilot.tick(records, stop_new=(ROOT / ".stop-testnet-pilot").exists())
                time.sleep(2)
    except KeyboardInterrupt:
        print("Pilot stopped; demo exchange TP/SL remain; timed exit requires worker running")
        return 0
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, DemoError) as exc:
        reason = (f"demo_api_code={exc.code}; uncertain={exc.ambiguous}" if isinstance(exc, DemoError) else
                  str(exc) if isinstance(exc, ValueError) and str(exc) in BLOCKS else "configuration_state_or_api_unavailable")
        print(f"TESTNET pilot blocked: {reason}; no secrets printed")
        return 2
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
