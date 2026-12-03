"""Offline research inputs only; never imports the live bot or its environment."""
from __future__ import annotations
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import time
import zipfile

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.eval_g2_minutes import load_day as minute_day, aggregate

STEP = 300_000
HOUR = 3_600_000
DAY = 24 * HOUR
HORIZONS = {'S1':24, 'S1+S4':24, 'S2':72, 'S3':4, 'G1_PROXY':4,
            'G1':4, 'G2':24, 'S5':24, 'S6':24}
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / 'research/data/all-execution-2026-10-02'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stamp(value):
    dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('timezone_missing')
    return int(dt.timestamp()*1000)


def valid_contract(value):
    # Some listed Binance contracts have non-Latin base names. Reject path or
    # control characters, not legitimate Unicode letters in an archived symbol.
    return (isinstance(value,str) and 4<len(value)<=80 and value.endswith('USDT')
            and value.isalnum() and value.upper()==value)


def normalize(history, backup, mapping, g2_events):
    """Whitelist public fields, deduplicate receipts, preserve distinct populations."""
    events, rejected, seen = [], Counter(), set()
    g2 = {(e['contract'], e['signal_ms']):e for e in g2_events}
    for row in history:
        strategy, symbol = row['strategy'], row['symbol']
        if strategy not in HORIZONS:
            rejected['unsupported_historical_strategy'] += 1
            continue
        market = 'um' if strategy in ('S2','G1_PROXY','G2') else 'spot'
        contract = mapping[symbol] if market == 'um' else symbol
        signal = int(row['time_ms'])
        anchor = signal + (HOUR if strategy == 'G2' else STEP)
        event = dict(strategy=strategy, universe=row['universe'], symbol=symbol,
                     contract=contract, market=market, signal_ms=signal, anchor_ms=anchor,
                     end_ms=anchor+HORIZONS[strategy]*HOUR, delivery='historical_proxy')
        if strategy == 'G2':
            original = g2[(contract, signal)]
            if original['entry_ms'] != anchor:
                raise ValueError('g2_entry_mismatch')
            event['split'] = original['split']
        events.append(event)
    # Prefer a confirmed delivery when both the enqueue and receipt are logged.
    ordered = sorted(backup, key=lambda r: bool(r.get('delivery_confirmed')), reverse=True)
    for row in ordered:
        strategy = row.get('strategy')
        if strategy not in ('G1','S5','S6'):
            rejected['backup_not_in_supplemental_scope'] += 1
            continue
        if row.get('direction') != 'LONG' or row.get('suppressed'):
            rejected['suppressed_or_non_long'] += 1
            continue
        try:
            symbol = row['symbol']
            if not valid_contract(symbol):
                raise ValueError('symbol')
            signal = stamp(row['bar_time'])
            key = row.get('event_id') or f'{strategy}|{symbol}|{signal}'
            if key in seen:
                rejected['duplicate_backup_event'] += 1
                continue
            confirmed = bool(row.get('delivery_confirmed') and row.get('delivered_at'))
            delivered = stamp(row['delivered_at'] if confirmed else row['notified_at'])
            anchor = (delivered//STEP+1)*STEP
            if delivered < signal or delivered-signal > DAY:
                raise ValueError('delivery_time')
            market = 'um' if strategy == 'G1' else 'spot'
            if row.get('performance_market') not in (('um_perp','perp','um') if market=='um' else ('spot',)):
                raise ValueError('market')
            contract = (row.get('performance_symbol') or mapping.get(symbol, symbol)) if market=='um' else symbol
            if not valid_contract(contract):
                raise ValueError('contract')
            events.append(dict(strategy=strategy, universe=row.get('universe','unknown'), symbol=symbol,
                               contract=contract, market=market, signal_ms=signal, anchor_ms=anchor,
                               end_ms=anchor+HORIZONS[strategy]*HOUR,
                               delivery='confirmed' if confirmed else 'logged_receipt_unknown'))
            seen.add(key)
        except (ValueError, TypeError, KeyError):
            rejected['invalid_backup_record'] += 1
    keys = set()
    for e in events:
        e['cohort'] = '|'.join((e['strategy'],e['universe'],e['market'],e['delivery']))
        e['key'] = '|'.join((e['cohort'],e['contract'],str(e['signal_ms'])))
        if e['key'] in keys:
            raise ValueError('duplicate_historical_event')
        keys.add(e['key'])
    return sorted(events,key=lambda e:(e['anchor_ms'],e['key'])), dict(rejected)


def jobs_for(events):
    return sorted({(e['market'],e['contract'],datetime.fromtimestamp(t/1000,timezone.utc).date().isoformat())
                   for e in events for t in range(e['anchor_ms']//DAY*DAY,(e['end_ms']-1)//DAY*DAY+1,DAY)})


def parse_zip(raw, day):
    result = {}
    start = stamp(day+'T00:00:00+00:00')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        if len(names)!=1 or not names[0].endswith('.csv') or archive.testzip():
            raise ValueError('invalid_archive')
        with archive.open(names[0]) as f:
            for row in csv.reader(io.TextIOWrapper(f,encoding='utf-8-sig')):
                if row and row[0]=='open_time':
                    continue
                if len(row)!=12:
                    raise ValueError('invalid_columns')
                raw_time = int(row[0])
                scale = 1000 if raw_time>=100_000_000_000_000 else 1
                t, end = raw_time//scale, int(row[6])//scale
                o,h,l,c = map(float,row[1:5])
                if (t%STEP or t in result or end!=t+STEP-1 or not start<=t<start+DAY
                        or not all(math.isfinite(v) for v in (o,h,l,c))
                        or not 0<l<=min(o,c)<=max(o,c)<=h):
                    raise ValueError('invalid_bar')
                result[t]=(o,h,l,c)
    return result


def load_day(cache, minute_cache, job, download=False):
    market,contract,day = job
    if market=='um' and (minute_cache/contract/f'{contract}-1m-{day}.zip').exists():
        source, meta = minute_day(minute_cache,contract,day)
        result = {}
        for t in sorted(source):
            if t%STEP==0 and all(t+i*60_000 in source for i in range(5)):
                result[t] = aggregate([source[t+i*60_000] for i in range(5)],5)[0]
        return result, {**meta,'status':'minute_cache','market':market}
    name = f'{contract}-5m-{day}.zip'
    path = cache/market/contract/name
    proof = path.with_suffix('.zip.CHECKSUM')
    if path.exists() and proof.exists():
        raw, check, status = path.read_bytes(),proof.read_text(encoding='utf-8'), 'cached'
    elif download:
        prefix = 'spot' if market=='spot' else 'futures/um'
        url = f'https://data.binance.vision/data/{prefix}/daily/klines/{contract}/5m/{name}'
        response = requests.get(url,timeout=30)
        if response.status_code==404:
            return {}, {'status':'missing','market':market,'file':name}
        response.raise_for_status()
        response_check = requests.get(url+'.CHECKSUM',timeout=30)
        response_check.raise_for_status()
        raw, check, status = response.content,response_check.text,'downloaded'
    else:
        return {}, {'status':'missing','market':market,'file':name}
    parts = check.split()
    digest = hashlib.sha256(raw).hexdigest()
    if len(parts)!=2 or parts[0].lower()!=digest or parts[1].lstrip('*')!=name:
        raise ValueError('checksum_mismatch')
    bars = parse_zip(raw,day)
    if status=='downloaded':
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(raw)
        proof.write_text(check,encoding='utf-8')
    return bars, dict(status=status,market=market,file=name,sha256=digest,bytes=len(raw))


def fetch_job(cache, minute_cache, job, download):
    for attempt in range(3):
        try:
            _, meta = load_day(cache,minute_cache,job,download)
            return meta
        except (requests.RequestException,ValueError,zipfile.BadZipFile) as exc:
            if not download or attempt==2:
                return dict(status='error',market=job[0],contract=job[1],day=job[2],error=type(exc).__name__)
            time.sleep(attempt+1)


def read_lines(path):
    rows, bad = [], 0
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            row = json.loads(line)
            if not isinstance(row,dict):
                raise ValueError()
            rows.append(row)
        except (ValueError,TypeError):
            bad += 1
    return rows,bad


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--events',type=Path,required=True)
    p.add_argument('--backup',type=Path,required=True)
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    p.add_argument('--download',action='store_true')
    p.add_argument('--verify',action='store_true',help='verify all cached jobs without network')
    p.add_argument('--workers',type=int,default=8)
    args = p.parse_args()
    history,bad1 = read_lines(args.events)
    backup,bad2 = read_lines(args.backup)
    mapping_path = ROOT/'research/data/manifest_um89.json'
    mapping = json.loads(mapping_path.read_text())['contract_map']
    review = ROOT/'research/data/g2-minute-review-2026-10-01'
    g2,_ = read_lines(review/'events.jsonl')
    events,rejected = normalize(history,backup,mapping,g2)
    jobs = jobs_for(events)
    plan = dict(version='all-execution-v1',events=len(events),jobs=len(jobs),rejected=rejected,
                malformed=bad1+bad2,cohorts=dict(Counter(e['cohort'] for e in events)),
                source_sha256={'historical_events':sha(args.events),'backup_signals':sha(args.backup),
                               'contract_map':sha(mapping_path),'g2_events':sha(review/'events.jsonl')},
                protocol_sha256=sha(Path(__file__).with_name('PREREG_ALL_EXECUTION.md')),
                preparation_code_sha256=sha(__file__))
    args.output.mkdir(parents=True,exist_ok=True)
    (args.output/'plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8')
    (args.output/'events.jsonl').write_text(''.join(json.dumps(e,sort_keys=True)+'\n' for e in events),encoding='utf-8')
    print(json.dumps(plan,indent=2),flush=True)
    if not (args.download or args.verify):
        return
    records=[]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(fetch_job,args.output/'cache',review/'cache',job,args.download) for job in jobs]
        for future in as_completed(futures):
            records.append(future.result())
            if len(records)%100==0 or len(records)==len(jobs):
                print(f'{len(records)}/{len(jobs)} {dict(Counter(r["status"] for r in records))}',flush=True)
    records.sort(key=lambda r:(r.get('market',''),r.get('file',''),r.get('contract',''),r.get('day','')))
    (args.output/'downloads.json').write_text(json.dumps(records,sort_keys=True,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
