"""Point-in-time archived contracts, including delisted names; never a bot import."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.eval_amd_poc import COLS, validate

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research/data/historical-universe-2026-10-05'
PROTOCOL = Path(__file__).with_name('PREREG_HISTORICAL_GAINERS_2026-10-05.md')
BUCKET = 'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision'
PREFIX = 'data/futures/um/monthly/klines/'
NS = {'s': 'http://s3.amazonaws.com/doc/2006-03-01/'}
HOUR = 3_600_000
START = int(pd.Timestamp('2019-09-01', tz='UTC').timestamp()*1000)
END = int(pd.Timestamp('2026-10-01', tz='UTC').timestamp()*1000)
CONTRACT = re.compile(r'^[A-Z0-9]+USDT$')
_HTTP = threading.local()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False), encoding='utf-8')


def get(url, **kwargs):
    if not hasattr(_HTTP, 'session'):
        _HTTP.session = requests.Session()
    for attempt in range(3):
        try:
            response = _HTTP.session.get(url, timeout=40, **kwargs)
            if response.status_code == 404:
                return response
            response.raise_for_status()
            return response
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(attempt+1)


def parse_listing(raw):
    tree = ET.fromstring(raw)
    flag = tree.findtext('s:IsTruncated', namespaces=NS)
    if tree.tag != '{'+NS['s']+'}ListBucketResult' or flag not in ('true','false'):
        raise ValueError('invalid_listing_response')
    prefixes = [r.text for r in tree.findall('s:CommonPrefixes/s:Prefix', NS)]
    keys = [r.text for r in tree.findall('s:Contents/s:Key', NS)]
    truncated = flag == 'true'
    marker = tree.findtext('s:NextMarker', namespaces=NS)
    if truncated and not marker:
        marker = max(keys) if keys else None
    if truncated and not marker:
        raise ValueError('missing_pagination_marker')
    return prefixes, keys, truncated, marker


def list_prefix(prefix, delimiter=None):
    marker = None
    prefixes, keys, proofs = [], [], []
    while True:
        params = {'prefix': prefix, 'max-keys': 1000}
        if delimiter:
            params['delimiter'] = delimiter
        if marker:
            params['marker'] = marker
        response = get(BUCKET, params=params)
        response.raise_for_status()
        p, k, more, next_marker = parse_listing(response.content)
        if any(not x.startswith(prefix) for x in p+k):
            raise ValueError('listing_outside_prefix')
        prefixes.extend(p); keys.extend(k)
        proofs.append(digest(response.content))
        if not more:
            return sorted(set(prefixes)), sorted(set(keys)), proofs
        if marker is not None and next_marker <= marker:
            raise ValueError('nonprogressing_pagination')
        marker = next_marker


def monthly_keys(keys, symbol):
    pattern = re.compile(re.escape(PREFIX+symbol+'/1h/'+symbol+'-1h-')+r'(\d{4}-\d{2})\.zip$')
    result = []
    for key in keys:
        match = pattern.fullmatch(key)
        if match and '2019-09' <= match[1] <= '2026-09':
            result.append(dict(key=key, month=match[1]))
    return sorted(result, key=lambda r: r['month'])


def freeze(out):
    value = dict(protocol_sha256=digest(PROTOCOL.read_bytes()), declared_date='2026-10-05',
                 start_ms=START, end_ms=END, source='official_binance_archive',
                 selection='archived_usdt_contracts_no_current_exchange_info')
    file = out/'frozen.json'
    if file.exists() and json.loads(file.read_text()) != value:
        raise ValueError('protocol_changed_start_a_new_study')
    write_json(file, value)
    return value


def inventory(out=OUT, workers=12):
    frozen = freeze(out)
    file = out/'inventory.json'
    if file.exists():
        value = json.loads(file.read_text())
        if value['protocol_sha256'] != frozen['protocol_sha256']:
            raise ValueError('inventory_protocol_mismatch')
        if not value['failures']:
            return value
    folders, _, proofs = list_prefix(PREFIX, '/')
    symbols = sorted(p[len(PREFIX):-1] for p in folders if CONTRACT.fullmatch(p[len(PREFIX):-1]))
    if not symbols:
        raise ValueError('empty_contract_inventory')
    result, failures = [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(list_prefix, PREFIX+s+'/1h/'): s for s in symbols}
        for n, future in enumerate(as_completed(jobs), 1):
            symbol = jobs[future]
            try:
                _, keys, sha = future.result()
                result.append(dict(symbol=symbol, files=monthly_keys(keys, symbol), listing_sha256=sha))
            except Exception as exc:
                failures.append(dict(symbol=symbol, error=type(exc).__name__))
            if n % 50 == 0 or n == len(jobs):
                print(f'inventory {n}/{len(jobs)} errors={len(failures)}', flush=True)
    value = dict(**frozen, folders=len(folders), usdt_folders=len(symbols),
                 root_listing_sha256=proofs, failures=sorted(failures, key=lambda r:r['symbol']),
                 symbols=sorted(result, key=lambda r:r['symbol']),
                 limitation='archive_presence_not_historical_TRADING_or_publication_time')
    write_json(file, value)
    return value


def verified_zip(key, out, seed=None):
    path = out/'zip'/key
    proof = path.with_suffix('.zip.CHECKSUM')
    if seed and not path.exists():
        candidate = seed/'zip'/key
        if candidate.exists() and candidate.with_suffix('.zip.CHECKSUM').exists():
            path, proof = candidate, candidate.with_suffix('.zip.CHECKSUM')
    if path.exists() and proof.exists():
        raw, checksum, status = path.read_bytes(), proof.read_text(encoding='utf-8'), 'cache'
    else:
        url = 'https://data.binance.vision/'+key
        response = get(url)
        if response.status_code == 404:
            return None, dict(status='missing_404')
        check = get(url+'.CHECKSUM'); check.raise_for_status()
        raw, checksum, status = response.content, check.text, 'download'
    tokens = checksum.split()
    sha = digest(raw)
    if len(tokens) != 2 or tokens[0].lower() != sha or tokens[1].lstrip('*') != Path(key).name:
        raise ValueError('checksum_mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.namelist()) != 1 or archive.testzip() is not None:
            raise ValueError('invalid_zip')
    if status == 'download':
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw); proof.write_text(checksum, encoding='utf-8')
    return raw, dict(status=status, sha256=sha, bytes=len(raw))


def parse_hourly(raw, month):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        with archive.open(archive.namelist()[0]) as stream:
            frame = pd.read_csv(stream, header=None)
    if frame.shape[1] != 12 or frame.empty:
        raise ValueError('invalid_columns')
    if str(frame.iloc[0,0]) == 'open_time':
        frame = frame.iloc[1:]
    numeric = frame.iloc[:,:8].apply(pd.to_numeric, errors='raise')
    unit = 1000 if numeric.iloc[:,0].max() > 10**14 else 1
    if not ((numeric.iloc[:,6]//unit)-(numeric.iloc[:,0]//unit)).eq(HOUR-1).all():
        raise ValueError('invalid_close_times')
    result = numeric.iloc[:,:6].copy(); result.columns = COLS
    result['open_time'] = (result['open_time']//unit).astype('int64')
    result['quote_volume'] = numeric.iloc[:,7].to_numpy()
    validate(result, HOUR)
    if not np.isfinite(result.quote_volume).all() or (result.quote_volume < 0).any():
        raise ValueError('invalid_quote_volume')
    if not pd.to_datetime(result.open_time,unit='ms',utc=True).dt.strftime('%Y-%m').eq(month).all():
        raise ValueError('month_mismatch')
    return result


def download_symbol(row, out):
    parts, records, failures = [], [], []
    for job in row['files']:
        try:
            raw, meta = verified_zip(job['key'], out)
            if raw is None:
                failures.append(dict(**job, error='listed_but_missing_404'))
                continue
            frame = parse_hourly(raw, job['month'])
            parts.append(frame); records.append(dict(**job, **meta, rows=len(frame)))
        except Exception as exc:
            failures.append(dict(**job, error=type(exc).__name__))
    coverage = dict(symbol=row['symbol'], rows=0)
    if parts:
        frame = pd.concat(parts,ignore_index=True).sort_values('open_time').reset_index(drop=True)
        validate(frame,HOUR)
        path = out/'1h'/f"{row['symbol']}.parquet"; path.parent.mkdir(parents=True,exist_ok=True)
        frame.to_parquet(path,index=False)
        coverage.update(rows=len(frame),first_ms=int(frame.open_time.min()),last_ms=int(frame.open_time.max()),
                        gaps=int((frame.open_time.diff().dropna()!=HOUR).sum()),parquet_sha256=digest(path.read_bytes()))
    return coverage, records, failures


def download(out=OUT, workers=12):
    inv = inventory(out,workers)
    if inv['failures']:
        raise ValueError('incomplete_inventory')
    symbols = [r for r in inv['symbols'] if r['files']]
    coverage, files, failures = [], [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(download_symbol,r,out):r['symbol'] for r in symbols}
        for n,future in enumerate(as_completed(jobs),1):
            symbol=jobs[future]
            try:
                c,f,e=future.result(); coverage.append(c); files.extend(f)
                failures.extend(dict(symbol=symbol,**r) for r in e)
            except Exception as exc:
                failures.append(dict(symbol=symbol,error=type(exc).__name__))
            if n%10==0 or n==len(jobs):
                print(f'1h contracts {n}/{len(jobs)} ZIPs={len(files)} errors={len(failures)}',flush=True)
                write_json(out/'download_progress.json',dict(completed_contracts=n,total_contracts=len(jobs),
                    completed_zip_files=len(files),errors=len(failures),running=n<len(jobs)))
    result=dict(protocol_sha256=inv['protocol_sha256'],inventory_sha256=digest((out/'inventory.json').read_bytes()),
                coverage=sorted(coverage,key=lambda r:r['symbol']),files=sorted(files,key=lambda r:r['key']),
                failures=sorted(failures,key=lambda r:(r['symbol'],r.get('key',''))),
                total_bars=sum(r['rows'] for r in coverage),zip_bytes=sum(r['bytes'] for r in files))
    write_json(out/'download_manifest.json',result)
    return len(failures)


def features(frame):
    """Past-only, exactly 25 contiguous observations; no fill across delist/gaps."""
    data=frame.set_index('open_time').sort_index()
    valid=data.index.to_series().diff().eq(HOUR).rolling(24,min_periods=24).sum().eq(24)
    result=pd.DataFrame(index=data.index)
    result['return_24h']=(data.close/data.close.shift(24)-1).where(valid)
    median=data.quote_volume.shift(1).rolling(24,min_periods=24).median()
    result['volume_ratio']=(data.quote_volume/median).where(valid & median.gt(0))
    return result


def ranks(returns):
    """Unique top-N deterministic ties, not post-hoc winners of the whole period."""
    return returns.reindex(sorted(returns.columns),axis=1).rank(axis=1,ascending=False,method='first')


def edge_times(condition):
    previous=False; last=None; result=[]; previous_time=None
    for t,value in condition.items():
        value=bool(value)
        if previous_time is not None and t-previous_time!=HOUR:
            previous=False
        if value and not previous and (last is None or t-last>=24*HOUR):
            result.append(int(t)); last=t
        previous=value; previous_time=t
    return result


def prepare(out=OUT):
    frozen=freeze(out)
    manifest=json.loads((out/'download_manifest.json').read_text())
    if manifest['protocol_sha256']!=frozen['protocol_sha256'] or manifest['failures']:
        raise ValueError('incomplete_or_changed_price_history')
    panel={}
    for row in manifest['coverage']:
        if not row['rows']:
            continue
        path=out/'1h'/f"{row['symbol']}.parquet"
        if digest(path.read_bytes())!=row['parquet_sha256']:
            raise ValueError('price_cache_changed')
        panel[row['symbol']]=features(pd.read_parquet(path))
    returns=pd.DataFrame({s:f.return_24h for s,f in panel.items()})
    ranking=ranks(returns); counts=returns.notna().sum(axis=1)
    event_rows=[]; metric_days=set(); feature_proofs=[]
    target=out/'features'; target.mkdir(parents=True,exist_ok=True)
    for s,f in sorted(panel.items()):
        f['rank']=ranking[s].reindex(f.index); f['universe_n']=counts.reindex(f.index)
        f['p0']=(f.return_24h>=.05)&(f['rank']<=10)
        f['p1']=f.p0&(f.volume_ratio>=2)
        feature_file=target/f'{s}.parquet'
        f.reset_index().to_parquet(feature_file,index=False)
        feature_proofs.append(dict(symbol=s,sha256=digest(feature_file.read_bytes())))
        for rule in ('p0','p1'):
            for t in edge_times(f[rule]):
                row=f.loc[t]
                event_rows.append(dict(symbol=s,rule=rule,bar_open_ms=t,decision_ms=t+HOUR,
                                       rank=int(row['rank']),universe_n=int(row.universe_n),
                                       return_24h=float(row.return_24h),volume_ratio=float(row.volume_ratio)
                                       if pd.notna(row.volume_ratio) else None))
        # All possible full G1 conditions, not only P1 edge events: OI/LS can
        # become true later while P1 remains true. Include prior context day.
        for t in f.index[f.p1]:
            day=int(t)//86_400_000*86_400_000
            metric_days.add((s,day)); metric_days.add((s,day-86_400_000))
    counts.rename('eligible_contracts').to_frame().reset_index(names='bar_open_ms').to_parquet(out/'universe_counts.parquet',index=False)
    write_json(out/'price_events.json',sorted(event_rows,key=lambda r:(r['decision_ms'],r['symbol'],r['rule'])))
    write_json(out/'metrics_jobs.json',[dict(symbol=s,date=pd.Timestamp(t,unit='ms',tz='UTC').strftime('%Y-%m-%d'))
                                      for s,t in sorted(metric_days)])
    write_json(out/'selection_manifest.json',dict(protocol_sha256=frozen['protocol_sha256'],
              contracts=len(panel),events=dict(Counter(r['rule'] for r in event_rows)),
              feature_files=feature_proofs,
              price_events_sha256=digest((out/'price_events.json').read_bytes()),
              metrics_jobs_sha256=digest((out/'metrics_jobs.json').read_bytes()),
              candidate_metrics_days=len(metric_days),
              first_eligible_ms=int(counts.index[counts.gt(0)][0]),
              last_eligible_ms=int(counts.index[counts.gt(0)][-1]),
              min_hour_universe=int(counts[counts.gt(0)].min()),max_hour_universe=int(counts.max()),
              event_definition='closed_hour_past_24h_top10_no_future_selection'))
    print(f'selection contracts={len(panel)} events={len(event_rows)} metric_days={len(metric_days)}',flush=True)


def verify_selection(out):
    frozen=freeze(out)
    selection=json.loads((out/'selection_manifest.json').read_text())
    if selection['protocol_sha256']!=frozen['protocol_sha256']:
        raise ValueError('selection_protocol_changed')
    for name in ('price_events','metrics_jobs'):
        if digest((out/f'{name}.json').read_bytes())!=selection[f'{name}_sha256']:
            raise ValueError('selection_cache_changed')
    for row in selection['feature_files']:
        if digest((out/'features'/f"{row['symbol']}.parquet").read_bytes())!=row['sha256']:
            raise ValueError('feature_cache_changed')
    return selection


def status(out=OUT):
    inv_path=out/'inventory.json'; manifest_path=out/'download_manifest.json'
    inv=json.loads(inv_path.read_text()) if inv_path.exists() else None
    manifest=json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    zips=list((out/'zip'/PREFIX).rglob('*.zip')) if (out/'zip'/PREFIX).exists() else []
    value=dict(source='official_binance_archive',live_strategy_changes=False,
        inventory_ready=bool(inv and not inv['failures']),
        inventory_contracts=len(inv['symbols']) if inv else 0,
        expected_hourly_zip_files=sum(len(r['files']) for r in inv['symbols']) if inv else None,
        cached_hourly_zips_with_proof=sum(p.with_suffix('.zip.CHECKSUM').exists() for p in zips),
        completed_price_contracts=len(list((out/'1h').glob('*.parquet'))),
        download_finished=manifest is not None,
        download_errors=len(manifest['failures']) if manifest else None,
        selection_ready=(out/'selection_manifest.json').exists(),
        price_amd_results_ready=(out/'results.json').exists(),
        g1_metrics_ready=(out/'metrics_manifest.json').exists(),
        g1_results_ready=(out/'g1_results.json').exists())
    return value


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('inventory','download','prepare','status'))
    parser.add_argument('--out',type=Path,default=OUT)
    parser.add_argument('--workers',type=int,default=12)
    args=parser.parse_args()
    if not 1<=args.workers<=16:
        parser.error('workers must be 1..16')
    if args.command=='status':
        print(json.dumps(status(args.out),indent=2));return 0
    if args.command=='inventory':
        value=inventory(args.out,args.workers)
        print(json.dumps(dict(folders=value['folders'],usdt_folders=value['usdt_folders'],
            contracts_with_history=sum(bool(r['files']) for r in value['symbols']),
            monthly_zips=sum(len(r['files']) for r in value['symbols']),errors=len(value['failures']))))
        return int(bool(value['failures']))
    if args.command=='download':
        return int(bool(download(args.out,args.workers)))
    prepare(args.out)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
