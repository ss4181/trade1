"""Pure, causal LONG execution research; no broker, credentials or live settings."""
from __future__ import annotations
from bisect import bisect_left, bisect_right
from collections import Counter
import math
import statistics as st

STEP = 300_000
HOUR = 3_600_000
DAY = 24*HOUR
TARGETS = (2.,3.,4.,6.)
STOPS = (1.,2.,3.)
ENTRIES = ('NOW','WAIT15','WAIT60','CONFIRM15')
MODES = ('FIXED','TRAIL','PARTIAL')
GRID = tuple((entry,mode,tp,sl) for entry in ENTRIES for mode in MODES
             for tp in TARGETS for sl in STOPS)
BASELINE = ('NOW','FIXED',3.,2.)


def label(config):
    entry,mode,tp,sl = config
    return f'{entry}_{mode}_TP{tp:g}_SL{sl:g}'


def entry_offset(bars, style):
    if style not in ENTRIES:
        raise ValueError('entry_style')
    if style=='CONFIRM15':
        if len(bars)<4:
            raise ValueError('short_window')
        if not (bars[2][3]>bars[0][0] and bars[2][3]>bars[1][3] and bars[2][2]>=bars[1][2]):
            return None
        return 3
    return {'NOW':0,'WAIT15':3,'WAIT60':12}[style]


def simulate(bars, config):
    """Trailing updates use a completed candle and take effect on NEXT candle.

    Legs carry abstract fractions (not invented asset quantities). Each leg
    includes its fill time interval for conservative funding boundary handling.
    """
    style,mode,tp,sl = config
    if mode not in MODES or not (0<sl<100 and tp>0) or not bars:
        raise ValueError('invalid_plan')
    offset = entry_offset(bars,style)
    if offset is None:
        return dict(status='NO_ENTRY',gross_pct=0.,entry_offset=None,legs=[],entered=False)
    if offset>=len(bars):
        raise ValueError('entry_after_end')
    entry = bars[offset][0]
    target, stop = entry*(1+tp/100),entry*(1-sl/100)
    active, remaining, peak, legs, touches = False,1.,entry,[],False
    status='TIMEOUT'
    for i in range(offset,len(bars)):
        o,h,l,c = bars[i]
        # Opening above a fixed TP is chronologically known, not ambiguous.
        if mode=='FIXED' and o>=target:
            status='TP'
            touches=True
            legs.append(dict(weight=1.,price=target,index=i,exact_open=True,timeout=False))
            remaining=0.
            break
        # Actual adverse opening gaps cannot be filled at the stale stop.
        if o<=stop or l<=stop:
            gap = o<=stop
            price = o if gap else stop
            status = ('TRAIL_STOP' if active else 'STOP') + ('_GAP' if gap else '')
            if not gap and not active and h>=target:
                status='AMBIGUOUS_STOP'
            legs.append(dict(weight=remaining,price=price,index=i,exact_open=gap,timeout=False))
            remaining=0.
            break
        if not active and h>=target:
            touches=True
            if mode=='FIXED':
                status='TP'
                legs.append(dict(weight=1.,price=target,index=i,exact_open=o>=target,timeout=False))
                remaining=0.
                break
            active=True
            if mode=='PARTIAL':
                legs.append(dict(weight=.5,price=target,index=i,exact_open=o>=target,timeout=False))
                remaining=.5
        peak=max(peak,h)
        if active:
            stop=max(stop,entry,peak*(1-sl/100))
    if remaining:
        legs.append(dict(weight=remaining,price=bars[-1][3],index=len(bars)-1,exact_open=False,timeout=True))
    gross = sum(l['weight']*(l['price']/entry-1)*100 for l in legs)
    last=legs[-1]
    return dict(status=status,gross_pct=gross,entry_price=entry,entry_offset=offset,
                entered=True,legs=legs,target_activated=touches,
                exit_minutes_upper=(last['index']-offset+(0 if last['exact_open'] else 1))*5)


