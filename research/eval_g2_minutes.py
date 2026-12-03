"""Frozen G2 events: paired 1m/5m execution diagnostics, never live signals."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import math
from pathlib import Path
import random
import re
import statistics as st
import sys
import zipfile

import requests

MINUTE = 60_000
HOUR = 60 * MINUTE
DAY = 24 * HOUR
CANDIDATE = 'fade_long_l1_up_d60_e2'
VERSION = 'g2-minute-review-v1'
PROTOCOL = Path(__file__).with_name('PREREG_G2_MINUTE_REVIEW.md')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events_from(folder):
    events, seen, sources = [], set(), {}
    for filename in ('search_outcomes.jsonl', 'confirm_outcomes.jsonl'):
        path = folder / filename
        sources[filename] = sha(path)
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                splits = [s for candidate, s in row['members'] if candidate == CANDIDATE]
                if not splits:
                    continue
                if len(splits) != 1 or row['key'] in seen:
                    raise ValueError('duplicate_or_invalid_event')
                contract = row['contract']
                if not re.fullmatch(r'[A-Z0-9]+USDT', contract):
                    raise ValueError('invalid_contract')
                signal = int(row['signal_hour']) * HOUR
                entry = int(row.get('entry_ms', signal + HOUR))
                if entry != signal + HOUR:
                    raise ValueError('entry_rule_mismatch')
                seen.add(row['key'])
                events.append(dict(key=row['key'], contract=contract, split=splits[0],
                                   signal_ms=signal, entry_ms=entry))
    if not events:
        raise ValueError('no_selected_g2_events')
    return sorted(events, key=lambda e: (e['signal_ms'], e['key'])), sources


def jobs_for(events):
    return sorted({(e['contract'], datetime.fromtimestamp(day / 1000, timezone.utc).date().isoformat())
                   for e in events for day in range(e['entry_ms'] // DAY * DAY,
                                                    (e['entry_ms'] + DAY - 1) // DAY * DAY + 1, DAY)})


def parse_zip(raw):
    bars = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = archive.namelist()
        if len(files) != 1 or not files[0].endswith('.csv') or archive.testzip():
            raise ValueError('invalid_zip')
        with archive.open(files[0]) as data:
            for row in csv.reader(io.TextIOWrapper(data, encoding='utf-8-sig')):
                if row and row[0] == 'open_time':
                    continue
                t = int(row[0])
                o, h, l, c = map(float, row[1:5])
                if (len(row) != 12 or t % MINUTE or int(row[6]) != t + MINUTE - 1
                        or t in bars or not all(math.isfinite(v) for v in (o,h,l,c))
                        or not 0 < l <= min(o,c) <= max(o,c) <= h):
                    raise ValueError('invalid_minute_bar')
                bars[t] = (o,h,l,c)
    return bars


def load_day(cache, contract, day, download=False):
    filename = f'{contract}-1m-{day}.zip'
    path = cache / contract / filename
    proof = path.with_suffix('.zip.CHECKSUM')
    if not (path.exists() and proof.exists()):
        if not download:
            return {}, {'status':'missing', 'file':filename}
        base = f'https://data.binance.vision/data/futures/um/daily/klines/{contract}/1m/{filename}'
        response = requests.get(base, timeout=25)
        if response.status_code == 404:
            return {}, {'status':'missing', 'file':filename}
        response.raise_for_status()
        check = requests.get(base + '.CHECKSUM', timeout=25)
        check.raise_for_status()
        raw, checksum = response.content, check.text
        status = 'downloaded'
    else:
        raw, checksum = path.read_bytes(), proof.read_text(encoding='utf-8')
        status = 'cached'
    tokens = checksum.split()
    digest = hashlib.sha256(raw).hexdigest()
    if len(tokens) != 2 or tokens[0].lower() != digest or tokens[1].lstrip('*') != filename:
        raise ValueError('checksum_mismatch')
    bars = parse_zip(raw)
    start = int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()*1000)
    if any(not start <= t < start+DAY for t in bars):
        raise ValueError('archive_date_mismatch')
    if status == 'downloaded':
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        proof.write_text(checksum, encoding='utf-8')
    return bars, {'status':status, 'file':filename, 'sha256':digest}


def aggregate(bars, width):
    if len(bars) % width:
        raise ValueError('incomplete_aggregation')
    return [(bars[i][0], max(b[1] for b in bars[i:i+width]),
             min(b[2] for b in bars[i:i+width]), bars[i+width-1][3])
            for i in range(0, len(bars), width)]


def bracket(bars, target_pct, minutes):
    entry = bars[0][0]
    target, stop = entry * (1 + target_pct/100), entry * .98
    result, fill, index = 'TIMEOUT', bars[-1][3], len(bars)-1
    for index, (o,h,l,c) in enumerate(bars):
        if o <= stop:
            result, fill = 'SL_GAP', o
        elif o >= target:
            result, fill = 'TP', target
        elif l <= stop:
            result, fill = ('AMBIGUOUS_SL' if h >= target else 'SL'), stop
        elif h >= target:
            result, fill = 'TP', target
        else:
            continue
        break
    gross = (fill/entry - 1)*100
    return dict(status=result, gross_pct=gross, net20_ex_funding_pct=gross-.2,
                net40_ex_funding_pct=gross-.4, minutes_to_exit_upper=(index+1)*minutes)


def touches(bars):
    entry = bars[0][0]
    result = {'mfe_24h_pct': (max(b[1] for b in bars)/entry-1)*100,
              'mae_24h_pct': (min(b[2] for b in bars)/entry-1)*100}
    for target in (2,3,5,10):
        index = next((i for i,b in enumerate(bars) if b[1] >= entry*(1+target/100)), None)
        result[f'tp{target}'] = dict(hit=index is not None, minutes_upper=None if index is None else index+1,
            mae_including_touch_bar_pct=None if index is None else
            min(0., (min(b[2] for b in bars[:index+1])/entry-1)*100))
    return result


def evaluate(event, data, cutoff_ms):
    if event['entry_ms'] + DAY > cutoff_ms:
        return {**event, 'status':'pending'}
    start = event['entry_ms']
    expected = list(range(start, start+DAY, MINUTE))
    if any(t not in data for t in expected):
        return {**event, 'status':'unavailable', 'reason':'missing_1m_bars'}
    bars = [data[t] for t in expected]
    scenarios = {f'{minutes}m_tp{target}': bracket(aggregate(bars, minutes), target, minutes)
                 for minutes in (1,5) for target in (2,3)}
    return {**event, 'status':'complete', 'scenarios':scenarios, 'touches':touches(bars)}


def paired_interval(rows, left, right):
    values = [r['scenarios'][left]['net20_ex_funding_pct'] -
              r['scenarios'][right]['net20_ex_funding_pct'] for r in rows]
    result = {'mean_difference_pp':st.mean(values) if values else None, 'ci95':None}
    days = {r['signal_ms']//DAY for r in rows}
    if len(rows) < 30 or len(days) < 28:
        return result
    blocks = defaultdict(list)
    first = min(days)
    for r, value in zip(rows, values):
        blocks[(r['signal_ms']//DAY-first)//7].append(value)
    groups = list(blocks.values())
    rng = random.Random(20261001)
    estimates = sorted(st.mean([v for _ in groups for v in rng.choice(groups)]) for _ in range(2000))
    result['ci95'] = [estimates[49], estimates[1949]]
    return result


def summarize(rows):
    result = {}
    for group in ('ALL','A','B','C'):
        selected = [r for r in rows if group == 'ALL' or r['split'] == group]
        good = [r for r in selected if r['status'] == 'complete']
        n = len(good)
        days = len({r['signal_ms']//DAY for r in good})
        item = {'n_total':len(selected), 'n_complete':n, 'status_counts':dict(Counter(r['status'] for r in selected)),
                'signal_days':days, 'small_sample':n<30 or days<28, 'scenarios':{}, 'touches':{}}
        for key in ('1m_tp3','5m_tp3','1m_tp2','5m_tp2'):
            outcomes = [r['scenarios'][key] for r in good]
            counts = Counter(o['status'] for o in outcomes)
            vals = [o['net20_ex_funding_pct'] for o in outcomes]
            item['scenarios'][key] = dict(counts=dict(counts),
                target_first_lower_pct=100*counts['TP']/n if n else None,
                target_first_upper_pct=100*(counts['TP']+counts['AMBIGUOUS_SL'])/n if n else None,
                positive_net20_pct=100*sum(v>0 for v in vals)/n if n else None,
                mean_net20_ex_funding_pct=st.mean(vals) if n else None,
                median_net20_ex_funding_pct=st.median(vals) if n else None,
                mean_net40_ex_funding_pct=st.mean(o['net40_ex_funding_pct'] for o in outcomes) if n else None)
        for target in (2,3,5,10):
            hits = [r['touches'][f'tp{target}'] for r in good if r['touches'][f'tp{target}']['hit']]
            item['touches'][f'tp{target}'] = dict(n_hit=len(hits), rate_pct=100*len(hits)/n if n else None,
                median_minutes_upper=st.median(h['minutes_upper'] for h in hits) if hits else None,
                median_mae_including_touch_bar_pct=st.median(h['mae_including_touch_bar_pct'] for h in hits) if hits else None)
        item['median_mfe_24h_pct'] = st.median(r['touches']['mfe_24h_pct'] for r in good) if n else None
        item['median_mae_24h_pct'] = st.median(r['touches']['mae_24h_pct'] for r in good) if n else None
        item['paired_tp2_minus_tp3_1m'] = paired_interval(good,'1m_tp2','1m_tp3')
        item['paired_1m_minus_5m_tp3'] = paired_interval(good,'1m_tp3','5m_tp3')
        result[group] = item
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--search', type=Path, required=True)
    p.add_argument('--output', type=Path, default=Path('research/data/g2-minute-review-2026-10-01'))
    p.add_argument('--download', action='store_true')
    p.add_argument('--plan-only', action='store_true')
    args = p.parse_args()
    events, hashes = events_from(args.search)
    jobs = jobs_for(events)
    manifest = dict(schema_version=VERSION, mode='EXPLORATORY_NOT_OOS', candidate=CANDIDATE,
                    generated_at_utc=datetime.now(timezone.utc).isoformat(), source_sha256=hashes,
                    protocol_sha256=sha(PROTOCOL), code_sha256=sha(__file__),
                    n_events=len(events), splits=dict(Counter(e['split'] for e in events)),
                    requested_contract_days=len(jobs), funding='not_modeled', round_trip_cost_bps=[20,40])
    print(json.dumps(manifest,indent=2),flush=True)
    if args.plan_only:
        return
    args.output.mkdir(parents=True,exist_ok=True)
    # Save frozen identities and plan BEFORE reading price outcomes.
    (args.output/'plan.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    (args.output/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf-8')
    data, proofs = defaultdict(dict), []
    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = {pool.submit(load_day,args.output/'cache',*job,args.download):job for job in jobs}
        for done, task in enumerate(as_completed(tasks),1):
            contract, day = tasks[task]
            try:
                bars, proof = task.result()
                data[contract].update(bars)
            except Exception as exc:
                proof = {'status':'error','reason':type(exc).__name__,'contract':contract,'day':day}
            proofs.append(proof)
            if done % 25 == 0 or done == len(jobs):
                print(f'1m files: {done}/{len(jobs)}',flush=True)
    cutoff = int(datetime.now(timezone.utc).timestamp()*1000)
    rows = [evaluate(e,data[e['contract']],cutoff) for e in events]
    report = {**manifest, 'files':sorted(proofs,key=lambda p:p.get('file',p.get('contract','')+p.get('day',''))),
              'download_status':dict(Counter(p['status'] for p in proofs)), 'summary':summarize(rows)}
    (args.output/'outcomes.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(report['summary'],indent=2,allow_nan=False))


if __name__ == '__main__':
    main()
