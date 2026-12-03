"""Read-only market-context audit; no bot import, network, fitting or returns.

Repeats and timing diagnostics do NOT select/reject observations for an
existing study. Legacy batch time is not a proven receipt/availability time.
Only allowlisted aggregate data and source hashes leave this module.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics


NUMERIC_FIELDS = (
    "oi", "perp_px", "spot", "mark_px", "index_px", "basis",
    "global_ls_ratio", "global_long_account", "global_short_account",
    "taker_buy_sell_ratio", "taker_buy_vol", "taker_sell_vol",
    "funding_rate_snapshot",
)
POSITIVE_FIELDS = {"oi", "perp_px", "spot", "mark_px", "index_px", "global_ls_ratio"}
NONNEGATIVE_FIELDS = {"taker_buy_sell_ratio", "taker_buy_vol", "taker_sell_vol"}
ACCOUNT_FIELDS = {"global_long_account", "global_short_account"}
TIME_FIELDS = ("oi_at", "global_ls_at", "taker_at", "premium_at", "spot_at")
TIME_VALUE_FIELDS = dict(zip(TIME_FIELDS, (
    "oi", "global_ls_ratio", "taker_buy_sell_ratio", "funding_rate_snapshot", "spot")))
FINGERPRINT_FIELDS = ("t", "sym", "perp_sym", "schema_version") + NUMERIC_FIELDS + TIME_FIELDS


def timestamp(value):
    """Timezone explicit, finite; bool and naive wall clocks stay unknown."""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)):
            if not math.isfinite(value) or value <= 0:
                return None
            result = float(value) / (1000 if value > 10_000_000_000 else 1)
            datetime.fromtimestamp(result, timezone.utc)  # Check supported range.
            return result
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.timestamp() if parsed.tzinfo else None
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def valid_number(field, value):
    try:
        finite = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite:
        return False
    if field in POSITIVE_FIELDS:
        return value > 0
    if field in NONNEGATIVE_FIELDS:
        return value >= 0
    if field in ACCOUNT_FIELDS:
        return 0 <= value <= 1
    return True  # Negative funding/basis is valid, not missing.


def _signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _distribution(values):
    if not values:
        return {"n": 0, "min_seconds": None, "median_seconds": None,
                "q99_seconds": None, "max_seconds": None}
    ordered = sorted(values)
    return {"n": len(ordered), "min_seconds": round(ordered[0], 3),
            "median_seconds": round(statistics.median(ordered), 3),
            "q99_seconds": round(ordered[math.floor((len(ordered) - 1) * .99)], 3),
            "max_seconds": round(ordered[-1], 3)}


def audit(directory, *, now=None):
    root = Path(directory).resolve()
    if not root.is_dir():
        raise ValueError("archive_directory_missing")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone_required")
    manifest_path = root / "backup_manifest.json"
    manifest_raw = None
    manifest = {}
    try:
        if not manifest_path.is_symlink():
            manifest_raw = manifest_path.read_bytes()
            parsed = json.loads(manifest_raw)
            if (isinstance(parsed, dict) and parsed.get("schema_version") == "trade1-backup-v1"
                    and isinstance(parsed.get("files"), dict)):
                manifest = parsed["files"]
    except (OSError, ValueError, TypeError):
        pass

    counts = Counter()
    fields = {key: Counter(valid=0, missing=0, invalid=0) for key in NUMERIC_FIELDS}
    timing = {key: Counter(known=0, missing=0, invalid=0, after_row_time=0,
                          at_or_after_next_hour=0, older_than_15m=0,
                          older_than_15m_with_present_value=0) for key in TIME_FIELDS}
    lags = {key: [] for key in TIME_FIELDS}
    exact_keys, hour_keys = {}, set()
    symbols, hours, symbols_by_hour = set(), set(), {}
    sources = []
    paths = sorted(root.glob("market_archive_*.jsonl"))
    for path in paths:
        if (not re.fullmatch(r"market_archive_\d{4}-\d{2}\.jsonl", path.name)
                or path.is_symlink() or not path.is_file()):
            counts["unsafe_source"] += 1
            continue
        digest, size = hashlib.sha256(), 0
        with path.open("rb") as stream:
            before = _signature(os.fstat(stream.fileno()))
            for line in stream:
                digest.update(line)
                size += len(line)
                counts["lines"] += 1
                if not line.strip():
                    counts["blank_lines"] += 1
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    counts["malformed_json"] += 1
                    continue
                if not isinstance(row, dict):
                    counts["non_object"] += 1
                    continue
                if row.get("schema_version") not in (None, "market-context-v1", "market-context-v2"):
                    counts["unsupported_schema"] += 1
                    continue
                symbol = row.get("sym")
                stamp = timestamp(row.get("t"))
                # Unicode contract names exist; an ASCII-only guard silently
                # shrinks the historical universe. No symbol text is exported.
                if (not isinstance(symbol, str) or not 2 <= len(symbol) <= 64
                        or not symbol.isalnum() or symbol != symbol.upper()):
                    counts["invalid_symbol"] += 1
                    continue
                if stamp is None or stamp > now.timestamp():
                    counts["invalid_or_future_row_time"] += 1
                    continue
                counts["rows"] += 1
                hour = math.floor(stamp / 3600)
                symbols.add(symbol)
                hours.add(hour)
                symbols_by_hour.setdefault(hour, set()).add(symbol)
                fingerprint = hashlib.sha256(json.dumps(
                    {key: row.get(key) for key in FINGERPRINT_FIELDS},
                    sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                ).encode()).digest()
                exact_key = (symbol, stamp)
                if exact_key in exact_keys:
                    counts["duplicate_symbol_timestamp"] += 1
                    counts["same_timestamp_identical_fields" if exact_keys[exact_key] == fingerprint
                           else "same_timestamp_conflicting_fields"] += 1
                else:
                    exact_keys[exact_key] = fingerprint
                hour_key = (symbol, hour)
                counts["extra_same_symbol_hour"] += int(hour_key in hour_keys)
                hour_keys.add(hour_key)
                for key in NUMERIC_FIELDS:
                    value = row.get(key)
                    state = "missing" if value is None else "valid" if valid_number(key, value) else "invalid"
                    fields[key][state] += 1
                long, short = row.get("global_long_account"), row.get("global_short_account")
                if valid_number("global_long_account", long) and valid_number("global_short_account", short):
                    counts["account_sum_outside_rounding_tolerance"] += int(abs(long + short - 1) > .001)
                # Exchange sample times describe samples, NOT when the bot
                # received them. Do not synthesize a historical receipt clock.
                counts["receipt_clock_unavailable"] += int(timestamp(row.get("received_at_utc")) is None)
                for key in TIME_FIELDS:
                    value = row.get(key)
                    source_time = timestamp(value)
                    if source_time is None:
                        timing[key]["missing" if value is None else "invalid"] += 1
                        continue
                    delta = source_time - stamp
                    lags[key].append(delta)
                    timing[key]["known"] += 1
                    timing[key]["after_row_time"] += int(delta > 0)
                    timing[key]["at_or_after_next_hour"] += int(source_time >= (hour + 1) * 3600)
                    timing[key]["older_than_15m"] += int(delta < -900)
                    timing[key]["older_than_15m_with_present_value"] += int(
                        delta < -900 and valid_number(TIME_VALUE_FIELDS[key], row.get(TIME_VALUE_FIELDS[key])))
            after = _signature(os.fstat(stream.fileno()))
        try:
            stable = before == after == _signature(path.stat())
        except OSError:
            stable = False
        expected = manifest.get(path.name)
        matched = (expected.get("bytes") == size and expected.get("sha256") == digest.hexdigest()
                   if isinstance(expected, dict) else None)
        sources.append({"file": path.name, "bytes": size, "sha256": digest.hexdigest(),
                        "stable": stable, "manifest_matches": matched})
    try:
        manifest_stable = manifest_path.read_bytes() == manifest_raw if manifest_raw is not None else None
    except OSError:
        manifest_stable = False
    warnings = []
    for name in ("same_timestamp_conflicting_fields", "extra_same_symbol_hour", "receipt_clock_unavailable"):
        if counts[name]:
            warnings.append(name)
    if any(item["after_row_time"] for item in timing.values()):
        warnings.append("batch_time_is_not_receipt_time")
    if any(item["older_than_15m"] for item in timing.values()):
        warnings.append("stale_exchange_samples_present")
    if any(item["invalid"] for item in fields.values()):
        warnings.append("invalid_numeric_fields")
    same_sources = [path.name for path in sorted(root.glob("market_archive_*.jsonl"))] == [path.name for path in paths]
    stable = (bool(sources) and same_sources and not counts["unsafe_source"]
              and all(item["stable"] for item in sources))
    return {
        "schema_version": "market-context-quality-v1", "generated_at_utc": now.isoformat(),
        "scope": "market_archive_only_not_full_backup", "research_only": True,
        "returns_computed": False, "live_integration": False, "input_files_modified": False,
        "source_stable": stable, "manifest_stable": manifest_stable,
        "source_manifest_verified": (stable and manifest_stable is True
                                     and all(item["manifest_matches"] is True for item in sources)),
        "counts": {key: counts[key] for key in (
            "lines", "rows", "blank_lines", "malformed_json", "non_object", "unsupported_schema",
            "invalid_symbol", "invalid_or_future_row_time", "unsafe_source", "duplicate_symbol_timestamp",
            "same_timestamp_identical_fields", "same_timestamp_conflicting_fields", "extra_same_symbol_hour",
            "receipt_clock_unavailable", "account_sum_outside_rounding_tolerance")},
        "symbols": len(symbols), "unique_hours": len(hours),
        "unique_symbol_hours": len(hour_keys),
        "median_unique_symbols_per_hour": statistics.median(map(len, symbols_by_hour.values())) if hours else None,
        "numeric_fields": {key: dict(value) for key, value in fields.items()},
        "timing": {key: {**dict(value), "source_minus_row_time": _distribution(lags[key])}
                   for key, value in timing.items()},
        "diagnostic_staleness_seconds": 900, "warnings": warnings, "sources": sources,
        "interpretation": ("Counts only; no observation filtering or parameter changes. "
                           "Sample timestamps do not prove receipt before an entry. "
                           "Repeated rows are not independent trials; missing stays unknown."),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, default=Path("."))
    args = parser.parse_args(argv)
    try:
        result = audit(args.dir)
    except (OSError, ValueError):
        print(json.dumps({"error": "market_context_audit_unavailable"}))
        return 1
    print(json.dumps(result, ensure_ascii=True, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
