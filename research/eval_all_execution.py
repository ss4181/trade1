"""Frozen all-strategy entry/exit discovery. Reads cache; never connects to a broker."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from functools import lru_cache
import json
import math
from pathlib import Path
import statistics as st
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.prepare_all_execution import (DEFAULT_OUTPUT, ROOT, load_day, read_lines, sha)
from research.all_execution_engine import (BASELINE, DAY, GRID, STEP, assign_splits, evaluate,
    funding_window, label, metrics, price_plan, select, sufficient, validate_bars)


def merge_funding(old_path,recent,mapping):
    result=defaultdict(dict)
    sources={'old':sha(old_path)}
    old=json.loads(old_path.read_text())
    for symbol,rows in old.items():
        contract=mapping.get(symbol,symbol)
        for t,rate in rows:
            if not math.isfinite(rate):
                raise ValueError('invalid_funding_rate')
            if int(t) in result[contract]:
                raise ValueError('duplicate_old_funding')
            result[contract][int(t)]=float(rate)
    for path in sorted(recent.glob('*.json')):
        source=json.loads(path.read_text())
        contract=source['contract']
        sources[path.name]=sha(path)
        stamps=[]
        for row in source['rows']:
            t,rate=int(row['t']),float(row['rate'])
            if not math.isfinite(rate):
                raise ValueError('invalid_funding_rate')
            stamps.append(t)
            previous=result[contract].get(t)
            if previous is not None and not math.isclose(previous,rate,rel_tol=1e-9,abs_tol=1e-12):
                raise ValueError('conflicting_funding_sources')
            result[contract][t]=rate
        if stamps!=sorted(set(stamps)):
            raise ValueError('recent_funding_order')
    return {k:sorted(v.items()) for k,v in result.items()},sources


def price_window(event,get_day):
    result={}
    for t in range(event['anchor_ms']//DAY*DAY,(event['end_ms']-1)//DAY*DAY+1,DAY):
        day=datetime.fromtimestamp(t/1000,timezone.utc).date().isoformat()
        rows=get_day(event['market'],event['contract'],day)
        result.update(rows)
    times=range(event['anchor_ms'],event['end_ms'],STEP)
    if any(t not in result for t in times):
        raise ValueError('incomplete_price_window')
    bars=[result[t] for t in times]
    validate_bars(bars)
    return bars


def run(output,recent_funding):
    plan=json.loads((output/'plan.json').read_text())
    protocol=Path(__file__).with_name('PREREG_ALL_EXECUTION.md')
    if sha(protocol)!=plan['protocol_sha256']:
        raise ValueError('protocol_changed_after_preparation')
    events,bad=read_lines(output/'events.jsonl')
    if bad:
        raise ValueError('malformed_normalized_events')
    mapping=json.loads((ROOT/'research/data/manifest_um89.json').read_text())['contract_map']
    funding,source_hashes=merge_funding(ROOT/'research/funding_cache/funding_history.json',recent_funding,mapping)

    @lru_cache(maxsize=128)
    def get_day(market,contract,day):
        data,_=load_day(output/'cache',ROOT/'research/data/g2-minute-review-2026-10-01/cache',
                        (market,contract,day),download=False)
        return data

    groups=defaultdict(list)
    for e in events:
        groups[e['cohort']].append(e)
    ready={}; audit={}; training={}; selections={}; details=[]
    for cohort,items in sorted(groups.items()):
        split_events,boundaries=assign_splits(items)
        accepted=[]; rejected=Counter(); purged=0
        for e in split_events:
            if e['purged']:
                purged+=1
                details.append({'key':e['key'],'cohort':cohort,'reason':'split_purge'})
            try:
                bars=price_window(e,get_day)
                rates=funding_window(funding.get(e['contract'],[]),e['anchor_ms'],e['end_ms']) if e['market']=='um' else []
                accepted.append((e,bars,rates))
            except ValueError as exc:
                reason=str(exc)
                rejected[reason]+=1
                details.append({'key':e['key'],'cohort':cohort,'reason':reason})
        ready[cohort]=accepted
        audit[cohort]=dict(total=len(items),accepted=len(accepted),rejected=dict(rejected),purged_from_splits=purged,
                          boundaries=boundaries,
                          by_split=dict(Counter(e['split'] for e,_,_ in accepted if not e['purged'])))
        train={s:[r for r in accepted if r[0]['split']==s and not r[0]['purged']] for s in ('A','B')}
        eligible=all(sufficient([e for e,_,_ in train[s]]) for s in ('A','B'))
        if not eligible:
            selections[cohort]=dict(status='insufficient_A_B',config=None)
            print(f'{cohort}: {len(accepted)}/{len(items)}; insufficient A/B',flush=True)
            continue
        summary={}
        for cfg in GRID:
            summary[label(cfg)]={s:metrics([evaluate(e,bars,cfg,rates) for e,bars,rates in train[s]],cfg[3])
                                 for s in ('A','B')}
        cfg,score=select(summary)
        training[cohort]=summary
        selections[cohort]=dict(status='frozen_research_candidate',config=cfg,score=score,
                               price_example_at_100=price_plan(100.,cfg))
        print(f'{cohort}: {len(accepted)}/{len(items)}; FROZEN {label(cfg)}',flush=True)
    # Never calculate a C exit before freezing the A/B-only choice for all cohorts.
    frozen=dict(protocol_sha256=sha(protocol),events_sha256=sha(output/'events.jsonl'),
                engine_sha256=sha(Path(__file__).with_name('all_execution_engine.py')),
                evaluator_sha256=sha(__file__),selections=selections)
    frozen_path=output/'frozen_selection.json'
    if frozen_path.exists() and json.loads(frozen_path.read_text())!=json.loads(json.dumps(frozen)):
        raise ValueError('refusing_to_replace_a_different_frozen_selection')
    frozen_path.write_text(json.dumps(frozen,sort_keys=True,indent=2),encoding='utf-8')
    (output/'training.json').write_text(json.dumps(training,sort_keys=True,indent=2),encoding='utf-8')
    result={}; outcomes=[]
    for cohort,rows in sorted(ready.items()):
        cfg=selections[cohort]['config']
        scenarios={'baseline':BASELINE}
        if cfg is not None:
            scenarios['candidate']=tuple(cfg)
        if rows and rows[0][0]['strategy']=='G2':
            scenarios['previous_g2_4_3']=('NOW','FIXED',4.,3.)
        summaries={}; individual={}
        for name,setting in scenarios.items():
            values=[{**evaluate(e,bars,setting,rates),'split':e['split'],'purged':e['purged'],'cohort':cohort,'scenario':name}
                    for e,bars,rates in rows]
            individual[name]=values
            summaries[name]={s:metrics([r for r in values if s=='ALL' or (r['split']==s and not r['purged'])],setting[3])
                             for s in ('A','B','C','ALL')}
            outcomes.extend(values)
        control=[e for e,_,_ in rows if e['split']=='C']
        decision='insufficient_selection_sample'
        paired=None
        if cfg is not None:
            control_summary=summaries['candidate']['C']
            if not sufficient(control) or control_summary['entered']<30:
                decision='control_sample_too_small'
            elif selections[cohort]['score']['own_score']<=0:
                decision='nonpositive_training_stress_return'
            elif control_summary['mean_net40_per_opportunity_pct']<=0:
                decision='failed_control_stress_return'
            else:
                decision='positive_retrospective_candidate_NOT_live_validated'
            baseline={r['key']:r for r in individual['baseline']}
            diffs=[r['net40_pct']-baseline[r['key']]['net40_pct'] for r in individual['candidate'] if r['split']=='C']
            paired=st.mean(diffs) if diffs else None
        result[cohort]=dict(audit=audit[cohort],selection=selections[cohort],decision=decision,
                           control_sample_sufficient=sufficient(control),
                           candidate_minus_baseline_C_mean_pp=paired,scenarios=summaries)
        print(f'{cohort}: {decision}',flush=True)
    report=dict(version='all-execution-v1',plan=plan,frozen_sha256=sha(frozen_path),
                funding_source_sha256=source_hashes,cohorts=result,
                methodology={'new_OOS':False,'cost_bps':[20,40],'funding':'entry_notional_approximation',
                  'funding_gap_guard':'8h maximum; shorter actual funding intervals not independently verified',
                  'currency':'percent underlying price, not leveraged ROI',
                  'market':'Binance spot or USD-M; not Hyperliquid fills',
                  'execution':'5m close-updated trailing, stop-first within ambiguous bars',
                  'not_an_order':True,'live_settings_changed':False})
    (output/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2),encoding='utf-8')
    (output/'selected_outcomes.jsonl').write_text(''.join(json.dumps(r,sort_keys=True)+'\n' for r in outcomes),encoding='utf-8')
    (output/'rejected.jsonl').write_text(''.join(json.dumps(r,sort_keys=True)+'\n' for r in details),encoding='utf-8')
    print(f'report_sha256 {sha(output/"report.json")}',flush=True)
    return report


def plans_at_price(report,strategy,entry_price):
    """Explicit user-supplied same-market price; never a ticker or live order."""
    if not math.isfinite(entry_price) or entry_price<=0:
        raise ValueError('invalid_entry_price')
    result=[]
    for cohort,row in report['cohorts'].items():
        if cohort.split('|')[0]!=strategy:
            continue
        cfg=row['selection']['config']
        result.append(dict(cohort=cohort,decision=row['decision'],research_only=True,
                           plan=price_plan(entry_price,cfg) if cfg else None,
                           warning='No live validation. Binance prices cannot be assumed to equal other exchange fills.'))
    if not result:
        raise ValueError('strategy_not_in_report')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    p.add_argument('--recent-funding',type=Path)
    p.add_argument('--show-plan',choices=['S1','S1+S4','S2','S3','S5','S6','G1','G1_PROXY','G2'])
    p.add_argument('--entry-price',type=float)
    args=p.parse_args()
    if args.show_plan:
        if args.entry_price is None:
            p.error('--show-plan requires --entry-price in the same contract price units')
        report=json.loads((args.output/'report.json').read_text())
        print(json.dumps(plans_at_price(report,args.show_plan,args.entry_price),indent=2))
        return
    if args.recent_funding is None:
        p.error('evaluation requires --recent-funding; missing funding is never treated as zero')
    run(args.output,args.recent_funding)


if __name__=='__main__':
    main()
