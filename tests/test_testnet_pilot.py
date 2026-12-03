"""Synthetic DEMO lifecycle tests. No keys, network or production bot imports."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from binance_testnet import BASE, DemoClient, DemoError, load_testnet_credentials
from qc_export import canonical_event_id
from testnet_pilot import Pilot, client_id, leader, main, read_signals
from testnet_risk import Policy, eligible, exits, plan, rules
import g1_entry

AT = 1_791_849_600_000


def signal(at=AT):
    r = dict(strategy="G1", symbol="SENTUSDT", direction="LONG", price=.02324,
             performance_market="um_perp", universe="all_active_usdm_perpetuals",
             config_version=g1_entry.CONFIG_VERSION, price_reference_status="fresh",
             price_target_measurement_version=g1_entry.MEASUREMENT,
             bar_time=datetime.fromtimestamp((at - 3_600_000) / 1000, timezone.utc).isoformat(),
             delivered_at=datetime.fromtimestamp(at / 1000, timezone.utc).isoformat(),
             delivery_confirmed=True, push_allowed=True, horizon_hours=4,
             entry_quote={"exchange_time_ms": at - 3500})
    r["event_id"] = canonical_event_id(r)
    return r


def info():
    return {"symbols": [{"symbol": "SENTUSDT", "status": "TRADING", "contractType": "PERPETUAL",
                          "marginAsset": "USDT", "quoteAsset": "USDT", "filters": [
                              {"filterType": "PRICE_FILTER", "tickSize": ".00001", "minPrice": ".00001", "maxPrice": "1000"},
                              {"filterType": "LOT_SIZE", "stepSize": "1", "minQty": "1", "maxQty": "100000"},
                              {"filterType": "MARKET_LOT_SIZE", "stepSize": "1", "minQty": "1", "maxQty": "100000"},
                              {"filterType": "MIN_NOTIONAL", "notional": "5"}]}]}


def book(at=AT):
    return dict(symbol="SENTUSDT", bidPrice=".02323", askPrice=".02324", time=at, askQty="100000")


class FakeDemo:
    def __init__(self):
        self.calls, self.order, self.algos = [], None, {}
        self.quantity = Decimal(0)
        self.fail_sl = self.fail_tp = self.entry_timeout = self.close_timeout = False
        self.hedge, self.net_income, self.no_fill = False, "0", False
        self.multi_assets = False
        self.symbol_config = dict(symbol="SENTUSDT", marginType="ISOLATED", isAutoAddMargin=False, leverage=1)
        self.trades = []

    def sync_clock(self):
        pass

    def request(self, method, path, params=None):
        p = params or {}
        self.calls.append((method, path, dict(p)))
        if path == "/fapi/v1/positionSide/dual":
            return {"dualSidePosition": self.hedge}
        if path == "/fapi/v1/multiAssetsMargin":
            return {"multiAssetsMargin": self.multi_assets}
        if path == "/fapi/v1/openOrders":
            return []
        if path == "/fapi/v1/openAlgoOrders":
            return {"orders": []}
        if path == "/fapi/v2/positionRisk":
            return [dict(symbol="SENTUSDT", positionSide="BOTH", positionAmt=str(self.quantity))]
        if path == "/fapi/v2/balance":
            return [dict(asset="USDT", availableBalance="5000")]
        if path == "/fapi/v1/income":
            if p.get("incomeType") == "FUNDING_FEE":
                return []
            return [dict(asset="USDT", incomeType="REALIZED_PNL", income=self.net_income)]
        if path == "/fapi/v1/userTrades":
            return self.trades
        if path == "/fapi/v1/exchangeInfo":
            return info()
        if path == "/fapi/v1/ticker/bookTicker":
            return book()
        if path == "/fapi/v1/leverage":
            return {"leverage": 1}
        if path == "/fapi/v1/marginType":
            return {"code": 200}
        if path == "/fapi/v1/symbolConfig":
            return [self.symbol_config]
        if path == "/fapi/v1/order":
            if method == "DELETE":
                self.order["status"] = "CANCELED"
                return self.order
            if method == "GET":
                if self.order is None:
                    raise DemoError(-2013)
                return self.order
            if p["side"] == "BUY":
                self.order = dict(clientOrderId=p["newClientOrderId"], symbol=p["symbol"],
                                  status="EXPIRED" if self.no_fill else "FILLED", avgPrice=".02324",
                                  executedQty="0" if self.no_fill else p["quantity"], orderId=123)
                self.quantity = Decimal(self.order["executedQty"])
                if self.entry_timeout:
                    raise DemoError(ambiguous=True)
            else:
                assert p["reduceOnly"] == "true"
                self.order = dict(clientOrderId=p["newClientOrderId"], symbol=p["symbol"],
                                  status="FILLED", executedQty=p["quantity"], avgPrice=".02300", orderId=124,
                                  side="SELL", positionSide="BOTH", reduceOnly=True)
                self.quantity = Decimal(0)
                if self.close_timeout:
                    raise DemoError(ambiguous=True)
            return self.order
        if path == "/fapi/v1/algoOrder":
            if method == "POST":
                role = "sl" if p["type"] == "STOP_MARKET" else "tp"
                if self.fail_sl and role == "sl" or self.fail_tp and role == "tp":
                    raise DemoError(-2021)
                self.algos[p["clientAlgoId"]] = dict(p, orderType=p["type"], algoStatus="NEW", reduceOnly=True)
                return self.algos[p["clientAlgoId"]]
            if method == "DELETE":
                self.algos.pop(p["clientAlgoId"], None)
                return {"code": 200}
            if p["clientAlgoId"] not in self.algos:
                raise DemoError(-2013)
            return self.algos[p["clientAlgoId"]]
        raise AssertionError("unexpected_endpoint")


class RiskTests(unittest.TestCase):
    def test_entry_guard_fresh_delivery_and_canonical_id(self):
        r = signal()
        self.assertTrue(eligible(r, started_ms=AT, now_ms=AT))
        for field, value in (("strategy", "S2"), ("delivery_confirmed", False),
                             ("push_allowed", False), ("event_id", "invented"),
                             ("performance_market", "spot"), ("config_version", "legacy"),
                             ("price_reference_status", "unavailable"), ("suppressed", True)):
            self.assertFalse(eligible(dict(r, **{field: value}), started_ms=AT, now_ms=AT))
        self.assertFalse(eligible(r, started_ms=AT + 1, now_ms=AT + 1))
        self.assertFalse(eligible(r, started_ms=AT, now_ms=AT + 30_001))
        self.assertFalse(eligible(r, started_ms=AT, now_ms=AT - 1))

    def test_budget_not_leverage_or_roi_and_no_upsize_to_minimum(self):
        limits = rules(info(), "SENTUSDT")
        p = plan(signal(), book(), limits, now_ms=AT, available=5000)
        self.assertLessEqual(Decimal(p["modeled_risk"]), Decimal(".50"))
        self.assertLessEqual(Decimal(p["notional"]), Decimal("25"))
        self.assertEqual(p["environment"], "BINANCE_TESTNET")
        self.assertFalse(p["validated"])
        with self.assertRaises(ValueError):
            plan(signal(), book(), dict(limits, min_notional="100"), now_ms=AT, available=5000)

    def test_stale_spread_depth_contract_and_demo_divergence(self):
        limits = rules(info(), "SENTUSDT")
        for patch_book in (dict(time=AT - 5001), dict(time=AT + 1), dict(askPrice=".025"),
                           dict(symbol="BTCUSDT"), dict(askQty="1"), dict(bidPrice=".022")):
            with self.assertRaises(ValueError):
                plan(signal(), dict(book(), **patch_book), limits, now_ms=AT, available=5000)
        with self.assertRaises(ValueError):
            rules(info(), "BTCUSDT")

    def test_tp_sl_are_from_actual_fill_and_tick_rounded(self):
        stop, target = exits(".02324", rules(info(), "SENTUSDT"))
        self.assertEqual(stop, "0.02278")
        self.assertEqual(target, "0.02394")
        self.assertNotEqual(exits(".02320", rules(info(), "SENTUSDT")), (stop, target))

    def test_entry_must_also_be_representable_as_market_exit(self):
        limits = rules(info(), "SENTUSDT")
        for changes in (dict(market_max_qty="1"), dict(market_min_qty="1000"), dict(market_step="100")):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "unrepresentable_market_exit"):
                plan(signal(), book(), dict(limits, **changes), now_ms=AT, available=5000)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "pilot.json"
        self.clock = AT
        self.demo = FakeDemo()
        self.pilot = Pilot(self.demo, self.path, clock=lambda: self.clock)

    def tearDown(self):
        self.tmp.cleanup()

    def buys(self):
        return [c for c in self.demo.calls if c[0] == "POST" and c[1] == "/fapi/v1/order" and c[2]["side"] == "BUY"]

    def sells(self):
        return [c for c in self.demo.calls if c[0] == "POST" and c[1] == "/fapi/v1/order" and c[2]["side"] == "SELL"]

    def test_full_lifecycle_protection_cancel_only_owned_and_no_fake_pnl(self):
        self.pilot.tick([signal()])
        status = self.pilot.status()
        self.assertEqual(status["confirmed_stop_count"], 1)
        self.assertEqual(len(self.buys()), 1)
        self.assertEqual(self.buys()[0][2]["timeInForce"], "FOK")
        self.assertEqual(len(self.demo.algos), 2)
        self.demo.quantity = Decimal(0)
        self.pilot.tick([])
        event = next(iter(self.pilot.state["events"].values()))
        self.assertEqual(event["status"], "CLOSED")
        self.assertIsNone(event["net_pnl"])
        self.assertIsNone(event["exit_price"])
        self.assertFalse(self.demo.algos)

    def test_dedup_after_restart_and_no_old_event_adoption(self):
        self.pilot.tick([signal()])
        restarted = Pilot(self.demo, self.path, clock=lambda: self.clock)
        restarted.tick([signal()])
        self.assertEqual(len(self.buys()), 1)
        self.assertEqual(restarted.status()["filled_entries"], 1)

    def test_failed_stop_or_target_flattens_and_latches_new_entry_halt(self):
        for role in ("sl", "tp"):
            with self.subTest(role=role), tempfile.TemporaryDirectory() as directory:
                demo = FakeDemo()
                setattr(demo, "fail_" + role, True)
                pilot = Pilot(demo, Path(directory) / "s.json", clock=lambda: AT)
                pilot.tick([signal()])
                self.assertTrue(pilot.status()["new_entries_halted"])
                self.assertEqual(demo.quantity, 0)
                self.assertEqual(next(iter(pilot.state["events"].values()))["status"], "CLOSING")
                pilot.tick([])
                self.assertEqual(next(iter(pilot.state["events"].values()))["status"], "CLOSED")

    def test_ambiguous_buy_is_reconciled_never_resubmitted(self):
        self.demo.entry_timeout = True
        self.pilot.tick([signal()])
        self.pilot.tick([signal()])
        self.assertEqual(len(self.buys()), 1)
        self.assertEqual(self.pilot.status()["confirmed_stop_count"], 1)
        self.assertTrue(self.pilot.status()["new_entries_halted"])

    def test_ambiguous_close_is_not_repeated(self):
        self.demo.fail_sl = self.demo.close_timeout = True
        self.pilot.tick([signal()])
        self.pilot.tick([])
        self.assertEqual(len(self.sells()), 1)
        self.assertEqual(next(iter(self.pilot.state["events"].values()))["status"], "CLOSED")

    def test_daily_loss_and_existing_position_and_hedge_mode_block_entry(self):
        for changes in (dict(net_income="-1.5"), dict(quantity=Decimal(1)), dict(hedge=True), dict(multi_assets=True)):
            with self.subTest(changes=changes):
                for key, value in changes.items():
                    setattr(self.demo, key, value)
                self.pilot.tick([signal()])
                self.assertFalse(self.buys())
                for key in changes:
                    setattr(self.demo, key, {"net_income": "0", "quantity": Decimal(0), "hedge": False, "multi_assets": False}[key])

    def test_corrupt_state_never_reset_or_ordered(self):
        self.path.write_text("{broken", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.pilot.tick([signal()])
        self.assertEqual(self.path.read_text(), "{broken")
        self.assertFalse(self.demo.calls)

    def test_operator_stop_blocks_new_but_keeps_existing_protection(self):
        self.pilot.tick([signal()], stop_new=True)
        self.assertFalse(self.buys())
        self.pilot.tick([signal()])
        self.pilot.tick([], stop_new=True)
        self.assertEqual(self.pilot.status()["confirmed_stop_count"], 1)

    def test_4h_timeout_closes_not_waits_for_more_notification(self):
        self.pilot.tick([signal()])
        self.clock += Policy().horizon_ms
        self.pilot.tick([])
        self.assertEqual(len(self.sells()), 1)
        self.assertFalse(self.pilot.status()["new_entries_halted"])

    def test_invalid_tp_sl_after_fill_calls_emergency_exit(self):
        original = self.pilot.reconcile
        def reconcile(event):
            event["limits"]["tick"] = "100"
            return original(event)
        with patch.object(self.pilot, "reconcile", side_effect=reconcile):
            self.pilot.tick([signal()])
        self.assertEqual(len(self.sells()), 1)
        self.assertEqual(self.demo.quantity, 0)

    def test_unavailable_position_query_halts_and_never_creates_zero_pnl(self):
        self.pilot.tick([signal()])
        request = self.demo.request
        def fail(method, path, params=None):
            if path == "/fapi/v2/positionRisk":
                raise DemoError()
            return request(method, path, params)
        with patch.object(self.demo, "request", side_effect=fail):
            self.pilot.tick([signal()])
        self.assertTrue(self.pilot.status()["new_entries_halted"])
        self.assertEqual(self.pilot.status()["counts"], {"OPEN": 1})
        self.assertEqual(len(self.buys()), 1)

    def test_disk_failure_after_confirmed_fill_attempts_reduce_only_exit(self):
        save = self.pilot.save
        def fail():
            if self.pilot.state and any(e.get("filled_qty") for e in self.pilot.state["events"].values()):
                raise PermissionError("synthetic disk locked")
            save()
        with patch.object(self.pilot, "save", side_effect=fail), self.assertRaises(OSError):
            self.pilot.tick([signal()])
        self.assertEqual(self.demo.quantity, 0)
        self.assertEqual(len(self.sells()), 1)

    def test_actual_demo_fills_net_pnl_not_target_or_quote_returns(self):
        self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        qty = event["filled_qty"]
        self.demo.trades = [
            dict(symbol="SENTUSDT", orderId=123, side="BUY", qty=qty, price=".02324", realizedPnl="0",
                 commission=".01", commissionAsset="USDT", time=AT),
            dict(symbol="SENTUSDT", orderId=124, side="SELL", qty=qty, price=".02300", realizedPnl="-.19",
                 commission=".01", commissionAsset="USDT", time=AT)]
        self.pilot.emergency_close(event, "test_exit")
        self.pilot.tick([])
        self.assertEqual(event["net_pnl"], "-0.21")
        self.assertEqual(event["outcome"], "DEMO_FILL_AND_INCOME_RECONCILED")
        self.assertEqual(self.pilot.status()["reconciled_demo_outcomes"], 1)
        self.assertEqual(self.pilot.status()["observed_demo_net_total"], "-0.21")
        self.assertEqual(self.pilot.status()["sample_warning"], "small_sample")

    def test_unknown_partial_fill_cancels_remaining_then_closes(self):
        request = self.demo.request
        def partial(method, path, params=None):
            result = request(method, path, params)
            if method == "GET" and path == "/fapi/v1/order" and result["orderId"] == 123:
                result = dict(result, status="PARTIALLY_FILLED")
            return result
        with patch.object(self.demo, "request", side_effect=partial):
            self.pilot.tick([signal()])
        self.assertEqual(self.demo.quantity, 0)
        self.assertEqual(len(self.sells()), 1)
        self.assertTrue(any(c[0] == "DELETE" and c[1] == "/fapi/v1/order" for c in self.demo.calls))

    def test_crash_after_close_intent_but_before_request_can_recover(self):
        self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        event.update(status="CLOSING", close_submitted=True)
        self.pilot.save()
        request = self.demo.request
        def missing(method, path, params=None):
            if method == "GET" and path == "/fapi/v1/order" and (params or {}).get("origClientOrderId") == client_id(event["event_id"], "close"):
                raise DemoError(-2013)
            return request(method, path, params)
        with patch.object(self.demo, "request", side_effect=missing):
            self.pilot.tick([])
        self.assertEqual(self.demo.quantity, 0)
        self.assertEqual(len(self.sells()), 1)

    def test_unavailable_contract_rejected_without_fallback_or_buy(self):
        with patch("testnet_pilot.rules", side_effect=ValueError("symbol_not_available_on_testnet")):
            self.pilot.tick([signal()])
        self.assertFalse(self.buys())
        self.assertEqual(self.pilot.status()["rejection_counts"], {"symbol_not_available_on_testnet": 1})

    def test_third_party_exit_is_unavailable_not_assumed_target_profit(self):
        self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        qty = event["filled_qty"]
        self.demo.trades = [
            dict(symbol="SENTUSDT", orderId=123, side="BUY", qty=qty, price=".02324", realizedPnl="0",
                 commission=".01", commissionAsset="USDT", time=AT),
            dict(symbol="SENTUSDT", orderId=999, side="SELL", qty=qty, price=".02395", realizedPnl="1",
                 commission=".01", commissionAsset="USDT", time=AT)]
        self.demo.quantity = Decimal(0)
        self.pilot.tick([])
        self.assertIsNone(event["net_pnl"])

    def test_query_failure_before_first_stop_attempts_reduce_only_close(self):
        request = self.demo.request
        def fail(method, path, params=None):
            if path == "/fapi/v2/positionRisk" and (params or {}).get("symbol"):
                raise DemoError()
            return request(method, path, params)
        with patch.object(self.demo, "request", side_effect=fail):
            self.pilot.tick([signal()])
        self.assertEqual(self.demo.quantity, 0)
        self.assertEqual(len(self.sells()), 1)
        self.assertTrue(self.pilot.status()["new_entries_halted"])

    def test_mismatched_position_symbol_cannot_be_treated_as_flat(self):
        self.pilot.tick([signal()])
        request = self.demo.request
        def wrong_symbol(method, path, params=None):
            if path == "/fapi/v2/positionRisk":
                return [dict(symbol="BTCUSDT", positionSide="BOTH", positionAmt="0")]
            return request(method, path, params)
        with patch.object(self.demo, "request", side_effect=wrong_symbol):
            self.pilot.tick([])
        self.assertEqual(self.pilot.status()["counts"], {"OPEN": 1})
        self.assertTrue(self.pilot.status()["new_entries_halted"])

    def test_filled_target_id_retained_before_cleanup_and_lagging_fills_retried(self):
        self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        self.demo.algos[client_id(event["event_id"], "sl")]["actualOrderId"] = ""
        self.demo.algos[client_id(event["event_id"], "tp")].update(actualOrderId="888", algoStatus="FINISHED")
        self.demo.quantity = Decimal(0)
        self.pilot.tick([])
        self.assertIsNone(event["net_pnl"])
        self.assertEqual(event["tp_actual_order_id"], 888)
        self.assertFalse(self.demo.algos)
        qty = event["filled_qty"]
        self.demo.trades = [
            dict(symbol="SENTUSDT", orderId=123, side="BUY", qty=qty, price=".02324", realizedPnl="0",
                 commission=".01", commissionAsset="USDT", time=AT),
            dict(symbol="SENTUSDT", orderId=888, side="SELL", qty=qty, price=".02394", realizedPnl=".56",
                 commission=".01", commissionAsset="USDT", time=AT)]
        self.clock += 60_000
        self.pilot.tick([], stop_new=True)
        self.assertEqual(event["net_pnl"], "0.54")
        self.assertEqual(len(self.buys()), 1)
        query = [c for c in self.demo.calls if c[1] == "/fapi/v1/userTrades"][-1]
        self.assertEqual(query[2]["endTime"], event["flat_observed_ms"])

    def test_three_daily_attempts_stop_new_entries(self):
        for i in range(3):
            self.clock = AT + i * 1000
            self.demo.no_fill = True
            self.pilot.tick([signal(self.clock)])
        self.clock = AT + 3000
        self.pilot.tick([signal(self.clock)])
        self.assertEqual(len(self.buys()), 3)

    def test_isolated_1x_no_auto_add_must_be_verified_before_entry(self):
        for changes in (dict(marginType="CROSSED"), dict(isAutoAddMargin=True), dict(leverage=5), dict(leverage=True)):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as directory:
                demo = FakeDemo()
                demo.symbol_config.update(changes)
                pilot = Pilot(demo, Path(directory) / "s.json", clock=lambda: AT)
                pilot.tick([signal()])
                self.assertFalse(any(c[0] == "POST" and c[1] == "/fapi/v1/order" for c in demo.calls))
                self.assertTrue(pilot.status()["new_entries_halted"])

    def test_quote_is_fetched_after_account_configuration(self):
        self.pilot.tick([signal()])
        paths = [path for method, path, params in self.demo.calls]
        self.assertLess(paths.index("/fapi/v1/symbolConfig"), paths.index("/fapi/v1/ticker/bookTicker"))

    def test_stop_intent_survives_restart_without_duplicate_algo(self):
        self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        event["sl_confirmed"] = False
        self.pilot.save()
        restarted = Pilot(self.demo, self.path, clock=lambda: self.clock)
        restarted.tick([])
        self.assertEqual(sum(c[0] == "POST" and c[1] == "/fapi/v1/algoOrder" for c in self.demo.calls), 2)
        self.assertEqual(restarted.status()["confirmed_stop_count"], 1)

    def test_status_redacts_unknown_halt_and_rejection_details(self):
        with patch("testnet_pilot.rules", side_effect=ValueError("symbol_not_available_on_testnet")):
            self.pilot.tick([signal()])
        event = next(iter(self.pilot.state["events"].values()))
        event["reason"] = "unit-secret-must-not-print"
        self.pilot.state["halted"] = "unit-secret-must-not-print"
        self.pilot.save()
        self.assertNotIn("unit-secret", json.dumps(self.pilot.status()))


class TransportTests(unittest.TestCase):
    def session(self, *, status=200, payload=None):
        s = Mock()
        s.request.return_value.status_code = status
        s.request.return_value.json.return_value = {} if payload is None else payload
        return s

    def test_read_only_default_and_host_pin_no_redirect_or_proxy(self):
        s = self.session()
        client = DemoClient("unit-key", "unit-secret", session=s, clock=lambda: AT)
        with self.assertRaises(DemoError):
            client.request("POST", "/fapi/v1/order")
        with self.assertRaises(DemoError):
            client.request("GET", "https://fapi.binance.com/fapi/v1/order")
        client.request("GET", "/fapi/v1/order", {"symbol": "SENTUSDT"})
        args, kw = s.request.call_args
        self.assertTrue(args[1].startswith(BASE + "/"))
        self.assertFalse(kw["allow_redirects"])
        self.assertFalse(s.trust_env)
        self.assertIn("signature", kw["params"])

    def test_unexpected_payload_shape_is_blocked_not_attribute_error(self):
        s = self.session(payload=[])
        client = DemoClient("unit-key", "unit-secret", session=s, clock=lambda: AT)
        with self.assertRaises(DemoError):
            client.request("GET", "/fapi/v1/positionSide/dual")
        s.request.return_value.json.return_value = {}
        with self.assertRaises(DemoError):
            client.request("GET", "/fapi/v2/positionRisk")

    def test_outbox_copy_strips_secrets_and_chat_routing(self):
        r = signal()
        r.update(secret="unit-secret", telegram_token="unit-token")
        when = r["delivered_at"]
        item = dict(record=r, created_at=when, first_delivered_at=when,
                    recipients={"999999999": dict(status="delivered", attempts=1, delivered_at=when)})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            path.write_text(json.dumps(dict(schema_version=1, events={r["event_id"]: item})), encoding="utf-8")
            result = read_signals(path)
        self.assertTrue(eligible(result[0], started_ms=AT, now_ms=AT))
        for private in ("unit-secret", "unit-token", "999999999"):
            self.assertNotIn(private, json.dumps(result))

    def test_error_redaction_timeout_and_rate_limit_no_retry(self):
        s = self.session(status=503, payload={"msg": "unit-secret", "code": -1})
        client = DemoClient("unit-key", "unit-secret", orders_enabled=True, session=s, clock=lambda: AT)
        with self.assertRaises(DemoError) as error:
            client.request("POST", "/fapi/v1/order")
        self.assertTrue(error.exception.ambiguous)
        self.assertNotIn("unit-secret", str(error.exception))
        self.assertEqual(s.request.call_count, 1)
        s.request.return_value.status_code = 429
        with self.assertRaises(DemoError):
            client.request("GET", "/fapi/v1/time")
        count = s.request.call_count
        with self.assertRaises(DemoError):
            client.request("GET", "/fapi/v1/time")
        self.assertEqual(s.request.call_count, count)

    def test_cli_default_status_has_no_network_or_state_write(self):
        with tempfile.TemporaryDirectory() as directory, patch("binance_testnet.requests.Session") as session:
            path = Path(directory) / "missing.json"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--state", str(path)]), 0)
            self.assertFalse(path.exists())
            session.assert_not_called()

    def test_cli_prints_only_allowlisted_block_reason(self):
        with patch("testnet_pilot.Pilot.status", side_effect=ValueError("unit-secret")), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main([]), 2)
            self.assertNotIn("unit-secret", output.getvalue())
        with patch("testnet_pilot.Pilot.status", side_effect=ValueError("one_way_mode_required")), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main([]), 2)
            self.assertIn("one_way_mode_required", output.getvalue())

    def test_dedicated_credentials_no_production_keys_and_double_arm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.env"
            path.write_text("GITHUB_TOKEN=unit-secret", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_testnet_credentials(path)
            path.write_text("BINANCE_TESTNET_API_KEY=unit-key\nBINANCE_TESTNET_API_SECRET=unit-secret\nBINANCE_TESTNET_ORDERS_ENABLED=false\n", encoding="utf-8")
            with patch("binance_testnet.requests.Session") as session, redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["--run-testnet", "--credentials", str(path)]), 2)
                self.assertEqual(main(["--run-testnet", "--confirm-testnet-orders", "--credentials", str(path)]), 2)
                session.assert_not_called()
                self.assertNotIn("unit-secret", output.getvalue())

    def test_one_process_leader_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.lock"
            with leader(path):
                with self.assertRaises(ValueError):
                    with leader(path):
                        self.fail("second leader must never start")
            with leader(path):
                pass


if __name__ == "__main__":
    unittest.main()
