"""Causal AMD/POC baseline. Pure research mechanics; no live bot or account access."""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import asdict, dataclass
import hashlib
import json
import math

import numpy as np


@dataclass(frozen=True)
class Rules:
    min_bars: int = 12
    max_bars: int = 30
    atr_period: int = 14
    range_atr: float = 2.5
    range_pct: float = 4.0
    rows: int = 40
    sweep_atr: float = .1
    close_inside: bool = True
    setup_validity: int = 30
    sweep_validity: int = 12
    buffer_atr: float = .1
    rr: float = 2.
    direction: str = 'Both'

    def __post_init__(self):
        if not 2<=self.min_bars<=self.max_bars<=100:
            raise ValueError('invalid_range_lengths')
        if not 2<=self.rows<=100 or self.atr_period<2:
            raise ValueError('invalid_profile_or_atr')
        if self.direction not in ('Both','Long','Short'):
            raise ValueError('invalid_direction')
        for name in ('range_atr','range_pct','sweep_atr','buffer_atr','rr'):
            value=getattr(self,name)
            if not math.isfinite(value) or value<=0:
                raise ValueError('invalid_'+name)
        if min(self.setup_validity,self.sweep_validity)<1:
            raise ValueError('invalid_validity')

    @property
    def config_hash(self):
        return hashlib.sha256(json.dumps(asdict(self),sort_keys=True).encode()).hexdigest()


def volume_profile(bars, low, high, rows):
    """Uniform OHLC-range allocation, conserving volume; lowest bin wins ties."""
    if not math.isfinite(low+high) or not 0<low<high or rows<2:
        raise ValueError('invalid_profile_range')
    edges=np.linspace(low,high,rows+1); volumes=np.zeros(rows)
    for bar in bars:
        h,l,v=float(bar[2]),float(bar[3]),float(bar[5])
        if not 0<low<=l<=h<=high or not math.isfinite(v) or v<0:
            raise ValueError('invalid_profile_bar')
        if h==l:
            index=min(rows-1,max(0,int((l-low)/(high-low)*rows)))
            volumes[index]+=v
        else:
            overlap=np.maximum(0.,np.minimum(h,edges[1:])-np.maximum(l,edges[:-1]))
            volumes+=v*overlap/(h-l)
    if volumes.sum()<=0:
        raise ValueError('no_profile_volume')
    index=int(np.argmax(volumes))
    return float((edges[index]+edges[index+1])/2),volumes


def wilder_atr(bars, period, step):
    result=np.full(len(bars),np.nan); window=deque(maxlen=period); previous=None
    value=None
    for i,b in enumerate(bars):
        if i and int(b[0])-int(bars[i-1][0])!=step:
            window.clear(); previous=None; value=None
        tr=float(b[2]-b[3]) if previous is None else max(float(b[2]-b[3]),abs(b[2]-previous),abs(b[3]-previous))
        if value is None:
            window.append(tr)
            if len(window)==period:
                value=sum(window)/period
        else:
            value=(value*(period-1)+tr)/period
        if value is not None:
            result[i]=value
        previous=float(b[4])
    return result


class Machine:
    def __init__(self,rules=Rules()):
        self.rules=rules; self.history=deque(maxlen=rules.max_bars)
        self.state='SEARCH'; self.setup=None; self.counts=Counter()

    def reset(self,reason=None,clear_history=False):
        if reason:
            self.counts[reason]+=1
        self.state='SEARCH'; self.setup=None
        if clear_history:
            self.history.clear()

    def update(self,bar,atr,index):
        previous_close=float(self.history[-1][4]) if self.history else None
        self.history.append(bar)
        r=self.rules
        if self.state=='ENTRY_PENDING':
            return None
        if not math.isfinite(atr) or atr<=0:
            return None
        if self.state=='SEARCH':
            if len(self.history)<r.min_bars:
                return None
            data=list(self.history); high=0.; low=math.inf; chosen=None
            for n,b in enumerate(reversed(data),1):
                high=max(high,float(b[2])); low=min(low,float(b[3]))
                width=high-low
                if n>=r.min_bars and width>0 and width<=r.range_atr*atr and 100*width/((high+low)/2)<=r.range_pct:
                    chosen=(n,high,low)
            if chosen:
                n,high,low=chosen
                try:
                    poc,_=volume_profile(data[-n:],low,high,r.rows)
                except ValueError:
                    self.counts['empty_profile']+=1; return None
                self.setup=dict(high=high,low=low,poc=poc,atr=atr,locked=index,
                    accumulation_start=int(data[-n][0]),accumulation_end=int(bar[0]),n_bars=n)
                self.state='RANGE'; self.counts['accumulations']+=1
            return None
        s=self.setup
        if index-s['locked']>r.setup_validity or ('swept' in s and index-s['swept']>r.sweep_validity):
            self.reset('expired'); return None
        down=float(bar[3])<s['low']-r.sweep_atr*s['atr']
        up=float(bar[2])>s['high']+r.sweep_atr*s['atr']
        inside=s['low']<=float(bar[4])<=s['high']
        if down and up:
            self.reset('dual_sweep'); return None
        if self.state=='RANGE':
            if not (down or up):
                return None
            if r.close_inside and not inside:
                self.reset('sweep_close_outside'); return None
            s.update(direction='LONG' if down else 'SHORT',swept=index,
                     extreme=float(bar[3] if down else bar[2]))
            self.counts['down_sweeps' if down else 'up_sweeps']+=1
            if inside:
                s['reentered']=index; self.state='POC'
            else:
                self.state='REENTRY'
            return None
        long=s['direction']=='LONG'
        s['extreme']=min(s['extreme'],float(bar[3])) if long else max(s['extreme'],float(bar[2]))
        if self.state=='REENTRY':
            if inside:
                s['reentered']=index; self.state='POC'
            return None
        confirmed=(float(bar[4])>s['poc'] and previous_close<=s['poc'] if long else
                   float(bar[4])<s['poc'] and previous_close>=s['poc'])
        if self.state=='POC' and index>s['reentered'] and confirmed:
            if r.direction!=('Long' if long else 'Short') and r.direction!='Both':
                self.reset('direction_filtered'); return None
            stop=s['extreme']+(-1 if long else 1)*r.buffer_atr*s['atr']
            if stop<=0:
                self.reset('invalid_stop'); return None
            self.state='ENTRY_PENDING'; self.counts['confirmations']+=1
            return dict(s,stop=stop,signal_index=index,signal_time=int(bar[0]),signal_close=float(bar[4]))
        return None


