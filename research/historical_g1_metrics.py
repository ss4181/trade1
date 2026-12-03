"""Checksum-verified candidate metrics and causal G1 historical diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.historical_universe import OUT,HOUR,digest,freeze,verified_zip,write_json,verify_selection
from research.eval_historical_universe import price_outcome,summarize,gate
from research.eval_amd_poc import validate

PROTOCOL=Path(__file__).with_name('PREREG_HISTORICAL_G1_METRICS_2026-10-06.md')
METRICS_DAY_END_GRACE_MS=60_000


def metric_freeze(out):
    base=freeze(out)
    value=dict(base_protocol_sha256=base['protocol_sha256'],metrics_protocol_sha256=digest(PROTOCOL.read_bytes()))
    path=out/'metrics_frozen.json'
    if path.exists() and json.loads(path.read_text())!=value:
        raise ValueError('metrics_protocol_changed')
    write_json(path,value)
    return value


def parse_metrics(raw,symbol,date):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        with z.open(z.namelist()[0]) as file:frame=pd.read_csv(file)
    required={'create_time','symbol','sum_open_interest','count_long_short_ratio'}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError('missing_metrics_columns')
    if not frame.symbol.eq(symbol).all():raise ValueError('metrics_symbol_mismatch')
    times=pd.DatetimeIndex(pd.to_datetime(frame.create_time,utc=True))
    time_ms=times.as_unit('ms').asi8
    day_start=int(pd.Timestamp(date,tz='UTC').timestamp()*1000)
    day_end=day_start+24*HOUR
    # Binance's daily metrics files can contain the midnight boundary snapshot
    # with up to 55 seconds of publication-time jitter. Keep its exact timestamp;
    # downstream joins still accept only exact hour boundaries and never round.
    if times.hasnans or time_ms.min()<day_start or time_ms.max()>day_end+METRICS_DAY_END_GRACE_MS:
        raise ValueError('metrics_date_mismatch')
    result=pd.DataFrame(dict(timestamp=time_ms,
        oi=pd.to_numeric(frame.sum_open_interest,errors='coerce').to_numpy(),
        ls=pd.to_numeric(frame.count_long_short_ratio,errors='coerce').to_numpy()))
    result['oi']=result.oi.where(np.isfinite(result.oi)&result.oi.gt(0))
    result['ls']=result.ls.where(np.isfinite(result.ls)&result.ls.ge(0))
    # Some verified source ZIPs repeat identical records. Collapse only exact
    # timestamp/OI/LS duplicates; conflicting snapshots stay a hard error.
    result=result.drop_duplicates(subset=['timestamp','oi','ls'])
    if result.timestamp.duplicated().any():
        raise ValueError('conflicting_duplicate_metrics')
    return result.sort_values('timestamp')


def resolve_metric_duplicates(frame):
    """Collapse identical cross-file snapshots; drop conflicting times as UNKNOWN."""
    duplicate=frame[frame.timestamp.duplicated(keep=False)]
    ambiguous=[]
    for timestamp,group in duplicate.groupby('timestamp',sort=False):
        if len(group[['oi','ls']].drop_duplicates())>1:
            ambiguous.append(int(timestamp))
    if ambiguous:
        frame=frame.loc[~frame.timestamp.isin(ambiguous)]
    frame=frame.drop_duplicates(subset=['timestamp','oi','ls'])
    if frame.timestamp.duplicated().any():raise ValueError('unresolved_duplicate_metrics')
    return frame,ambiguous


def download_symbol(symbol,days,out,force_refresh=False):
    rows=[]; files=[]; errors=[]
    # A long all-contract archive pull may outlive one desktop task session.
    # Reuse only rows already materialized by this checksum-verified downloader,
    # and re-verify the corresponding source ZIP before accepting them.
    existing_path=out/'metrics'/f'{symbol}.parquet'
    existing_days={}
    if existing_path.exists() and not force_refresh:
        existing=pd.read_parquet(existing_path)
        required={'timestamp','oi','ls'}
        if not required.issubset(existing.columns):
            raise ValueError('invalid_existing_metrics_cache')
        if existing.timestamp.isna().any() or existing.timestamp.duplicated().any():
            raise ValueError('invalid_existing_metrics_cache')
        requested_dates=set(days)
        date_values=pd.to_datetime(existing.timestamp,unit='ms',utc=True).dt.strftime('%Y-%m-%d')
        existing=existing.loc[date_values.isin(requested_dates)].copy()
        existing_days=Counter(pd.to_datetime(existing.timestamp,unit='ms',utc=True).dt.strftime('%Y-%m-%d'))
        if not existing.empty:
            rows.append(existing)
    for day in days:
        key=f'data/futures/um/daily/metrics/{symbol}/{symbol}-metrics-{day}.zip'
        try:
            if existing_days.get(day,0):
                raw,meta=verified_zip(key,out)
                if raw is None:
                    raise ValueError('cached_metrics_without_source_zip')
                files.append(dict(key=key,date=day,symbol=symbol,
                                  rows=int(existing_days[day]),**meta))
                continue
            raw,meta=verified_zip(key,out)
            if raw is None:
                files.append(dict(key=key,date=day,symbol=symbol,**meta));continue
            frame=parse_metrics(raw,symbol,day);rows.append(frame)
            files.append(dict(key=key,date=day,symbol=symbol,rows=len(frame),**meta))
        except Exception as exc:
            errors.append(dict(symbol=symbol,date=day,error=type(exc).__name__))
    coverage=dict(symbol=symbol,rows=0,missing_days=sum(r['status']=='missing_404' for r in files))
    if rows:
        frame=pd.concat(rows,ignore_index=True).sort_values('timestamp')
        frame,ambiguous=resolve_metric_duplicates(frame)
        coverage['ambiguous_snapshots_utc']=[pd.Timestamp(t,unit='ms',tz='UTC').isoformat() for t in ambiguous]
        path=out/'metrics'/f'{symbol}.parquet';path.parent.mkdir(parents=True,exist_ok=True)
        frame.to_parquet(path,index=False)
        coverage.update(rows=len(frame),parquet_sha256=digest(path.read_bytes()))
    return coverage,files,errors


def download(out=OUT,workers=12):
    frozen=metric_freeze(out)
    selection=verify_selection(out)
    if selection['protocol_sha256']!=frozen['base_protocol_sha256']:raise ValueError('selection_changed')
    jobs=json.loads((out/'metrics_jobs.json').read_text());by_symbol=defaultdict(list)
    for row in jobs:by_symbol[row['symbol']].append(row['date'])
    coverage=[];files=[];errors=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(download_symbol,s,days,out):s for s,days in sorted(by_symbol.items())}
        for n,future in enumerate(as_completed(futures),1):
            try:
                c,f,e=future.result();coverage.append(c);files.extend(f);errors.extend(e)
            except Exception as exc:
                errors.append(dict(symbol=futures[future],error=type(exc).__name__))
            if n%10==0 or n==len(futures):
                print(f'metrics {n}/{len(futures)} days={len(files)} missing={sum(r["status"]=="missing_404" for r in files)} errors={len(errors)}',flush=True)
    write_json(out/'metrics_manifest.json',dict(**frozen,selection_manifest_sha256=digest((out/'selection_manifest.json').read_bytes()),
        jobs_sha256=digest((out/'metrics_jobs.json').read_bytes()),requested_days=len(jobs),
        coverage=sorted(coverage,key=lambda r:r['symbol']),files=sorted(files,key=lambda r:r['key']),errors=errors))
    return int(bool(errors))


def retry_errors(out=OUT,workers=12):
    """Retry only prior technical errors, reusing and re-verifying valid caches."""
    manifest_path=out/'metrics_manifest.json'
    manifest=json.loads(manifest_path.read_text())
    frozen=metric_freeze(out)
    selection=verify_selection(out)
    if any(manifest.get(k)!=v for k,v in frozen.items()):raise ValueError('metrics_protocol_changed')
    if manifest.get('selection_manifest_sha256')!=digest((out/'selection_manifest.json').read_bytes()):raise ValueError('selection_changed')
    if manifest.get('jobs_sha256')!=digest((out/'metrics_jobs.json').read_bytes()):raise ValueError('metrics_jobs_changed')
    jobs=json.loads((out/'metrics_jobs.json').read_text());by_symbol=defaultdict(list)
    for row in jobs:by_symbol[row['symbol']].append(row['date'])
    retry_symbols=sorted({e['symbol'] for e in manifest.get('errors',[]) if e.get('symbol') in by_symbol})
    if not retry_symbols:return 0
    coverage=[];files=[];errors=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Rebuild affected symbols from their verified daily ZIPs. This avoids
        # assigning a prior file's midnight-boundary row to the next source day.
        futures={pool.submit(download_symbol,s,by_symbol[s],out,True):s for s in retry_symbols}
        for n,future in enumerate(as_completed(futures),1):
            try:
                c,f,e=future.result();coverage.append(c);files.extend(f);errors.extend(e)
            except Exception as exc:
                errors.append(dict(symbol=futures[future],error=type(exc).__name__))
            if n%10==0 or n==len(futures):
                print(f'retry {n}/{len(futures)} symbols errors={len(errors)}',flush=True)
    retry_set=set(retry_symbols)
    merged=dict(manifest)
    merged['coverage']=sorted([r for r in manifest['coverage'] if r['symbol'] not in retry_set]+coverage,key=lambda r:r['symbol'])
    merged['files']=sorted([r for r in manifest['files'] if r['symbol'] not in retry_set]+files,key=lambda r:r['key'])
    merged['errors']=[r for r in manifest['errors'] if r.get('symbol') not in retry_set]+errors
    merged['retry_passes']=manifest.get('retry_passes',[])+[dict(symbols=len(retry_symbols),errors_before=len(manifest['errors']),errors_after=len(merged['errors']))]
    write_json(manifest_path,merged)
    print(json.dumps(dict(retried_symbols=len(retry_symbols),errors_before=len(manifest['errors']),errors_after=len(merged['errors'])),indent=2))
    return int(bool(merged['errors']))


def refresh_parquet_hashes(out=OUT):
    """Repair hash proofs only after row/schema checks; never alter observations."""
    manifest_path=out/'metrics_manifest.json';manifest=json.loads(manifest_path.read_text())
    frozen=metric_freeze(out);verify_selection(out)
    if manifest.get('errors'):raise ValueError('cannot_refresh_hashes_with_errors')
    if any(manifest.get(k)!=v for k,v in frozen.items()):raise ValueError('metrics_protocol_changed')
    if manifest.get('jobs_sha256')!=digest((out/'metrics_jobs.json').read_bytes()):raise ValueError('metrics_jobs_changed')
    updated=0
    for proof in manifest['coverage']:
        if not proof.get('rows'):continue
        path=out/'metrics'/(proof['symbol']+'.parquet')
        if not path.exists():raise ValueError('metrics_cache_missing')
        frame=pd.read_parquet(path)
        if not {'timestamp','oi','ls'}.issubset(frame.columns) or len(frame)!=proof['rows'] or frame.timestamp.duplicated().any():
            raise ValueError('metrics_cache_content_mismatch')
        sha=digest(path.read_bytes())
        if proof.get('parquet_sha256')!=sha:proof['parquet_sha256']=sha;updated+=1
    write_json(manifest_path,manifest)
    print(json.dumps(dict(hash_proofs_refreshed=updated,coverage_symbols=len(manifest['coverage'])),indent=2))


def conditions(features,metrics):
    """Never use the last 5m of the hour as if it were an hourly boundary."""
    snapshots=metrics.set_index('timestamp')
    oi=snapshots.oi.reindex(features.index)
    before=snapshots.oi.reindex(features.index-HOUR).set_axis(features.index)
    ls=snapshots.ls.reindex(features.index)
    known=oi.notna()&before.notna()&ls.notna()
    change=oi/before-1
    condition=pd.Series(False,index=features.index,dtype='boolean')
    condition.loc[features.p1]=(change.ge(.02)&ls.lt(1)).loc[features.p1]
    condition.loc[features.p1&~known]=pd.NA
    if 'return_24h' in features:
        condition.loc[features.return_24h.isna()]=pd.NA
    return condition,pd.DataFrame(dict(oi_change=change,ls=ls,known=known),index=features.index)


def nullable_edges(condition):
    previous=False;prev_time=None;last=None;events=[];unknown_edges=0
    for t,value in condition.items():
        if prev_time is not None and t-prev_time!=HOUR:previous=None
        if pd.isna(value):previous=None
        else:
            value=bool(value)
            if value and previous is None:unknown_edges+=1
            if value and previous is False and (last is None or t-last>=24*HOUR):
                events.append(int(t));last=t
            previous=value
        prev_time=t
    return events,unknown_edges


def evaluate(out=OUT):
    frozen=metric_freeze(out);manifest=json.loads((out/'metrics_manifest.json').read_text())
    verify_selection(out)
    prices=json.loads((out/'download_manifest.json').read_text())
    if manifest['errors'] or any(manifest[k]!=v for k,v in frozen.items()) or prices['failures']:
        raise ValueError('incomplete_or_changed_history')
    if manifest['jobs_sha256']!=digest((out/'metrics_jobs.json').read_bytes()):raise ValueError('metrics_jobs_changed')
    if manifest['selection_manifest_sha256']!=digest((out/'selection_manifest.json').read_bytes()):raise ValueError('selection_changed')
    price_proofs={r['symbol']:r for r in prices['coverage']}
    metric_proofs={r['symbol']:r for r in manifest['coverage']}
    rows=[];coverage=[]
    for path in sorted((out/'features').glob('*.parquet')):
        symbol=path.stem;f=pd.read_parquet(path).set_index('open_time')
        if not f.p1.any():continue
        mpath=out/'metrics'/f'{symbol}.parquet';proof=metric_proofs.get(symbol,{})
        if proof.get('rows',0):
            if digest(mpath.read_bytes())!=proof['parquet_sha256']:raise ValueError('metrics_cache_changed')
            metrics=pd.read_parquet(mpath)
        else:metrics=pd.DataFrame(columns=['timestamp','oi','ls'])
        c,m=conditions(f,metrics);times,unknown_edges=nullable_edges(c)
        coverage.append(dict(symbol=symbol,p1_hours=int(f.p1.sum()),
            known_p1_hours=int((f.p1&m.known).sum()),unknown_p1_hours=int((f.p1&c.isna()).sum()),
            unknown_edge_suppressions=unknown_edges,g1_events=len(times)))
        ppath=out/'1h'/f'{symbol}.parquet'
        if digest(ppath.read_bytes())!=price_proofs[symbol]['parquet_sha256']:raise ValueError('price_cache_changed')
        bars=validate(pd.read_parquet(ppath),HOUR)
        for t in times:
            value=f.loc[t];metric=m.loc[t]
            event=dict(symbol=symbol,rule='g1',bar_open_ms=t,decision_ms=t+HOUR,
                       rank=int(value['rank']),universe_n=int(value.universe_n),
                       return_24h=float(value.return_24h),volume_ratio=float(value.volume_ratio),
                       oi_change_1h=float(metric.oi_change),global_account_ls=float(metric.ls))
            rows.append(price_outcome(event,bars))
    groups=defaultdict(list);years=defaultdict(list)
    for row in rows:
        if row['partition'] is not None:groups[f"{row['partition']}/g1/LONG"].append(row)
        years[str(pd.Timestamp(row['entry_time'],unit='ms',tz='UTC').year)].append(row)
    summaries={k:summarize(v) for k,v in sorted(groups.items())}
    known=sum(r['known_p1_hours'] for r in coverage);total=sum(r['p1_hours'] for r in coverage)
    report=dict(**frozen,metrics_manifest_sha256=digest((out/'metrics_manifest.json').read_bytes()),
        summaries=summaries,yearly={k:summarize(v) for k,v in sorted(years.items())},
        coverage=coverage,known_candidate_hours=known,total_candidate_hours=total,
        candidate_coverage_pct=100*known/total if total else None,
        minute_followup_gate=gate(summaries,'g1'),forward_oos=False,
        matched_subset_only=True,historical_publication_lag='unknown',activation='NONE_RESEARCH_ONLY')
    write_json(out/'g1_results.json',report)
    write_json(out/'g1_events.json',sorted(rows,key=lambda r:(r['entry_time'],r['symbol'])))
    print(json.dumps(dict(candidate_coverage_pct=report['candidate_coverage_pct'],summaries=summaries),indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('download','retry','refresh-hashes','evaluate'))
    p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=12)
    args=p.parse_args()
    if not 1<=args.workers<=16:p.error('workers must be 1..16')
    if args.command=='download':raise SystemExit(download(args.out,args.workers))
    if args.command=='retry':raise SystemExit(retry_errors(args.out,args.workers))
    if args.command=='refresh-hashes':refresh_parquet_hashes(args.out);raise SystemExit(0)
    evaluate(args.out)
