from dataclasses import replace
import io
import unittest
import zipfile

import numpy as np

from research.amd_poc import Machine, Rules, exit_on_bar, simulate, touches, volume_profile, wilder_atr
from research.eval_amd_poc import BOUNDARY, parse_month, stats, validate, week_block_ci
import pandas as pd

STEP=900_000
RULES=Rules(min_bars=2,max_bars=3,atr_period=2,rows=4,setup_validity=8,sweep_validity=3)


def bar(index,o=100,h=101,l=99,c=100,v=10):
    return np.array([index*STEP,o,h,l,c,v],dtype=float)


def locked(rules=RULES):
    machine=Machine(rules)
    machine.update(bar(0),2.,0); machine.update(bar(1),2.,1)
    return machine


class AMDPocTests(unittest.TestCase):
    def test_volume_conservation_including_flat_bar(self):
        bars=[bar(0,v=10),bar(1,h=100,l=100,v=7)]
        _,volumes=volume_profile(bars,99,101,4)
        self.assertAlmostEqual(volumes.sum(),17)

    def test_poc_is_max_volume_bin_not_vwap(self):
        _,v=volume_profile([bar(0,v=4),bar(1,h=99.5,l=99,c=99.1,v=16)],99,101,4)
        poc,_=volume_profile([bar(0,v=4),bar(1,h=99.5,l=99,c=99.1,v=16)],99,101,4)
        self.assertEqual(poc,99.25)
        self.assertEqual(int(v.argmax()),0)

    def test_zero_range_no_division_by_zero(self):
        poc,v=volume_profile([bar(0,h=101,l=101,c=101,v=4)],99,101,4)
        self.assertEqual(poc,100.75)
        self.assertEqual(v[-1],4)
        with self.assertRaises(ValueError):
            volume_profile([bar(0)],100,100,4)

    def test_zero_volume_profile_rejected(self):
        with self.assertRaises(ValueError):
            volume_profile([bar(0,v=0)],99,101,4)

    def test_no_sweep_on_accumulation_detection_bar(self):
        m=locked()
        self.assertEqual(m.state,'RANGE')
        self.assertNotIn('swept',m.setup)

    def test_poc_cross_without_sweep_has_no_entry(self):
        m=locked()
        self.assertIsNone(m.update(bar(2,c=99.1),2.,2))
        self.assertIsNone(m.update(bar(3,c=100.5),2.,3))
        self.assertEqual(m.state,'RANGE')

    def test_sweep_reentry_then_later_confirmation(self):
        m=locked()
        self.assertIsNone(m.update(bar(2,h=100,l=98,c=99.1),2.,2))
        self.assertEqual(m.state,'POC')
        signal=m.update(bar(3,h=100.5,l=99,c=100),2.,3)
        self.assertEqual(signal['direction'],'LONG')
        self.assertAlmostEqual(signal['stop'],97.8)
        self.assertEqual(m.state,'ENTRY_PENDING')

    def test_profile_stays_locked_despite_future_volume(self):
        m=locked(); old=dict(m.setup)
        m.update(bar(2,h=100,l=98,c=99.1,v=100000),4.,2)
        self.assertEqual(m.setup['poc'],old['poc'])
        self.assertEqual(m.setup['atr'],old['atr'])
        self.assertEqual(m.setup['low'],old['low'])

    def test_close_outside_rejected_with_strict_setting(self):
        m=locked(); m.update(bar(2,h=100,l=98,c=98.5),2.,2)
        self.assertEqual(m.state,'SEARCH')
        self.assertEqual(m.counts['sweep_close_outside'],1)

    def test_non_strict_requires_actual_reentry_before_cross(self):
        m=locked(replace(RULES,close_inside=False))
        m.update(bar(2,h=100,l=98,c=98.5),2.,2)
        self.assertEqual(m.state,'REENTRY')
        self.assertIsNone(m.update(bar(3,h=100,l=98.5,c=99.1),2.,3))
        self.assertEqual(m.state,'POC')
        self.assertIsNotNone(m.update(bar(4,h=100.5,l=99,c=100),2.,4))

    def test_double_sweep_rejected(self):
        m=locked(); m.update(bar(2,h=103,l=97),2.,2)
        self.assertEqual(m.state,'SEARCH')
        self.assertEqual(m.counts['dual_sweep'],1)

    def test_expired_sweep_cannot_open_later_cross(self):
        m=locked(); m.update(bar(2,h=100,l=98,c=99.1),2.,2)
        for i in range(3,7):
            self.assertIsNone(m.update(bar(i,c=99.1),2.,i))
        self.assertEqual(m.state,'SEARCH')
        self.assertIsNone(m.update(bar(7,c=100),2.,7))

    def test_short_sequence(self):
        m=locked(); m.update(bar(2,h=102,l=100,c=100.5),2.,2)
        signal=m.update(bar(3,h=100.5,l=98.9,c=99),2.,3)
        self.assertEqual(signal['direction'],'SHORT')
        self.assertAlmostEqual(signal['stop'],102.2)

    def test_minimum_sweep_distance(self):
        m=locked(); m.update(bar(2,h=100,l=98.9,c=99.1),2.,2)
        self.assertEqual(m.state,'RANGE')

    def test_long_only_excludes_short(self):
        m=locked(replace(RULES,direction='Long'))
        m.update(bar(2,h=102,l=100,c=100.5),2.,2)
        self.assertIsNone(m.update(bar(3,h=100.5,l=98.9,c=99),2.,3))
        self.assertEqual(m.counts['direction_filtered'],1)

    def test_stop_lock_after_signal(self):
        m=locked(); m.update(bar(2,h=100,l=98,c=99.1),2.,2)
        signal=m.update(bar(3,h=100.5,l=99,c=100),2.,3)
        stop=signal['stop']
        self.assertIsNone(m.update(bar(4,h=104,l=95,c=96),2.,4))
        self.assertEqual(signal['stop'],stop)

    def test_long_short_exit_symmetry_and_ambiguous(self):
        long=dict(direction='LONG',stop=98,target=104)
        short=dict(direction='SHORT',stop=102,target=96)
        self.assertEqual(exit_on_bar(bar(0,h=105,l=97),long)[0],'AMBIGUOUS_SL')
        self.assertEqual(exit_on_bar(bar(0,h=103,l=95),short)[0],'AMBIGUOUS_SL')
        self.assertEqual(exit_on_bar(bar(0,o=95,h=97,l=94,c=96),long),('SL_GAP',95.))
        self.assertEqual(exit_on_bar(bar(0,o=105,h=106,l=103,c=104),short),('SL_GAP',105.))

    def test_entry_only_on_next_bar_open(self):
        bars=np.array([bar(0),bar(1),bar(2,h=100,l=98,c=99.1),
            bar(3,h=100.5,l=99,c=100),bar(4,o=100.4,h=110,l=100,c=106)])
        trades,_,_,_=simulate(bars,STEP,RULES)
        self.assertEqual(len(trades),1)
        self.assertEqual(trades[0]['entry_index'],4)
        self.assertEqual(trades[0]['entry'],100.4)
        self.assertAlmostEqual(trades[0]['target']-100.4,2*(100.4-trades[0]['stop']))

    def test_prefix_invariance_of_confirmed_signals(self):
        prefix=np.array([bar(0),bar(1),bar(2,h=100,l=98,c=99.1),
            bar(3,h=100.5,l=99,c=100),bar(4,h=110,l=100,c=106)])
        first=simulate(prefix,STEP,RULES)[0]
        extended=np.vstack((prefix,bar(5,o=106,h=200,l=1,c=100,v=1e9)))
        second=simulate(extended,STEP,RULES)[0]
        self.assertEqual(first[0],second[0])

    def test_gap_cancels_pending_and_resets_atr(self):
        bars=np.array([bar(0),bar(1),bar(2,h=100,l=98,c=99.1),
            bar(3,h=100.5,l=99,c=100),bar(6,h=110,l=100,c=106)])
        trades,_,rejected,gaps=simulate(bars,STEP,RULES)
        self.assertFalse(trades)
        self.assertEqual(rejected['pending_entry_gap'],1)
        self.assertEqual(gaps,1)
        self.assertTrue(np.isnan(wilder_atr(bars,2,STEP)[-1]))

    def test_open_position_at_end_is_pending(self):
        bars=np.array([bar(0),bar(1),bar(2,h=100,l=98,c=99.1),
            bar(3,h=100.5,l=99,c=100),bar(4,h=101,l=99,c=100)])
        trade=simulate(bars,STEP,RULES)[0][0]
        self.assertEqual(trade['status'],'pending')
        self.assertNotIn('gross_pct',trade)

    def test_touch_horizon_missing_not_a_failure(self):
        trade=dict(entry_index=0,entry_time=0,entry=100,direction='LONG')
        result=touches(np.array([bar(0)]),trade,STEP)
        self.assertEqual(result['status'],'pending_or_missing')

    def test_personal_24h_label_purged_at_discovery_boundary(self):
        row=dict(status='pending',entry_time=BOUNDARY-STEP,
                 personal=dict(status='complete',mfe_pct=5,mae_pct=-2,
                    targets={str(i):dict(hit=True,mae_including_hit_bar_pct=-2,minutes_upper=15) for i in (2,3,5,10)}))
        self.assertEqual(stats([row],BOUNDARY)['personal_n'],0)
        self.assertEqual(stats([row])['personal_n'],1)

    def test_invalid_ohlcv_not_silently_cleaned(self):
        data=pd.DataFrame([bar(0,h=98)],columns=('open_time','open','high','low','close','volume'))
        with self.assertRaises(ValueError):
            validate(data,STEP)

    def test_archive_close_time_validation(self):
        def zipped(close_time):
            buffer=io.BytesIO()
            with zipfile.ZipFile(buffer,'w') as archive:
                archive.writestr('data.csv',f'0,100,101,99,100,1,{close_time},1,1,1,1,0\n')
            return buffer.getvalue()
        self.assertEqual(len(parse_month(zipped(STEP-1))),1)
        with self.assertRaises(ValueError):
            parse_month(zipped(STEP))

    def test_cluster_interval_requires_independent_days(self):
        same_day=[dict(entry_time=0,net40_ex_funding_pct=1.) for _ in range(100)]
        self.assertIsNone(week_block_ci(same_day))
        different_days=[dict(entry_time=i*86_400_000,net40_ex_funding_pct=1.) for i in range(40)]
        self.assertEqual(week_block_ci(different_days),[1.,1.])


if __name__=='__main__':
    unittest.main()