def exit_on_bar(bar,position):
    _,o,h,l,c,_=bar; stop,target=position['stop'],position['target']
    long=position['direction']=='LONG'
    stop_open=o<=stop if long else o>=stop
    target_open=o>=target if long else o<=target
    stop_hit=l<=stop if long else h>=stop
    target_hit=h>=target if long else l<=target
    if stop_open:
        return 'SL_GAP',float(o)
    if target_open:
        return 'TP',target
    if stop_hit:
        return ('AMBIGUOUS_SL' if target_hit else 'SL'),stop
    if target_hit:
        return 'TP',target
    return None


def simulate(bars,step,rules=Rules(),signal_allowed=None):
    """Signal at close, fill next open; one virtual research position per symbol."""
    if signal_allowed is not None and len(signal_allowed)!=len(bars):
        raise ValueError('selection_length_mismatch')
    atr=wilder_atr(bars,rules.atr_period,step); machine=Machine(rules)
    position=None; pending=None; trades=[]; rejected=Counter(); gaps=0
    for i,bar in enumerate(bars):
        gapped=i>0 and int(bar[0])-int(bars[i-1][0])!=step
        if gapped:
            gaps+=1
            machine.reset('data_gap',clear_history=True)
            if pending:
                rejected['pending_entry_gap']+=1; pending=None
            if position:
                trades.append({**position,'status':'unavailable','reason':'price_path_gap'})
                position=None
        if pending:
            entry=float(bar[1]); long=pending['direction']=='LONG'
            risk=(entry-pending['stop']) if long else (pending['stop']-entry)
            if risk<=0:
                rejected['entry_beyond_stop']+=1; machine.reset()
            else:
                position=dict(pending,entry=entry,entry_index=i,entry_time=int(bar[0]),risk=risk,
                    risk_pct=100*risk/entry,target=entry+(1 if long else -1)*rules.rr*risk)
                if position['target']<=0:
                    rejected['nonpositive_target']+=1; position=None; machine.reset()
            pending=None
        if position:
            outcome=exit_on_bar(bar,position)
            if outcome:
                status,price=outcome; sign=1 if position['direction']=='LONG' else -1
                gross=sign*(price/position['entry']-1)*100
                trades.append(dict(position,status=status,exit_price=price,exit_time=int(bar[0])+step,
                    exit_index=i,gross_pct=gross,gross_r=gross/position['risk_pct'],
                    net20_ex_funding_pct=gross-.2,net40_ex_funding_pct=gross-.4,
                    net20_ex_funding_r=(gross-.2)/position['risk_pct'],
                    net40_ex_funding_r=(gross-.4)/position['risk_pct'],funding_cost_status='not_modeled'))
                position=None; machine.reset('positions_closed')
            # Maintain available history while suppressing fresh signals on fill/exit bars.
            machine.history.append(bar)
            continue
        pending=machine.update(bar,float(atr[i]),i)
        # Optional research selection is decided at the CLOSED signal bar,
        # before a position exists; default baseline remains unchanged.
        if pending and signal_allowed is not None and not signal_allowed[i]:
            rejected['point_in_time_selection']+=1
            machine.reset('point_in_time_selection'); pending=None
    if position:
        trades.append(dict(position,status='pending',reason='open_at_data_end'))
    if pending:
        rejected['entry_missing_next_bar']+=1
    return trades,dict(machine.counts),dict(rejected),gaps


def touches(bars,trade,step,hours=24):
    """Independent signal-price excursion, including after simulated RR exit."""
    start=trade['entry_index']; n=hours*3_600_000//step
    window=bars[start:start+n]
    if len(window)!=n or any(int(b[0])!=trade['entry_time']+i*step for i,b in enumerate(window)):
        return dict(status='pending_or_missing')
    long=trade['direction']=='LONG'; entry=trade['entry']
    favorable=((window[:,2]/entry-1) if long else (1-window[:,3]/entry))*100
    adverse=((window[:,3]/entry-1) if long else (1-window[:,2]/entry))*100
    targets={}
    for target in (2,3,5,10):
        found=np.flatnonzero(favorable>=target); index=int(found[0]) if len(found) else None
        targets[str(target)]=dict(hit=index is not None,
            minutes_upper=(index+1)*step/60_000 if index is not None else None,
            mae_including_hit_bar_pct=float(min(0.,adverse[:index+1].min())) if index is not None else None)
    return dict(status='complete',mfe_pct=float(max(0.,favorable.max())),
                mae_pct=float(min(0.,adverse.min())),targets=targets)
