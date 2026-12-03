"""Read-only fixed-cohort G1 1m entry diagnostics. No bot imports or live orders."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics as st

import requests

try:
    from .audit_g1_live import confirmed_rows, time_of
except ImportError:
    from audit_g1_live import confirmed_rows, time_of

MINUTE=60_000
HOUR=60*MINUTE
ENDPOINT='https://fapi.binance.com/fapi/v1/klines'
SCENARIOS=('reference','minute_open','wait5','wait15','confirm5')
PROTOCOL=Path(__file__).with_name('PROTOCOL_G1_LIVE_ENTRY_AUDIT_2026-10-03.md')


def ms(value):
    return int(time_of(value).timestamp()*1000)


def iso(value):
    return datetime.fromtimestamp(value/1000,timezone.utc).isoformat()


def ceil_minute(value):
    return ((value+MINUTE-1)//MINUTE)*MINUTE


def parse_bars(rows, start, end):
    if not isinstance(rows,list):
        raise ValueError('invalid_response')
    bars={}
    for row in rows:
        if not isinstance(row,list) or len(row)!=12:
            raise ValueError('invalid_kline')
        t=int(row[0]); o,h,l,c=map(float,row[1:5])
        if (t%MINUTE or int(row[6])!=t+MINUTE-1 or t in bars
                or not start<=t<end or not all(math.isfinite(v) for v in (o,h,l,c))
                or not 0<l<=min(o,c)<=max(o,c)<=h):
            raise ValueError('invalid_ohlc_or_timestamp')
        bars[t]=(o,h,l,c)
    return bars


def load_prices(folder, row, cutoff, download=False):
    delivery=ms(row['delivered_at'])
    # Include delivery minute only for a reference-price diagnostic, never entry.
    start=delivery//MINUTE*MINUTE
    end=min(delivery+4*HOUR,cutoff)//MINUTE*MINUTE
    eid=row['event_id']
    if not eid.isalnum() or not row['symbol'].isalnum() or not row['symbol'].endswith('USDT'):
        raise ValueError('invalid_identifier')
    params=dict(symbol=row['symbol'],interval='1m',startTime=start,endTime=end-1,limit=499)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{eid}.json'; proof=folder/f'{eid}.metadata.json'
    if path.exists() and proof.exists():
        raw=path.read_bytes(); meta=json.loads(proof.read_text(encoding='utf-8'))
        if meta['params']!=params or hashlib.sha256(raw).hexdigest()!=meta['sha256']:
            raise ValueError('cache_mismatch')
    elif download:
        response=requests.get(ENDPOINT,params=params,timeout=30)
        response.raise_for_status()
        raw=response.content
        parse_bars(response.json(),start,end)
        meta=dict(endpoint=ENDPOINT,params=params,sha256=hashlib.sha256(raw).hexdigest(),
                  downloaded_at=datetime.now(timezone.utc).isoformat())
        path.write_bytes(raw); proof.write_text(json.dumps(meta,indent=2),encoding='utf-8')
    else:
        return {},dict(status='missing_cache')
    return parse_bars(json.loads(raw),start,end),meta


def path_stats(bars, entry, start):
    result=dict(mfe_pct=max(0.,(max(b[1] for b in bars)/entry-1)*100),
                mae_pct=min(0.,(min(b[2] for b in bars)/entry-1)*100),targets={})
    for target in (2,3,5,10):
        index=next((i for i,b in enumerate(bars) if b[1]>=entry*(1+target/100)),None)
        hit=index is not None
        before=min([entry]+[b[2] for b in bars[:index]]) if hit else None
        including=min(before,bars[index][2]) if hit else None
        result['targets'][str(target)]=dict(hit=hit,
            hit_bar_at=iso(start+index*MINUTE) if hit else None,
            minutes_upper=index+1 if hit else None,
            mae_excluding_hit_bar_pct=(before/entry-1)*100 if hit else None,
            mae_including_hit_bar_pct=(including/entry-1)*100 if hit else None)
    return result


def bracket(bars, entry, tp, sl):
    target=entry*(1+tp/100); stop=entry*(1-sl/100)
    status='TIMEOUT'; fill=bars[-1][3]
    for i,(o,h,l,c) in enumerate(bars):
        if o<=stop:
            status='SL_GAP'; fill=o
        elif o>=target:
            status='TP'; fill=target
        elif l<=stop:
            status='AMBIGUOUS_SL' if h>=target else 'SL'; fill=stop
        elif h>=target:
            status='TP'; fill=target
        else:
            continue
        break
    gross=(fill/entry-1)*100
    return dict(status=status,gross_pct=gross,net20_ex_funding_pct=gross-.2,
                net40_ex_funding_pct=gross-.4,minutes_to_exit_upper=i+1,
                funding_cost_status='not_modeled')


def check_published(row, data, cutoff):
    """Reproduce the existing 5m tracker from independent 1m OHLC, not its totals."""
    profile=row['price_target']; ref=profile['entry_ref']; width=5*MINUTE
    delivery=ms(row['delivered_at'])
    start=((delivery+width-1)//width)*width
    end=min(delivery+4*HOUR,cutoff)//width*width
    times=list(range(start,end,MINUTE))
    if not times or any(t not in data for t in times):
        return dict(status='unavailable')
    targets={}
    for published in profile.get('targets',[]):
        level=published['level_pct']; key=f'{level:g}'
        index=next((t for t in times if data[t][1]>=ref*(1+level/100)),None)
        bucket=None if index is None else index//width*width
        adverse=min([ref]+[data[t][2] for t in times if bucket is not None and t<bucket+width])
        computed_mae=None if index is None else (adverse/ref-1)*100
        published_hit=ms(published['hit_at']) if published.get('hit_at') else None
        targets[key]=dict(rebuilt_hit_at=iso(bucket) if bucket is not None else None,
            hit_matches_published=bucket==published_hit,
            rebuilt_pre_hit_mae_pct=computed_mae,
            published_pre_hit_mae_pct=published.get('max_adverse_before_hit_pct'))
    return dict(status='measured',targets=targets,
                all_hit_times_match=all(t['hit_matches_published'] for t in targets.values()))


def evaluate(row, data, cutoff):
    delivery=ms(row['delivered_at']); start=ceil_minute(delivery)
    deadline=delivery+4*HOUR; end=min(deadline,cutoff)//MINUTE*MINUTE
    result=dict(event_id=row['event_id'],symbol=row['symbol'],delivered_at=row['delivered_at'],
                deadline=iso(deadline),status='matured' if deadline<=cutoff else 'pending',
                scenarios={})
    profile=row.get('price_target') or {}
    ref=profile.get('entry_ref'); config=row.get('config_version')
    if (row.get('direction')!='LONG' or row.get('performance_market')!='um_perp'
            or profile.get('delivery_evidence')!='confirmed'
            or profile.get('measurement_version')!='signal-reference-touch-v1'
            or profile.get('config_version')!=config
            or float(row.get('horizon_h') or 0)!=4
            or not isinstance(ref,(int,float)) or not math.isfinite(ref) or ref<=0):
        return {**result,'status':'unavailable','reason':'incompatible_event'}
    times=list(range(start,end,MINUTE))
    if not times or any(t not in data for t in times):
        return {**result,'status':'unavailable','reason':'incomplete_1m_path'}
    result['reference_price']=ref
    result['reference_to_first_minute_open_pct']=(data[start][0]/ref-1)*100
    # This checks consistency, not exact ticker timestamp or actual executable ask.
    containing=data.get(delivery//MINUTE*MINUTE)
    result['reference_in_delivery_minute_range']=(containing[2]<=ref<=containing[1]
                                                 if containing else None)
    result['published_5m_check']=check_published(row,data,cutoff)
    for name in SCENARIOS:
        offset={'reference':0,'minute_open':0,'wait5':5,'wait15':15,'confirm5':5}[name]
        entered=start+offset*MINUTE
        if entered>=end:
            result['scenarios'][name]=dict(status='pending_entry'); continue
        if name=='confirm5':
            past=[data[t] for t in range(start,entered,MINUTE)]
            if not (past[-1][3]>past[0][0] and past[-1][3]>past[-2][3]
                    and past[-1][2]>=past[-2][2]):
                result['scenarios'][name]=dict(status='no_entry'); continue
        bars=[data[t] for t in range(entered,end,MINUTE)]
        entry=ref if name=='reference' else bars[0][0]
        result['scenarios'][name]=dict(status='measured',entry=entry,entry_at=iso(entered),
            last_closed_bar_end=iso(end),n_bars=len(bars),path=path_stats(bars,entry,entered),
            brackets={f'tp{tp}_sl{sl}':bracket(bars,entry,tp,sl)
                      for tp in (2,3) for sl in (2,3)} if result['status']=='matured' else {})
    return result


def summarize(rows):
    good=[r for r in rows if r['status']=='matured']; result={}
    for name in SCENARIOS:
        entered=[r['scenarios'][name] for r in good if r['scenarios'][name]['status']=='measured']
        n=len(entered)
        item=dict(n_matured_opportunities=len(good),n_entered=n,
            n_no_entry=sum(r['scenarios'][name]['status']=='no_entry' for r in good),
            targets={},brackets={})
        for level in (2,3,5,10):
            hits=[e['path']['targets'][str(level)] for e in entered if e['path']['targets'][str(level)]['hit']]
            item['targets'][str(level)]=dict(hits=len(hits),n=n,rate_pct=100*len(hits)/n if n else None,
                median_pre_hit_mae_pct=st.median(h['mae_including_hit_bar_pct'] for h in hits) if hits else None)
        for key in ('tp2_sl2','tp2_sl3','tp3_sl2','tp3_sl3'):
            scores=[e['brackets'][key] for e in entered]; counts=Counter(e['status'] for e in scores)
            item['brackets'][key]=dict(counts=dict(counts),
                tp_first_lower_pct=100*counts['TP']/n if n else None,
                tp_first_upper_pct=100*(counts['TP']+counts['AMBIGUOUS_SL'])/n if n else None,
                mean_net20_ex_funding_pct=st.mean(s['net20_ex_funding_pct'] for s in scores) if scores else None,
                mean_net40_ex_funding_pct=st.mean(s['net40_ex_funding_pct'] for s in scores) if scores else None)
        result[name]=item
    return dict(n_selected=len(rows),statuses=dict(Counter(r['status'] for r in rows)),scenarios=result)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dir',type=Path,default=Path(__file__).resolve().parent/'data/g1-live-audit-2026-10-03')
    p.add_argument('--download',action='store_true')
    args=p.parse_args(); snapshot_path=args.dir/'snapshot.json'
    snapshot=json.loads(snapshot_path.read_text(encoding='utf-8'))
    selected,excluded=confirmed_rows(snapshot); selected=selected[:20]
    cutoff=ms(snapshot['published_at']); rows=[]; sources=[]
    for i,row in enumerate(selected,1):
        try:
            data,source=load_prices(args.dir/'minute_cache',row,cutoff,args.download)
            result=evaluate(row,data,cutoff); source['event_id']=row['event_id']; sources.append(source)
        except (requests.RequestException,ValueError,OSError) as exc:
            result=dict(event_id=row['event_id'],symbol=row['symbol'],delivered_at=row['delivered_at'],
                        status='unavailable',reason=type(exc).__name__)
        rows.append(result)
        print(f"{i}/{len(selected)} {row['symbol']} {result['status']}",flush=True)
    streak=[r for r in rows if ms('2026-10-01T13:00:00Z')<=ms(r['delivered_at'])<ms('2026-10-02T08:01:00Z')]
    report=dict(schema_version='g1-live-entry-audit-v1',source_snapshot_at=snapshot['published_at'],
        snapshot_sha256=hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        protocol_sha256=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        all_twenty=summarize(rows),five_event_streak=summarize(streak),rows=rows,sources=sources,
        excluded=excluded,interpretation='Retrospective price diagnostics; not OOS, fills or funding-inclusive PnL.')
    (args.dir/'entry_report.json').write_text(json.dumps(report,sort_keys=True,indent=2),encoding='utf-8')
    for group in ('all_twenty','five_event_streak'):
        summary=report[group]
        print(group,summary['statuses'])
        for name,item in summary['scenarios'].items():
            print(name,'entered',item['n_entered'],'tp2',item['targets']['2']['hits'],
                  'tp3',item['targets']['3']['hits'],
                  'tp2_sl2',item['brackets']['tp2_sl2']['counts'])
    return int(any(r['status']=='unavailable' for r in rows))


if __name__=='__main__':
    raise SystemExit(main())
