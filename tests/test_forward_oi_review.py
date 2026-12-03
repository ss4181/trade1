"""Offline safeguards for the discovery-only review wrapper."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from research.run_forward_oi_review import diagnostics, freeze_inputs


class ForwardOIReviewTests(unittest.TestCase):
    def fixture(self, folder):
        source = Path(folder) / "source"
        source.mkdir()
        raw = b'{"sym":"AAAUSDT","t":"2026-11-01T00:00:00+00:00"}\n'
        name = "market_archive_2026-11.jsonl"
        (source / name).write_bytes(raw)
        manifest = {"created_at_utc":"2026-11-06T00:00:00+00:00", "files":{
            name:{"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}}}
        (source / "backup_manifest.json").write_text(json.dumps(manifest))
        (source / ".env").write_text("SECRET=do-not-copy")
        return source, Path(folder) / "snapshot", raw

    def test_freeze_is_verified_idempotent_and_excludes_secrets(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest, raw = self.fixture(folder)
            report = freeze_inputs(source, dest)
            self.assertEqual(report, freeze_inputs(source, dest))
            self.assertEqual((dest / "market_archive_2026-11.jsonl").read_bytes(), raw)
            self.assertFalse((dest / ".env").exists())
            self.assertNotIn("do-not-copy", json.dumps(report))

    def test_manifest_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            source, dest, _ = self.fixture(folder)
            (source / "market_archive_2026-11.jsonl").write_bytes(b'{}\n')
            with self.assertRaisesRegex(ValueError, "source_manifest_mismatch"):
                freeze_inputs(source, dest)

    def test_refuses_destination_inside_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source, _, _ = self.fixture(folder)
            with self.assertRaisesRegex(ValueError, "outside_source"):
                freeze_inputs(source, source / "new")

    def test_missing_is_not_zero_and_stress_does_not_change_samples(self):
        rows = [{"available":False},
                {"available":True,"symbol":"A","entry_time_ms":0,"net_return_pct":2.,"mfe_pct":3.},
                {"available":True,"symbol":"B","entry_time_ms":0,"net_return_pct":2.,"mfe_pct":3.},
                {"available":True,"symbol":"A","entry_time_ms":86400000,"net_return_pct":-1.,"mfe_pct":.5}]
        a = diagnostics(rows)
        self.assertEqual(a, diagnostics(rows))
        self.assertEqual(a["n"], 3)
        self.assertEqual(a["days"], 2)
        self.assertAlmostEqual(a["event_weighted_mean_net_pct"], 1.)
        self.assertAlmostEqual(a["equal_day_mean_net_pct"], .5)
        self.assertAlmostEqual(a["mean_net_20bp_pct"], .92)
        self.assertAlmostEqual(a["mean_net_30bp_pct"], .82)

    def test_one_day_does_not_claim_confidence_interval(self):
        row = {"available":True,"symbol":"A","entry_time_ms":0,"net_return_pct":2.,"mfe_pct":3.}
        self.assertIsNone(diagnostics([row])["event_weighted_daily_block_ci95"])
        self.assertEqual(diagnostics([{"available":False}]), {"n":0})


if __name__ == "__main__":
    unittest.main()
