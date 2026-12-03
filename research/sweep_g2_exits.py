"""Offline, frozen-grid G2 TP/SL discovery. Never modifies bot settings."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.eval_g2_minutes import DAY, HOUR, MINUTE, jobs_for, load_day, sha

TARGETS = (1.,1.5,2.,2.5,3.,4.,5.,6.)
STOPS = (.75,1.,1.5,2.,2.5,3.)
GRID = tuple((tp,sl) for tp in TARGETS for sl in STOPS)
PROTOCOL = Path(__file__).with_name('PREREG_G2_EXIT_SWEEP.md')


def label(tp, sl):
    return f'tp{tp:g}_sl{sl:g}'


def simulate(bars, tp, sl):
    if not bars or not 0 < sl < 100 or tp <= 0:
        raise ValueError('invalid_bracket')
    entry = bars[0][0]
    target, stop = entry*(1+tp/100), entry*(1-sl/100)
    status, fill, index = 'TIMEOUT', bars[-1][3], len(bars)-1
    exact_open_exit = False
    for index,(o,h,l,c) in enumerate(bars):
        if o <= stop:
            status, fill, exact_open_exit = 'SL_GAP', o, True
        elif o >= target:
            status, fill, exact_open_exit = 'TP', target, True
        elif l <= stop:
            status, fill = ('AMBIGUOUS_SL' if h >= target else 'SL'), stop
        elif h >= target:
            status, fill = 'TP', target
        else:
            continue
        break
    return dict(status=status, gross_pct=(fill/entry-1)*100, exit_index=index,
                exact_open_exit=exact_open_exit, minutes_upper=index if exact_open_exit else index+1)


def funding_window(source, contract, start):
    if source.get('contract') != contract or source['start'] > start or source['end_exclusive'] < start+DAY:
        raise ValueError('funding_coverage')
    rows = source['rows']
    stamps = [int(r['t']) for r in rows]
    if stamps != sorted(set(stamps)):
        raise ValueError('funding_order')
    for r in rows:
        if not math.isfinite(r['rate']) or not math.isfinite(r['mark']) or r['mark'] <= 0:
            raise ValueError('invalid_funding')
    before = [t for t in stamps if t <= start]
    after = [t for t in stamps if t >= start+DAY]
    if not before or not after:
        raise ValueError('funding_boundary_missing')
    covering = [t for t in stamps if before[-1] <= t <= after[0]]
    if max(b-a for a,b in zip(covering,covering[1:])) > 8*HOUR+MINUTE:
        raise ValueError('funding_gap')
    return [r for r in rows if start <= r['t'] < start+DAY]


def funding_cost(rows, start, entry_price, result):
    exit_start = start + result['exit_index']*MINUTE
    exact = result['exact_open_exit'] or result['status']=='TIMEOUT'
    exit_end = exit_start if result['exact_open_exit'] else exit_start+MINUTE
    total, ambiguous = 0., 0
    for r in rows:
        t = r['t']
        if not start <= t < exit_end:
            continue
        cost = r['rate']*r['mark']/entry_price*100
        if t < start+MINUTE or (not exact and t >= exit_start):
            total += max(0.,cost)
            ambiguous += 1
        else:
            total += cost
    return total, ambiguous


def quantile(values, q):
    values = sorted(values)
    pos = (len(values)-1)*q
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo]+(values[hi]-values[lo])*(pos-lo)


def metrics(rows, sl):
    if not rows:
        raise ValueError('no_complete_events')
    vals = [r['net20_pct'] for r in rows]
    counts = Counter(r['status'] for r in rows)
    streak = longest = 0
    for value in vals:
        streak = streak+1 if value < 0 else 0
        longest = max(longest,streak)
    days = len({r['signal_ms']//DAY for r in rows})
    return dict(n=len(rows), days=days, counts=dict(counts),
        tp_first_pct=100*counts['TP']/len(rows),
        tp_upper_pct=100*(counts['TP']+counts['AMBIGUOUS_SL'])/len(rows),
        positive_net_pct=100*sum(v>0 for v in vals)/len(rows),
        mean_net20_pct=st.mean(vals), median_net20_pct=st.median(vals),
        mean_net40_pct=st.mean(r['net40_pct'] for r in rows),
        mean_R40=st.mean(r['net40_pct']/sl for r in rows),
        q10_net20_pct=quantile(vals,.1),
        worst_decile_mean_pct=st.mean(sorted(vals)[:math.ceil(len(vals)*.1)]),
        min_net20_pct=min(vals), longest_loss_streak=longest,
        median_minutes=st.median(r['minutes_upper'] for r in rows),
        mean_funding_cost_pct=st.mean(r['funding_cost_pct'] for r in rows),
        funding_ambiguous=sum(r['funding_ambiguous'] for r in rows),
        sample_warning='few_days' if days<28 else '')


def neighbors(tp, sl):
    i,j = TARGETS.index(tp),STOPS.index(sl)
    return [(TARGETS[a],STOPS[b]) for a,b in ((i,j),(i-1,j),(i+1,j),(i,j-1),(i,j+1))
            if 0<=a<len(TARGETS) and 0<=b<len(STOPS)]


def select(train):
    def own(tp,sl):
        pair = train[label(tp,sl)]
        return min(pair['A']['mean_R40'],pair['B']['mean_R40'])
    ranked = []
    for tp,sl in GRID:
        plateau = st.median(own(t,s) for t,s in neighbors(tp,sl))
        ranked.append(dict(tp=tp,sl=sl,label=label(tp,sl),neighborhood_score=plateau,
                           worst_fold_score=own(tp,sl)))
    return sorted(ranked,key=lambda r:(-r['neighborhood_score'],-r['worst_fold_score'],r['sl'],r['tp']))


def paired_control(candidate, baseline):
    differences = [a['net20_pct']-b['net20_pct'] for a,b in zip(candidate,baseline)]
    days = {r['signal_ms']//DAY for r in candidate}
    result = dict(mean_difference_pp=st.mean(differences),ci95=None)
    if len(candidate) < 30 or len(days) < 28:
        result['reason'] = 'fewer_than_30_events_or_28_days'
        return result
    blocks = defaultdict(list)
    for row,d in zip(candidate,differences):
        blocks[(row['signal_ms']//DAY-min(days))//7].append(d)
    groups = list(blocks.values())
    rng = random.Random(20261002)
    samples = sorted(st.mean(v for _ in groups for v in rng.choice(groups)) for _ in range(2000))
    result['ci95'] = [samples[49],samples[1949]]
    return result


def run(args):
    events = [json.loads(line) for line in (args.review/'events.jsonl').read_text().splitlines()]
    if len({r['key'] for r in events}) != len(events):
        raise ValueError('duplicate_events')
    for a,b in (('A','B'),('B','C')):
        if max(e['entry_ms']+DAY for e in events if e['split']==a) >= min(e['entry_ms'] for e in events if e['split']==b):
            raise ValueError('overlapping_split_outcomes')
    args.output.mkdir(parents=True,exist_ok=True)
    plan = dict(mode='EXPLORATORY_REUSED_HISTORY_NOT_NEW_OOS',protocol_sha256=sha(PROTOCOL),
                code_sha256=sha(__file__),events_sha256=sha(args.review/'events.jsonl'),
                targets=TARGETS,stops=STOPS,n_events=len(events),costs_bps=[20,40],
                funding='historical_binance_conservative_boundary_minutes')
    (args.output/'plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8')
    raw, proofs = defaultdict(dict), []
    for contract,day in jobs_for(events):
        bars,proof = load_day(args.review/'cache',contract,day)
        raw[contract].update(bars)
        proofs.append(proof)
    windows, funding, hashes, rejected = {}, {}, {}, []
    for e in events:
        try:
            bars = [raw[e['contract']][t] for t in range(e['entry_ms'],e['entry_ms']+DAY,MINUTE)]
            path = args.funding/(e['contract']+'.json')
            source = json.loads(path.read_text(encoding='utf-8'))
            funding[e['key']] = funding_window(source,e['contract'],e['entry_ms'])
            hashes[path.name] = sha(path)
            windows[e['key']] = bars
        except (OSError,ValueError,KeyError) as exc:
            rejected.append(dict(key=e['key'],reason=type(exc).__name__))
    good = [e for e in events if e['key'] in windows]
    results = {label(t,s):[] for t,s in GRID}
    def calculate(selected):
        for e in selected:
            bars = windows[e['key']]
            for tp,sl in GRID:
                result = simulate(bars,tp,sl)
                cost,uncertain = funding_cost(funding[e['key']],e['entry_ms'],bars[0][0],result)
                result.update(key=e['key'],split=e['split'],signal_ms=e['signal_ms'],
                              funding_cost_pct=cost,funding_ambiguous=uncertain,
                              net20_pct=result['gross_pct']-.2-cost,net40_pct=result['gross_pct']-.4-cost)
                results[label(tp,sl)].append(result)
    calculate([e for e in good if e['split'] in ('A','B')])
    train = {label(t,s):{split:metrics([r for r in results[label(t,s)] if r['split']==split],s)
                        for split in ('A','B')} for t,s in GRID}
    ranking = select(train)
    selected = ranking[0]
    frozen = {**selected,'train_ranking':ranking, 'selection_inputs':'A_AND_B_ONLY'}
    (args.output/'frozen_selection.json').write_text(json.dumps(frozen,indent=2),encoding='utf-8')
    # Only now evaluate C. Never reselect after this call.
    calculate([e for e in good if e['split']=='C'])
    stats = {label(t,s):{split:metrics([r for r in results[label(t,s)] if split=='ALL' or r['split']==split],s)
                        for split in ('A','B','C','ALL')} for t,s in GRID}
    best_all = max(stats,key=lambda k:stats[k]['ALL']['mean_net20_pct'])
    candidate = [r for r in results[selected['label']] if r['split']=='C']
    baseline = [r for r in results['tp3_sl2'] if r['split']=='C']
    report = {**plan,'selected':selected,'best_all_hindsight_only':best_all,
              'rejected':rejected,'n_complete':len(good),'funding_sha256':hashes,'price_proofs':proofs,
              'stats':stats,'candidate_vs_baseline_C':paired_control(candidate,baseline),
              'live_promotion':False,'reason':'historical_reuse_48_tests_and_no_fresh_forward_validation'}
    (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    (args.output/'outcomes.json').write_text(json.dumps(results,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('stats','price_proofs','funding_sha256')},indent=2))
    for key in dict.fromkeys((selected['label'],best_all,'tp3_sl2','tp2_sl2')):
        print(key,json.dumps(stats[key],indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review',type=Path,default=Path('research/data/g2-minute-review-2026-10-01'))
    parser.add_argument('--funding',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=Path('research/data/g2-exit-sweep-2026-10-02'))
    run(parser.parse_args())
