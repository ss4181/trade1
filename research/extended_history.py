"""Checksum-verified long-history research; no bot imports, secrets or orders."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.amd_poc import Rules, simulate, touches
from research.download_data import SYMBOLS
from research.eval_amd_poc import stats, validate, COLS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research/data/extended-history-2026-10-03'
PROTOCOL = Path(__file__).with_name('PREREG_EXTENDED_ENTRY_2026-10-03.md')
STEP = {'5m': 300_000, '15m': 900_000, '1h': 3_600_000, '1d': 86_400_000}
BASELINE_HASH = 'bdd21c10689a49ec9375ad3e5ae3a8c669a6844cbeb46d0d09cbc691e80437a5'
PARTITIONS = [('long_history', '2021-10-01', '2024-07-01'),
              ('previously_seen', '2024-07-01', '2026-07-01'),
              ('recent_control', '2026-07-01', '2026-10-01')]


def stamp(text):
    return int(pd.Timestamp(text, tz='UTC').timestamp()*1000)


def months(start='2021-10', end='2026-09'):
    return [str(p) for p in pd.period_range(start, end, freq='M')]


def parse_zip(raw, step):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.namelist()) != 1 or archive.testzip() is not None:
            raise ValueError('invalid_zip')
        with archive.open(archive.namelist()[0]) as stream:
            frame = pd.read_csv(stream, header=None)
    if len(frame.columns) != 12 or not len(frame):
        raise ValueError('invalid_columns')
    if str(frame.iloc[0, 0]) == 'open_time':
        frame = frame.iloc[1:]
    numeric = frame.iloc[:, :7].apply(pd.to_numeric, errors='raise')
    unit = 1000 if numeric.iloc[:, 0].max() > 10**14 else 1
    if not ((numeric.iloc[:, 6]//unit)-(numeric.iloc[:, 0]//unit)).eq(step-1).all():
        raise ValueError('invalid_close_times')
    out = numeric.iloc[:, :6].copy()
    out.columns = COLS
    out['open_time'] = (out['open_time']//unit).astype('int64')
    validate(out, step)
    return out


def archive_job(market, symbol, interval, month, out=OUT, frequency='monthly'):
    name = f'{symbol}-{interval}-{month}.zip'
    path = out/'zip'/market/interval/symbol/name
    proof = path.with_suffix('.zip.CHECKSUM')
    if path.exists() and proof.exists():
        raw, check, status = path.read_bytes(), proof.read_text(encoding='utf-8'), 'cache'
    else:
        base = 'futures/um' if market == 'um' else 'spot'
        url = f'https://data.binance.vision/data/{base}/{frequency}/klines/{symbol}/{interval}/{name}'
        for attempt in range(3):
            try:
                response = requests.get(url, timeout=45)
                if response.status_code == 404:
                    return None, {'status': 'missing_404'}
                response.raise_for_status()
                checksum = requests.get(url+'.CHECKSUM', timeout=35)
                checksum.raise_for_status()
                raw, check, status = response.content, checksum.text, 'download'
                break
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(attempt+1)
    digest = hashlib.sha256(raw).hexdigest()
    tokens = check.split()
    if len(tokens) != 2 or tokens[0].lower() != digest or tokens[1].lstrip('*') != name:
        raise ValueError('checksum_mismatch')
    frame = parse_zip(raw, STEP[interval])
    date_format = '%Y-%m-%d' if frequency == 'daily' else '%Y-%m'
    if not pd.to_datetime(frame.open_time, unit='ms', utc=True).dt.strftime(date_format).eq(month).all():
        raise ValueError('month_mismatch')
    if status == 'download':
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        proof.write_text(check, encoding='utf-8')
    return frame, {'status': status, 'sha256': digest, 'bytes': len(raw), 'rows': len(frame)}


def resample(frame, target, base=300_000):
    """Only aligned and contiguous complete groups. Do not forward-fill gaps."""
    if target == base:
        return frame.copy()
    data = frame.copy()
    data['bucket'] = data.open_time//target*target
    grouped = data.groupby('bucket', sort=True)
    result = grouped.agg(open=('open', 'first'), high=('high', 'max'),
        low=('low', 'min'), close=('close', 'last'), volume=('volume', 'sum'),
        n=('open_time', 'size'), first=('open_time', 'first'), last=('open_time', 'last'))
    keep = ((result.n == target//base) & (result['first'] == result.index)
            & (result['last'] == result.index+target-base))
    return result.loc[keep, ['open','high','low','close','volume']].reset_index().rename(columns={'bucket':'open_time'})


def download(out=OUT):
    mapping = {s: '1000PEPEUSDT' if s == 'PEPEUSDT' else s for s in SYMBOLS}
    out.mkdir(parents=True, exist_ok=True)
    frozen = dict(protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        config_hash=Rules().config_hash, contracts=[mapping[s] for s in SYMBOLS],
        months=months(), declared_date='2026-10-03')
    frozen_path = out/'frozen.json'
    if frozen_path.exists() and json.loads(frozen_path.read_text()) != frozen:
        raise ValueError('protocol_changed_start_a_new_study')
    frozen_path.write_text(json.dumps(frozen,indent=2,sort_keys=True),encoding='utf-8')
    tasks = [('um', mapping[s], '5m', m) for s in SYMBOLS for m in months()]
    tasks += [('spot', s, '1d', m) for s in ('BTCUSDT', 'ETHUSDT') for m in months('2017-01')]
    manifest, frames, failures = [], {}, []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(archive_job, *task, out): task for task in tasks}
        for n, future in enumerate(as_completed(futures), 1):
            market, symbol, interval, month = futures[future]
            try:
                frame, meta = future.result()
                manifest.append(dict(market=market, symbol=symbol, interval=interval, month=month, **meta))
                if frame is not None:
                    frames.setdefault((market,symbol,interval), {})[month] = frame
            except Exception as exc:
                failures.append(dict(market=market, symbol=symbol, interval=interval, month=month, error=type(exc).__name__))
            if n % 50 == 0 or n == len(tasks):
                print(f'archives {n}/{len(tasks)}; errors={len(failures)}', flush=True)
    coverage = []
    for (market,symbol,interval), parts in sorted(frames.items()):
        frame = pd.concat([parts[m] for m in sorted(parts)], ignore_index=True)
        validate(frame, STEP[interval])
        gaps = int((frame.open_time.diff().dropna() != STEP[interval]).sum())
        coverage.append(dict(market=market, symbol=symbol, interval=interval,
            rows=len(frame), first_ms=int(frame.open_time.iloc[0]), last_ms=int(frame.open_time.iloc[-1]),
            gaps=gaps, full_months=len(parts), available_years=len(frame)*STEP[interval]/86_400_000/365.25))
        path = out/market/interval
        path.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path/f'{symbol}.parquet', index=False)
        if interval == '5m':
            for tf in ('15m','1h'):
                path = out/market/tf
                path.mkdir(parents=True, exist_ok=True)
                resample(frame, STEP[tf]).to_parquet(path/f'{symbol}.parquet', index=False)
    out.mkdir(parents=True, exist_ok=True)
    (out/'manifest.json').write_text(json.dumps(dict(protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        source='data.binance.vision', failures=failures, files=sorted(manifest,key=lambda r:(r['market'],r['symbol'],r['month'])),
        coverage=coverage, survivorship_bias=True), indent=2), encoding='utf-8')
    return complete_spot_daily(out)


def complete_spot_daily(out=OUT):
    """Monthly spot archives can lag; fill only with verified official daily ZIPs."""
    file = out/'manifest.json'
    manifest = json.loads(file.read_text())
    for symbol in ('BTCUSDT','ETHUSDT'):
        path = out/'spot/1d'/f'{symbol}.parquet'
        frame = pd.read_parquet(path)
        wanted = set(range(int(frame.open_time.min()),stamp('2026-10-01'),STEP['1d']))-set(frame.open_time)
        parts = [frame]
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(archive_job,'spot',symbol,'1d',
                pd.Timestamp(t,unit='ms',tz='UTC').strftime('%Y-%m-%d'),out,'daily'):t for t in sorted(wanted)}
            for future in as_completed(futures):
                t = futures[future]
                try:
                    daily,meta = future.result()
                    manifest['files'].append(dict(market='spot',symbol=symbol,interval='1d',
                        month=pd.Timestamp(t,unit='ms',tz='UTC').strftime('%Y-%m-%d'),frequency='daily',**meta))
                    if daily is not None:
                        parts.append(daily)
                except Exception as exc:
                    manifest['failures'].append(dict(market='spot',symbol=symbol,date_ms=t,error=type(exc).__name__))
        frame = pd.concat(parts,ignore_index=True).sort_values('open_time')
        validate(frame,STEP['1d'])
        frame.to_parquet(path,index=False)
        for coverage in manifest['coverage']:
            if coverage['market']=='spot' and coverage['symbol']==symbol:
                coverage.update(rows=len(frame),last_ms=int(frame.open_time.max()),
                    gaps=int((frame.open_time.diff().dropna()!=STEP['1d']).sum()),
                    available_years=len(frame)/365.25)
        print(f'{symbol} verified daily coverage {len(frame)} days',flush=True)
    manifest['files'].sort(key=lambda r:(r['market'],r['symbol'],r['month']))
    file.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return len(manifest['failures'])


def btc_regimes(out):
    file = out/'spot/1d/BTCUSDT.parquet'
    frame = pd.read_parquet(file)
    # Shift daily close and SMA before joining event time: today's unfinished
    # daily return can never label an intraday entry.
    sma = frame.close.rolling(200, min_periods=200).mean()
    return {int(t): ('UNKNOWN' if pd.isna(s) else 'BULL' if c>s else 'BEAR')
        for t,c,s in zip(frame.open_time,frame.close.shift(1),sma.shift(1))}


def evaluate_symbol(path, tf, regimes):
    frame = pd.read_parquet(path)
    bars = validate(frame, STEP[tf])
    rows, stages, rejects, gaps = simulate(bars, STEP[tf], Rules())
    for row in rows:
        row['symbol'] = path.stem
        row['personal'] = touches(bars,row,STEP[tf])
        row['regime'] = regimes.get(row['entry_time']//86_400_000*86_400_000, 'UNKNOWN')
    return rows, dict(symbol=path.stem,bars=len(bars),stages=stages,rejects=rejects,gaps=gaps,
        parquet_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def evaluate(out=OUT, timeframes=('5m','15m','1h')):
    if Rules().config_hash != BASELINE_HASH:
        raise ValueError('baseline_changed_start_a_new_study')
    manifest = json.loads((out/'manifest.json').read_text())
    if manifest['protocol_sha256'] != hashlib.sha256(PROTOCOL.read_bytes()).hexdigest():
        raise ValueError('protocol_changed_after_download')
    if manifest['failures']:
        raise ValueError('download_errors_must_be_resolved')
    regimes = btc_regimes(out)
    for tf in timeframes:
        results, audit, all_rows = {}, [], []
        paths = sorted((out/'um'/tf).glob('*.parquet'))
        if len(paths) != 30:
            raise ValueError('incomplete_core30_dataset')
        with ProcessPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(evaluate_symbol,path,tf,regimes):path for path in paths}
            for n,future in enumerate(as_completed(futures),1):
                rows,source = future.result()
                all_rows.extend(rows)
                audit.append(source)
                print(f'{tf} evaluated {n}/30 {source["symbol"]}; events={len(rows)}', flush=True)
        all_rows.sort(key=lambda r:(r['entry_time'],r['symbol'],r['direction']))
        audit.sort(key=lambda r:r['symbol'])
        for label, first, last in PARTITIONS:
            a,b = stamp(first),stamp(last)
            # TP/SL positions spanning the boundary are censored, not selected
            # by knowledge of their future outcome. Personal paths have own gate.
            rows = []
            for row in all_rows:
                if not a <= row['entry_time'] < b:
                    continue
                r = dict(row)
                if r.get('exit_time',b+1) > b:
                    r.update(status='pending', reason='partition_boundary')
                if r['entry_time']+86_400_000 > b:
                    r['personal'] = {'status':'pending_partition'}
                rows.append(r)
            results[label] = {direction: stats([r for r in rows if direction=='BOTH' or r['direction']==direction], b)
                              for direction in ('LONG','SHORT','BOTH')}
            results[label]['regimes'] = {regime: stats([r for r in rows if r['regime']==regime], b)
                                         for regime in ('BULL','BEAR','UNKNOWN')}
        for year in range(2021,2027):
            a,b = stamp(f'{year}-01-01'),min(stamp(f'{year+1}-01-01'),stamp('2026-10-01'))
            rows = []
            for row in all_rows:
                if a<=row['entry_time']<b:
                    r = dict(row)
                    if r.get('exit_time',b+1)>b:
                        r.update(status='pending',reason='year_boundary')
                    if r['entry_time']+86_400_000>b:
                        r['personal']={'status':'pending_partition'}
                    rows.append(r)
            results[str(year)] = stats(rows,b)
        document = dict(schema_version='extended-amd-v1', protocol_sha256=manifest['protocol_sha256'],
            config_hash=Rules().config_hash, funding='not_modeled', timeframe=tf, data_audit=audit,
            partitions=results, historical_not_forward_oos=True, survivorship_bias=True,
            live_enabled=False)
        (out/f'results_{tf}.json').write_text(json.dumps(document,indent=2),encoding='utf-8')
        # Events are stored locally as research records; no hypothetical qty/$.
        (out/f'events_{tf}.jsonl').write_text('\n'.join(json.dumps(r) for r in all_rows)+'\n',encoding='utf-8')
        print(f'{tf} report complete; live_enabled=false', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--evaluate', action='store_true')
    parser.add_argument('--complete-spot-daily', action='store_true')
    parser.add_argument('--out', type=Path, default=OUT)
    parser.add_argument('--timeframes', nargs='+', choices=['5m','15m','1h'], default=['5m','15m','1h'])
    args = parser.parse_args()
    if args.download and download(args.out):
        return 1
    if args.complete_spot_daily and complete_spot_daily(args.out):
        return 1
    if args.evaluate:
        evaluate(args.out,args.timeframes)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
