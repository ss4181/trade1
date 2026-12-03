"""Replay old minute cache with new frozen entries; diagnostics, NOT forward OOS."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from g1_entry import MEASUREMENT, ceil_bar, advance_entry_shadow, finish_entry_shadow
from research.audit_g1_entries import load_prices, ms, HOUR, MINUTE
from research.audit_g1_live import confirmed_rows
from research.review_g1_entry_shadow import summarize


def replay(folder):
    snapshot_path=folder/'snapshot.json'
    snapshot=json.loads(snapshot_path.read_text(encoding='utf-8'))
    selected,_=confirmed_rows(snapshot)
    cutoff=ms(snapshot['published_at'])
    events,unknown=[],[]
    for row in selected[:20]:
        delivery=ms(row['delivered_at'])
        start=ceil_bar(delivery,MINUTE)
        end=min(delivery+4*HOUR,cutoff)//MINUTE*MINUTE
        data,_=load_prices(folder/'minute_cache',row,cutoff,False)
        if any(t not in data for t in range(start,end,MINUTE)):
            unknown.append(row['event_id']);continue
        e=dict(event_id=row['event_id'],strategy='G1',started_at=row['delivered_at'],
            status='expired' if delivery+4*HOUR<=cutoff else 'active',
            measurement_version=MEASUREMENT,delivery_evidence='confirmed',tracking_start_ms=start)
        bars=[dict(open_time=t,open=data[t][0],high=data[t][1],low=data[t][2],close=data[t][3])
              for t in range(start,end,MINUTE)]
        advance_entry_shadow(e,bars)
        if e['status']=='expired':finish_entry_shadow(e)
        events.append(e)
    report=dict(snapshot_sha256=hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        protocol_sha256=hashlib.sha256(Path(__file__).with_name('PREREG_EXTENDED_ENTRY_2026-10-03.md').read_bytes()).hexdigest(),
        retrospective=True,forward_oos=False,quote_definition='next_full_1m_open_proxy_NOT_fresh_ask',
        unknown=unknown,summary=summarize(events),events=events)
    (folder/'frozen_entry_replay.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report['summary'],ensure_ascii=False,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dir',type=Path,default=Path(__file__).resolve().parent/'data/g1-live-audit-2026-10-03')
    replay(p.parse_args().dir)
