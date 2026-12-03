import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from research.all_execution_engine import (BASELINE, DAY, GRID, HOUR, STEP, assign_splits,
    entry_offset,evaluate,funding_cost,funding_window,label,metrics,price_plan,select,
    simulate,sufficient,validate_bars)
from research.prepare_all_execution import normalize,parse_zip,stamp,valid_contract
from research.eval_all_execution import price_window,merge_funding
import research.eval_all_execution as runner
from research.audit_all_execution import diagnostics


class ExecutionTests(unittest.TestCase):
    def test_fixed_target(self):
        r=simulate([(100,104,99,102)],BASELINE)
        self.assertEqual(r['status'],'TP')
        self.assertAlmostEqual(r['gross_pct'],3.)

    def test_both_barriers_stop_first(self):
        for mode in ('FIXED','TRAIL','PARTIAL'):
            r=simulate([(100,106,97,103)],('NOW',mode,3.,2.))
            self.assertEqual(r['status'],'AMBIGUOUS_STOP')
            self.assertAlmostEqual(r['gross_pct'],-2.)

    def test_stop_gap_is_not_filled_at_stale_stop(self):
        r=simulate([(100,101,99,100),(95,99,94,97)],BASELINE)
        self.assertEqual(r['status'],'STOP_GAP')
        self.assertAlmostEqual(r['gross_pct'],-5.)

    def test_known_target_open_before_later_low(self):
        r=simulate([(100,101,99,100),(104,105,97,100)],BASELINE)
        self.assertEqual(r['status'],'TP')
        self.assertTrue(r['legs'][0]['exact_open'])
        self.assertAlmostEqual(r['gross_pct'],3.)

    def test_trail_uses_next_bar_not_activation_bar_low(self):
        r=simulate([(100,105,99,104),(104,106,102,105)],('NOW','TRAIL',3.,2.))
        self.assertEqual(r['legs'][0]['index'],1)
        self.assertAlmostEqual(r['gross_pct'],2.9)

    def test_new_high_does_not_retroactively_stop_same_bar(self):
        r=simulate([(100,104,99,103),(104,110,103,109),(109,109,107,108)],('NOW','TRAIL',3.,2.))
        self.assertEqual(r['legs'][0]['index'],2)
        self.assertAlmostEqual(r['gross_pct'],7.8)

    def test_partial_preserves_one_total_weight(self):
        r=simulate([(100,105,99,104),(104,106,102,105)],('NOW','PARTIAL',3.,2.))
        self.assertEqual(sum(l['weight'] for l in r['legs']),1.)
        self.assertEqual(len(r['legs']),2)
        self.assertAlmostEqual(r['gross_pct'],2.95)

    def test_partial_timeout(self):
        r=simulate([(100,104,99,103)],('NOW','PARTIAL',3.,2.))
        self.assertEqual(r['status'],'TIMEOUT')
        self.assertAlmostEqual(r['gross_pct'],3.)

    def test_entry_confirmation_only_closed_first_three_bars(self):
        bars=[(100,101,99,100),(100,102,99,101),(101,104,100,103),(103,110,98,100)]
        self.assertEqual(entry_offset(bars,'CONFIRM15'),3)
        bars[3]=(1,9999,.5,2)
        self.assertEqual(entry_offset(bars,'CONFIRM15'),3)
        bars[2]=(101,104,98,103)
        self.assertIsNone(entry_offset(bars,'CONFIRM15'))

    def test_no_entry_means_no_cost_and_zero_opportunity(self):
        bars=[(100,101,99,100)]*20
        e=dict(key='x',anchor_ms=0,signal_ms=0)
        r=evaluate(e,bars,('CONFIRM15','FIXED',3.,2.),[(0,.1)])
        self.assertEqual(r['status'],'NO_ENTRY')
        self.assertEqual(r['net20_pct'],0.)
        self.assertEqual(metrics([r],2)['mean_R40_per_opportunity'],0.)

    def test_delayed_entry_keeps_absolute_end(self):
        bars=[(100,100,100,100)]*20
        r=simulate(bars,('WAIT60','FIXED',3.,2.))
        self.assertEqual(r['entry_offset'],12)
        self.assertEqual(r['exit_minutes_upper'],40)

    def test_funding_partial_remainder_only(self):
        bars=[(100,101,99,100),(100,104,99,103),(103,104,102.5,103)]
        r=simulate(bars,('NOW','PARTIAL',3.,2.))
        self.assertAlmostEqual(funding_cost([(2*STEP,.001)],0,r),.05)

    def test_funding_ambiguous_credit_excluded_charge_included(self):
        r=simulate([(100,104,99,103)],BASELINE)
        self.assertEqual(funding_cost([(0,-.001)],0,r),0.)
        self.assertAlmostEqual(funding_cost([(0,.001)],0,r),.1)

    def test_complete_funding_window_requires_bounds(self):
        rows=[(0,.001),(8*HOUR,.001),(16*HOUR,.001)]
        self.assertEqual(funding_window(rows,HOUR,10*HOUR),[(8*HOUR,.001)])
        with self.assertRaisesRegex(ValueError,'boundary'):
            funding_window(rows,0,24*HOUR)
        with self.assertRaisesRegex(ValueError,'gap'):
            funding_window([(0,0.),(16*HOUR,0.)],HOUR,10*HOUR)

    def test_purge_prevents_training_outcome_crossing_cutoff(self):
        rows=[dict(strategy='S1',signal_ms=t*DAY,end_ms=(t+2)*DAY) for t in range(11)]
        split,_=assign_splits(rows)
        self.assertTrue(any(e['purged'] and e['split']=='A' for e in split))
        self.assertTrue(any(e['purged'] and e['split']=='B' for e in split))
        self.assertFalse(any(e['purged'] for e in split if e['split']=='C'))

    def test_selection_rejects_control_statistics(self):
        summary={label(c):{s:{'mean_R40_per_opportunity':0.} for s in ('A','B')} for c in GRID}
        self.assertEqual(select(summary)[0],('NOW','FIXED',2.,1.))
        summary[label(GRID[0])]['C']={'mean_R40_per_opportunity':1000.}
        with self.assertRaisesRegex(ValueError,'only_A_B'):
            select(summary)

    def test_sample_requires_distinct_days(self):
        self.assertFalse(sufficient([{'signal_ms':0}]*40))
        self.assertTrue(sufficient([{'signal_ms':(i//2)*DAY} for i in range(30)]))

    def test_diagnostic_does_not_change_small_sample_into_confidence(self):
        rows=[dict(key=str(i),signal_ms=i*DAY,net40_pct=1.,entered=True) for i in range(20)]
        self.assertIsNone(diagnostics(rows,rows)['mean_net40_ci95'])
        rows=[dict(key=str(i),signal_ms=i*DAY,net40_pct=1.,entered=True) for i in range(40)]
        result=diagnostics(rows,rows)
        self.assertEqual(result['mean_net40_ci95'],[1.,1.])
        self.assertEqual(result['paired_difference_ci95'],[0.,0.])

    def test_price_plan_reference_not_order(self):
        r=price_plan(100,('WAIT15','PARTIAL',4.,2.))
        self.assertEqual(r['initial_stop'],98.)
        self.assertEqual(r['target_or_activation'],104.)
        self.assertEqual(r['partial_at_target'],.5)

    def test_insufficient_cohort_does_not_invent_targets(self):
        report={'cohorts':{'S5|observe|spot|confirmed':{
            'selection':{'config':None},'decision':'insufficient_selection_sample'}}}
        r=runner.plans_at_price(report,'S5',100.)
        self.assertIsNone(r[0]['plan'])
        self.assertTrue(r[0]['research_only'])
        with self.assertRaises(ValueError):
            runner.plans_at_price(report,'S5',float('nan'))

    def test_market_and_timing_identity(self):
        history=[dict(strategy=s,symbol='PEPEUSDT',time_ms=0,universe='core30') for s in ('S1','S2','S3')]
        rows,_=normalize(history,[],{'PEPEUSDT':'1000PEPEUSDT'},[])
        for e in rows:
            self.assertEqual(e['anchor_ms'],STEP)
            self.assertEqual(e['market'],'um' if e['strategy']=='S2' else 'spot')
            self.assertEqual(e['contract'],'1000PEPEUSDT' if e['strategy']=='S2' else 'PEPEUSDT')

    def test_backup_dedup_receipt_and_secret_whitelist(self):
        base=dict(strategy='S5',symbol='BTCUSDT',direction='LONG',bar_time='2026-08-01T00:00:00Z',
                  notified_at='2026-08-01T01:01:00Z',performance_market='spot',event_id='a',token='DO_NOT_EXPORT')
        receipt={**base,'delivery_confirmed':True,'delivered_at':'2026-08-01T01:05:00Z'}
        rows,rejected=normalize([], [base,receipt], {}, [])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['delivery'],'confirmed')
        self.assertEqual(rows[0]['anchor_ms'],stamp('2026-08-01T01:10:00Z'))
        self.assertNotIn('DO_NOT_EXPORT',json.dumps(rows))
        self.assertEqual(rejected['duplicate_backup_event'],1)

    def test_missing_prices_never_forward_filled(self):
        event=dict(market='spot',contract='BTCUSDT',anchor_ms=0,end_ms=2*STEP)
        with self.assertRaisesRegex(ValueError,'incomplete'):
            price_window(event,lambda *args:{0:(100,101,99,100)})

    def test_invalid_ohlc(self):
        with self.assertRaises(ValueError):
            validate_bars([(100,99,98,100)])

    def test_non_latin_contract_names_not_misclassified_as_bad_records(self):
        self.assertTrue(valid_contract('\u9f99\u867eUSDT'))
        self.assertFalse(valid_contract('../BTCUSDT'))
        self.assertFalse(valid_contract('BTC\nUSDT'))

    def test_spot_microseconds_and_duplicate_guard(self):
        start=stamp('2025-01-01T00:00:00Z')
        line=f'{start*1000},100,101,99,100,1,{(start+STEP)*1000-1},100,1,1,1,0\n'
        def archive(text):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:z.writestr('prices.csv',text)
            return buf.getvalue()
        bars=parse_zip(archive(line),'2025-01-01')
        self.assertEqual(list(bars),[start])
        with self.assertRaisesRegex(ValueError,'invalid_bar'):
            parse_zip(archive(line+line),'2025-01-01')

    def test_conflicting_funding_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); recent=root/'recent'; recent.mkdir()
            old=root/'old.json'; old.write_text(json.dumps({'BTCUSDT':[[0,.001]]}))
            (recent/'BTCUSDT.json').write_text(json.dumps({'contract':'BTCUSDT','rows':[{'t':0,'rate':.002}]}))
            with self.assertRaisesRegex(ValueError,'conflicting'):
                merge_funding(old,recent,{})

    def test_freeze_precedes_control_and_deterministic_offline_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); data=root/'research/data'; data.mkdir(parents=True)
            (data/'manifest_um89.json').write_text(json.dumps({'contract_map':{}}))
            output=root/'out'; output.mkdir()
            (output/'plan.json').write_text(json.dumps({'protocol_sha256':'fixture_protocol'}))
            e=dict(key='a',cohort='S5|observe|spot|confirmed',strategy='S5',signal_ms=0,
                   anchor_ms=STEP,end_ms=HOUR,market='spot',contract='BTCUSDT')
            (output/'events.jsonl').write_text(json.dumps(e)+'\n')
            def checked_evaluate(*args):
                self.assertTrue((output/'frozen_selection.json').exists())
                return evaluate(*args)
            candles={t:(100,101,99,100) for t in range(0,HOUR,STEP)}
            original_sha=runner.sha
            def fixture_sha(path):
                return 'fixture_protocol' if Path(path).name=='PREREG_ALL_EXECUTION.md' else original_sha(path)
            with patch.object(runner,'ROOT',root), patch.object(runner,'merge_funding',return_value=({},{})), \
                 patch.object(runner,'load_day',return_value=(candles,{})), \
                 patch.object(runner,'sha',side_effect=fixture_sha), \
                 patch.object(runner,'evaluate',side_effect=checked_evaluate), patch('builtins.print'):
                first=runner.run(output,root/'funding')
                second=runner.run(output,root/'funding')
            self.assertEqual(first,second)
            result=first['cohorts'][e['cohort']]
            self.assertEqual(result['scenarios']['baseline']['ALL']['n'],1)
            self.assertIsNone(result['selection']['config'])


if __name__=='__main__':
    unittest.main()
