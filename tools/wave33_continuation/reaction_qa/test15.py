"""Manual data only. No results or tags."""
import unittest
from types import SimpleNamespace
from scope15 import check
from trace15 import ratio,crossing,levels,choices,pt,FOUR,SIMPLE
from engine import Pivot,Line,pivots
from tape import Bar


class Edges(unittest.TestCase):
    def setUp(self):
        self.l=SimpleNamespace(d=1,w2=100.,w2_t=120,peak=110.,known=400,from_t=60,touch=100,
              raw=[Pivot(60,240,1,109.),Pivot(120,300,-1,102.),Pivot(180,360,1,106.),
                   Pivot(240,420,-1,100.),Pivot(300,480,1,104.)])
        self.b=Bar(60,480,540,102,106,101,105)
        self.a=choices(self.l)[SIMPLE]

    def test_ratios(self):
        for d in (-1,1):
            self.assertEqual(ratio(d,1000+d*100,1000,1000+d*50,0),"ge")
            self.assertEqual(ratio(d,1000+d*100,1000,1000+d*50,30),"lt")
            self.assertEqual(ratio(d,1000+d*100,1000,1000,0),"invalid_risk")
            self.assertEqual(ratio(d,1000+d*100,1000,1000+d*100,0),"no_reward")
        self.assertEqual(ratio(1,100,None,40,0),"unknown")

    def test_prior(self):
        self.assertTrue(crossing(-1,100,100,99))
        self.assertFalse(crossing(1,100,101,102))
        self.assertFalse(crossing(1,100,99,100))

    def test_right_delayed(self):
        five=[Bar(60,t*60,(t+1)*60,1,2+(t==2),1,2) for t in range(5)]
        self.assertFalse(pivots(five[:4],300))
        self.assertEqual(pivots(five,370)[0].at,370)

    def test_switch(self):
        self.assertEqual(set(choices(self.l)),{SIMPLE,FOUR})
        self.l.raw.pop()
        self.assertEqual(set(choices(self.l)),{FOUR})
        self.l.raw.extend([Pivot(300,480,1,104.),Pivot(360,540,-1,100.)])
        self.assertEqual(set(choices(self.l)),{SIMPLE})

    def test_both(self):
        self.l.raw=[Pivot(60,240,1,109.),Pivot(120,300,-1,100.),Pivot(180,360,1,106.),
                    Pivot(240,420,-1,102.),Pivot(300,480,1,104.),Pivot(360,540,-1,100.)]
        self.assertEqual(set(choices(self.l)),{FOUR,SIMPLE})

    def test_late_choice(self):
        self.assertEqual(levels(self.l,self.b,self.a,481,10200)["why"],"not_selected")
        self.assertEqual(levels(self.l,self.b,self.a,480,10200)["why"],"usable")
        self.l.known=540
        self.assertEqual(levels(self.l,self.b,self.a,480,10200)["why"],"not_known")

    def test_cancel(self):
        self.l.w2=99.
        self.assertEqual(levels(self.l,self.b,self.a,480,10200)["why"],"cancelled")
        self.assertFalse(choices(self.l))


if __name__=="__main__":
    unittest.main()
