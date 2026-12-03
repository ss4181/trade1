"""Summarize cached frozen AMD results and verify local archive proofs; no tuning."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

try:
    from .eval_amd_poc import OUTPUT, ROOT, SYMBOLS, BOUNDARY, END, month_job, stats
except ImportError:
    from eval_amd_poc import OUTPUT, ROOT, SYMBOLS, BOUNDARY, END, month_job, stats


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dir',type=Path,default=OUTPUT)
    parser.add_argument('--verify-cache',action='store_true')
    args=parser.parse_args(); result={}
    mapping=json.loads((ROOT/'research/data/manifest_um89.json').read_text())['contract_map']
    core={mapping[s] for s in SYMBOLS}
    if args.verify_cache:
        manifest=json.loads((args.dir/'download_manifest.json').read_text())
        jobs=[(f['contract'],f['month']) for f in manifest['files']]
        for contract,month in jobs:
            zipfile=args.dir/'zip15m'/contract/f'{contract}-15m-{month}.zip'
            if not zipfile.exists() or not zipfile.with_suffix('.zip.CHECKSUM').exists():
                raise ValueError('verification_requires_existing_local_cache')
        def check(job):
            contract,month=job
            _,_,frame,meta=month_job(args.dir/'zip15m',contract,month)
            return meta['status']=='cached',len(frame)
        with ThreadPoolExecutor(max_workers=8) as pool:
            checked=list(pool.map(check,jobs))
        result['archive_review']=dict(files=len(checked),all_local=all(c for c,n in checked),
            rows=sum(n for c,n in checked),zip_bytes=sum(p.stat().st_size for p in (args.dir/'zip15m').rglob('*.zip')))
        print('archive verification',result['archive_review'],flush=True)
    for tf in ('1h','15m'):
        path=args.dir/f'results_{tf}.json'; report=json.loads(path.read_text())
        groups={}
        for scope in ('all','core30'):
            rows=[r for r in report['rows'] if scope=='all' or r['symbol'] in core]
            groups[scope]={}
            for direction in ('LONG','SHORT','BOTH'):
                selected=[r for r in rows if direction=='BOTH' or r['direction']==direction]
                groups[scope][direction]=dict(all=stats(selected),
                    discovery=stats([r for r in selected if r['entry_time']<BOUNDARY and r.get('exit_time',END)<BOUNDARY],BOUNDARY),
                    control=stats([r for r in selected if r['entry_time']>=BOUNDARY]))
        result[tf]=dict(groups=groups,source_files=report['source_files'],rejected=report['rejected'],
            strategy_counts=report['counts'],quarter_net20={q:r['mean_net20_ex_funding_pct'] for q,r in report['quarters'].items()})
        for scope,g in groups.items():
            for direction,r in g.items():
                control=r['control']; print(tf,scope,direction,'N',control['n_closed'],
                    'mean40',round(control['mean_net40_ex_funding_pct'],4),
                    'CI',control['mean_net40_week_block_ci95'],flush=True)
    (args.dir/'review.json').write_text(json.dumps(result,ensure_ascii=True,sort_keys=True,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
