"""S3 bear-regime forward test (s3-bear-forward-v1): gate, refusals, decisions. Offline."""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
import eval_s3_bear_forward as s3  # noqa: E402

H, DAY = s3.HOUR, s3.DAY


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def rec(bar_ms, symbol="AAAUSDT", regime="BEAR", **kw):
    base = {"strategy": "S3", "symbol": symbol, "bar_time": iso(bar_ms),
            "market_regime": regime, "config_version": s3.CONFIG_VERSION,
            "performance_market": "spot"}
    return {**base, **kw}


def ev(day, symbol="DOWNUSDT", arm="BEAR", hour=10):
    ref = s3.START_MS + day * DAY + hour * H
    return {"symbol": symbol, "bar_ms": ref - H, "ref_ms": ref,
            "label": "BEAR" if arm == "BEAR" else "BULL", "arm": arm}


def day_iso(day):
    return (datetime.fromtimestamp(s3.START_MS / 1000, timezone.utc).date()
            + timedelta(days=day)).isoformat()


RETURNS = {"DOWNUSDT": -1.0, "UPUSDT": 1.0, "FLATUSDT": 0.0}


def fake_fetch(symbol, start_ms, limit):
    if symbol == "BADUSDT":
        raise ValueError("missing_required_candle")
    rows = []
    for i in range(limit):
        close = 100 * (1 + RETURNS[symbol] / 100) if i == s3.HORIZON_HOURS else 100.0
        rows.append([start_ms + i * H, "100", "101", "99", str(close), "0", start_ms + (i + 1) * H - 1])
    return rows


INFO = {"window_start": iso(s3.START_MS), "window_end": iso(s3.END_MS),
        "window_end_ms": s3.END_MS, "window_end_reason": "deadline",
        "records_in_window": 0, "excluded": {}}
AFTER_ALL = s3.END_MS + s3.MATURITY_MS


class RecordTests(unittest.TestCase):
    def test_first_record_wins_and_prefix_lines(self):
        bar = s3.START_MS
        lines = ["junk", "2026-12-05 INFO " + json.dumps(rec(bar)),
                 "2026-12-05 INFO " + json.dumps(rec(bar, regime="BULL")),
                 json.dumps(rec(bar, strategy="G1")), "{broken"]
        records = s3.read_records(lines)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["market_regime"], "BEAR")

    def test_window_regime_market_and_symbol_rules(self):
        start = s3.START_MS
        records = [rec(start - 2 * H, symbol="OLD"),            # ref before window
                   rec(start - H, symbol="FIRST"),                # ref == window start
                   rec(start + H, symbol="UNK", regime="UNKNOWN"),
                   rec(start + 2 * H, symbol="NOREG", market_regime=None),
                   rec(start + 3 * H, symbol="PERP", performance_market="um_perp"),
                   rec(start + 4 * H, symbol="RAW", performance_symbol="altusdt", regime="TRANSITION"),
                   rec(s3.END_MS - H, symbol="LATE"),             # ref == end, excluded
                   {"strategy": "S3", "symbol": "BADT", "bar_time": "2026-12-10T10:30:00+00:00"}]
        events, info = s3.forward_events(records)
        self.assertEqual([e["symbol"] for e in events], ["FIRST", "ALTUSDT"])
        self.assertEqual([e["arm"] for e in events], ["BEAR", "NON_BEAR"])
        self.assertEqual(events[0]["ref_ms"], start)
        self.assertEqual(info["excluded"], {"unknown_regime": 2, "non_spot": 1, "unparseable_time": 1})
        self.assertEqual(info["window_end_reason"], "deadline")

    def test_config_change_ends_window(self):
        start = s3.START_MS
        records = [rec(start + 10 * H, symbol="LATER"), rec(start, symbol="EARLY"),
                   rec(start + 5 * H, symbol="NEWCFG", config_version="2027-01-01-v3")]
        events, info = s3.forward_events(records)
        self.assertEqual([e["symbol"] for e in events], ["EARLY"])
        self.assertEqual(info["window_end_reason"], "config_change")
        self.assertEqual(info["window_end_ms"], start + 6 * H)
        self.assertEqual(info["excluded"], {"after_config_change": 2})


