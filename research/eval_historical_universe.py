"""Frozen historical gainers controls and AMD; not live performance or orders."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import statistics as st
import sys

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.amd_poc import Rules, simulate, touches
from research.eval_amd_poc import validate, week_block_ci
from research.historical_universe import OUT, HOUR, END, START, digest, freeze, write_json, verify_selection

RULES_HASH='bdd21c10689a49ec9375ad3e5ae3a8c669a6844cbeb46d0d09cbc691e80437a5'
PARTITIONS=[('older_history',START,int(pd.Timestamp('2024-07-01',tz='UTC').timestamp()*1000)),
            ('previously_seen',int(pd.Timestamp('2024-07-01',tz='UTC').timestamp()*1000),
             int(pd.Timestamp('2026-07-01',tz='UTC').timestamp()*1000)),
            ('recent_control',int(pd.Timestamp('2026-07-01',tz='UTC').timestamp()*1000),END)]


def partition(entry):
    for name,start,end in PARTITIONS:
        if start<=entry<end:
            return name,end
    return None,None


def price_outcome(event,bars):
    """Four complete bars AFTER signal close; missing data never a zero return."""
    result=dict(event,direction='LONG',entry_time=event['decision_ms'],
                status='unavailable',funding_cost_status='not_modeled')
    part,boundary=partition(result['entry_time']); result['partition']=part
    if part is None:
        result.update(status='pending',reason='entry_outside_study'); return result
    start=int(np.searchsorted(bars[:,0],result['entry_time']))
    if start>=len(bars) or int(bars[start,0])!=result['entry_time']:
        result['reason']='missing_next_open'; return result
    result['entry']=float(bars[start,1]); result['entry_index']=start
    if result['entry_time']+4*HOUR>boundary:
        result.update(status='pending',reason='horizon_crosses_partition')
    else:
        window=bars[start:start+4]
        if len(window)!=4 or any(int(b[0])!=result['entry_time']+i*HOUR for i,b in enumerate(window)):
            result['reason']='missing_4h_path'
        else:
            price=float(window[-1,4]); gross=100*(price/result['entry']-1)
            result.update(status='HORIZON',exit_time=result['entry_time']+4*HOUR,
                exit_price=price,gross_pct=gross,net20_ex_funding_pct=gross-.2,
                net40_ex_funding_pct=gross-.4)
    result['personal']=touches(bars,result,HOUR)
    if result['entry_time']+24*HOUR>boundary:
        result['personal']=dict(status='pending_partition_boundary')
    return result


def summarize(rows):
    closed=[r for r in rows if r['status'] in ('TP','SL','SL_GAP','AMBIGUOUS_SL','HORIZON')]
    personal=[r for r in rows if r.get('personal',{}).get('status')=='complete']
    n=len(closed); days=len({r['entry_time']//86_400_000 for r in closed})
    result=dict(n_total=len(rows),n_matured=n,n_personal=len(personal),event_days=days,
        statuses=dict(Counter(r['status'] for r in rows)),small_sample=n<30 or days<28,
        mean_gross_pct=st.mean(r['gross_pct'] for r in closed) if n else None,
        median_gross_pct=st.median(r['gross_pct'] for r in closed) if n else None,
        mean_net20_ex_funding_pct=st.mean(r['net20_ex_funding_pct'] for r in closed) if n else None,
        mean_net40_ex_funding_pct=st.mean(r['net40_ex_funding_pct'] for r in closed) if n else None,
        net40_win_rate_pct=100*sum(r['net40_ex_funding_pct']>0 for r in closed)/n if n else None,
        q10_net40_pct=float(np.quantile([r['net40_ex_funding_pct'] for r in closed],.1)) if n else None,
        q90_net40_pct=float(np.quantile([r['net40_ex_funding_pct'] for r in closed],.9)) if n else None,
        mean_net40_week_block_ci95=week_block_ci(closed),personal={})
    if closed and closed[0]['status']!='HORIZON':
        result['tp_first_lower_pct']=100*sum(r['status']=='TP' for r in closed)/n
        result['tp_first_upper_pct']=100*sum(r['status'] in ('TP','AMBIGUOUS_SL') for r in closed)/n
    for level in (2,3,5,10):
        hits=[r['personal']['targets'][str(level)] for r in personal if r['personal']['targets'][str(level)]['hit']]
        result['personal'][str(level)]=dict(n=len(personal),hits=len(hits),
            rate_pct=100*len(hits)/len(personal) if personal else None,
            median_minutes_upper=st.median(r['minutes_upper'] for r in hits) if hits else None,
            median_pre_hit_mae_pct=st.median(r['mae_including_hit_bar_pct'] for r in hits) if hits else None)
    result['median_mfe_pct']=st.median(r['personal']['mfe_pct'] for r in personal) if personal else None
    result['median_mae_pct']=st.median(r['personal']['mae_pct'] for r in personal) if personal else None
    return result


def evaluate_symbol(out,symbol,events,include_amd=True):
    path=out/'1h'/f'{symbol}.parquet'
    bars=validate(pd.read_parquet(path),HOUR)
    results=[price_outcome(e,bars) for e in events]
    counts=[]
    if include_amd:
        f=pd.read_parquet(out/'features'/f'{symbol}.parquet').set_index('open_time')
        allowed=f.p0.reindex(bars[:,0].astype('int64')).fillna(False).to_numpy(dtype=bool)
        for rule,selection in (('amd_all',None),('amd_gainers',allowed)):
            trades,stages,rejected,gaps=simulate(bars,HOUR,Rules(),signal_allowed=selection)
            counts.append(dict(symbol=symbol,rule=rule,stages=stages,rejected=rejected,gaps=gaps))
            for row in trades:
                part,boundary=partition(row['entry_time'])
                if part is None:
                    continue
                row.update(symbol=symbol,rule=rule,partition=part)
                row['personal']=touches(bars,row,HOUR)
                if row['entry_time']+24*HOUR>boundary:
                    row['personal']=dict(status='pending_partition_boundary')
                if row.get('exit_time',0)>boundary:
                    row.update(status='pending',reason='exit_crosses_partition')
                    for key in ('exit_time','exit_price','gross_pct','net20_ex_funding_pct','net40_ex_funding_pct'):
                        row.pop(key,None)
                elif row['status']=='pending' and bars[-1,0]+HOUR<boundary:
                    row.update(status='unavailable',reason='history_ends_before_study')
                results.append(row)
    return results,counts


def gate(groups,rule):
    first=groups.get(f'older_history/{rule}/LONG',{})
    recent=groups.get(f'recent_control/{rule}/LONG',{})
    ci=recent.get('mean_net40_week_block_ci95')
    return (not first.get('small_sample',True) and not recent.get('small_sample',True)
            and all(r.get('mean_net40_ex_funding_pct') is not None
                    and r['mean_net40_ex_funding_pct']>0 for r in (first,recent))
            and ci is not None and ci[0]>0)


def evaluate(out=OUT,workers=4,include_amd=True):
    frozen=freeze(out)
    if Rules().config_hash!=RULES_HASH:
        raise ValueError('amd_baseline_changed')
    manifest=json.loads((out/'download_manifest.json').read_text())
    selection=verify_selection(out)
    if manifest['failures'] or manifest['protocol_sha256']!=frozen['protocol_sha256'] or selection['protocol_sha256']!=frozen['protocol_sha256']:
        raise ValueError('incomplete_or_changed_history')
    events=json.loads((out/'price_events.json').read_text()); by_symbol={}
    for row in events:
        by_symbol.setdefault(row['symbol'],[]).append(row)
    rows=[]; counts=[]
    symbols=[r for r in manifest['coverage'] if r['rows']]
    # Reject changed price files even when the selection has already been built.
    for row in symbols:
        if digest((out/'1h'/f"{row['symbol']}.parquet").read_bytes())!=row['parquet_sha256']:
            raise ValueError('price_cache_changed')
    with ProcessPoolExecutor(max_workers=workers) as pool:
        jobs={pool.submit(evaluate_symbol,out,r['symbol'],by_symbol.get(r['symbol'],[]),include_amd):r['symbol'] for r in symbols}
        for n,future in enumerate(as_completed(jobs),1):
            data,stages=future.result(); rows.extend(data); counts.extend(stages)
            if n%25==0 or n==len(jobs):
                print(f'evaluation {n}/{len(jobs)} events={len(rows)}',flush=True)
    rows.sort(key=lambda r:(r['entry_time'],r['symbol'],r['rule'],r['direction']))
    groups={}
    for row in rows:
        key=f"{row['partition']}/{row['rule']}/{row['direction']}"
        groups.setdefault(key,[]).append(row)
    summaries={key:summarize(data) for key,data in sorted(groups.items())}
    years={}
    for row in rows:
        year=pd.Timestamp(row['entry_time'],unit='ms',tz='UTC').year
        key=f"{year}/{row['rule']}/{row['direction']}"; years.setdefault(key,[]).append(row)
    for key,result in summaries.items():
        print(key,json.dumps({k:result[k] for k in ('n_matured','mean_net40_ex_funding_pct','net40_win_rate_pct')},sort_keys=True),flush=True)
    gates={rule:gate(summaries,rule) for rule in ('p0','p1','amd_all','amd_gainers') if include_amd or not rule.startswith('amd')}
    report=dict(protocol_sha256=frozen['protocol_sha256'],config_hash=RULES_HASH,
        archive_manifest_sha256=digest((out/'download_manifest.json').read_bytes()),
        selection_manifest_sha256=digest((out/'selection_manifest.json').read_bytes()),
        universe=selection,hourly_price_proxy=True,forward_oos=False,funding_cost_status='not_modeled',
        summaries=summaries,yearly={k:summarize(v) for k,v in sorted(years.items())},
        minute_followup_gate=gates,activation='NONE_RESEARCH_ONLY')
    name='results' if include_amd else 'price_controls'
    write_json(out/f'{name}.json',report)
    with (out/f'{name}_events.jsonl').open('w',encoding='utf-8') as stream:
        for row in rows:
            stream.write(json.dumps(row,sort_keys=True,allow_nan=False)+'\n')
    write_json(out/f'{name}_mechanics.json',sorted(counts,key=lambda r:(r['symbol'],r['rule'])))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--price-only',action='store_true')
    args=p.parse_args()
    if not 1<=args.workers<=8:p.error('workers must be 1..8')
    evaluate(args.out,args.workers,not args.price_only)
