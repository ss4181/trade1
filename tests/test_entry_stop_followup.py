"""Offline, synthetic-data guards for the secondary discovery report."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from research import review_forward_oi_entry_stop as review
from research import review_live_execution_snapshot as live


class EntryStopFollowupTests(unittest.TestCase):
    def test_ambiguous_stop_first_and_adverse_gap(self):
        ambiguous = [(100., 104., 98., 100.)]
        result = review.simulate(ambiguous, ("NOW", 3., 1.5))
        self.assertEqual(result["status"], "AMBIGUOUS_STOP")
        self.assertAlmostEqual(result["gross_pct"], -1.5)
        gap = review.simulate([(100., 101., 99.9, 100.), (97., 104., 96., 99.)],
                              ("NOW", 3., 1.5))
        self.assertEqual(gap["status"], "STOP_GAP")
        self.assertAlmostEqual(gap["gross_pct"], -3.)

    def test_confirmation_uses_closed_window_not_future_rally(self):
        bars = [(100., 101., 99., 99.5), (99.5, 120., 99.4, 119.)]
        r = review.simulate(bars, ("CONFIRM5", 3., 1.5))
        self.assertEqual(r["status"], "NO_ENTRY")
        self.assertFalse(r["entered"])
        wait = review.simulate(bars, ("WAIT5", 3., 1.5))
        self.assertEqual(wait["status"], "TP")
        self.assertEqual(wait["entry_offset"], 1)

    def test_wait_does_not_trade_earlier_target_or_extend_deadline(self):
        bars = [(100., 110., 99.9, 101.), (101., 101.2, 100.9, 101.1)]
        r = review.simulate(bars, ("WAIT5", 3., 1.5))
        self.assertEqual(r["status"], "TIMEOUT")
        self.assertEqual(r["entry_price"], 101.)
        self.assertEqual(r["legs"][-1]["index"], 1)
        self.assertTrue(r["waiting_tp_touch"])

    def test_exact_confirmation_entry_and_no_negative_index(self):
        bars = [(100., 101., 99.9, 100.5)]*3+[(100.7, 101., 100.6, 100.8)]
        for style, index in (("NOW", 0), ("WAIT5", 1), ("WAIT15", 3),
                             ("CONFIRM5", 1), ("CONFIRM15", 3)):
            self.assertEqual(review.simulate(bars, (style, 3., 1.5))["entry_offset"], index)
        with self.assertRaisesRegex(ValueError, "short_window"):
            review.simulate(bars[:3], ("WAIT15", 3., 1.5))
        with self.assertRaisesRegex(ValueError, "invalid_ohlc"):
            review.simulate([(100., 90., 99., 100.)], ("NOW", 3., 1.5))

    def test_purge_shared_horizon(self):
        split = {"a_end_ms":10*review.DAY, "b_end_ms":20*review.DAY}
        self.assertEqual(review.partition(split["a_end_ms"]-review.HORIZON, split), "A")
        self.assertEqual(review.partition(split["a_end_ms"]-review.HORIZON+1, split), "PURGED")
        self.assertEqual(review.partition(split["a_end_ms"], split), "B")
        self.assertEqual(review.partition(split["b_end_ms"]-1, split), "PURGED")
        self.assertEqual(review.partition(split["b_end_ms"], split), "C")

    def test_unknown_not_zero_no_entry_has_no_cost(self):
        r = dict(available=True, entered=False, status="NO_ENTRY", gross_pct=0., t0=0,
                 symbol="EXAMPLEUSDT", baseline_net40=-1.9)
        report = review.summarize([r, dict(available=False, status="UNKNOWN"),
                                  dict(available=False, status="PENDING")], 1.5)
        self.assertEqual(report["n_total"], 3)
        self.assertEqual(report["n_available"], 1)
        self.assertEqual(report["n_unknown"], 1)
        self.assertEqual(report["n_pending"], 1)
        self.assertEqual(report["net40_per_opportunity"]["mean"], 0.)
        self.assertIsNone(report["net40_per_entry"]["mean"])

    def test_selection_cannot_use_positive_C_to_rescue_negative_B(self):
        def stage(mean):
            return dict(n_entered=40, n_entry_days=20, net40_per_opportunity={"mean":mean},
                        paired_net40_vs_baseline={"mean":.1}, mean_net40_R=mean/2)
        data = {"bad":dict(A=stage(.3), B=stage(-.1), C=stage(100.))}
        self.assertEqual(review.select(data)["status"], "NO_CANDIDATE")
        data["good"] = dict(A=stage(.2), B=stage(.1), C=stage(-100.))
        self.assertEqual(review.select(data)["selected"], "good")

    def test_grid_bounded_and_diagnostics_deterministic(self):
        self.assertEqual(len(review.GRID), 40)
        rows = [dict(available=True, entered=True, gross_pct=1., t0=i*review.DAY,
                     symbol="EXAMPLEUSDT") for i in range(5)]
        self.assertEqual(review.diagnostics(rows), review.diagnostics(rows))

    def test_live_snapshot_hashes_and_no_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, dst = root/"source", root/"snapshot"
            src.mkdir()
            manifest = dict(created_at_utc="2026-11-06T00:00:00+00:00", files={})
            for name in live.FILES:
                raw = b'{"events":{}}'
                (src/name).write_bytes(raw)
                manifest["files"][name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            (src/"backup_manifest.json").write_text(json.dumps(manifest))
            (src/".env").write_text("TOKEN=private-test-marker")
            a = live.freeze(src, dst)
            self.assertEqual(a, live.freeze(src, dst))
            self.assertFalse((dst/".env").exists())
            self.assertNotIn("private-test-marker", json.dumps(a))
            (src/live.FILES[0]).write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, "manifest_mismatch"):
                live.freeze(src, dst)


if __name__ == "__main__":
    unittest.main()
