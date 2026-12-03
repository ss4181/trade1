"""Read-only G1 dashboard audit: target touches are NOT stop-first net returns."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import statistics as st

import requests

URL='https://raw.githubusercontent.com/ss4181/trade1/trade1-data/data.json'
OUTPUT=Path(__file__).resolve().parent/'data/g1-live-audit-2026-10-03'
FIELDS=('event_id','t','strategy','symbol','direction','universe','config_version',
        'measurement_version','entry','horizon_h','signal_price','signal_price_source',
        'notified_at','delivered_at','delivery_confirmed','entry_basis','entry_market',
        'performance_market','exit_by','status','gross_pnl_pct','net_pnl_pct',
        'round_trip_cost_bps','funding_cost_status','price_target','market_regime',
        'market_regime_subtype')


def time_of(value):
    dt=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if not dt.tzinfo:
        raise ValueError('timezone_missing')
    return dt.astimezone(timezone.utc)


def sanitize(payload):
    rows=[]
    for record in payload['signals']:
        if record.get('strategy')!='G1':
            continue
        row={k:record.get(k) for k in FIELDS}
        profile=record.get('price_target')
        if isinstance(profile,dict):
            row['price_target']={k:profile.get(k) for k in (
                'basis','measurement_version','entry_definition','universe',
                'config_version','delivery_evidence','entry_ref','started_at',
                'expires_at','status','max_favorable_pct','max_adverse_pct',
                'path_complete','success_target_pct','success_status','as_of')}
            row['price_target']['targets']=[{k:t.get(k) for k in (
                'level_pct','price','hit_at','status',
                'max_adverse_before_hit_pct','minutes_to_hit_upper')}
                for t in profile.get('targets',[])]
        rows.append(row)
    return dict(published_at=payload['now'],rows=rows,source_url=URL)


def confirmed_rows(snapshot):
    """First confirmed receipt per event; an unconfirmed duplicate cannot hide it."""
    candidates=[]; excluded=Counter(); seen=set(); selected=[]
    now=time_of(snapshot['published_at'])
    for row in snapshot['rows']:
        if not row.get('event_id'):
            excluded['missing_id']+=1
            continue
        if row.get('delivery_confirmed') is not True or not row.get('delivered_at'):
            excluded['delivery_unconfirmed']+=1
            continue
        try:
            delivered=time_of(row['delivered_at'])
        except (ValueError,TypeError):
            excluded['invalid_delivery_time']+=1
            continue
        if delivered>now:
            excluded['future_delivery']+=1
            continue
        candidates.append(row)
    for row in sorted(candidates,key=lambda r:(time_of(r['delivered_at']),r['event_id'])):
        if row['event_id'] in seen:
            excluded['duplicate_id']+=1
            continue
        seen.add(row['event_id']); selected.append(row)
    selected.sort(key=lambda r:(time_of(r['delivered_at']),r['event_id']),reverse=True)
    return selected,dict(excluded)


def summarize(rows):
    """Keep pending/unknown in view; never replace recent missing rows with old winners."""
    result={'n_selected':len(rows),'levels':{},'day_count':len({time_of(r['delivered_at']).date() for r in rows})}
    for level in (2.,3.,5.,10.):
        counts=Counter(); adverse=[]; minutes=[]
        for row in rows:
            profile=row.get('price_target') or {}
            target=next((v for v in profile.get('targets',[]) if v.get('level_pct')==level),None)
            compatible=(profile.get('measurement_version')=='signal-reference-touch-v1'
                        and profile.get('delivery_evidence')=='confirmed'
                        and profile.get('config_version')==row.get('config_version'))
            if not compatible or not target or profile.get('status') not in ('active','expired'):
                counts['unknown']+=1
            elif profile['status']=='active':
                counts['pending']+=1
                counts['pending_hit']+=bool(target.get('hit_at'))
            elif not profile.get('path_complete'):
                counts['unknown']+=1
            elif target.get('hit_at'):
                counts['hit']+=1
                if target.get('max_adverse_before_hit_pct') is not None:
                    adverse.append(float(target['max_adverse_before_hit_pct']))
                if target.get('minutes_to_hit_upper') is not None:
                    minutes.append(float(target['minutes_to_hit_upper']))
            else:
                counts['miss']+=1
        n=counts['hit']+counts['miss']
        result['levels'][f'{level:g}']=dict(counts,resolved=n,rate_pct=100*counts['hit']/n if n else None,
            observed_hits_including_pending=counts['hit']+counts['pending_hit'],
            median_adverse_before_hit_pct=st.median(adverse) if adverse else None,
            worst_adverse_before_hit_pct=min(adverse) if adverse else None,
            median_minutes_to_hit_upper=st.median(minutes) if minutes else None)
    return result


def audit(snapshot):
    delivered,excluded=confirmed_rows(snapshot)
    recent={str(n):summarize(delivered[:n]) for n in (5,10,20,30,50,len(delivered)) if n>0}
    now=time_of(snapshot['published_at'])
    windows={str(days):summarize([r for r in delivered if now-timedelta(days=days)<=time_of(r['delivered_at'])<=now])
             for days in (7,14,30)}
    rows=[]
    for r in delivered:
        p=r.get('price_target') or {}
        rows.append(dict(event_id=r['event_id'],symbol=r['symbol'],delivered_at=r['delivered_at'],
                         config=r['config_version'],reference_price=p.get('entry_ref'),
                         target_status=p.get('status'),path_complete=p.get('path_complete'),
                         targets={f"{t['level_pct']:g}":{k:t.get(k) for k in ('hit_at','status','max_adverse_before_hit_pct','minutes_to_hit_upper')}
                                  for t in p.get('targets',[])},
                         time_exit_net_pct=r.get('net_pnl_pct'),measurement=p.get('measurement_version')))
    return dict(published_at=snapshot['published_at'],source_url=URL,logged_g1=len(snapshot['rows']),
                delivered_g1=len(delivered),excluded=dict(excluded),recent=recent,calendar_windows=windows,
                all_delivered=summarize(delivered),rows=rows,
                interpretation='Notification-reference gross target touch within 4h; no stop/funding/order-fill claim.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--output',type=Path,default=OUTPUT)
    args=p.parse_args()
    path=args.output/'snapshot.json'
    if args.fetch:
        response=requests.get(URL,headers={'Cache-Control':'no-cache'},timeout=30)
        response.raise_for_status()
        snapshot=sanitize(response.json())
        snapshot['source_sha256']=hashlib.sha256(response.content).hexdigest()
        args.output.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(snapshot,ensure_ascii=True,indent=2),encoding='utf-8')
    else:
        snapshot=json.loads(path.read_text(encoding='utf-8'))
    report=audit(snapshot)
    report['snapshot_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    (args.output/'report.json').write_text(json.dumps(report,sort_keys=True,indent=2),encoding='utf-8')
    print('published',report['published_at'],'logged',report['logged_g1'],'delivered',report['delivered_g1'])
    for kind in ('recent','calendar_windows'):
        for name,r in report[kind].items():
            print(kind,name,'selected',r['n_selected'],'days',r['day_count'],json.dumps(r['levels']))


if __name__=='__main__':
    main()