class GateTests(unittest.TestCase):
    def test_weeks_bind(self):
        cut = s3.gate_cut([ev(d) for d in range(70)])
        # Dec 4 2026 is ISO 2026-W49; the 8th ISO week (2027-W03) starts on 18 Jan.
        self.assertEqual(cut["cut_day"], "2027-01-18")
        self.assertEqual(len(cut["cohort"]), 46)

    def test_days_bind(self):
        events = [ev(d, hour=h) for d in range(0, 84, 3) for h in (1, 2)]
        cut = s3.gate_cut(events)
        self.assertEqual(cut["cut_day"], day_iso(81))
        self.assertEqual(len(cut["cohort"]), 56)

    def test_events_bind_and_later_data_never_changes_cohort(self):
        events = [ev(d) for d in range(0, 84, 3)] + [ev(84, hour=h) for h in (1, 2)]
        cut = s3.gate_cut(events)
        self.assertEqual(cut["cut_day"], day_iso(84))
        self.assertEqual(len(cut["cohort"]), 30)
        later = s3.gate_cut(events + [ev(d) for d in range(85, 120)])
        self.assertEqual(later["cut_day"], cut["cut_day"])
        self.assertEqual(later["cohort"], cut["cohort"])

    def test_not_met(self):
        self.assertIsNone(s3.gate_cut([ev(d) for d in range(27)]))
        self.assertIsNone(s3.gate_cut([]))

    def test_counts_report_hides_outcomes(self):
        events = [ev(d) for d in range(70)]
        last = s3.gate_cut(events)["cohort"][-1]["ref_ms"]
        early = s3.counts_report(events, INFO, last + H)
        self.assertTrue(early["arms"]["BEAR"]["gate_met"])
        self.assertFalse(early["evaluate_allowed"])
        ready = s3.counts_report(events, INFO, last + s3.MATURITY_MS)
        self.assertTrue(ready["evaluate_allowed"])
        text = json.dumps(ready)
        for word in ("mean_pct", "median_pct", "win_pct", "net_pct", "gross_pct"):
            self.assertNotIn(word, text)
        self.assertIn("kapı GEÇTİ", s3.render_text(ready))


