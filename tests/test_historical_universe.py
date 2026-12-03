import io
import hashlib
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import numpy as np
import pandas as pd

from research.historical_universe import HOUR, features, ranks, edge_times, monthly_keys, parse_listing, parse_hourly, verified_zip
from research.eval_historical_universe import price_outcome, PARTITIONS, gate
from research.amd_poc import Rules, simulate
from research.historical_g1_metrics import conditions,nullable_edges,parse_metrics,resolve_metric_duplicates


def frame(n=30):
    return pd.DataFrame(dict(open_time=np.arange(n)*HOUR,open=[100.]*n,high=[101.]*n,
                            low=[99.]*n,close=np.arange(n)+100.,volume=[1.]*n,quote_volume=[10.]*n))


class HistoricalUniverseTests(unittest.TestCase):
    def test_features_require_25_actual_contiguous_bars(self):
        data=frame(); result=features(data)
        self.assertTrue(result.return_24h.iloc[:24].isna().all())
        self.assertAlmostEqual(result.return_24h.iloc[24],.24)
        missing=data.drop(index=12)
        self.assertTrue(features(missing).return_24h.isna().all())

    def test_future_winner_does_not_change_current_ranking(self):
        data=frame(); before=features(data.iloc[:26])
        data.loc[29,'close']=1e9
        after=features(data)
        pd.testing.assert_frame_equal(before,after.iloc[:26])
        ranked=ranks(pd.DataFrame({'B':[.1,.9],'A':[.2,.1]}))
        self.assertEqual(ranked.loc[0,'A'],1)
        self.assertEqual(ranked.loc[0,'B'],2)

    def test_deterministic_ties_and_delisted_not_filled(self):
        ranked=ranks(pd.DataFrame({'Z':[.1,np.nan],'A':[.1,.3]}))
        self.assertEqual(ranked.loc[0,'A'],1)
        self.assertEqual(ranked.loc[0,'Z'],2)
        self.assertTrue(pd.isna(ranked.loc[1,'Z']))

    def test_volume_baseline_does_not_include_signal_volume(self):
        data=frame(); data.loc[24,'quote_volume']=1000
        self.assertEqual(features(data).volume_ratio.iloc[24],100)
        self.assertTrue(np.isfinite(features(data).volume_ratio.iloc[25]))

    def test_zero_volume_not_infinite_signal(self):
        data=frame(); data['quote_volume']=0
        self.assertTrue(features(data).volume_ratio.isna().all())

    def test_edge_cooldown_and_gap_reset(self):
        c=pd.Series([True,True,False,True,False,True],index=np.array([0,1,2,23,24,25])*HOUR)
        self.assertEqual(edge_times(c),[0,25*HOUR])
        gap=pd.Series([True,True],index=[0,25*HOUR])
        self.assertEqual(edge_times(gap),[0,25*HOUR])

    def test_listing_pagination_marker(self):
        raw=b'<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>true</IsTruncated><NextMarker>Z/</NextMarker><CommonPrefixes><Prefix>A/</Prefix></CommonPrefixes></ListBucketResult>'
        self.assertEqual(parse_listing(raw),(['A/'],[],True,'Z/'))
        with self.assertRaises(ValueError):
            parse_listing(raw.replace(b'<NextMarker>Z/</NextMarker>',b''))
        with self.assertRaises(ValueError):parse_listing(b'<Error><Code>AccessDenied</Code></Error>')

    def test_only_exact_contract_hourly_zip_within_frozen_period(self):
        root='data/futures/um/monthly/klines/LUNAUSDT/1h/'
        keys=[root+'LUNAUSDT-1h-2021-01.zip',root+'LUNAUSDT-1h-2021-01.zip.CHECKSUM',
              root+'LUNAUSDT-1h-2026-10.zip',root+'LUNAUSDT-15m-2021-01.zip']
        result=monthly_keys(keys,'LUNAUSDT')
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['month'],'2021-01')

    def test_hourly_parser_keeps_quote_volume(self):
        raw=io.BytesIO(); t=int(pd.Timestamp('2021-01-01',tz='UTC').timestamp()*1000)
        with zipfile.ZipFile(raw,'w') as z:
            z.writestr('x.csv',f'{t},100,101,99,100,1,{t+HOUR-1},123,1,1,1,0\n')
        parsed=parse_hourly(raw.getvalue(),'2021-01')
        self.assertEqual(parsed.quote_volume.iloc[0],123)
        with self.assertRaises(ValueError):parse_hourly(raw.getvalue(),'2021-02')

    def test_entry_next_open_exit_four_hours_after_entry(self):
        t=PARTITIONS[0][1]+30*HOUR
        bars=np.array([[t+i*HOUR,100+i,110+i,90+i,101+i,1] for i in range(30)],dtype=float)
        event=dict(decision_ms=t+HOUR,bar_open_ms=t,symbol='OLDUSDT',rule='p0')
        result=price_outcome(event,bars)
        self.assertEqual(result['entry'],101)
        self.assertEqual(result['exit_price'],105)
        self.assertEqual(result['exit_time'],t+5*HOUR)
        self.assertEqual(result['status'],'HORIZON')
        self.assertAlmostEqual(result['net40_ex_funding_pct'],100*(105/101-1)-.4)
        self.assertEqual(result['funding_cost_status'],'not_modeled')

    def test_missing_path_not_loss_and_partition_purge(self):
        t=PARTITIONS[0][2]-2*HOUR
        bars=np.array([[t+i*HOUR,100,101,99,100,1] for i in range(30)],dtype=float)
        event=dict(decision_ms=t+HOUR,bar_open_ms=t,symbol='OLDUSDT',rule='p0')
        result=price_outcome(event,bars)
        self.assertEqual(result['status'],'pending')
        self.assertNotIn('gross_pct',result)
        self.assertNotEqual(result['personal']['status'],'complete')
        event['decision_ms']=PARTITIONS[0][1]+30*HOUR
        self.assertEqual(price_outcome(event,bars)['reason'],'missing_next_open')

    def test_optional_amd_filter_does_not_change_default_or_use_entry_bar(self):
        rules=Rules(min_bars=2,max_bars=3,atr_period=2,rows=4,setup_validity=8,sweep_validity=3)
        bars=np.array([[0,100,101,99,100,10],[HOUR,100,101,99,100,10],
            [2*HOUR,100,100,98,99.1,10],[3*HOUR,100,100.5,99,100,10],
            [4*HOUR,100.4,110,100,106,10]],dtype=float)
        default=simulate(bars,HOUR,rules)
        all_true=simulate(bars,HOUR,rules,[True]*5)
        self.assertEqual(default,all_true)
        allowed=[False]*5; allowed[3]=True
        self.assertEqual(default,simulate(bars,HOUR,rules,allowed))
        allowed[3]=False; allowed[4]=True
        rejected=simulate(bars,HOUR,rules,allowed)
        self.assertFalse(rejected[0]); self.assertEqual(rejected[2]['point_in_time_selection'],1)
        with self.assertRaises(ValueError):simulate(bars,HOUR,rules,[True])

    def test_gate_requires_old_recent_positive_ci_and_independent_days(self):
        good=dict(small_sample=False,mean_net40_ex_funding_pct=.2,mean_net40_week_block_ci95=[.01,.3])
        groups={'older_history/p0/LONG':good,'recent_control/p0/LONG':good}
        self.assertTrue(gate(groups,'p0'))
        groups['recent_control/p0/LONG']=dict(good,mean_net40_week_block_ci95=[-.01,.3])
        self.assertFalse(gate(groups,'p0'))

    def test_metrics_exact_boundary_not_last_5m_or_future(self):
        idx=pd.Index([HOUR],name='open_time')
        f=pd.DataFrame({'p1':[True]},index=idx)
        metrics=pd.DataFrame({'timestamp':[0,HOUR,HOUR+55*60000,2*HOUR],
                              'oi':[100.,103.,10.,1.], 'ls':[1.,.9,10.,10.]})
        c,fields=conditions(f,metrics)
        self.assertTrue(c.iloc[0]);self.assertAlmostEqual(fields.oi_change.iloc[0],.03)
        self.assertEqual(fields.ls.iloc[0],.9)

    def test_unknown_metrics_not_false_edge_or_failure(self):
        f=pd.DataFrame({'p1':[True]},index=[HOUR])
        metrics=pd.DataFrame({'timestamp':[0,HOUR+5*60000],'oi':[100.,103.],'ls':[1.,.9]})
        c,_=conditions(f,metrics)
        self.assertTrue(pd.isna(c.iloc[0]))
        mask=pd.Series([False,pd.NA,True,True,False,True],
                       index=np.arange(6)*HOUR,dtype='boolean')
        events,skipped=nullable_edges(mask)
        self.assertEqual(events,[5*HOUR]);self.assertEqual(skipped,1)

    def test_metrics_parser_date_symbol_duplicates_and_missing_fields(self):
        def raw(text):
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:z.writestr('data.csv',text)
            return b.getvalue()
        header='create_time,symbol,sum_open_interest,count_long_short_ratio\n'
        row='2021-01-01 00:00:00,LUNAUSDT,100,.9\n'
        parsed=parse_metrics(raw(header+row),'LUNAUSDT','2021-01-01')
        self.assertEqual(parsed.oi.iloc[0],100)
        self.assertEqual(parsed.timestamp.iloc[0],1609459200000)
        with self.assertRaises(ValueError):parse_metrics(raw(header+row),'NEWUSDT','2021-01-01')
        repeated=parse_metrics(raw(header+row+row),'LUNAUSDT','2021-01-01')
        self.assertEqual(len(repeated),1)
        conflict=row+'2021-01-01 00:00:00,LUNAUSDT,101,.9\n'
        with self.assertRaisesRegex(ValueError,'conflicting_duplicate_metrics'):
            parse_metrics(raw(header+conflict),'LUNAUSDT','2021-01-01')
        with self.assertRaises(ValueError):parse_metrics(raw(header+row),'LUNAUSDT','2021-01-02')
        jitter='2021-01-01 12:00:02,LUNAUSDT,101,.8\n'
        parsed_jitter=parse_metrics(raw(header+jitter),'LUNAUSDT','2021-01-01')
        self.assertEqual(parsed_jitter.timestamp.iloc[0],1609502402000)
        boundary='2021-01-02 00:00:55,LUNAUSDT,102,.7\n'
        parsed_boundary=parse_metrics(raw(header+boundary),'LUNAUSDT','2021-01-01')
        self.assertEqual(parsed_boundary.timestamp.iloc[0],1609545655000)
        too_late='2021-01-02 00:01:01,LUNAUSDT,102,.7\n'
        with self.assertRaisesRegex(ValueError,'metrics_date_mismatch'):
            parse_metrics(raw(header+too_late),'LUNAUSDT','2021-01-01')
        missing=parse_metrics(raw(header+row.replace('100,.9','0,NaN')),'LUNAUSDT','2021-01-01')
        self.assertTrue(missing.oi.isna().all());self.assertTrue(missing.ls.isna().all())

    def test_conflicting_midnight_snapshots_become_unknown_not_chosen(self):
        t=1609459200000
        metrics=pd.DataFrame({'timestamp':[t,t,t+HOUR],
                              'oi':[100.,101.,105.],'ls':[.8,.7,.6]})
        clean,ambiguous=resolve_metric_duplicates(metrics)
        self.assertEqual(ambiguous,[t])
        self.assertEqual(clean.timestamp.tolist(),[t+HOUR])
        identical=pd.DataFrame({'timestamp':[t,t],'oi':[100.,100.],'ls':[.8,.8]})
        deduped,ambiguous=resolve_metric_duplicates(identical)
        self.assertEqual(ambiguous,[])
        self.assertEqual(len(deduped),1)

    def test_verified_archive_cache_rejects_changed_checksum(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as z:z.writestr('x.csv','a,b\n1,2\n')
        raw=buffer.getvalue();name='OLDUSDT-1h-2021-01.zip'
        key='data/futures/um/monthly/klines/OLDUSDT/1h/'+name
        proof=hashlib.sha256(raw).hexdigest()+'  '+name
        responses=[SimpleNamespace(status_code=200,content=raw),
                   SimpleNamespace(status_code=200,text=proof,raise_for_status=lambda:None)]
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            with patch('research.historical_universe.get',side_effect=responses) as http:
                contents,meta=verified_zip(key,out)
                self.assertEqual(contents,raw);self.assertEqual(meta['status'],'download')
                self.assertEqual(http.call_count,2)
            with patch('research.historical_universe.get',side_effect=AssertionError('must_not_request')):
                self.assertEqual(verified_zip(key,out)[1]['status'],'cache')
                (out/'zip'/key).with_suffix('.zip.CHECKSUM').write_text('bad  '+name)
                with self.assertRaises(ValueError):verified_zip(key,out)

    def test_archive_404_is_not_fabricated_empty_prices(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            with patch('research.historical_universe.get',return_value=SimpleNamespace(status_code=404)):
                raw,meta=verified_zip('missing.zip',out)
            self.assertIsNone(raw);self.assertEqual(meta['status'],'missing_404')
            self.assertFalse((out/'zip').exists())


if __name__=='__main__':unittest.main()
