"""Fixed AMD/POC baseline on complete OHLCV histories, never live alerts."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import statistics as st
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import requests

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.amd_poc import Rules, simulate, touches
from research.download_data import SYMBOLS, MONTHS

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'research/data/amd-poc-baseline-2026-10-03'
PROTOCOL=Path(__file__).with_name('PREREG_AMD_POC.md')
START=1719792000000
BOUNDARY=1767225600000
END=1782864000000
COLS=('open_time','open','high','low','close','volume')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_month(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names=archive.namelist()
        if len(names)!=1 or archive.testzip() is not None:
            raise ValueError('invalid_zip')
        with archive.open(names[0]) as file:
            frame=pd.read_csv(file,header=None)
    if len(frame.columns)!=12:
        raise ValueError('invalid_kline_columns')
    if str(frame.iloc[0,0])=='open_time':
        frame=frame.iloc[1:].copy()
    numeric=frame.iloc[:,:7].apply(pd.to_numeric,errors='raise')
    unit=1000 if int(numeric.iloc[:,0].max())>10**14 else 1
    if not ((numeric.iloc[:,6]//unit)-(numeric.iloc[:,0]//unit)).eq(900_000-1).all():
        raise ValueError('invalid_kline_close_time')
    frame=numeric.iloc[:,:6].copy()
    frame.columns=COLS
    frame['open_time']=frame['open_time']//unit
    frame['open_time']=frame['open_time'].astype('int64')
    return frame


def month_job(folder,contract,month):
    filename=f'{contract}-15m-{month}.zip'; path=folder/contract/filename
    proof=path.with_suffix('.zip.CHECKSUM')
    if path.exists() and proof.exists():
        raw=path.read_bytes(); check=proof.read_text(encoding='utf-8'); status='cached'
    else:
        url=f'https://data.binance.vision/data/futures/um/monthly/klines/{contract}/15m/{filename}'
        for attempt in range(3):
            try:
                response=requests.get(url,timeout=35)
                if response.status_code==404:
                    return contract,month,None,dict(status='missing')
                response.raise_for_status()
                checksum=requests.get(url+'.CHECKSUM',timeout=35); checksum.raise_for_status()
                raw=response.content; check=checksum.text; break
            except requests.RequestException:
                if attempt==2:
                    raise
                time.sleep(attempt+1)
        status='downloaded'
    tokens=check.split(); digest=hashlib.sha256(raw).hexdigest()
    if len(tokens)!=2 or tokens[0].lower()!=digest or tokens[1].lstrip('*')!=filename:
        raise ValueError('checksum_mismatch')
    frame=parse_month(raw)
    dates=pd.to_datetime(frame['open_time'],unit='ms',utc=True).dt.strftime('%Y-%m')
    if not dates.eq(month).all():
        raise ValueError('archive_month_mismatch')
    validate(frame,900_000)
    if status=='downloaded':
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw); proof.write_text(check,encoding='utf-8')
    return contract,month,frame,dict(status=status,sha256=digest,rows=len(frame))


def validate(frame,step):
    bars=frame.loc[:,COLS].to_numpy(dtype=np.float64)
    if not len(bars) or not np.isfinite(bars).all():
        raise ValueError('missing_or_nonfinite')
    t,o,h,l,c,v=bars.T
    if (np.any(t%step) or np.any(t[1:]<=t[:-1]) or np.any(l<=0) or np.any(v<0)
            or np.any(l>np.minimum(o,c)) or np.any(h<np.maximum(o,c))):
        raise ValueError('invalid_ohlcv')
    return bars


def download(folder,mapping):
    tasks=[(mapping[s],m) for s in SYMBOLS for m in MONTHS]
    frames={}; manifest=[]; failures=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures={pool.submit(month_job,folder/'zip15m',contract,month):(contract,month) for contract,month in tasks}
        for done,future in enumerate(as_completed(futures),1):
            contract,month=futures[future]
            try:
                _,_,frame,meta=future.result()
                manifest.append(dict(contract=contract,month=month,**meta))
                if frame is not None:
                    frames.setdefault(contract,{})[month]=frame
            except Exception as exc:
                failures.append(dict(contract=contract,month=month,reason=type(exc).__name__))
            if done%25==0 or done==len(tasks):
                print(f'15m archives {done}/{len(tasks)} failures={len(failures)}',flush=True)
    target=folder/'15m'; target.mkdir(parents=True,exist_ok=True)
    for contract,months in frames.items():
        pd.concat([months[m] for m in sorted(months)],ignore_index=True).to_parquet(target/f'{contract}.parquet',index=False)
    (folder/'download_manifest.json').write_text(json.dumps(dict(source='official_binance_monthly_um_15m',
        files=sorted(manifest,key=lambda r:(r['contract'],r['month'])),failures=failures),indent=2),encoding='utf-8')
    return len(failures)


def stats(rows,cutoff=END):
    closed=[r for r in rows if r['status'] in ('TP','SL','SL_GAP','AMBIGUOUS_SL')]
    n=len(closed); days=len({r['entry_time']//86_400_000 for r in closed})
    complete=[r for r in rows if r.get('personal',{}).get('status')=='complete'
              and r['entry_time']+86_400_000<=cutoff]
    result=dict(n_total=len(rows),n_closed=n,statuses=dict(Counter(r['status'] for r in rows)),
        event_days=days,small_sample=n<30 or days<28,
        mean_gross_pct=st.mean(r['gross_pct'] for r in closed) if n else None,
        median_gross_pct=st.median(r['gross_pct'] for r in closed) if n else None,
        mean_net20_ex_funding_pct=st.mean(r['net20_ex_funding_pct'] for r in closed) if n else None,
        mean_net40_ex_funding_pct=st.mean(r['net40_ex_funding_pct'] for r in closed) if n else None,
        mean_net20_ex_funding_r=st.mean(r['net20_ex_funding_r'] for r in closed) if n else None,
        net20_win_rate_pct=100*sum(r['net20_ex_funding_pct']>0 for r in closed)/n if n else None,
        tp_first_lower_pct=100*sum(r['status']=='TP' for r in closed)/n if n else None,
        tp_first_upper_pct=100*sum(r['status'] in ('TP','AMBIGUOUS_SL') for r in closed)/n if n else None,
        median_stop_distance_pct=st.median(r['risk_pct'] for r in closed) if n else None,
        median_tp_distance_pct=st.median(100*abs(r['target']/r['entry']-1) for r in closed) if n else None,
        worst_gross_pct=min((r['gross_pct'] for r in closed),default=None),
        median_hold_minutes=st.median((r['exit_time']-r['entry_time'])/60000 for r in closed) if n else None,
        personal_n=len(complete),personal={})
    for level in (2,3,5,10):
        hits=[r['personal']['targets'][str(level)] for r in complete if r['personal']['targets'][str(level)]['hit']]
        result['personal'][str(level)]=dict(hits=len(hits),n=len(complete),
            rate_pct=100*len(hits)/len(complete) if complete else None,
            median_pre_hit_mae_pct=st.median(h['mae_including_hit_bar_pct'] for h in hits) if hits else None,
            median_minutes_upper=st.median(h['minutes_upper'] for h in hits) if hits else None)
    result['median_mfe_24h_pct']=st.median(r['personal']['mfe_pct'] for r in complete) if complete else None
    result['median_mae_24h_pct']=st.median(r['personal']['mae_pct'] for r in complete) if complete else None
    result['mean_net40_week_block_ci95']=week_block_ci(closed)
    return result


def week_block_ci(rows):
    """Same-week coin outcomes stay together; descriptive, not selection-adjusted."""
    days={r['entry_time']//86_400_000 for r in rows}
    if len(rows)<30 or len(days)<28:
        return None
    first=min(days); blocks={}
    for row in rows:
        blocks.setdefault((row['entry_time']//86_400_000-first)//7,[]).append(row['net40_ex_funding_pct'])
    totals=np.array([sum(block) for block in blocks.values()]); sizes=np.array([len(block) for block in blocks.values()])
    draws=np.random.default_rng(20261003).integers(0,len(totals),size=(2000,len(totals)))
    means=totals[draws].sum(axis=1)/sizes[draws].sum(axis=1)
    return list(map(float,np.quantile(means,[.025,.975])))


def evaluate_files(source,paths,mapping,tf,rules):
    step={'1h':3_600_000,'15m':900_000}[tf]
    all_rows=[]; data=[]; totals=Counter(); rejects=Counter()
    for i,path in enumerate(paths,1):
        symbol=path.stem; contract=mapping.get(symbol,symbol)
        frame=pd.read_parquet(path,columns=list(COLS))
        frame=frame[(frame.open_time>=START)&(frame.open_time<END)]
        bars=validate(frame,step)
        trades,counts,rejected,gaps=simulate(bars,step,rules)
        data.append(dict(file=str(path.relative_to(source)),sha256=sha(path),contract=contract,
            rows=len(bars),gap_count=gaps,first_ms=int(bars[0,0]),last_ms=int(bars[-1,0]),
            full_calendar=len(bars)==(END-START)//step and int(bars[0,0])==START and int(bars[-1,0])+step==END))
        for trade in trades:
            trade['symbol']=contract; trade['tf']=tf
            trade['personal']=touches(bars,trade,step)
            all_rows.append(trade)
        totals.update(counts); rejects.update(rejected)
        if i%5==0 or i==len(paths):
            print(f'{tf} symbols {i}/{len(paths)} positions={len(all_rows)}',flush=True)
    groups={}
    for direction in ('LONG','SHORT','BOTH'):
        selected=[r for r in all_rows if direction=='BOTH' or r['direction']==direction]
        groups[direction]=dict(all=stats(selected),
            discovery=stats([r for r in selected if r['entry_time']<BOUNDARY and r.get('exit_time',END)<BOUNDARY],BOUNDARY),
            control=stats([r for r in selected if r['entry_time']>=BOUNDARY]),
            purged_at_boundary=sum(r['entry_time']<BOUNDARY<=r.get('exit_time',END) for r in selected))
    quarters={}
    for row in all_rows:
        day=datetime.fromtimestamp(row['entry_time']/1000,timezone.utc)
        quarters.setdefault(f'{day.year}Q{(day.month-1)//3+1}',[]).append(row)
    return dict(tf=tf,n_symbols=len(paths),source_files=data,counts=dict(totals),rejected=dict(rejects),
                groups=groups,quarters={q:stats(v) for q,v in sorted(quarters.items())},rows=all_rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dir',type=Path,default=OUTPUT)
    p.add_argument('--tf',choices=('1h','15m'),default='1h')
    p.add_argument('--download',action='store_true')
    args=p.parse_args(); args.dir.mkdir(parents=True,exist_ok=True)
    manifest_path=ROOT/'research/data/manifest_um89.json'
    mapping=json.loads(manifest_path.read_text(encoding='utf-8'))['contract_map']
    rules=Rules(); frozen=args.dir/'frozen_baseline.json'
    expected=dict(rules=asdict(rules),config_hash=rules.config_hash,protocol_sha256=sha(PROTOCOL),
        source_manifest_sha256=sha(manifest_path),primary='15m/core30',secondary='1h/existing89')
    if frozen.exists():
        if json.loads(frozen.read_text(encoding='utf-8'))!=expected:
            raise ValueError('baseline_changed_start_new_study')
    else:
        frozen.write_text(json.dumps(expected,sort_keys=True,indent=2),encoding='utf-8')
    if args.download:
        if download(args.dir,mapping):
            return 1
    if args.tf=='1h':
        source=ROOT/'research/data/um'; paths=sorted(source.glob('*.parquet'))
    else:
        source=args.dir/'15m'; paths=[source/f'{mapping[s]}.parquet' for s in SYMBOLS]
    if not paths or any(not path.exists() for path in paths):
        raise ValueError('missing_baseline_input')
    report=evaluate_files(source,paths,mapping,args.tf,rules)
    report.update(schema_version='amd-poc-baseline-v1',config_hash=rules.config_hash,
                  engine_sha256=sha(Path(__file__).with_name('amd_poc.py')),
                  runner_sha256=sha(Path(__file__)),protocol_sha256=sha(PROTOCOL),
                  funding_cost_status='not_modeled',interpretation='Fixed retrospective baseline; not new OOS.')
    (args.dir/f'results_{args.tf}.json').write_text(json.dumps(report,ensure_ascii=True,sort_keys=True,indent=2),encoding='utf-8')
    for direction,groups in report['groups'].items():
        s=groups['control']
        print(args.tf,direction,'control N',s['n_closed'],'TP%',s['tp_first_lower_pct'],
              'net20',s['mean_net20_ex_funding_pct'],'TP2/24h',s['personal']['2']['rate_pct'],flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
