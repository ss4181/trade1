"""Audit target-touch versus realized-rule profit; retrospective, not a filter fit.

No bot imports, credentials, orders or notifications. Frozen G1 v3 delivery
cohort; compare quote versus next complete-minute entry; TP2/3 and 4h deadline.
No-price-stop is a diagnostic, NOT a leveraged trading recommendation.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics as st
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import g1_entry_comparison as cohort
from research.audit_g1_entries import load_prices, path_stats, bracket, MINUTE

# Fixed before computing these new outcome/feature comparisons. Exploratory
# buckets, not learned cutoffs; selection on this inspected data is not OOS.
BUCKETS = {"return24_ge20": ("return_24h_pct", 20., "ge"),
           "volume_ge10x": ("volume_ratio", 10., "ge"),
           "oi1h_ge10": ("oi_change_1h_pct", 10., "ge"),
           "ls_below_half": ("global_long_short_ratio", .5, "lt"),
           "spread_ge10bp": ("spread_bps", 10., "ge"),
           "rank_top3": ("rank_24h", 3., "le")}


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def dist(values):
    v = sorted(values)
    return dict(n=len(v), mean=st.mean(v) if v else None, median=st.median(v) if v else None,
                worst=min(v) if v else None, best=max(v) if v else None)


def horizon_plan(bars, ref, target, start):
    if not bars or not math.isfinite(ref) or ref <= 0:
        raise ValueError("invalid_path")
    if target not in (2, 3) or any(not all(math.isfinite(x) for x in b)
            or not 0 < b[2] <= min(b[0], b[3]) <= max(b[0], b[3]) <= b[1] for b in bars):
        raise ValueError("invalid_path")
    path = path_stats(bars, ref, start)
    touch = path["targets"][str(target)]
    end_return = (bars[-1][3]/ref-1)*100
    gross = float(target) if touch["hit"] else end_return
    return dict(gross_pct=gross, net12=gross-.12, net20=gross-.2, net40=gross-.4,
                target_hit=touch["hit"], status="TP" if touch["hit"] else "TIMEOUT",
                terminal_return_pct=end_return, path=path, touch=touch,
                big_terminal_loss=(not touch["hit"] and end_return <= -5),
                interpretation="No price stop; close at the common 4h deadline; funding not modeled")


def summary(rows, reference, target):
    plans = [r[reference][str(target)]["no_price_stop"] for r in rows]
    brackets = [r[reference][str(target)]["stop2"] for r in rows]
    hits = [p for p in plans if p["target_hit"]]
    misses = [p for p in plans if not p["target_hit"]]
    values = sorted(p["net40"] for p in plans)
    return dict(n=len(rows), hit_n=len(hits), hit_pct=100*len(hits)/len(rows) if rows else None,
                no_price_stop=dict(gross=dist(p["gross_pct"] for p in plans),
                                   net12=dist(p["net12"] for p in plans),
                                   net20=dist(p["net20"] for p in plans), net40=dist(values),
                                   missed_target_terminal_return=dist(p["terminal_return_pct"] for p in misses),
                                   big_loss_n=sum(p["big_terminal_loss"] for p in plans),
                                   oracle_remove_worst3_mean_net40=st.mean(values[3:]) if len(values)>3 else None),
                price_stop2=dict(net20=dist(p["net20_ex_funding_pct"] for p in brackets),
                                 net40=dist(p["net40_ex_funding_pct"] for p in brackets),
                                 statuses=dict(Counter(p["status"] for p in brackets))),
                hit_path=dict(mae_excluding_target_bar=dist(p["touch"]["mae_excluding_hit_bar_pct"] for p in hits),
                              mae_including_target_bar=dist(p["touch"]["mae_including_hit_bar_pct"] for p in hits),
                              minutes_to_target=dist(p["touch"]["minutes_upper"] for p in hits)),
                warning="Oracle removal is hindsight, not an implementable filter. No leverage/funding modeled.")


def load_features(log_path, events):
    raw = log_path.read_bytes()
    manifest_raw = (log_path.parent/"backup_manifest.json").read_bytes()
    expected = json.loads(manifest_raw)["files"][log_path.name]
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected["sha256"] or len(raw) != expected["bytes"]:
        raise ValueError("signal_log_manifest_mismatch")
    by_id = defaultdict(list)
    for line in raw.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if (isinstance(record, dict) and record.get("strategy") == "G1"
                and record.get("delivery_confirmed") is True):
            by_id[record.get("event_id")].append(record)
    fields = {v[0] for v in BUCKETS.values()}-{"spread_bps"}
    output = {}
    for event in events:
        choices = []
        for r in by_id[event["event_id"]]:
            try:
                delivery = cohort.utc(r["delivered_at"])
                if abs((delivery-cohort.utc(event["started_at"])).total_seconds()) > 1:
                    continue
                if cohort.utc(r["detected_at"]) > delivery:
                    continue
                f = {k:r.get(k) for k in fields}
                f["spread_bps"] = (r.get("entry_quote") or {}).get("spread_bps")
                choices.append(f)
            except (ValueError, TypeError, KeyError):
                continue
        unique = {json.dumps(f, sort_keys=True) for f in choices}
        output[event["event_id"]] = json.loads(next(iter(unique))) if len(unique)==1 else {}
    return output, dict(name=log_path.name, sha256=digest, bytes=len(raw),
                        matched_event_features=sum(bool(v) for v in output.values()))


def audit(snapshot, logs, output, download=False):
    proof = json.loads((snapshot/"source_evidence.json").read_bytes())
    raw = (snapshot/"input/.price_target_state.json").read_bytes()
    expected = next(x for x in proof["files"] if x["name"] == ".price_target_state.json")
    if hashlib.sha256(raw).hexdigest() != expected["sha256"]:
        raise ValueError("state_hash_mismatch")
    now = cohort.utc(proof["manifest_created_at_utc"])
    events, excluded = cohort.cohort_filter(json.loads(raw)["events"].values(), now, "forward")
    matured = [e for e in events if cohort.utc(e["expires_at"]) <= now]
    features, log_evidence = load_features(logs, matured)
    definition = dict(state_sha256=expected["sha256"], log=log_evidence,
                      as_of_utc=now.isoformat(), n_matured=len(matured), n_pending=len(events)-len(matured),
                      excluded=excluded, targets=[2,3], price_stop_comparison_pct=2, horizon_hours=4,
                      reference_prices=["notification_ask", "next_complete_minute_open"],
                      exploratory_feature_buckets=BUCKETS, cost_bps=[12,20,40], funding="not_modeled",
                      big_loss_definition="no target hit and 4h terminal price return <= -5%",
                      inspected_sample_not_OOS=True, exit_shadow_gate_unchanged=True,
                      code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dump(output/"audit_definition.json", definition)
    records, sources, unavailable, mismatches = [], [], [], []

    def fetch(e):
        row = dict(event_id=e["event_id"], symbol=e.get("performance_symbol") or e["symbol"],
                   delivered_at=e["started_at"])
        try:
            bars, meta = load_prices(output/"minute_cache", row, int(now.timestamp()*1000), download)
            return e, bars, meta, None
        except Exception as exc:
            return e, {}, {}, type(exc).__name__

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(fetch, e) for e in matured]
        for count, f in enumerate(as_completed(futures), 1):
            e, data, meta, error = f.result()
            start = e["tracking_start_ms"]
            end = int(cohort.utc(e["expires_at"]).timestamp()*1000)//MINUTE*MINUTE
            stamps = list(range(start, end, MINUTE))
            if error or any(t not in data for t in stamps):
                unavailable.append(dict(event_id=e["event_id"], symbol=e["symbol"],
                                        reason=error or "incomplete_minute_path"))
            else:
                bars = [data[t] for t in stamps]
                refs = dict(ask=e["entry_ref"], minute_open=bars[0][0])
                row = dict(event_id=e["event_id"], symbol=e["symbol"], started_at=e["started_at"],
                           features=features[e["event_id"]],
                           entry_price_change_pct=(bars[0][0]/e["entry_ref"]-1)*100)
                for name, ref in refs.items():
                    row[name] = {str(tp):dict(no_price_stop=horizon_plan(bars, ref, tp, start),
                                             stop2=bracket(bars, ref, tp, 2.)) for tp in (2,3)}
                for tp in (2,3):
                    actual = row["ask"][str(tp)]["no_price_stop"]["touch"]
                    stored = e["targets"][str(tp)]
                    if actual["hit"] != bool(stored.get("hit_at")) or (
                            actual["hit"] and cohort.utc(actual["hit_bar_at"]) != cohort.utc(stored["hit_at"])):
                        mismatches.append(dict(event_id=e["event_id"], comparison=f"ask_tp{tp}",
                                               stored_hit_at=stored.get("hit_at"), replay_hit_at=actual["hit_bar_at"]))
                old = cohort.outcome(e, "immediate")
                replay = row["minute_open"]["3"]["stop2"]
                if old is None or old["status"] != replay["status"] or abs(old["gross_pct"]-replay["gross_pct"])>1e-8:
                    mismatches.append(dict(event_id=e["event_id"], comparison="previous_immediate_TP3_SL2",
                                           stored_status=(old or {}).get("status"), replay_status=replay["status"],
                                           stored_gross_pct=(old or {}).get("gross_pct"), replay_gross_pct=replay["gross_pct"]))
                records.append(row)
                sources.append(dict(event_id=e["event_id"], **meta))
            if count % 10 == 0 or count == len(matured):
                print(f"1m audit {count}/{len(matured)}; available={len(records)}, unavailable={len(unavailable)}", flush=True)
    records.sort(key=lambda r:(r["started_at"],r["event_id"]))
    sources.sort(key=lambda r:r["event_id"])
    unavailable.sort(key=lambda r:r["event_id"])
    mismatches.sort(key=lambda r:(r["event_id"],r["comparison"]))
    groups = {}
    for name, (field, cutoff, op) in BUCKETS.items():
        def qualifies(r):
            x = r["features"].get(field)
            if type(x) not in (int,float) or not math.isfinite(x):
                return None
            return x>=cutoff if op=="ge" else x<cutoff if op=="lt" else x<=cutoff
        groups[name] = {str(value):summary([r for r in records if qualifies(r) is value], "minute_open", 2)
                        for value in (True, False, None)}
    report = dict(definition=definition, sources=sources, unavailable=unavailable,
                  independent_price_mismatches=mismatches, measured_events=len(records),
                  plans={ref:{str(tp):summary(records,ref,tp) for tp in (2,3)} for ref in ("ask","minute_open")},
                  feature_groups=groups, activation=False, decision="AUDIT_ONLY_NOT_OPTIMIZATION")
    dump(output/"outcomes.json", records)
    dump(output/"report.json", report)
    print(json.dumps({k:report[k] for k in ("measured_events","independent_price_mismatches","plans")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--logs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    args = p.parse_args()
    audit(args.snapshot, args.logs, args.output, args.download)
