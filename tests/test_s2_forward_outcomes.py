import math
import unittest

from research.review_s2_forward_outcomes import time_exit_outcome


class S2ForwardOutcomeTests(unittest.TestCase):
    def bars(self):
        return [{"open_time_ms":i*300000,"open":100.,"high":104.,
                 "low":99.,"close":103.} for i in range(864)]

    def test_exact_72h_log_cost_and_excursions(self):
        r=time_exit_outcome(self.bars())
        self.assertTrue(r['available'])
        self.assertAlmostEqual(r['net_return_pct'],math.log(1.03)*100-.12)
        self.assertAlmostEqual(r['simple_net_return_pct'],2.88)
        self.assertAlmostEqual(r['mae_pct'],-1.)
        self.assertAlmostEqual(r['mfe_pct'],4.)

    def test_gap_and_missing_are_unknown(self):
        bars=self.bars()
        self.assertFalse(time_exit_outcome(bars[:-1])['available'])
        bars[10]['open_time_ms']+=1
        self.assertFalse(time_exit_outcome(bars)['available'])


if __name__=='__main__':
    unittest.main()
