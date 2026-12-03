import unittest

from research import sweep_g2_exits as s
from research import eval_g2_minutes as old


class ExitSweepTests(unittest.TestCase):
    def test_fixed_stop_baseline_is_unchanged(self):
        for bars in ([(100,104,99,103)],[(100,101,97,98)],[(100,104,97,100)],
                     [(100,101,99,100)]*4,[(100,101,99,100),(96,97,94,95)]):
            for target in (2,3):
                a,b = s.simulate(bars,target,2),old.bracket(bars,target,1)
                self.assertEqual(a['status'],b['status'])
                self.assertAlmostEqual(a['gross_pct'],b['gross_pct'])

    def test_stop_is_variable_and_gap_fills_at_open(self):
        bars = [(100,101,98.5,100),(100,106,100,105)]
        self.assertEqual(s.simulate(bars,5,1)['status'],'SL')
        self.assertEqual(s.simulate(bars,5,2)['status'],'TP')
        gap = s.simulate([(100,100,100,100),(95,96,94,95)],3,1)
        self.assertAlmostEqual(gap['gross_pct'],-5)

    def test_funding_internal_signed_entry_exit_conservative(self):
        result = dict(exit_index=3,exact_open_exit=False,status='TP')
        rows = [dict(t=i*s.MINUTE+1,rate=rate,mark=100) for i,rate in
                ((0,-.001),(1,-.001),(2,.002),(3,-.001),(4,.05))]
        cost,ambiguous = s.funding_cost(rows,0,100,result)
        self.assertAlmostEqual(cost,.1)
        self.assertEqual(ambiguous,2)

    def test_timeout_funding_and_open_exit_boundary(self):
        rows = [dict(t=2*s.MINUTE+1,rate=-.001,mark=100)]
        result = dict(exit_index=2,exact_open_exit=False,status='TIMEOUT')
        self.assertAlmostEqual(s.funding_cost(rows,0,100,result)[0],-.1)
        result.update(exact_open_exit=True,status='SL_GAP')
        self.assertEqual(s.funding_cost(rows,0,100,result)[0],0)

    def test_funding_missing_coverage_is_not_zero(self):
        source = dict(contract='BTCUSDT',start=0,end_exclusive=2*s.DAY,
                      rows=[dict(t=i*s.HOUR,rate=0.,mark=100) for i in range(0,49,8)])
        self.assertEqual(len(s.funding_window(source,'BTCUSDT',s.HOUR)),3)
        source['rows'].pop(1)
        with self.assertRaisesRegex(ValueError,'funding_gap'):
            s.funding_window(source,'BTCUSDT',s.HOUR)

    def test_selection_ignores_control_and_smooths_single_spike(self):
        grid = {s.label(t,p):{split:dict(mean_R40=0) for split in ('A','B')}
                for t,p in s.GRID}
        grid['tp6_sl3']['A']['mean_R40'] = 100
        grid['tp6_sl3']['B']['mean_R40'] = 100
        for t,p in s.neighbors(2.,1.5):
            for split in ('A','B'):
                grid[s.label(t,p)][split]['mean_R40'] = .1
        ranked = s.select(grid)
        self.assertEqual(ranked[0]['label'],'tp2_sl1.5')
        for value in grid.values():value['C'] = dict(mean_R40=1e6)
        self.assertEqual(ranked,s.select(grid))

    def test_small_control_never_publishes_interval(self):
        rows = [dict(signal_ms=0,net20_pct=1) for _ in range(40)]
        self.assertIsNone(s.paired_control(rows,rows)['ci95'])


if __name__ == '__main__':
    unittest.main()
