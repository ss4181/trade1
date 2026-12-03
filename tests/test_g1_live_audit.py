import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research.audit_g1_live import audit, confirmed_rows, sanitize, summarize
from research.audit_g1_entries import (MINUTE, HOUR, SCENARIOS, bracket, ceil_minute,
    check_published, evaluate, iso, load_prices, ms, parse_bars, path_stats,
    summarize as entry_summary)


def event(eid='a', delivery='2026-10-01T13:00:10Z'):
    return dict(event_id=eid,strategy='G1',symbol='BTCUSDT',direction='LONG',
        delivered_at=delivery,delivery_confirmed=True,config_version='g1v2',
        performance_market='um_perp',horizon_h=4,signal_price=100,
        price_target=dict(entry_ref=100,measurement_version='signal-reference-touch-v1',
            config_version='g1v2',delivery_evidence='confirmed',status='expired',path_complete=True,
            targets=[dict(level_pct=2,hit_at='2026-10-01T14:00:00Z',status='HIT')]))


def snapshot(rows):
    return dict(published_at='2026-10-03T18:00:19Z',rows=rows)


def prices(row):
    start=ms(row['delivered_at'])//MINUTE*MINUTE
    return {t:(100,100.5,99.5,100) for t in range(start,start+4*HOUR,MINUTE)}


