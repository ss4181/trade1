"""Post-selection diagnostics only. Does not select or alter any candidate."""
from collections import defaultdict
import json
import math
from pathlib import Path
import random
import statistics as st
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.all_execution_engine import DAY,quantile
from research.prepare_all_execution import DEFAULT_OUTPUT,read_lines,sha


def diagnostics(candidate,baseline,seed=20261002):
    values=[r['net40_pct'] for r in candidate]
    ordered=sorted(values)
    result={'n':len(values),'days':len({r['signal_ms']//DAY for r in candidate}),
            'without_best_1_mean_net40_per_opportunity_pct':st.mean(ordered[:-1]) if len(ordered)>1 else None,
            'without_best_3_mean_net40_per_opportunity_pct':st.mean(ordered[:-3]) if len(ordered)>3 else None,
            'mean_net40_ci95':None,'paired_difference_ci95':None,'bootstrap_samples':0,
            'interpretation':'post-selection sensitivity, not confidence of future profits'}
    if len(candidate)<30 or result['days']<28 or sum(r['entered'] for r in candidate)<30:
        result['interval_unavailable']='requires_30_events_30_entries_28_event_days'
        return result
    base={r['key']:r for r in baseline}
    by_day=defaultdict(lambda:[0,0.,0.])
    for r in candidate:
        day=r['signal_ms']//DAY
        bucket=by_day[day];bucket[0]+=1;bucket[1]+=r['net40_pct']
        bucket[2]+=r['net40_pct']-base[r['key']]['net40_pct']
    start,end=min(by_day),max(by_day)
    grid=[by_day[d] for d in range(start,end+1)]
    rng=random.Random(seed); samples=[]; differences=[]
    for _ in range(2000):
        indices=[]
        for _ in range(math.ceil(len(grid)/7)):
            at=rng.randrange(len(grid))
            indices.extend((at+i)%len(grid) for i in range(7))
        selected=[grid[i] for i in indices[:len(grid)]]
        count=sum(d[0] for d in selected)
        if count:
            samples.append(sum(d[1] for d in selected)/count)
            differences.append(sum(d[2] for d in selected)/count)
    result.update(mean_net40_ci95=[quantile(samples,.025),quantile(samples,.975)],
                  paired_difference_ci95=[quantile(differences,.025),quantile(differences,.975)],
                  bootstrap_samples=len(samples))
    return result


def main():
    output=Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT_OUTPUT
    rows,bad=read_lines(output/'selected_outcomes.jsonl')
    if bad:
        raise ValueError('malformed_outcomes')
    groups=sorted({r['cohort'] for r in rows if r['scenario']=='candidate'})
    result={}
    for cohort in groups:
        candidate=[r for r in rows if r['cohort']==cohort and r['scenario']=='candidate' and r['split']=='C']
        baseline=[r for r in rows if r['cohort']==cohort and r['scenario']=='baseline' and r['split']=='C']
        result[cohort]=diagnostics(candidate,baseline)
        print(cohort,json.dumps(result[cohort]),flush=True)
    report=dict(report_sha256=sha(output/'report.json'),frozen_sha256=sha(output/'frozen_selection.json'),
                diagnostic_code_sha256=sha(__file__),seed=20261002,cohorts=result,
                note='Historical C has been seen before; intervals do not correct 144-plan selection or past reuse.')
    (output/'sensitivity.json').write_text(json.dumps(report,sort_keys=True,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
