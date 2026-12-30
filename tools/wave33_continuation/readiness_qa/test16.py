import unittest
from types import SimpleNamespace
import scope16
from window16 import observe, state, wave_pivot
from engine import Pivot


def run(values,pad=30,amb=False):
    end=60*len(values)
    rows=[(i*60,i*60-60,v) for i,v in enumerate(values,1) if v is not None]
    return observe(100,60,end,rows,pad,amb)


class Tests(unittest.TestCase):
    def test_sides(self):
        for d in (1,-1):
            p,w=1000+100*d,1000
            for n,exp in ((35,"ge"),(36,"lt"),(100,"reward"),(-30,"risk")):
                self.assertEqual(state(d*(p-w),d*(1000+d*n-w),30),exp)
        self.assertEqual(state(100,0,0),"risk")
        self.assertEqual(state(100,None,0),"missing")

    def test_sensitivity(self):
        self.assertEqual(run([35,36,36])["status"],"hit")
        self.assertEqual(run([35,36,36],0)["status"],"not_lost")

    def test_left(self):
        self.assertEqual(run([36,10,50,50])["status"],"left")
        self.assertEqual(run([100,50,40])["status"],"invalid_start")
        self.assertEqual(run([10,100,20])["status"],"not_lost")

    def test_same_second(self):
        self.assertEqual(run([35,36])["status"],"unknown_order")
        self.assertEqual(run([35])["status"],"no_interval")
        self.assertEqual(run([35,36,36])["status"],"hit")

    def test_missing(self):
        self.assertEqual(run([10,None,20])["status"],"unknown_gap")
        self.assertEqual(run([None,36,20])["status"],"unknown_start")
        self.assertEqual(run([None,20,20])["status"],"no_possible_loss")
        self.assertEqual(run([10,None,40,20])["status"],"hit")
        self.assertEqual(run([10,40,20],amb=True)["status"],"unknown_selection")

    def test_recovery(self):
        v=run([10,50,35,55,35])
        self.assertEqual((v["loss"],v["recovery"],v["again"]),(120,180,240))

    def test_split(self):
        old=run([10,20,20])
        new=run([40,45,45])
        self.assertEqual((old["status"],new["status"]),("not_lost","left"))

    def test_pivot(self):
        l=SimpleNamespace(known=500,w2_t=100,w2=100.,from_t=100,d=1,
                          raw=[Pivot(100,280,-1,100.),Pivot(100,280,1,110.)])
        self.assertIsNone(wave_pivot(l))
        l.raw.append(Pivot(340,520,-1,100.))
        self.assertEqual(wave_pivot(l).at,520)
        l.w2=99.
        self.assertIsNone(wave_pivot(l))

    def test_censor(self):
        self.assertEqual(observe(100,60,0,[],30)["status"],"unknown_clock")
        self.assertEqual(observe(100,60,180,[(60,0,10),(60,0,45),(120,60,40)],30)["status"],
                         "unknown_start")


if __name__=="__main__":
    unittest.main()