class G1LiveAuditTests(unittest.TestCase):
    def test_duplicate_unconfirmed_does_not_hide_confirmed(self):
        r=event(); old={**r,'delivery_confirmed':False}
        found,rejected=confirmed_rows(snapshot([old,r,r]))
        self.assertEqual(len(found),1)
        self.assertEqual(rejected,{'delivery_unconfirmed':1,'duplicate_id':1})

    def test_first_confirmed_delivery_retained(self):
        rows=[event(delivery='2026-10-01T13:05:10Z'),event()]
        self.assertEqual(confirmed_rows(snapshot(rows))[0][0]['delivered_at'],event()['delivered_at'])

    def test_invalid_future_times_rejected(self):
        rows=[event('a','bad'),event('b','2026-10-04T13:00:10Z'),event('c','2026-10-01T13:00:10')]
        found,rejected=confirmed_rows(snapshot(rows))
        self.assertFalse(found)
        self.assertEqual(sum(rejected.values()),3)

    def test_pending_hit_not_promoted_to_matured(self):
        r=event(); r['price_target']['status']='active'
        r['price_target']['path_complete']=False
        s=summarize([r])['levels']['2']
        self.assertEqual(s['pending_hit'],1)
        self.assertEqual(s['observed_hits_including_pending'],1)
        self.assertEqual(s['resolved'],0)
        self.assertIsNone(s['rate_pct'])

    def test_unknown_not_replaced_with_older_winners(self):
        rows=[event(str(i),f'2026-10-01T13:{i:02d}:10Z') for i in range(6)]
        rows[-1]['price_target']['measurement_version']='legacy'
        s=audit(snapshot(rows))['recent']['5']['levels']['2']
        self.assertEqual(s['hit'],4)
        self.assertEqual(s['unknown'],1)

    def test_incomplete_expired_not_a_miss(self):
        r=event(); r['price_target']['path_complete']=False
        s=summarize([r])['levels']['2']
        self.assertEqual(s['unknown'],1)
        self.assertEqual(s['resolved'],0)

    def test_nested_unrelated_fields_not_exported(self):
        r=event(); r['token']='secret-sentinel'
        r['price_target']['token']='secret-sentinel'
        r['price_target']['targets'][0]['chat_id']='secret-sentinel'
        s=sanitize(dict(now=snapshot([])['published_at'],signals=[r],strategies=[{'token':'secret-sentinel'}]))
        self.assertNotIn('secret-sentinel',json.dumps(s))

    def test_parse_candles_rejects_future_duplicate_and_invalid(self):
        row=[0,'100','101','99','100','1',MINUTE-1,'1',1,'1','1','0']
        self.assertEqual(len(parse_bars([row],0,MINUTE)),1)
        for rows,start,end in (([row,row],0,MINUTE),([row],MINUTE,2*MINUTE),
                               ([row[:2]],0,MINUTE)):
            with self.assertRaises(ValueError):
                parse_bars(rows,start,end)
        row[2]='NaN'
        with self.assertRaises(ValueError):
            parse_bars([row],0,MINUTE)

    def test_entry_excludes_delivery_partial_minute(self):
        r=event(); data=prices(r); data[ms(r['delivered_at'])//MINUTE*MINUTE]=(100,200,1,100)
        out=evaluate(r,data,ms(snapshot([])['published_at']))
        s=out['scenarios']['minute_open']
        self.assertEqual(s['entry_at'],'2026-10-01T13:01:00+00:00')
        self.assertLess(s['path']['mfe_pct'],1)
        self.assertGreater(s['path']['mae_pct'],-1)
        self.assertEqual(s['n_bars'],239)

    def test_wait_does_not_extend_deadline(self):
        r=event(); out=evaluate(r,prices(r),ms(snapshot([])['published_at']))
        now=out['scenarios']['minute_open']; waited=out['scenarios']['wait15']
        self.assertEqual(now['last_closed_bar_end'],waited['last_closed_bar_end'])
        self.assertEqual(now['n_bars']-waited['n_bars'],15)

    def test_missing_minute_never_filled(self):
        r=event(); data=prices(r); del data[ceil_minute(ms(r['delivered_at']))+MINUTE]
        self.assertEqual(evaluate(r,data,ms(snapshot([])['published_at']))['status'],'unavailable')

    def test_pending_uses_no_future_bars_and_no_timeout_result(self):
        r=event(); data=prices(r); cutoff=ms('2026-10-01T14:00:00Z')
        data[cutoff]=(100,200,1,100)
        out=evaluate(r,data,cutoff)
        self.assertEqual(out['status'],'pending')
        self.assertEqual(out['scenarios']['minute_open']['brackets'],{})
        self.assertLess(out['scenarios']['minute_open']['path']['mfe_pct'],1)
        self.assertEqual(entry_summary([out])['scenarios']['minute_open']['n_entered'],0)

    def test_spot_rejected(self):
        r=event(); r['performance_market']='spot'
        self.assertEqual(evaluate(r,prices(r),ms(snapshot([])['published_at']))['reason'],'incompatible_event')

    def test_confirmation_uses_only_closed_history(self):
        r=event(); data=prices(r); start=ceil_minute(ms(r['delivered_at']))
        data[start+4*MINUTE]=(100,102,99.5,101)
        out=evaluate(r,data,ms(snapshot([])['published_at']))['scenarios']['confirm5']
        self.assertEqual(out['entry_at'],iso(start+5*MINUTE))
        self.assertEqual(out['entry'],100)
        # Change entry/future high, not confirmation history.
        data[start+5*MINUTE]=(100,500,1,100)
        self.assertEqual(evaluate(r,data,ms(snapshot([])['published_at']))['scenarios']['confirm5']['status'],'measured')

    def test_failed_confirmation_is_no_entry_not_replaced(self):
        r=event(); out=evaluate(r,prices(r),ms(snapshot([])['published_at']))
        self.assertEqual(out['scenarios']['confirm5']['status'],'no_entry')
        s=entry_summary([out])['scenarios']['confirm5']
        self.assertEqual(s['n_no_entry'],1)
        self.assertEqual(s['n_entered'],0)

    def test_stop_first_and_gap_loss(self):
        self.assertEqual(bracket([(100,104,97,100)],100,2,2)['status'],'AMBIGUOUS_SL')
        self.assertAlmostEqual(bracket([(95,101,94,100)],100,2,2)['gross_pct'],-5)
        self.assertEqual(bracket([(103,104,97,100)],100,2,2)['status'],'TP')

    def test_mae_bounds_do_not_invent_intrabar_order(self):
        out=path_stats([(100,101,99,100),(100,104,95,103)],100,0)['targets']['2']
        self.assertAlmostEqual(out['mae_excluding_hit_bar_pct'],-1)
        self.assertAlmostEqual(out['mae_including_hit_bar_pct'],-5)

    def test_first_minutes_missed_by_five_minute_tracker(self):
        r=event(); data=prices(r); start=ceil_minute(ms(r['delivered_at']))
        data[start]=(100,103,99.5,100)
        r['price_target']['targets'][0]['hit_at']=None
        out=evaluate(r,data,ms(snapshot([])['published_at']))
        self.assertTrue(out['scenarios']['reference']['path']['targets']['2']['hit'])
        self.assertTrue(out['published_5m_check']['all_hit_times_match'])
        self.assertIsNone(out['published_5m_check']['targets']['2']['rebuilt_hit_at'])

    def test_five_minute_hit_bucket_and_worst_low(self):
        r=event(); data=prices(r); hit=ms('2026-10-01T14:03:00Z')
        data[hit]=(100,103,99,100); data[hit+MINUTE]=(100,101,90,100)
        out=check_published(r,data,ms(snapshot([])['published_at']))
        self.assertTrue(out['all_hit_times_match'])
        self.assertAlmostEqual(out['targets']['2']['rebuilt_pre_hit_mae_pct'],-10)

    def test_offline_cache_miss_does_not_call_network(self):
        with tempfile.TemporaryDirectory() as folder, patch('requests.get',side_effect=AssertionError('network')):
            data,meta=load_prices(Path(folder),event(),ms(snapshot([])['published_at']))
        self.assertEqual(data,{})
        self.assertEqual(meta['status'],'missing_cache')

    def test_repeat_evaluation_deterministic(self):
        r=event(); data=prices(r); cutoff=ms(snapshot([])['published_at'])
        self.assertEqual(evaluate(r,data,cutoff),evaluate(copy.deepcopy(r),data,cutoff))


if __name__=='__main__':
    unittest.main()
