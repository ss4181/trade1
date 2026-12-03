"""Forward S2 diagnostics cannot promote, backfill or leak credentials."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timezone

from research import audit_s2_forward as audit

NOW = datetime(2026, 10, 12, 12, tzinfo=timezone.utc)
EVENT = int(NOW.timestamp() * 1000) - 96 * audit.HOUR


def sample():
    return {
        "kind": "S2_DERIV_SHADOW", "schema_version": "s2-derivatives-shadow-v1",
        "config_version": "S2-DERIV-v2-forward-shadow", "symbol": "BTCUSDT",
        "contract": "BTCUSDT", "event_id": f"S2-DERIV|BTCUSDT|{EVENT}",
        "event_time_ms": EVENT, "recorded_at": audit.iso(EVENT + 60_000),
        "universe": "core30", "performance_market": "um_perp", "direction": "LONG",
        "oi": 120, "oi_lag8h": 100, "oi_at": EVENT - 300_000,
        "oi_lag8h_at": EVENT - 8 * audit.HOUR - 300_000,
        "top_position_ls_ratio": .8, "top_position_ls_at": EVENT - 300_000,
        "global_ls_ratio": .9, "global_ls_lag8h": .8,
        "global_ls_at": EVENT - 300_000,
        "global_ls_lag8h_at": EVENT - 8 * audit.HOUR - 300_000,
        "funding_rate": -.0004, "funding_previous": -.0003,
    }


def write_source(root, rows, manifest=True):
    raw = ("\n".join(json.dumps(r) for r in rows) + "\n").encode()
    path = root / "shadow_events_2026-10.jsonl"
    path.write_bytes(raw)
    if manifest:
        (root / "backup_manifest.json").write_text(json.dumps({
            "schema_version": "trade1-backup-v1", "created_at_utc": NOW.isoformat(), "files": {
                path.name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}}}))
    return path


class S2ForwardAuditTests(unittest.TestCase):
    def test_missing_top_is_unknown_not_false_and_raw_flags_not_trusted(self):
        row = sample()
        row.update(top_position_ls_ratio=None, oi_short_build_complete=True,
                   oi_short_build_candidate=True)
        event, reason = audit.inspect_event(row, int(NOW.timestamp() * 1000))
        self.assertIsNone(reason)
        self.assertIsNone(event["OI_SHORT_BUILD"])
        self.assertTrue(event["FUNDING_LS_DIVERGENCE"])

    def test_future_stale_nonpositive_and_nonfinite_metrics_remain_unknown(self):
        for value, stamp in [(1, EVENT), (1, EVENT + 1), (1, EVENT - audit.MAX_AGE - 1),
                             (float("nan"), EVENT - 300_000), (0, EVENT - 300_000),
                             (True, EVENT - 300_000), (-1, EVENT - 300_000)]:
            row = sample()
            row.update(top_position_ls_ratio=value, top_position_ls_at=stamp)
            event, _ = audit.inspect_event(row, int(NOW.timestamp() * 1000))
            self.assertIsNone(event["OI_SHORT_BUILD"])

    def test_duplicates_once_conflicts_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_source(root, [sample(), sample()])
            report = audit.audit(root, NOW)
            self.assertEqual(report["unique_events"], 1)
            self.assertEqual(report["duplicates_removed"], 1)
            conflicting = sample()
            conflicting["top_position_ls_ratio"] = 2
            write_source(root, [sample(), conflicting])
            report = audit.audit(root, NOW)
            self.assertEqual(report["unique_events"], 0)
            self.assertEqual(report["rejected"], {"conflicting_duplicate": 2})

    def test_complete_deterministic_secret_free_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = sample()
            row.update(token="DO_NOT_EXPORT_SECRET", error="DO_NOT_EXPORT_SECRET")
            path = write_source(root, [row])
            (root / ".env").write_text("TOKEN=DO_NOT_EXPORT_SECRET")
            before = {p.name: p.read_bytes() for p in root.iterdir()}
            first = audit.audit(root, NOW)
            self.assertEqual(first, audit.audit(root, NOW))
            self.assertEqual(before, {p.name: p.read_bytes() for p in root.iterdir()})
            self.assertNotIn("DO_NOT_EXPORT_SECRET", json.dumps(first))
            self.assertTrue(first["source_manifest_verified"])
            self.assertFalse(first["historical_test_opened"])
            self.assertFalse(first["live_integration_allowed"])
            self.assertFalse(first["returns_computed"])
            self.assertEqual(first["candidates"]["OI_SHORT_BUILD"]["matched"], 1)

    def test_missing_bad_stale_manifest_never_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_source(root, [sample()], manifest=False)
            self.assertFalse(audit.audit(root, NOW)["source_manifest_verified"])
            manifest = root / "backup_manifest.json"
            manifest.write_text("[]")
            self.assertFalse(audit.audit(root, NOW)["source_manifest_verified"])
            write_source(root, [sample()])
            data = json.loads(manifest.read_text())
            data["created_at_utc"] = audit.iso(EVENT)
            manifest.write_text(json.dumps(data))
            self.assertFalse(audit.audit(root, NOW)["source_manifest_verified"])
            write_source(root, [sample()])
            data = json.loads(manifest.read_text())
            next(iter(data["files"].values()))["sha256"] = "0" * 64
            manifest.write_text(json.dumps(data))
            self.assertFalse(audit.audit(root, NOW)["source_manifest_verified"])

    def test_late_collection_not_counted_as_available_at_entry(self):
        row = sample()
        row["recorded_at"] = audit.iso(EVENT + audit.HOUR)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_source(root, [row])
            result = audit.audit(root, NOW)
        self.assertEqual(result["late_observations"], 1)
        self.assertEqual(result["candidates"]["OI_SHORT_BUILD"]["matched"], 0)

    def test_invalid_inputs_rejected_and_contract_alias_preserved(self):
        for field, value in [("symbol", "TEST"), ("contract", "../secret"),
                             ("universe", "extended59"), ("performance_market", "spot"),
                             ("event_time_ms", True), ("event_id", "OTHER"),
                             ("funding_rate", 0), ("recorded_at", "2026-10-09")]:
            row = sample()
            row[field] = value
            self.assertIsNotNone(audit.inspect_event(row, int(NOW.timestamp() * 1000))[1])
        row = sample()
        row.update(symbol="PEPEUSDT", contract="1000PEPEUSDT",
                   event_id=f"S2-DERIV|PEPEUSDT|{EVENT}")
        self.assertIsNone(audit.inspect_event(row, int(NOW.timestamp() * 1000))[1])

    def test_subsecond_cutoff_flagged_not_silently_rounded(self):
        row = sample()
        row["oi_at"] = EVENT - 9
        event, _ = audit.inspect_event(row, int(NOW.timestamp() * 1000))
        self.assertTrue(event["subsecond_metric_gap"])
        self.assertTrue(event["OI_SHORT_BUILD"])


if __name__ == "__main__":
    unittest.main()
