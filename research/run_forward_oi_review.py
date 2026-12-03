"""Reproducible discovery review of frozen P0-P5/Q1 rules; never activates trades.

Reads only allowlisted archives, verifies them against the tablet manifest,
freezes a private copy, and reuses the existing barrier engine unchanged.
The supplemental diagnostics do not select parameters or declare an OOS start.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys
import threading
import time

import numpy as np
import requests

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research import eval_forward_oi_barriers as barriers
from research import explore_forward_oi as explore
from research.audit_market_context import audit as market_audit
from research.audit_s2_forward import audit as s2_audit

VERSION = "forward-oi-discovery-review-v1"
SEED = 20261107
_HTTP = threading.local()


def pooled_download(url: str, retries: int = 4):
    """Same official URL/retry/checksum contract, reusing TLS per worker."""
    if not url.startswith(barriers.VISION_BASE + "/"):
        raise ValueError("unexpected_download_host")
    if not hasattr(_HTTP, "session"):
        _HTTP.session = requests.Session()
    for attempt in range(retries):
        try:
            response = _HTTP.session.get(url, timeout=(15, 45))
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(2 ** attempt)


def dump(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2,
                               allow_nan=False) + "\n", encoding="utf-8")


def freeze_inputs(source: Path, dest: Path) -> dict:
    source = source.resolve()
    dest = dest.resolve()
    if source == dest or dest.is_relative_to(source):
        raise ValueError("snapshot_must_be_outside_source")
    manifest_raw = (source / "backup_manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    files = sorted([*source.glob("market_archive_*.jsonl"),
                    *source.glob("shadow_events_*.jsonl")])
    if not any(p.name.startswith("market_archive_") for p in files):
        raise ValueError("no_market_archives")
    dest.mkdir(parents=True, exist_ok=True)
    evidence = []
    for path in files:
        if path.is_symlink() or path.resolve().parent != source:
            raise ValueError("unsafe_source")
        before = path.stat()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("source_changed_during_freeze")
        expected = manifest.get("files", {}).get(path.name, {})
        if expected.get("sha256") != digest or expected.get("bytes") != len(raw):
            raise ValueError("source_manifest_mismatch:" + path.name)
        target = dest / path.name
        if target.exists():
            if target.read_bytes() != raw:
                raise ValueError("existing_snapshot_differs")
        else:
            with target.open("xb") as handle:
                handle.write(raw)
        evidence.append({"name": path.name, "bytes": len(raw), "sha256": digest})
    if (source / "backup_manifest.json").read_bytes() != manifest_raw:
        raise ValueError("manifest_changed_during_freeze")
    # Full manifest is kept private; audits verify only their allowlisted subset.
    target = dest / "backup_manifest.json"
    if target.exists() and target.read_bytes() != manifest_raw:
        raise ValueError("existing_manifest_differs")
    if not target.exists():
        target.write_bytes(manifest_raw)
    return {"scope": "market_and_shadow_events_only_not_full_backup",
            "manifest_created_at_utc": manifest.get("created_at_utc"),
            "manifest_sha256": hashlib.sha256(manifest_raw).hexdigest(),
            "files": evidence}


def day_of(row):
    return datetime.fromtimestamp(row["entry_time_ms"] / 1000,
                                  tz=timezone.utc).date().isoformat()


def diagnostics(rows: list[dict]) -> dict:
    rows = [r for r in rows if r.get("available")]
    if not rows:
        return {"n": 0}
    values = [r["net_return_pct"] for r in rows]
    by_day, by_symbol, by_month = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in rows:
        day = day_of(row)
        by_day[day].append(row["net_return_pct"])
        by_symbol[row["symbol"]].append(row["net_return_pct"])
        by_month[day[:7]].append(row["net_return_pct"])
    # Resample whole days, then recompute event-weighted means. Also retain
    # equal-day weighting so the legacy diagnostic is not mislabelled.
    days = sorted(by_day)
    sums = np.array([sum(by_day[d]) for d in days])
    counts = np.array([len(by_day[d]) for d in days])
    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, len(days), size=(10000, len(days)))
    boot = sums[indices].sum(axis=1) / counts[indices].sum(axis=1)
    daily_boot = (sums / counts)[indices].mean(axis=1)
    concentration = sorted(((k, len(v)) for k, v in by_symbol.items()),
                           key=lambda pair: (-pair[1], pair[0]))
    best_day = max(by_day, key=lambda k: sum(by_day[k]))
    best_symbol = max(by_symbol, key=lambda k: sum(by_symbol[k]))
    def excluding(group):
        return ((sum(values) - sum(group)) / (len(values) - len(group))
                if len(values) > len(group) else None)
    return {
        "n": len(rows), "days": len(days), "symbols": len(by_symbol),
        "top5_event_share_pct": 100 * sum(n for _, n in concentration[:5]) / len(rows),
        "top5_symbols": concentration[:5],
        "event_weighted_mean_net_pct": statistics.mean(values),
        "event_weighted_daily_block_ci95": np.quantile(boot, [.025, .975]).tolist() if len(days) > 1 else None,
        "event_weighted_bootstrap_fraction_nonpositive": float((boot <= 0).mean()) if len(days) > 1 else None,
        "equal_day_mean_net_pct": float((sums / counts).mean()),
        "equal_day_ci95": np.quantile(daily_boot, [.025, .975]).tolist() if len(days) > 1 else None,
        "mean_net_20bp_pct": statistics.mean(values) - .08,
        "mean_net_30bp_pct": statistics.mean(values) - .18,
        "median_mfe_until_exit_pct": statistics.median(r["mfe_pct"] for r in rows),
        "mean_without_best_total_pnl_day": excluding(by_day[best_day]),
        "mean_without_best_total_pnl_symbol": excluding(by_symbol[best_symbol]),
        "best_total_pnl_day": best_day, "best_total_pnl_symbol": best_symbol,
        "monthly": {m: {"n": len(v), "mean_net_pct": statistics.mean(v),
                         "median_net_pct": statistics.median(v)} for m, v in sorted(by_month.items())},
        "limits": "Descriptive; no multiplicity-adjusted inference, no account sizing, no funding. Whole exit-bar extremes included.",
    }


def evaluate(source: Path, output: Path, download: bool, workers: int):
    output.mkdir(parents=True, exist_ok=True)
    snap = output / "input"
    evidence = freeze_inputs(source, snap)
    evidence["version"] = VERSION
    evidence["generated_at_utc"] = datetime.now(timezone.utc).isoformat()
    evidence["code_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(barriers.__file__), Path(explore.__file__))}
    dump(output / "source_evidence.json", evidence)
    print("Archive snapshot hash-verified", flush=True)
    qa = market_audit(snap)
    dump(output / "market_quality.json", qa)
    s2 = s2_audit(snap)
    dump(output / "s2_input_audit.json", s2)
    panel, ingest = explore.load_rows(snap)
    features = explore.build_features(panel)
    names = list(explore.conditions(features[0])) if features else []
    events = {name: explore.independent_events(features, name) for name in names}
    dump(output / "hourly_snapshot_results.json", {
        "mode": "DESCRIPTIVE_NOT_OOS", "ingest": ingest,
        "rules": {name: explore.summarize(es) for name, es in events.items()}})
    dump(output / "events.json", events)
    jobs = barriers.required_jobs(events)
    dump(output / "required_5m_jobs.json", jobs)
    print(json.dumps({"ingest": ingest, "feature_rows": len(features),
                      "events": {k:len(v) for k,v in events.items()},
                      "daily_jobs": len(jobs), "quality_warnings": qa["warnings"]}), flush=True)
    original_download = barriers._download
    try:
        barriers._download = pooled_download
        daily, downloads = barriers.load_jobs(
            barriers.VisionKlineStore(output / "cache5m", download), jobs, workers)
    finally:
        barriers._download = original_download
    dump(output / "download_summary.json", downloads)
    # Capture hashes for all consumed official daily source files.
    prices = []
    for contract, day in jobs:
        p = output / "cache5m" / contract / f"{contract}-5m-{day}.zip"
        if p.exists():
            prices.append({"contract":contract,"day":day,"bytes":p.stat().st_size,
                           "sha256":hashlib.sha256(p.read_bytes()).hexdigest(),
                           "source_url":barriers.VisionKlineStore.url(contract, day)})
    dump(output / "price_sources.json", prices)
    results, primary_outcomes = {}, {}
    for name, es in events.items():
        results[name] = {}
        windows = {h:{barriers.event_key(e):barriers.window_for_event(e, daily, h) for e in es}
                   for h in barriers.HORIZONS_HOURS}
        for tp in barriers.TARGETS_PCT:
            for sl in barriers.STOPS_PCT:
                for h in barriers.HORIZONS_HOURS:
                    out = []
                    for e in es:
                        bars, reason = windows[h][barriers.event_key(e)]
                        row = barriers.simulate_long(bars, tp, sl) if not reason else {
                            "available":False,"unavailable_reason":reason}
                        row.update(symbol=e["symbol"], contract=e["contract"],
                                   event_hour=e["hour"], entry_time_ms=barriers.entry_time_ms(e))
                        out.append(row)
                    key = f"tp{tp:g}_sl{sl:g}_{h}h"
                    stats = barriers.summarize_outcomes(out, len(es))
                    if sl == 1.5 and h == 4:
                        stats["diagnostics"] = diagnostics(out)
                        stats["unavailable_reasons"] = dict(Counter(r.get("unavailable_reason") for r in out if not r["available"]))
                        primary_outcomes[name + "/" + key] = out
                    results[name][key] = stats
        print("evaluated " + name, flush=True)
    dump(output / "primary_outcomes.json", primary_outcomes)
    # Compare short-majority / funding-rise on the SAME parent event cohort.
    # Independent rule cooldowns otherwise make child rows non-nested.
    matched = {}
    for parent, child in (("P3_plus_oi_2pct", "P4_plus_short_majority"),
                          ("P4_plus_short_majority", "P5_plus_funding_rise")):
        flags = {barriers.event_key(e):explore.conditions(e)[child] for e in events[parent]}
        matched[child] = {}
        for tp in (2, 3):
            rows = primary_outcomes[parent + f"/tp{tp}_sl1.5_4h"]
            groups = {flag:[r for r in rows if flags[(r["symbol"],r["event_hour"])] == flag]
                      for flag in (True, False)}
            matched[child][f"tp{tp}"] = {str(flag): diagnostics(group) for flag,group in groups.items()}
    dump(output / "matched_parent_diagnostics.json", matched)
    dump(output / "barrier_results.json", {
        "version":VERSION, "mode":"DISCOVERY_NOT_OOS_NO_PROMOTION",
        "method":{"targets_pct":[2,3],"stops_pct":[1,1.5,2],"horizons_hours":[4,12,24],
                  "round_trip_cost_bps":12,"funding":"not_modeled","slippage":"not_modeled",
                  "entry":"next exact UTC hour, 5m USD-M open","same_bar":"stop_first",
                  "cooldown_hours":24,"live_changes":False},
        "ingest":ingest,"downloads":downloads,"rules":results})
    print("DONE " + str(output), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    evaluate(args.source, args.output, args.download, args.workers)


if __name__ == "__main__":
    main()
