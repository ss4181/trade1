"""Profit is all closed-rule outcomes, not only eventual winning touches."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from research.audit_g1_profit_definition import horizon_plan, summary, load_features
from research.audit_g1_entries import bracket


class ProfitDefinitionTests(unittest.TestCase):
    def test_drawdown_then_target_is_hit_but_stop_first_loses(self):
        bars = [(100., 101., 95., 96.), (96., 103., 96., 102.)]
        p = horizon_plan(bars, 100., 2, 0)
        s = bracket(bars, 100., 2, 2)
        self.assertTrue(p["target_hit"])
        self.assertAlmostEqual(p["net20"], 1.8)
        self.assertAlmostEqual(p["touch"]["mae_excluding_hit_bar_pct"], -5.)
        self.assertEqual(s["status"], "SL")
        self.assertAlmostEqual(s["gross_pct"], -2.)

    def test_nine_hits_do_not_cancel_one_large_loss(self):
        good = [(100., 102.5, 100., 102.)]
        bad = [(100., 101., 70., 75.)]
        rows = []
        for bars in [good]*9+[bad]:
            rows.append({"minute_open":{"2":{
                "no_price_stop":horizon_plan(bars,100.,2,0), "stop2":bracket(bars,100.,2,2)}}})
        s = summary(rows,"minute_open",2)
        self.assertEqual(s["hit_pct"],90.)
        self.assertAlmostEqual(s["no_price_stop"]["gross"]["mean"], -.7)
        self.assertAlmostEqual(s["no_price_stop"]["net12"]["mean"], -.82)
        self.assertEqual(s["no_price_stop"]["big_loss_n"],1)

    def test_positive_timeout_is_not_false_target_hit(self):
        p = horizon_plan([(100.,101.9,99.,101.)],100.,2,0)
        self.assertFalse(p["target_hit"])
        self.assertEqual(p["status"],"TIMEOUT")
        self.assertAlmostEqual(p["gross_pct"],1.)

    def test_ask_and_actual_reference_are_not_interchangeable(self):
        bars = [(102.,103.,101.,102.)]
        self.assertTrue(horizon_plan(bars,100.,2,0)["target_hit"])
        self.assertFalse(horizon_plan(bars,102.,2,0)["target_hit"])

    def test_same_candle_adverse_extreme_is_only_an_order_bound(self):
        p = horizon_plan([(100.,103.,94.,101.)],100.,2,0)
        self.assertEqual(p["touch"]["mae_excluding_hit_bar_pct"],0.)
        self.assertAlmostEqual(p["touch"]["mae_including_hit_bar_pct"],-6.)
        self.assertEqual(bracket([(100.,103.,94.,101.)],100.,2,2)["status"],"AMBIGUOUS_SL")

    def test_missing_and_invalid_are_not_losses(self):
        for bars in ([], [(100.,90.,99.,100.)], [(100.,float('inf'),99.,100.)]):
            with self.assertRaises(ValueError):
                horizon_plan(bars,100.,2,0)
        s = summary([],"minute_open",2)
        self.assertIsNone(s["hit_pct"])
        self.assertIsNone(s["no_price_stop"]["net40"]["mean"])

    def test_future_features_and_conflicts_are_unknown_no_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"signals.log"
            t = "2026-10-15T12:00:10+00:00"
            r = dict(event_id="a",strategy="G1",delivery_confirmed=True,delivered_at=t,
                     detected_at="2026-10-15T12:00:05+00:00",volume_ratio=5.,
                     entry_quote={"spread_bps":3.,"secret":"private-marker"},TOKEN="private-marker")
            rows = [r, {**r,"event_id":"b","detected_at":"2026-10-15T12:00:11+00:00"},
                    {**r,"event_id":"c"},{**r,"event_id":"c","volume_ratio":6.}]
            raw = ("\n".join(json.dumps(x) for x in rows)+"\n").encode()
            path.write_bytes(raw)
            manifest = {"files":{"signals.log":{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}}}
            (path.parent/"backup_manifest.json").write_text(json.dumps(manifest))
            events = [dict(event_id=x,started_at=t) for x in "abc"]
            features,evidence = load_features(path,events)
            self.assertEqual(features['a']['volume_ratio'],5.)
            self.assertEqual(features['b'],{})
            self.assertEqual(features['c'],{})
            self.assertNotIn('private-marker',json.dumps((features,evidence)))
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError,'manifest_mismatch'):
                load_features(path,events)


if __name__ == '__main__':
    unittest.main()
