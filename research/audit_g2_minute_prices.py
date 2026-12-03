"""Compare minute-derived OHLC with the independently archived 5m G2 source."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from research.eval_g2_minutes import DAY, MINUTE, aggregate, bracket, jobs_for, load_day, sha
from research.regime_eventual_touch import load_g2_prices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--prices-5m', type=Path, required=True)
    args = parser.parse_args()
    rows = [json.loads(line) for line in (args.review/'outcomes.jsonl').read_text().splitlines()]
    groups = defaultdict(list)
    for row in rows:
        if row['status'] == 'complete':
            groups[row['contract']].append(row)
    report = dict(review_sha256=sha(args.review/'report.json'), checked_bars=0,
                  mismatches=[], outcome_changes=[], old_5m_proofs={})
    for contract, events in groups.items():
        frame, proofs = load_g2_prices(args.prices_5m, contract)
        report['old_5m_proofs'][contract] = proofs
        old = {int(r.open_time):(r.open,r.high,r.low,r.close) for r in frame.itertuples()}
        minute = {}
        for _,day in jobs_for(events):
            minute.update(load_day(args.review/'cache',contract,day)[0])
        for event in events:
            t = event['entry_ms']
            five = aggregate([minute[k] for k in range(t,t+DAY,MINUTE)],5)
            prior = []
            for i, bar in enumerate(five):
                report['checked_bars'] += 1
                stamp = t+i*5*MINUTE
                previous = old[stamp]
                prior.append(previous)
                if not all(math.isclose(x,y,rel_tol=1e-10,abs_tol=0) for x,y in zip(bar,previous)):
                    report['mismatches'].append(dict(contract=contract,time_ms=stamp,
                                                     from_1m=bar,archive_5m=previous))
            for target in (2,3):
                a, b = bracket(five,target,5), bracket(prior,target,5)
                if a['status'] != b['status'] or not math.isclose(a['gross_pct'],b['gross_pct'],abs_tol=1e-9):
                    report['outcome_changes'].append(dict(key=event['key'],target=target,from_1m=a,archive_5m=b))
    (args.review/'price_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k != 'old_5m_proofs'},indent=2))


if __name__ == '__main__':
    main()
