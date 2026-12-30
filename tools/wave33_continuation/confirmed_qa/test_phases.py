"""Hand-built reachable stage preconditions, without reading the research ledger."""
import unittest
from scope import WHY,BLOCK
from phases import Dual,PHASES,qualifies
from slots import Seed,Owner
from tape import Start,Bar
from engine import Lane,Line,Pivot,SIMPLE


def leg(d):
    s=Seed("L" if d==1 else "S",Start(d,600,100. if d==1 else 115.,1500,1800),1500)
    o=Owner(s)
    b=Bar(300,1500,1800,107.,110.,103.,108.)
    l=Lane(s.start,{60:[],300:[]},b)
    o.lane=l
    o.opened=0
    o.events=l.events
    l.lower=[Bar(60,2640,2700,107.,108.,106.,107.)]
    l.known,l.peak_t,l.now,l.from_t=2400,1500,2700,1800
    l.peak=110. if d==1 else 103.
    l.f38,l.f61=(106.18,103.82) if d==1 else (107.584,110.416)
    l.w2_t=l.touch=2400
    l.w2=105. if d==1 else 109.
    l.locked=True
    return o


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.x=Dual()
        self.a,self.b=leg(1),leg(-1)
        self.x.slots={1:self.a,-1:self.b}
        self.x.results={"L":self.a,"S":self.b}
        self.bar=Bar(60,2700,2760,107.,109.,106.,108.5)

    def lower(self):
        self.x.consume(("bar",self.bar))

    def signal(self):
        p=Pivot(2400,2580,-1,105.)
        self.a.lane.line=Line(SIMPLE,2640,(p,),p,108.,2520)

    def test_pair(self):
        self.lower()
        self.assertEqual(self.x.rivals,{"L":"S","S":"L"})
        self.assertFalse(self.x.slots)
        self.assertEqual((self.a.why,self.b.why),(WHY,WHY))
        self.assertFalse(self.x.gates)

    def test_signal_blocked(self):
        self.signal()
        for i,name in enumerate(PHASES):
            self.x.apply((name,self.bar))
            if 1<=i<5:
                self.assertEqual(self.a.stage,"STAGED")
                self.assertIn(1,self.x.slots)
            if i<6:
                self.assertFalse(self.x.gates)
        self.assertEqual(self.x.gates["L"],(2760,BLOCK))
        self.assertEqual([e[1] for e in self.a.events[-2:]],["SIGNAL","INVALIDATE"])
        self.assertFalse(self.a.journal)
        self.x.external("L",2760,"ORDER",())
        self.assertTrue(self.a.issue)
        self.assertFalse(self.a.ever)

    def test_same_bar_invalidation(self):
        self.signal()
        self.bar=Bar(60,2700,2760,107.,115.,106.,108.5)
        self.lower()
        self.assertEqual(self.x.gates["L"],(2760,"PASS"))
        self.assertEqual(self.b.why,"WAVE1_ORIGIN_BROKEN")
        self.assertIn("signal_then_other_invalid",self.x.cases[-1][3])
        self.assertFalse(self.x.rivals)

    def test_extension(self):
        self.b.lane.known=0
        self.b.lane.rev=1
        self.lower()
        self.assertIn("extending",self.x.cases[-1][3])
        self.assertEqual(len(self.x.slots),2)

    def test_before_fixed(self):
        self.b.lane.known=0
        self.lower()
        self.assertFalse(self.x.rivals)

    def test_clock(self):
        self.a.lane.known=2761
        self.assertFalse(qualifies(self.a,2760))
        self.assertTrue(qualifies(self.a,2761))

    def test_staged_current(self):
        self.a.pending=True
        self.lower()
        self.assertFalse(self.x.rivals)

    def test_reject_sticky(self):
        self.a.stage="ORDER"
        self.a.signal=2700
        self.x.gates["L"]=(2700,"PASS")
        self.x.external("L",2700,"ORDER",())
        self.x.external("L",2700,"REJECT",())
        self.assertTrue(self.a.ever and not self.a.pending and self.a.issue)
        self.lower()
        self.assertFalse(self.x.rivals)

    def test_hold_exit(self):
        self.a.stage="ORDER"
        self.a.signal=2700
        self.x.gates["L"]=(2700,"PASS")
        self.x.external("L",2700,"ORDER",())
        self.x.external("L",2700,"FILL",())
        self.lower()
        self.assertTrue(self.a.held and self.a.ever)
        self.assertFalse(self.x.rivals)
        self.x.external("L",2761,"EXIT",())
        self.assertNotIn(1,self.x.slots)
        self.x.consume(("bar",Bar(60,2760,2820,107.,109.,106.,108.)))
        self.assertIn("first_after_exit",self.x.cases[-1][3])

    def test_same_close(self):
        self.x.consume(("bar",Bar(300,2400,2700,107.,109.,106.,107.)))
        self.assertFalse(self.x.rivals)
        self.bar=Bar(60,2640,2700,107.,109.,106.,108.)
        for o in (self.a,self.b):
            o.lane.lower.clear()
        self.lower()
        self.assertTrue(self.x.rivals)
        self.assertIn("same_close",self.x.cases[-1][3])

    def test_delayed(self):
        self.bar=Bar(60,2700,2900,107.,109.,106.,108.)
        self.lower()
        self.assertEqual(self.a.at,2900)
        self.assertIn("delayed",self.x.cases[-1][3])

    def test_reuse_after_release(self):
        self.lower()
        b=Bar(300,2700,3000,107.,109.,106.,108.)
        self.x.consume(("bar",b))
        s=Seed("C",Start(1,1800,105.,2700,3000),2700)
        self.x.admit(s,b,{300:[],60:[]})
        self.assertFalse(self.x.slots[1].ever)
        self.assertEqual(self.a.at,2760)
        with self.assertRaises(ValueError):
            self.x.admit(s,b,{300:[],60:[]})

    def test_atomic(self):
        self.x.apply(("begin",self.bar))
        with self.assertRaises(ValueError):
            self.x.apply(("external",("L",2760,"ORDER",())))

    def test_same_id(self):
        self.b.s=Seed("L",self.b.s.start,self.b.s.known)
        self.assertTrue(qualifies(self.b,2760))
        self.x.frame=dict(members=("L","L"),flags=[],pair=False)
        self.x.resolve(self.bar)
        self.assertFalse(self.x.rivals)


if __name__=="__main__":
    unittest.main()