def validate_bars(bars):
    if not bars:
        raise ValueError('missing_bars')
    for o,h,l,c in bars:
        if not all(math.isfinite(x) for x in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('invalid_ohlc')


def funding_window(rows, start, end):
    """Requires bounding observations and no gaps above the conservative 8h cap.

    This does not prove completeness when a contract had a shorter interval.
    Funding is an entry-notional approximation, not exchange-account PnL.
    """
    stamps=[r[0] for r in rows]
    a,b=bisect_right(stamps,start)-1,bisect_left(stamps,end)
    if a<0 or b>=len(rows):
        raise ValueError('funding_boundary_missing')
    covering=rows[a:b+1]
    if any(v[0]-u[0]>8*HOUR+60_000 for u,v in zip(covering,covering[1:])):
        raise ValueError('funding_gap')
    return [r for r in covering if start<=r[0]<end]


def funding_cost(rows, anchor, result):
    if not result['entered']:
        return 0.
    start=anchor+result['entry_offset']*STEP
    total=0.
    for leg in result['legs']:
        bar=anchor+leg['index']*STEP
        end=bar if leg['exact_open'] else bar+STEP
        for t,rate in rows:
            if not start<=t<end:
                continue
            value=rate*100*leg['weight']
            ambiguous=t<start+STEP or (not leg['timeout'] and not leg['exact_open'] and t>=bar)
            total+=max(0.,value) if ambiguous else value
    return total


def evaluate(event,bars,config,funding):
    result=simulate(bars,config)
    cost=funding_cost(funding,event['anchor_ms'],result)
    fees=.2 if result['entered'] else 0.
    outcome={**result,'key':event['key'],'signal_ms':event['signal_ms'],
             'funding_cost_pct':cost,'net20_pct':result['gross_pct']-fees-cost,
             'net40_pct':result['gross_pct']-2*fees-cost}
    if result['entered']:
        path=bars[result['entry_offset']:]
        entry=result['entry_price']
        mfe=max(0.,(max(b[1] for b in path)/entry-1)*100)
        outcome['full_window_mfe_pct']=mfe
        outcome['full_window_mae_pct']=min(0.,(min(b[2] for b in path)/entry-1)*100)
        # This is hindsight excursion, NOT attainable profit or an optimization target.
        outcome['mfe_minus_realized_gross_pp']=mfe-result['gross_pct']
    return outcome


def quantile(values,q):
    if not values:
        return None
    xs=sorted(values); p=(len(xs)-1)*q; a,b=math.floor(p),math.ceil(p)
    return xs[a]+(xs[b]-xs[a])*(p-a)


def metrics(rows,sl):
    if not rows:
        return {'n':0,'days':0,'entered':0}
    entered=[r for r in rows if r['entered']]
    vals=[r['net20_pct'] for r in entered]
    return dict(n=len(rows),days=len({r['signal_ms']//DAY for r in rows}),entered=len(entered),
        entry_pct=100*len(entered)/len(rows),counts=dict(Counter(r['status'] for r in rows)),
        mean_net20_per_opportunity_pct=st.mean(r['net20_pct'] for r in rows),
        mean_net40_per_opportunity_pct=st.mean(r['net40_pct'] for r in rows),
        mean_R40_per_opportunity=st.mean(r['net40_pct']/sl for r in rows),
        mean_net20_per_entry_pct=st.mean(vals) if vals else None,
        mean_net40_per_entry_pct=st.mean(r['net40_pct'] for r in entered) if entered else None,
        median_net20_pct=st.median(vals) if vals else None,
        positive_net20_pct=100*sum(v>0 for v in vals)/len(vals) if vals else None,
        q10_net20_pct=quantile(vals,.1),worst_net20_pct=min(vals) if vals else None,
        median_hold_minutes=st.median(r['exit_minutes_upper'] for r in entered) if entered else None,
        mean_funding_cost_pct=st.mean(r['funding_cost_pct'] for r in rows),
        median_full_window_mfe_pct=st.median(r['full_window_mfe_pct'] for r in entered) if entered else None,
        median_full_window_mae_pct=st.median(r['full_window_mae_pct'] for r in entered) if entered else None,
        median_missed_excursion_pp=st.median(r['mfe_minus_realized_gross_pp'] for r in entered) if entered else None)


def sufficient(rows):
    return len(rows)>=30 and len({r['signal_ms']//DAY for r in rows})>=14


def assign_splits(events):
    """Use calendar cutoffs; purge training outcome windows across next split."""
    first=min(e['signal_ms'] for e in events); last=max(e['signal_ms'] for e in events)+STEP
    if events[0]['strategy']=='G2':
        b=min(e['signal_ms'] for e in events if e['split']=='B')
        c=min(e['signal_ms'] for e in events if e['split']=='C')
    else:
        b,c=first+int((last-first)*.6),first+int((last-first)*.8)
    result=[]
    for e in events:
        split=e.get('split') or ('A' if e['signal_ms']<b else 'B' if e['signal_ms']<c else 'C')
        purge=(split=='A' and e['end_ms']>b) or (split=='B' and e['end_ms']>c)
        result.append({**e,'split':split,'purged':purge})
    return result,dict(first_ms=first,b_ms=b,c_ms=c,last_ms=last)


def select(training):
    """Only A/B summaries accepted. C may not influence scoring or tie breaks."""
    def score(config):
        values=training[label(config)]
        if set(values)!= {'A','B'}:
            raise ValueError('selection_must_use_only_A_B')
        return min(values[s]['mean_R40_per_opportunity'] for s in ('A','B'))
    ranking=[]
    for cfg in GRID:
        entry,mode,tp,sl=cfg
        i,j=TARGETS.index(tp),STOPS.index(sl)
        neighborhood=[cfg]
        for x,y in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
            if 0<=x<len(TARGETS) and 0<=y<len(STOPS):
                neighborhood.append((entry,mode,TARGETS[x],STOPS[y]))
        smooth=st.median(score(c) for c in neighborhood)
        ranking.append((smooth,score(cfg),-{'NOW':0,'WAIT15':15,'WAIT60':60,'CONFIRM15':15}[entry],
                        -MODES.index(mode),-ENTRIES.index(entry),-sl,-tp,cfg))
    winner=max(ranking)
    return winner[-1],dict(neighborhood_score=winner[0],own_score=winner[1])


def price_plan(entry,config):
    if not math.isfinite(entry) or entry<=0:
        raise ValueError('invalid_entry_price')
    style,mode,tp,sl=config
    return dict(entry_price=entry,initial_stop=entry*(1-sl/100),target_or_activation=entry*(1+tp/100),
                entry_rule=style,exit_rule=mode,partial_at_target=.5 if mode=='PARTIAL' else 1. if mode=='FIXED' else 0.,
                trailing_distance_pct=sl if mode!='FIXED' else None,
                note='hypothetical_reference_only_not_an_order')
