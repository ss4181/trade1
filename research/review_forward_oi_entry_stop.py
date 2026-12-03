"""Bounded, cache-only entry/stop discovery. Not OOS and never activation."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics as st
import sys

import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research import all_execution_engine as engine
from research import eval_forward_oi_barriers as source

PROTOCOL = Path(__file__).with_name("PREREG_FORWARD_OI_ENTRY_STOP_2026-11-07.md")
ENTRIES = ("NOW", "WAIT5", "WAIT15", "CONFIRM5", "CONFIRM15")
TARGETS = (2., 3.)
STOPS = (1., 1.5, 2., 3.)
GRID = tuple((e, t, s) for e in ENTRIES for t in TARGETS for s in STOPS)
BASELINE = ("NOW", 3., 1.5)
HORIZON = 4 * 3_600_000
DAY = 86_400_000
SEED = 20261107


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf-8")


def label(plan):
    return f"{plan[0]}_TP{plan[1]:g}_SL{plan[2]:g}"


def simulate(bars, plan):
    """Already closed confirmation candles; common endpoint; no retrospective fill."""
    style, tp, sl = plan
    if style not in ENTRIES or tp not in TARGETS or sl not in STOPS:
        raise ValueError("invalid_plan")
    engine.validate_bars(bars)
    offset = 0 if style == "NOW" else 1 if style.endswith("5") else 3
    if style.endswith("15"):
        offset = 3
    if len(bars) <= offset:
        raise ValueError("short_window")
    if style.startswith("CONFIRM") and bars[offset-1][3] <= bars[0][0]:
        return dict(status="NO_ENTRY", entered=False, gross_pct=0., wait_minutes=offset*5,
                    entry_price_change_pct=None, waiting_tp_touch=False,
                    mae_pct=None, mfe_pct=None)
    out = engine.simulate(bars[offset:], ("NOW", "FIXED", tp, sl))
    last = offset + out["legs"][-1]["index"]
    entry_price = out["entry_price"]
    path = bars[offset:last+1]
    # Full exit candle is included; not an executable pre-exit excursion.
    out.update(wait_minutes=offset*5, entry_price_change_pct=(entry_price/bars[0][0]-1)*100,
               waiting_tp_touch=any(b[1] >= bars[0][0]*(1+tp/100) for b in bars[:offset]),
               mae_pct=min(0., (min(b[2] for b in path)/entry_price-1)*100),
               mfe_pct=max(0., (max(b[1] for b in path)/entry_price-1)*100))
    # Avoid a misleading slice-relative entry offset in persisted output.
    out["entry_offset"] = offset
    for leg in out["legs"]:
        leg["index"] += offset
    return out


def calendar_split(events):
    times = [source.entry_time_ms(e) for es in events.values() for e in es]
    start, end = min(times)//DAY*DAY, (max(times)+HORIZON+DAY-1)//DAY*DAY
    days = (end-start)//DAY
    return dict(start_ms=start, a_end_ms=start+int(days*.6)*DAY,
                b_end_ms=start+int(days*.8)*DAY, end_ms=end)


def partition(timestamp, split):
    if timestamp < split["a_end_ms"]:
        return "A" if timestamp+HORIZON <= split["a_end_ms"] else "PURGED"
    if timestamp < split["b_end_ms"]:
        return "B" if timestamp+HORIZON <= split["b_end_ms"] else "PURGED"
    return "C"


def distribution(values):
    values = list(values)
    if not values:
        return dict(n=0, mean=None, median=None, q10=None, worst=None)
    return dict(n=len(values), mean=st.mean(values), median=st.median(values),
                q10=float(np.quantile(values, .1)), worst=min(values))


def net(row, bps):
    if not row.get("available"):
        return None
    return row["gross_pct"]-bps/100 if row["entered"] else 0.


def summarize(rows, sl):
    good = [r for r in rows if r["available"]]
    entered = [r for r in good if r["entered"]]
    vals = [net(r, 40) for r in good]
    stats = dict(n_total=len(rows), n_available=len(good), n_entered=len(entered),
                 n_no_entry=len(good)-len(entered),
                 n_unknown=sum(r["status"] == "UNKNOWN" for r in rows),
                 n_pending=sum(r["status"] == "PENDING" for r in rows),
                 n_entry_days=len({r["t0"]//DAY for r in entered}),
                 symbols=len({r["symbol"] for r in entered}),
                 statuses=dict(sorted(Counter(r["status"] for r in rows).items())),
                 net20_per_opportunity=distribution(net(r, 20) for r in good),
                 net40_per_opportunity=distribution(vals),
                 net40_per_entry=distribution(net(r, 40) for r in entered),
                 mean_net40_R=st.mean(vals)/sl if vals else None,
                 tp_first_pct=100*sum(r["status"] == "TP" for r in entered)/len(entered) if entered else None,
                 entry_price_change_pct=distribution(r["entry_price_change_pct"] for r in entered),
                 cheaper_entry_pct=100*sum(r["entry_price_change_pct"] < 0 for r in entered)/len(entered) if entered else None,
                 waiting_tp_touches=sum(r["waiting_tp_touch"] for r in entered),
                 mae_full_exit_bar_pct=distribution(r["mae_pct"] for r in entered),
                 mfe_full_exit_bar_pct=distribution(r["mfe_pct"] for r in entered))
    pairs = [r for r in good if r.get("baseline_net40") is not None]
    stats["paired_net40_vs_baseline"] = distribution(net(r, 40)-r["baseline_net40"] for r in pairs)
    stats["skipped_profitable_baseline"] = sum(not r["entered"] and r["baseline_net40"] > 0 for r in pairs)
    stats["skipped_losing_baseline"] = sum(not r["entered"] and r["baseline_net40"] < 0 for r in pairs)
    return stats


def select(training):
    eligible = []
    failures = Counter()
    for name, stages in training.items():
        a, b = stages["A"], stages["B"]
        if a["n_entered"] < 30 or b["n_entered"] < 20 or a["n_entry_days"] < 14 or b["n_entry_days"] < 10:
            failures["sample_gate"] += 1
            continue
        if min(a["net40_per_opportunity"]["mean"], b["net40_per_opportunity"]["mean"]) <= 0:
            failures["nonpositive_A_or_B"] += 1
            continue
        if min(a["paired_net40_vs_baseline"]["mean"], b["paired_net40_vs_baseline"]["mean"]) <= 0:
            failures["no_improvement_A_or_B"] += 1
            continue
        eligible.append((min(a["mean_net40_R"], b["mean_net40_R"]), name))
    eligible.sort(key=lambda pair: (-pair[0], pair[1]))
    return dict(selected=eligible[0][1] if eligible else None,
                status="DISCOVERY_CANDIDATE" if eligible else "NO_CANDIDATE",
                eligible_count=len(eligible), failures=dict(failures),
                selection_scope="A_B_only_C_already_seen_in_prior_research_not_OOS")


def diagnostics(rows):
    good = [r for r in rows if r["available"]]
    if not good:
        return dict(n=0)
    by_day = defaultdict(list)
    for r in good:
        by_day[r["t0"]//DAY].append(net(r, 40))
    blocks = [by_day[d] for d in sorted(by_day)]
    sums, counts = np.array([sum(b) for b in blocks]), np.array([len(b) for b in blocks])
    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, len(blocks), size=(10000, len(blocks)))
    means = sums[indices].sum(axis=1)/counts[indices].sum(axis=1)
    vals = sorted(net(r, 40) for r in good)
    return dict(n=len(good), days=len(blocks),
                net40_day_block_ci95=np.quantile(means, [.025, .975]).tolist() if len(blocks)>1 else None,
                mean_without_best_three=st.mean(vals[:-3]) if len(vals)>3 else None,
                symbol_counts=dict(Counter(r["symbol"] for r in good)),
                warning="Unadjusted exploratory interval; not activation evidence")


def load_prices(parent, jobs):
    """No fallback or download: honor exactly the previous frozen source inventory."""
    inventory = json.loads((parent/"price_sources.json").read_bytes())
    known = {(p["contract"], p["day"]):p for p in inventory}
    daily, evidence = {}, []
    for contract, day in sorted(jobs):
        expected = known.get((contract, day))
        if expected is None:
            daily[contract, day] = []
            continue
        path = parent/"cache5m"/contract/f"{contract}-5m-{day}.zip"
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha != expected["sha256"] or len(raw) != expected["bytes"]:
            raise ValueError("price_hash_mismatch")
        daily[contract, day] = source.parse_kline_zip(raw)
        evidence.append(expected)
    return daily, evidence


def evaluate(parent, output):
    output.mkdir(parents=True, exist_ok=True)
    events = json.loads((parent/"events.json").read_bytes())
    ev = json.loads((parent/"source_evidence.json").read_bytes())
    as_of_ms = int(datetime.fromisoformat(ev["manifest_created_at_utc"]).timestamp()*1000)
    split = calendar_split(events)
    jobs = {(str(e.get("contract") or e["symbol"]).upper(), d)
            for es in events.values() for e in es for d in source.event_days(e, 4)}
    daily, prices = load_prices(parent, jobs)
    evidence = dict(protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
                    code_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                 for p in (Path(__file__), Path(engine.__file__), Path(source.__file__))},
                    events_sha256=hashlib.sha256((parent/"events.json").read_bytes()).hexdigest(),
                    parent_evidence_sha256=hashlib.sha256((parent/"source_evidence.json").read_bytes()).hexdigest(),
                    as_of_ms=as_of_ms, partition=split, network_used=False,
                    price_files=prices, jobs_required=len(jobs), jobs_available=len(prices),
                    mode="SECONDARY_DISCOVERY_NOT_OOS", funding="not_modeled")
    dump(output/"source_evidence.json", evidence)
    windows = {}
    for es in events.values():
        for e in es:
            key = source.event_key(e)
            if key not in windows:
                rows, error = source.window_for_event(e, daily, 4)
                bars = [(b["open"], b["high"], b["low"], b["close"]) for b in rows]
                if bars:
                    engine.validate_bars(bars)
                windows[key] = bars, error

    def evaluate_stage(e, plan):
        anchor = source.entry_time_ms(e)
        row = dict(symbol=e["symbol"], t0=anchor, partition=partition(anchor, split))
        bars, error = windows[source.event_key(e)]
        if anchor+HORIZON > as_of_ms:
            return dict(row, available=False, status="PENDING")
        if error:
            return dict(row, available=False, status="UNKNOWN", unavailable_reason=error)
        result = simulate(bars, plan)
        baseline = simulate(bars, BASELINE)
        return dict(row, available=True, **result, baseline_net40=baseline["gross_pct"]-.4)

    rows_by_rule, training, selections = {}, {}, {}
    for rule, es in events.items():
        rows_by_rule[rule], training[rule] = {}, {}
        for plan in GRID:
            name = label(plan)
            rows = [evaluate_stage(e, plan) for e in es
                    if partition(source.entry_time_ms(e), split) in ("A", "B")]
            rows_by_rule[rule][name] = rows
            training[rule][name] = {stage:summarize([r for r in rows if r["partition"] == stage], plan[2])
                                    for stage in ("A", "B")}
        selections[rule] = select(training[rule])
    # Critical order: persist all A/B selections before evaluating any C outcomes.
    dump(output/"selection_before_C.json", dict(selections=selections, training=training,
                                               protocol_sha256=evidence["protocol_sha256"]))
    summaries, selected_outcomes = {}, {}
    for rule, es in events.items():
        summaries[rule] = {}
        for plan in GRID:
            name = label(plan)
            rows = rows_by_rule[rule][name]
            rows.extend(evaluate_stage(e, plan) for e in es
                        if partition(source.entry_time_ms(e), split) not in ("A", "B"))
            summaries[rule][name] = {stage:summarize([r for r in rows if r["partition"] == stage], plan[2])
                                    for stage in ("A", "B", "C", "PURGED")}
            summaries[rule][name]["ALL_DESCRIPTIVE"] = summarize(rows, plan[2])
            if selections[rule]["selected"] == name:
                selected_outcomes[rule] = rows
                summaries[rule][name]["C_diagnostics"] = diagnostics([r for r in rows if r["partition"] == "C"])
    dump(output/"results.json", dict(selections=selections, partition=split, rules=summaries,
                                    decision="NO_LIVE_CHANGE", validated=False, funding="not_modeled"))
    dump(output/"selected_outcomes.json", selected_outcomes)
    print(json.dumps(dict(selections=selections, partition=split,
                          available_price_files=len(prices), required_price_files=len(jobs)), indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parent", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.parent.resolve() == a.output.resolve():
        p.error("output must not overwrite the parent study")
    evaluate(a.parent, a.output)


if __name__ == "__main__":
    main()
