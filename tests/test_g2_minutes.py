import json
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

from research import eval_g2_minutes as m


class MinuteTests(unittest.TestCase):
    def test_one_minute_resolves_order_hidden_by_five(self):
        bars = [(100,104,99,103), (103,104,97,100)] + [(100,101,99,100)]*3
        self.assertEqual(m.bracket(bars,3,1)['status'],'TP')
        self.assertEqual(m.bracket(m.aggregate(bars,5),3,5)['status'],'AMBIGUOUS_SL')

    def test_stop_first_still_loses_after_later_rebound(self):
        bars = [(100,101,97,99), (99,111,99,110)]
        self.assertEqual(m.bracket(bars,3,1)['status'],'SL')
        self.assertTrue(m.touches(bars)['tp3']['hit'])
        self.assertGreater(m.touches(bars)['mfe_24h_pct'],10)

    def test_same_minute_ambiguity_and_stop_gap(self):
        self.assertEqual(m.bracket([(100,104,97,100)],3,1)['status'],'AMBIGUOUS_SL')
        out = m.bracket([(100,101,99,100),(95,96,94,95)],3,1)
        self.assertEqual(out['status'],'SL_GAP')
        self.assertAlmostEqual(out['gross_pct'],-5)

    def test_timeout_cost_and_pending_gap(self):
        bars = [(100,101,99,100)]*1440
        out = m.bracket(bars,3,1)
        self.assertEqual(out['minutes_to_exit_upper'],1440)
        self.assertAlmostEqual(out['net20_ex_funding_pct'],-.2)
        event = dict(entry_ms=m.HOUR,signal_ms=0,key='x',contract='BTCUSDT',split='A')
        data = {m.HOUR+i*m.MINUTE:b for i,b in enumerate(bars)}
        self.assertEqual(m.evaluate(event,data,m.HOUR+m.DAY-1)['status'],'pending')
        self.assertEqual(m.evaluate(event,data,m.HOUR+m.DAY)['status'],'complete')
        del data[m.HOUR+15*m.MINUTE]
        self.assertEqual(m.evaluate(event,data,m.HOUR+m.DAY)['status'],'unavailable')

    def test_selected_event_ids_delayed_entry_and_dedup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            row = dict(key='x',contract='1000BONKUSDT',signal_hour=100,
                       entry_ms=101*m.HOUR,members=[[m.CANDIDATE,'A']])
            (root/'search_outcomes.jsonl').write_text(json.dumps(row)+'\n')
            (root/'confirm_outcomes.jsonl').write_text('')
            events, hashes = m.events_from(root)
            self.assertEqual(events[0]['contract'],'1000BONKUSDT')
            self.assertEqual(len(hashes),2)
            (root/'confirm_outcomes.jsonl').write_text(json.dumps(row)+'\n')
            with self.assertRaises(ValueError):m.events_from(root)

    def test_archive_checksum_and_bad_bar_rejected(self):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw,'w') as z:
            z.writestr('data.csv','0,100,101,99,100,1,59999,1,1,1,1,0\n')
        self.assertEqual(m.parse_zip(raw.getvalue())[0],(100.,101.,99.,100.))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root/'BTCUSDT'/'BTCUSDT-1m-1970-01-01.zip'
            path.parent.mkdir()
            path.write_bytes(raw.getvalue())
            proof = path.with_suffix('.zip.CHECKSUM')
            proof.write_text(hashlib.sha256(raw.getvalue()).hexdigest()+' '+path.name)
            bars, status = m.load_day(root,'BTCUSDT','1970-01-01')
            self.assertEqual(len(bars),1)
            self.assertEqual(status['status'],'cached')
            proof.write_text('0'*64+' '+path.name)
            with self.assertRaises(ValueError):m.load_day(root,'BTCUSDT','1970-01-01')
        bad = io.BytesIO()
        with zipfile.ZipFile(bad,'w') as z:
            z.writestr('data.csv','0,100,90,99,100,1,59999,1,1,1,1,0\n')
        with self.assertRaises(ValueError):m.parse_zip(bad.getvalue())

    def test_price_before_entry_is_never_used(self):
        event = dict(entry_ms=m.HOUR,signal_ms=0,key='x',contract='BTCUSDT',split='A')
        data = {m.HOUR+i*m.MINUTE:(100,101,99,100) for i in range(1440)}
        data[m.HOUR-m.MINUTE] = (100,200,1,100)
        out = m.evaluate(event,data,m.HOUR+m.DAY)
        self.assertFalse(out['touches']['tp3']['hit'])
        self.assertAlmostEqual(out['touches']['mfe_24h_pct'],1)

    def test_summary_missing_is_not_a_loss_and_deterministic(self):
        event = dict(entry_ms=m.HOUR,signal_ms=0,key='x',contract='BTCUSDT',split='A')
        rows = [m.evaluate(event,{},m.HOUR+m.DAY)]
        summary = m.summarize(rows)
        self.assertEqual(summary['ALL']['n_total'],1)
        self.assertEqual(summary['ALL']['n_complete'],0)
        self.assertIsNone(summary['ALL']['scenarios']['1m_tp3']['target_first_lower_pct'])
        self.assertEqual(summary,m.summarize(rows))


if __name__ == '__main__':
    unittest.main()