class EvaluateTests(unittest.TestCase):
    def test_refuses_before_gate_and_before_maturity(self):
        with self.assertRaisesRegex(s3.NotReady, "gate_not_met"):
            s3.evaluate([ev(d) for d in range(20)], INFO, s3.START_MS + 60 * DAY, fake_fetch)
        events = [ev(d) for d in range(70)]
        last = s3.gate_cut(events)["cohort"][-1]["ref_ms"]
        with self.assertRaisesRegex(s3.NotReady, "cohort_not_matured"):
            s3.evaluate(events, INFO, last + s3.MATURITY_MS - 1, fake_fetch)

    def test_supported_and_refuted(self):
        events = [ev(d) for d in range(70)]
        last = s3.gate_cut(events)["cohort"][-1]["ref_ms"]
        report = s3.evaluate(events, INFO, last + s3.MATURITY_MS, fake_fetch)
        self.assertEqual(report["decision"], "SUPPORTED")
        stats = report["primary"]["stats"]
        self.assertEqual(report["primary"]["cohort_n"], 46)
        self.assertAlmostEqual(stats["mean_pct"], -1.12)
        self.assertAlmostEqual(stats["mean_ci95"][1], -1.12)
        up = [ev(d, symbol="UPUSDT") for d in range(70)]
        self.assertEqual(s3.evaluate(up, INFO, AFTER_ALL, fake_fetch)["decision"], "REFUTED")
        self.assertIn("DESTEKLENDİ", s3.render_text(report))

    def test_decision_rules(self):
        base = {"mean_pct": -0.5, "mean_ci95": [-1.0, -0.1], "mean_without_worst3_pct": -0.2}
        self.assertEqual(s3.decide(base), "SUPPORTED")
        self.assertEqual(s3.decide({**base, "mean_without_worst3_pct": 0.2}), "INCONCLUSIVE")
        self.assertEqual(s3.decide({**base, "mean_ci95": [-1.0, 0.3]}), "INCONCLUSIVE")
        self.assertEqual(s3.decide({"mean_pct": 0.5, "mean_ci95": [0.1, 0.9],
                                    "mean_without_worst3_pct": 0.3}), "REFUTED")

    def test_data_quality_limit(self):
        base = [ev(d) for d in range(70)]
        cut = s3.gate_cut(base)["cohort"]           # 46 events
        def with_bad(k):
            bad = {id(e) for e in cut[:k]}
            return [dict(e, symbol="BADUSDT") if id(e) in bad else e for e in base]
        ok = s3.evaluate(with_bad(4), INFO, AFTER_ALL, fake_fetch)   # 4/46 = 8.7%
        self.assertEqual(ok["decision"], "SUPPORTED")
        self.assertEqual(ok["primary"]["unmeasured"], 4)
        bad = s3.evaluate(with_bad(5), INFO, AFTER_ALL, fake_fetch)  # 5/46 = 10.9%
        self.assertEqual(bad["decision"], "DATA_QUALITY_INSUFFICIENT")
        self.assertEqual(bad["primary"]["failures"], {"missing_required_candle": 5})

    def test_deadline_without_gate_is_insufficient(self):
        report = s3.evaluate([ev(d) for d in range(10)], INFO, AFTER_ALL, fake_fetch)
        self.assertEqual(report["decision"], "INSUFFICIENT_DATA")
        self.assertIsNone(report["primary"]["stats"]["mean_ci95"])
        self.assertIsNone(s3.evaluate([], INFO, AFTER_ALL, fake_fetch)["primary"]["stats"])

    def test_secondary_difference_only_when_both_gated(self):
        bear = [ev(d) for d in range(70)]
        other = [ev(d, symbol="UPUSDT", arm="NON_BEAR", hour=12) for d in range(70)]
        report = s3.evaluate(bear + other, INFO, AFTER_ALL, fake_fetch)
        sec = report["secondary"]
        self.assertTrue(sec["gate_met"])
        self.assertAlmostEqual(sec["bear_minus_non_bear_pct"], -2.0)
        self.assertAlmostEqual(sec["difference_ci95"][0], -2.0)
        short = s3.evaluate(bear + other[:10], INFO, AFTER_ALL, fake_fetch)["secondary"]
        self.assertFalse(short["gate_met"])
        self.assertNotIn("stats", short)

    def test_label_agreement_sensitivity(self):
        first = s3.START_MS - 400 * DAY
        btc = [[first + i * DAY, "0", "0", "0", str(100000 * 0.997 ** i), "0",
                first + (i + 1) * DAY - 1] for i in range(560)]
        events = [ev(d) for d in range(70)]
        report = s3.evaluate(events, INFO, AFTER_ALL, fake_fetch, btc)
        agree = report["label_agreement"]
        self.assertEqual((agree["agree"], agree["total"]), (46, 46))
        self.assertEqual(agree["primary_recomputed_bear"]["n"], 46)


class BootstrapTests(unittest.TestCase):
    def test_reproducible_and_matches_regime_review(self):
        import numpy as np
        import pandas as pd
        from market_regime_review import block_interval
        rng = np.random.default_rng(7)
        refs = [s3.START_MS + int(d) * DAY + 3 * H for d in rng.integers(0, 80, size=60)]
        values = rng.normal(-0.3, 2.0, size=60).tolist()
        first = s3.block_ci(refs, values, s3.SEEDS["BEAR"])
        self.assertEqual(first, s3.block_ci(refs, values, s3.SEEDS["BEAR"]))
        expected = block_interval(pd.DataFrame({"time_ms": refs}), values)
        self.assertIsNotNone(expected)
        for a, b in zip(first, expected):
            self.assertAlmostEqual(a, b, places=12)


class CliTests(unittest.TestCase):
    def test_counts_mode_needs_no_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signals.log"
            path.write_text("\n".join(json.dumps(rec(s3.START_MS + d * DAY)) for d in range(3)),
                            encoding="utf-8")
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["x", "--signals", str(path), "--format", "json"]), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(s3.main(), 0)
            report = json.loads(out.getvalue())
            self.assertEqual(report["mode"], "counts")
            self.assertEqual(report["arms"]["BEAR"]["n"], 3)
            self.assertFalse(report["evaluate_allowed"])

    def test_evaluate_refuses_before_any_network_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "signals.log"
            path.write_text(json.dumps(rec(s3.START_MS)), encoding="utf-8")
            err = io.StringIO()
            with mock.patch.object(sys, "argv", ["x", "--signals", str(path), "--evaluate"]), \
                    mock.patch.object(s3, "_get_json", side_effect=AssertionError("network")), \
                    contextlib.redirect_stderr(err):
                self.assertEqual(s3.main(), 2)
            self.assertIn("gate_not_met_before_deadline", err.getvalue())


if __name__ == "__main__":
    unittest.main()
