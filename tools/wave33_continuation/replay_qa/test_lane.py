"""Hand calculations and deliberately isolated boundary contracts. No MT5."""
from dataclasses import replace
import unittest

from engine import FOUR, SIMPLE, Lane, Line, Pivot, pick_line, pivots
from tape import Bar,Start


def bar(t,tf=60,h=1090,l=1070,c=1080):
    return Bar(tf,t,t+tf,c,h,l,c)


def initial():
    history={300:[bar(i,300) for i in (300,600,900,1200)],
             60:[bar(i) for i in (1500,1560,1620,1680)]}
    return Lane(Start(1,300,1000,1500,1800),history,bar(1500,300,h=1100))


def fixed():
    s=initial()
    s.feed(bar(1800,300))
    s.feed(bar(2100,300))
    return s


class Manual(unittest.TestCase):
    def test_right_two_and_delay(self):
        s=initial()
        s.feed(bar(1800,300))
        self.assertEqual(s.known,0)
        s.feed(replace(bar(2100,300),at=2403))
        self.assertEqual((s.peak_t,s.known,s.from_t),(1500,2403,1800))

    def test_equal_height(self):
        self.assertEqual(pivots([bar(i*60) for i in range(5)],300),[])

    def test_equal_fib_is_allowed(self):
        s=fixed()
        s.feed(bar(2400,300,l=1038.2,c=1038.2))
        self.assertTrue(s.locked and not s.done)
        s.feed(bar(2700,300,l=1038.19,c=1038.19))
        self.assertEqual(s.events[-1][3],("FIB_CLOSE_TOO_DEEP",))

    def test_simultaneous_lock_prevents_extension(self):
        s=fixed()
        s.feed(bar(2400,300,h=1101,l=1061.8))
        self.assertEqual((s.rev,s.locked,s.events[-1][3][-1]),(0,True,"AMBIGUOUS_EXTREME_AND_FIB_TOUCH"))

    def test_extension_retains_age(self):
        s=fixed()
        s.feed(bar(2400,300,h=1101))
        self.assertEqual((s.elapsed,s.known,s.rev,s.w2_t),(3,0,1,0))

    def test_timeout_precedes_break(self):
        s=fixed()
        s.elapsed=95
        s.feed(bar(2400,300,l=990))
        self.assertEqual(s.events[-1][3],("TIMEOUT|NO_LOWER_REVERSAL",))

    def test_origin_equal(self):
        s=fixed()
        s.feed(bar(2400,l=1000))
        self.assertEqual(s.events[-1][3],("WAVE1_ORIGIN_BROKEN",))

    def test_ambiguous_pivot_resets_four(self):
        p=[Pivot(i,i+180,d,x) for i,d,x in
           [(1,1,1090),(2,-1,1060),(3,1,1080),(4,-1,1050),(5,1,1070)]]
        four,simple,*_=pick_line(p[:4],1,1050,0)
        self.assertEqual((four.mode,four.level,simple),(FOUR,1080,None))
        p.insert(3,Pivot(3,183,-1,1058))
        four,simple,*_=pick_line(p,1,1050,0)
        self.assertEqual((four,simple.level),(None,1070))

    def test_trigger_must_be_known_by_open(self):
        for lag,ok in ((0,True),(1,False)):
            s=fixed()
            s.feed(bar(2400,l=1050,c=1080))
            s.line=Line(SIMPLE,2460+lag,(),Pivot(2400,2460,-1,1050),1080,2400)
            s.feed(bar(2460,c=1081))
            self.assertEqual(s.done,ok)
            if ok:
                self.assertEqual(s.events[-1][1],"SIGNAL")

    def test_touch_not_prior_until_next_bar(self):
        s=fixed()
        s.feed(bar(2400,l=1050,h=1102,c=1101))
        self.assertFalse(s.done)
        s.feed(bar(2460,h=1102,c=1101))
        self.assertEqual(s.events[-1][3],("INITIAL_MOVE_MISSED",))

    def test_line_lost_before_cross(self):
        s=fixed()
        s.feed(bar(2400,l=1050))
        s.line=Line(SIMPLE,2460,(),Pivot(2400,2460,-1,1050),1080,2400)
        s.feed(bar(2460,l=1049,c=1081))
        self.assertTrue(any(e[1]=="LOWER_STRUCTURE_LOST" for e in s.events))
        self.assertFalse(s.done)

    def test_same_close_order(self):
        upper,lower=bar(2400,300),bar(2640)
        self.assertEqual(sorted([lower,upper],key=Bar.order),[upper,lower])

    def test_illegal_receipt(self):
        with self.assertRaises(ValueError):
            fixed().feed(replace(bar(2400),at=2459))

    def test_opposite_preconditions_only(self):
        # Miniature standalone oracle for two otherwise eligible opposite candidates.
        # Not a production pair engine. All IDs, directions, prices, TFs assumed valid.
        def pair(now,prior_known,new_origin,submitted,other_peak):
            if submitted or prior_known>now:
                return "keep"
            if new_origin==1500:
                return "connected"
            if other_peak and other_peak<=now:
                return "confirmed"
            return "keep"
        self.assertEqual(pair(2400,2400,1500,False,0),"connected")
        self.assertEqual(pair(2400,2401,1500,False,0),"keep")
        self.assertEqual(pair(2400,2400,1500,True,2300),"keep")
        self.assertEqual(pair(2400,2400,1501,False,2399),"confirmed")
        self.assertEqual(pair(2400,2400,1501,False,2401),"keep")


if __name__=="__main__":
    unittest.main(verbosity=2)
