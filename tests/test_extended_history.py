import io
import unittest
import zipfile
import pandas as pd
from research.extended_history import months, parse_zip, resample


class ExtendedHistoryTests(unittest.TestCase):
    def test_five_year_months_without_current_partial_month(self):
        m=months()
        self.assertEqual(len(m),60)
        self.assertEqual((m[0],m[-1]),('2021-10','2026-09'))

    def test_missing_bar_drops_whole_resample_bucket(self):
        df=pd.DataFrame(dict(open_time=[0,300000,900000,1200000,1500000],
            open=[1]*5,high=[2]*5,low=[.5]*5,close=[1.1]*5,volume=[10]*5))
        out=resample(df,900000)
        self.assertEqual(out.open_time.tolist(),[900000])
        self.assertEqual(out.volume.tolist(),[30])

    def test_resample_open_close_and_volume(self):
        df=pd.DataFrame(dict(open_time=[0,300000,600000],open=[1,1.1,1.2],
            high=[2,3,4],low=[.9,.8,.7],close=[1.1,1.2,1.3],volume=[2,3,4]))
        r=resample(df,900000).iloc[0]
        self.assertEqual((r.open,r.high,r.low,r.close,r.volume),(1.,4.,.7,1.3,9.))

    def test_microseconds_normalized_and_close_time_validated(self):
        def raw(close):
            s=io.BytesIO()
            with zipfile.ZipFile(s,'w') as z:
                z.writestr('data.csv',f'1735689600000000,1,2,.5,1.1,3,{close},4,5,6,7,0\n')
            return s.getvalue()
        df=parse_zip(raw(1735775999999999),86400000)
        self.assertEqual(df.open_time.iloc[0],1735689600000)
        with self.assertRaises(ValueError):parse_zip(raw(1735689600000001),86400000)


if __name__=='__main__':unittest.main()
