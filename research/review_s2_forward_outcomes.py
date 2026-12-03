"""Descriptive 72h S2 forward outcomes; frozen candidates, no activation or fit."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from research import eval_forward_oi_barriers as barriers
from research.audit_s2_forward import audit, time_ms
from research.run_forward_oi_review import diagnostics, dump, pooled_download


def time_exit_outcome(bars):
    """Exactly 72 hours, no missing candles; primary unit is net log percent."""
    if len(bars) != 72 * 12:
        return {"available":False,"unavailable_reason":"incomplete_72h_path"}
    if any(b["open_time_ms"] != bars[0]["open_time_ms"] + i * barriers.BAR_MS
           for i,b in enumerate(bars)):
        return {"available":False,"unavailable_reason":"noncontiguous_72h_path"}
    entry, exit_price = bars[0]["open"], bars[-1]["close"]
    if entry <= 0 or exit_price <= 0:
        return {"available":False,"unavailable_reason":"invalid_price"}
    return {"available":True,"entry_price":entry,"exit_price":exit_price,
            "gross_log_return_pct":math.log(exit_price / entry)*100,
            "net_return_pct":math.log(exit_price / entry)*100-.12,
            "simple_net_return_pct":(exit_price / entry-1)*100-.12,
            "mfe_pct":(max(b["high"] for b in bars)/entry-1)*100,
            "mae_pct":(min(b["low"] for b in bars)/entry-1)*100}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    args=p.parse_args()
    checked=audit(args.snapshot)
    if not checked["source_manifest_verified"]:
        raise ValueError("source_verification_failed")
    events=[r for r in checked["events"] if r["available_before_entry"]]
    now=int(datetime.now(timezone.utc).timestamp()*1000)
    jobs=set()
    prepared=[]
    for event in events:
        start=time_ms(event["entry_time_utc"])
        item={**event,"entry_hour":start//3600000,"hour":start//3600000-1}
        prepared.append(item)
        if start+72*3600000 <= now:
            for day in barriers.event_days(item,72):
                jobs.add((item["contract"],day))
    original=barriers._download
    try:
        barriers._download=pooled_download
        daily,dl=barriers.load_jobs(barriers.VisionKlineStore(args.output/'s2_cache5m',args.download),sorted(jobs),8)
    finally:
        barriers._download=original
    outcomes=[]
    for event in prepared:
        start=time_ms(event["entry_time_utc"])
        bars,reason=barriers.window_for_event(event,daily,72)
        if start+72*3600000 > now:
            result={"available":False,"unavailable_reason":"pending"}
        else:
            result={"available":False,"unavailable_reason":reason} if reason else time_exit_outcome(bars)
        outcomes.append({**result,"symbol":event["symbol"],"entry_time_ms":start,
            "entry_time_utc":event["entry_time_utc"],
            "OI_SHORT_BUILD":event["OI_SHORT_BUILD"],
            "FUNDING_LS_DIVERGENCE":event["FUNDING_LS_DIVERGENCE"]})
    groups={}
    import statistics
    for flag in (True,False):
        rows=[r for r in outcomes if r["FUNDING_LS_DIVERGENCE"] is flag and r["available"]]
        values=[r['net_return_pct'] for r in rows]
        groups[str(flag)]={**diagnostics(rows),"median_net_log_pct":statistics.median(values) if values else None,
                         "win_rate_pct":100*sum(v>0 for v in values)/len(values) if values else None}
    prices=[]
    for contract,day in sorted(jobs):
        f=args.output/'s2_cache5m'/contract/f'{contract}-5m-{day}.zip'
        if f.exists():
            prices.append({"contract":contract,"day":day,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()})
    report={"mode":"DESCRIPTIVE_FORWARD_NOT_VALIDATED_OOS_NO_ACTIVATION",
        "method":{"entry":"next hour 5m USD-M open","exit":"last 5m close before entry+72h",
                  "return_unit":"log percent minus 12bp","funding":"not_modeled","slippage":"not_modeled"},
        "source_audit":{k:checked[k] for k in ('unique_events','duplicates_removed','rejected','source_manifest_verified','top_position_complete','candidates')},
        "download":dl,"funding_ls_groups":groups,"outcomes":outcomes,"price_sources":prices,
        "note":"18 observed events are not enough to pass frozen gates. Missing top-position stays unknown; 72h overlap limits daily-block independence."}
    dump(args.output/'s2_forward_outcomes.json',report)
    print({"evaluated":len(outcomes),"available":sum(r['available'] for r in outcomes),"groups":{k:v['n'] for k,v in groups.items()}})


if __name__=='__main__':
    main()
