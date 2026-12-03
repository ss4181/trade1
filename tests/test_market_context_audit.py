"""Metadata-only research audit must not mutate or leak input records."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.audit_market_context import audit, timestamp


NOW = datetime(2026, 10, 15, tzinfo=timezone.utc)
BASE = {"schema_version": "market-context-v2", "t": "2026-10-14T10:00:00Z",
        "sym": "BTCUSDT", "oi": 100, "perp_px": 60000,
        "funding_rate_snapshot": -.0003, "basis": -.001,
        "global_long_account": .4, "global_short_account": .6}


class MarketAuditTests(unittest.TestCase):
    def run_audit(self, rows, *, manifest=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "market_archive_2026-10.jsonl"
            raw = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            source.write_bytes(raw)
            if manifest:
                (root / "backup_manifest.json").write_text(json.dumps({
                    "schema_version": "trade1-backup-v1", "files": {source.name: {
                        "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}}}), encoding="utf-8")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            report = audit(root, now=NOW)
            self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, before)
            return report

    def test_duplicates_and_conflicts_are_counted_not_deleted(self):
        report = self.run_audit([BASE, BASE, {**BASE, "oi": 101}])
        counts = report["counts"]
        self.assertEqual(counts["rows"], 3)
        self.assertEqual(counts["duplicate_symbol_timestamp"], 2)
        self.assertEqual(counts["same_timestamp_identical_fields"], 1)
        self.assertEqual(counts["same_timestamp_conflicting_fields"], 1)
        self.assertEqual(report["unique_symbol_hours"], 1)
        self.assertEqual(report["median_unique_symbols_per_hour"], 1)

    def test_different_time_same_hour_is_repeat_not_exact_duplicate(self):
        report = self.run_audit([BASE, {**BASE, "t": "2026-10-14T10:03:00Z"}])
        self.assertEqual(report["counts"]["extra_same_symbol_hour"], 1)
        self.assertEqual(report["counts"]["duplicate_symbol_timestamp"], 0)

    def test_unicode_contract_is_not_dropped_from_historical_universe(self):
        report = self.run_audit([BASE, {**BASE, "sym": "币安人生USDT"}])
        self.assertEqual(report["symbols"], 2)
        self.assertEqual(report["counts"]["invalid_symbol"], 0)

    def test_epoch_and_iso_sample_times_respect_next_hour_boundary(self):
        t = timestamp(BASE["t"])
        report = self.run_audit([{**BASE, "oi_at": int((t + 75) * 1000),
                                 "global_ls_at": int((t + 3600) * 1000),
                                 "spot_at": "2026-10-14T09:00:00Z"}])
        self.assertEqual(report["timing"]["oi_at"]["after_row_time"], 1)
        self.assertEqual(report["timing"]["oi_at"]["at_or_after_next_hour"], 0)
        self.assertEqual(report["timing"]["global_ls_at"]["at_or_after_next_hour"], 1)
        self.assertEqual(report["timing"]["spot_at"]["older_than_15m"], 1)
        self.assertEqual(report["timing"]["spot_at"]["older_than_15m_with_present_value"], 0)
        self.assertEqual(report["counts"]["receipt_clock_unavailable"], 1)

    def test_negative_funding_and_basis_and_zero_taker_are_valid(self):
        report = self.run_audit([{**BASE, "taker_buy_vol": 0}])
        for field in ("funding_rate_snapshot", "basis", "taker_buy_vol"):
            self.assertEqual(report["numeric_fields"][field]["valid"], 1)

    def test_missing_invalid_and_true_zero_are_distinct(self):
        report = self.run_audit([{**BASE, "oi": 0, "spot": None, "mark_px": True,
                                 "index_px": float("inf"), "global_long_account": 1.2}])
        for field in ("oi", "mark_px", "index_px", "global_long_account"):
            self.assertEqual(report["numeric_fields"][field]["invalid"], 1)
        self.assertEqual(report["numeric_fields"]["spot"]["missing"], 1)
        json.dumps(report, allow_nan=False)

    def test_bool_naive_future_and_invalid_row_times_are_not_accepted(self):
        for value in (True, "2026-10-14T10:00:00", "invalid", "2027-01-01T00:00:00Z"):
            report = self.run_audit([{**BASE, "t": value}])
            self.assertEqual(report["counts"]["invalid_or_future_row_time"], 1)
            self.assertEqual(report["counts"]["rows"], 0)

    def test_bad_lines_objects_and_schema_are_separate(self):
        report = self.run_audit([[], {**BASE, "schema_version": "unexpected"}])
        self.assertEqual(report["counts"]["non_object"], 1)
        self.assertEqual(report["counts"]["unsupported_schema"], 1)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "market_archive_2026-10.jsonl").write_bytes(b'{broken\n\xff\n')
            self.assertEqual(audit(tmp, now=NOW)["counts"]["malformed_json"], 2)

    def test_manifest_verification_is_source_scoped(self):
        report = self.run_audit([BASE], manifest=True)
        self.assertTrue(report["source_manifest_verified"])
        self.assertEqual(report["scope"], "market_archive_only_not_full_backup")
        self.assertIsNone(self.run_audit([BASE])["sources"][0]["manifest_matches"])

    def test_manifest_hash_mismatch_does_not_repair_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "market_archive_2026-10.jsonl").write_text(json.dumps(BASE) + "\n", encoding="utf-8")
            (root / "backup_manifest.json").write_text(json.dumps({"schema_version": "trade1-backup-v1",
                "files": {"market_archive_2026-10.jsonl": {"bytes": 0, "sha256": "0" * 64}}}), encoding="utf-8")
            self.assertFalse(audit(root, now=NOW)["source_manifest_verified"])

    def test_file_changed_during_read_is_not_verified(self):
        with patch("research.audit_market_context._signature", side_effect=range(3)):
            report = self.run_audit([BASE], manifest=True)
        self.assertFalse(report["source_stable"])
        self.assertFalse(report["source_manifest_verified"])

    def test_empty_directory_is_unknown_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = audit(tmp, now=NOW)
        self.assertFalse(report["source_manifest_verified"])
        self.assertFalse(report["source_stable"])
        self.assertIsNone(report["median_unique_symbols_per_hour"])

    def test_secrets_raw_records_network_and_env_are_never_exposed(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")):
            report = self.run_audit([{**BASE, "token": "SECRET_VALUE", "source": "SECRET_VALUE"}])
        self.assertNotIn("SECRET_VALUE", json.dumps(report))
        self.assertFalse(report["returns_computed"])
        self.assertFalse(report["live_integration"])
        self.assertFalse(report["input_files_modified"])
        self.assertEqual(self.run_audit([BASE]), self.run_audit([BASE]))


if __name__ == "__main__":
    unittest.main()
