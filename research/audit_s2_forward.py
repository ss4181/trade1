"""Read-only S2 forward-input audit. No .env, bot import, network or returns.

Counts are descriptive, NOT a new acceptance gate or a strategy confidence.
Missing observations stay unknown; retrospective fields are never substituted.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

HOUR = 3_600_000
MAX_AGE = 15 * 60_000
# Frozen S2-DERIV-v2 core30, NOT today's dynamic/extended universe.
CORE30 = frozenset((
    "BTCUSDT,ETHUSDT,BNBUSDT,SOLUSDT,XRPUSDT,DOGEUSDT,ADAUSDT,TRXUSDT,"
    "LINKUSDT,AVAXUSDT,LTCUSDT,DOTUSDT,BCHUSDT,UNIUSDT,ATOMUSDT,NEARUSDT,"
    "APTUSDT,ARBUSDT,OPUSDT,FILUSDT,SUIUSDT,INJUSDT,SEIUSDT,TIAUSDT,"
    "AAVEUSDT,ETCUSDT,XLMUSDT,SANDUSDT,GALAUSDT,PEPEUSDT"
).split(","))


def number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def time_ms(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000) if dt.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


def feature(row, name, time_name, cutoff):
    value, stamp = number(row.get(name)), row.get(time_name)
    if (value is None or value <= 0 or type(stamp) is not int
            or not 0 < cutoff - stamp <= MAX_AGE):
        return None
    return value


def inspect_event(row, now_ms):
    symbol, event = row.get("symbol"), row.get("event_time_ms")
    if not isinstance(symbol, str) or symbol not in CORE30 or row.get("universe") != "core30":
        return None, "outside_frozen_universe"
    if (row.get("schema_version") != "s2-derivatives-shadow-v1"
            or row.get("config_version") != "S2-DERIV-v2-forward-shadow"
            or row.get("performance_market") != "um_perp"
            or row.get("direction") != "LONG"):
        return None, "wrong_schema_config_or_market"
    contract = "1000PEPEUSDT" if symbol == "PEPEUSDT" else symbol
    if row.get("contract") != contract:
        return None, "wrong_contract"
    recorded = time_ms(row.get("recorded_at"))
    if (type(event) is not int or not 0 < event <= now_ms
            or recorded is None or not event <= recorded <= now_ms):
        return None, "invalid_or_future_time"
    event_id = f"S2-DERIV|{symbol}|{event}"
    if row.get("event_id") != event_id:
        return None, "wrong_event_id"
    rate, previous = number(row.get("funding_rate")), number(row.get("funding_previous"))
    if rate is None or previous is None or max(rate, previous) > -.0003:
        return None, "missing_or_ineligible_funding"
    entry = (event // HOUR + 1) * HOUR
    oi = feature(row, "oi", "oi_at", event)
    lag = feature(row, "oi_lag8h", "oi_lag8h_at", event - 8 * HOUR)
    top = feature(row, "top_position_ls_ratio", "top_position_ls_at", event)
    global_ls = feature(row, "global_ls_ratio", "global_ls_at", event)
    global_lag = feature(row, "global_ls_lag8h", "global_ls_lag8h_at", event - 8 * HOUR)
    oi_candidate = (oi > lag and top < 1) if None not in (oi, lag, top) else None
    divergence = (rate < previous and global_ls > global_lag
                  if None not in (global_ls, global_lag) else None)
    return {
        "event_id": event_id, "symbol": symbol, "contract": contract,
        "event_time_utc": iso(event), "recorded_at_utc": iso(recorded),
        "entry_time_utc": iso(entry), "available_before_entry": recorded < entry,
        "horizon_elapsed": now_ms >= entry + 72 * HOUR,
        "top_position_complete": top is not None,
        "OI_SHORT_BUILD": oi_candidate, "FUNDING_LS_DIVERGENCE": divergence,
        # Millisecond settlement jitter allows equal-hour metric rows under the
        # legacy rule. Flag this; do not silently alter the frozen cutoff.
        "subsecond_metric_gap": any(
            type(row.get(k)) is int and 0 < event - row[k] < 1000
            for k in ("oi_at", "global_ls_at", "top_position_ls_at")),
    }, None


def audit(root, now=None):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError("archive_directory_missing")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone_required")
    now_ms = int(now.timestamp() * 1000)
    manifest_path = root / "backup_manifest.json"
    manifest_raw = manifest_path.read_bytes() if manifest_path.is_file() else None
    try:
        manifest = json.loads(manifest_raw) if manifest_raw else {}
        if (not isinstance(manifest, dict) or manifest.get("schema_version") != "trade1-backup-v1"
                or not isinstance(manifest.get("files", {}), dict)):
            manifest = {}
    except (ValueError, TypeError):
        manifest = {}
    sources, rejected, groups = [], Counter(), defaultdict(list)
    paths = sorted(root.glob("shadow_events_*.jsonl"))
    for path in paths:
        if path.is_symlink() or not path.is_file():
            rejected["unsafe_source"] += 1
            continue
        digest, size = hashlib.sha256(), 0
        with path.open("rb") as stream:
            for line in stream:
                digest.update(line)
                size += len(line)
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    rejected["malformed_json"] += 1
                    continue
                if not isinstance(row, dict):
                    rejected["non_object"] += 1
                    continue
                if row.get("kind") != "S2_DERIV_SHADOW":
                    continue
                event, reason = inspect_event(row, now_ms)
                if reason:
                    rejected[reason] += 1
                else:
                    # Only whitelisted derived fields can enter output.
                    groups[event["event_id"]].append(event)
        expected = manifest.get("files", {}).get(path.name, {})
        if not isinstance(expected, dict):
            expected = {}
        sources.append({"name": path.name, "bytes": size, "sha256": digest.hexdigest(),
                        "manifest_match": (expected.get("sha256") == digest.hexdigest()
                                           and expected.get("bytes") == size) if expected else None})
    events, duplicates = [], 0
    for event_id in sorted(groups):
        group = groups[event_id]
        if any(row != group[0] for row in group[1:]):
            rejected["conflicting_duplicate"] += len(group)
            continue
        duplicates += len(group) - 1
        events.append(group[0])
    stable = [p.name for p in paths] == [p.name for p in sorted(root.glob("shadow_events_*.jsonl"))]
    for source in sources:
        if hashlib.sha256((root / source["name"]).read_bytes()).hexdigest() != source["sha256"]:
            stable = False
    current_manifest = manifest_path.read_bytes() if manifest_path.is_file() else None
    stable = stable and current_manifest == manifest_raw
    manifest_time = time_ms(manifest.get("created_at_utc"))
    age = (now_ms - manifest_time) / HOUR if manifest_time else None
    source_ok = bool(sources) and stable and all(s["manifest_match"] is True for s in sources)
    source_ok = source_ok and age is not None and 0 <= age <= 36
    candidates = {}
    for name in ("OI_SHORT_BUILD", "FUNDING_LS_DIVERGENCE"):
        eligible = [r for r in events if r["available_before_entry"]]
        complete = [r for r in eligible if r[name] is not None]
        chosen = [r for r in complete if r[name] is True]
        counts = Counter(r["symbol"] for r in chosen)
        candidates[name] = {
            "complete": len(complete), "unknown": len(eligible) - len(complete),
            "matched": len(chosen), "nonmatching": len(complete) - len(chosen),
            "matched_days": len({r["event_time_utc"][:10] for r in chosen}),
            "matched_symbols": len(counts),
            "top5_share_pct": 100 * sum(v for _, v in counts.most_common(5)) / len(chosen) if chosen else None,
        }
    return {
        "schema_version": "s2-forward-input-audit-v1", "generated_at_utc": now.isoformat(),
        "classification": "descriptive_input_audit_not_oos_not_success_probability",
        "source_stable_during_read": stable, "source_manifest_verified": source_ok,
        "verification_scope": "shadow_event_files_only_not_full_backup",
        "backup_age_hours": round(age, 2) if age is not None else None,
        "sources": sources, "events": events, "unique_events": len(events),
        "duplicates_removed": duplicates, "rejected": dict(sorted(rejected.items())),
        "symbols": len({r["symbol"] for r in events}),
        "first_event_utc": min((r["event_time_utc"] for r in events), default=None),
        "last_event_utc": max((r["event_time_utc"] for r in events), default=None),
        "late_observations": sum(not r["available_before_entry"] for r in events),
        "subsecond_metric_gap_events": sum(r["subsecond_metric_gap"] for r in events),
        "top_position_complete": sum(r["top_position_complete"] for r in events),
        "candidates": candidates, "returns_computed": False, "historical_test_opened": False,
        "live_integration_allowed": False,
        "decision": "Continue frozen collection; verify backup and API access. No threshold selection.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Optional separate private report; never in the source archive")
    args = parser.parse_args()
    try:
        if args.output and (args.output.resolve().is_relative_to(args.dir.resolve())
                            or args.output.exists()):
            raise ValueError("output_must_be_new_and_outside_archive")
        result = audit(args.dir)
        payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(payload)
        print(payload)
        return 0 if result["source_stable_during_read"] else 2
    except (OSError, ValueError, TypeError):
        print('{"error":"s2_forward_input_audit_failed"}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
