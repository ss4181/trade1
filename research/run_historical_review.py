"""One-shot PC research pipeline; resume caches, no schedules or bot imports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.historical_universe import OUT,download,prepare,status,verify_selection
from research.eval_historical_universe import evaluate
from research.historical_g1_metrics import download as download_metrics, evaluate as evaluate_g1


def run(out,workers=12,await_download=False,timeout=7200):
    if await_download:
        # A separately running downloader owns the ZIP writers. Never launch
        # a second writer against the same cache while waiting for it.
        deadline=time.monotonic()+timeout
        file=out/'download_manifest.json'
        while not file.exists():
            if time.monotonic()>=deadline:
                raise TimeoutError('download_manifest_not_ready_resume_pipeline_later')
            time.sleep(10)
    elif download(out,workers):
        raise ValueError('download_errors_no_backtest')
    print('historical selection starting',flush=True)
    prepare(out)
    print('historical price/AMD evaluation starting',flush=True)
    evaluate(out,4)
    print('historical G1 metrics starting',flush=True)
    if download_metrics(out,workers):
        raise ValueError('metrics_errors_no_g1_backtest')
    print('historical G1 evaluation starting',flush=True)
    evaluate_g1(out)
    print(json.dumps(status(out),indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--workers',type=int,default=12)
    p.add_argument('--await-download',action='store_true')
    p.add_argument('--timeout',type=int,default=7200)
    args=p.parse_args()
    if not 1<=args.workers<=16:p.error('workers must be 1..16')
    if not 0<args.timeout<=86400:p.error('timeout must be 1..86400 seconds')
    run(args.out,args.workers,args.await_download,args.timeout)
