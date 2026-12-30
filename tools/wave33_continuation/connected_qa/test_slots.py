"""Hand-built examples only. No ledger read."""
import unittest
from dataclasses import replace
from slots import Book, Seed, eligible, PAIR
from tape import Bar, Start


def bar(t,h=109,l=108,c=108.5):
    return Bar(300,t,t+300,c,h,l,c)


class Tests(unittest.TestCase):
    def setUp(self):
        self.w={300:[bar(t) for t in range(300,1500,300)],60:[]}
        self.a=Seed("a",Start(1,600,100.,1500,1800),1200)
        self.b=Seed("b",Start(-1,1500,110.,2100,2400),2400)
        self.x=Book()
        first=bar(1500,110)
        self.x.feed(first)
        self.x.admit(self.a,first,self.w)
        self.old=self.x.results["a"]
        self.x.feed(bar(1800))
        self.last=bar(2100)

    def test_provisional(self):
        self.assertFalse(eligible(self.old,self.b,2400))

    def test_equal_close(self):
        self.x.feed(self.last)
        self.x.admit(self.b,self.last,self.w)
        self.assertFalse(self.x.slots)
        self.assertEqual(self.old.shared,(1500,110,2400,0))
        self.assertEqual(self.x.results["b"].events,[(2400,"INVALIDATE",0,(PAIR,))])
        self.assertEqual(self.old.events[-1],self.x.results["b"].events[0])
        self.x.feed(Bar(60,2340,2400,105,110,99,105))
        self.assertEqual(self.old.why,PAIR)

    def test_earlier_invalidation(self):
        b=bar(2100,l=99)
        self.x.feed(b)
        self.x.admit(self.b,b,self.w)
        self.assertEqual(self.old.why,"WAVE1_ORIGIN_BROKEN")
        self.assertEqual(set(self.x.slots),{-1})

    def test_price(self):
        self.x.feed(self.last)
        for gap,want in ((0,True),(.0049999999,True),(.005,True),(.0050000001,False)):
            for sign in (1,-1):
                s=replace(self.b,start=replace(self.b.start,origin=110+sign*gap))
                self.assertEqual(eligible(self.old,s,2400),want)

    def test_unequal_time(self):
        self.x.feed(self.last)
        for args in (dict(origin_time=1200),dict(d=1),dict(seen=1800),dict(seen=2401)):
            self.assertFalse(eligible(self.old,replace(self.b,start=replace(self.b.start,**args)),2400))

    def test_known(self):
        self.x.feed(self.last)
        self.assertFalse(eligible(self.old,replace(self.b,known=2401),2400))
        self.assertFalse(eligible(self.old,self.b,2399))

    def test_extension(self):
        self.x.feed(self.last)
        self.x.feed(bar(2400,h=111))
        self.assertEqual((self.old.lane.known,self.old.lane.rev),(0,1))
        self.assertFalse(eligible(self.old,self.b,2700))
        self.x.feed(bar(2700))
        self.x.feed(bar(3000))
        s=Seed("c",Start(-1,2400,111.,3000,3300),3300)
        self.assertTrue(eligible(self.old,s,3300))
        self.assertFalse(eligible(self.old,replace(s,start=replace(s.start,origin_time=1500)),3300))

    def test_not_adopted(self):
        self.x.feed(self.last)
        self.x.admit(self.b,self.last,self.w,False)
        self.assertEqual(self.x.slots,{1:self.old})

    def test_sticky(self):
        self.x.feed(self.last)
        self.old.ever=True
        self.assertTrue(eligible(self.old,self.b,2400))
        for name in ("sent","filled","held","pending","at"):
            setattr(self.old,name,1)
            self.assertFalse(eligible(self.old,self.b,2400))
            setattr(self.old,name,0)

    def submitted(self):
        self.x.feed(self.last)
        self.old.signal=2400
        self.old.stage="ORDER"
        self.x.external("a",2400,"ORDER",())
        self.assertFalse(eligible(self.old,self.b,2400))

    def test_rejection(self):
        self.submitted()
        self.x.external("a",2400,"REJECT",())
        self.assertTrue(self.old.ever and eligible(self.old,self.b,2400))
        self.assertTrue(self.old.issue)

    def test_held(self):
        self.submitted()
        self.x.external("a",2400,"FILL",())
        self.assertFalse(eligible(self.old,self.b,2400))
        self.x.external("a",2401,"EXIT",())
        self.assertFalse(self.x.slots)

    def test_unknown_prior(self):
        self.x.slots.clear()
        self.x.opaque[1]=(1500,1)
        self.x.feed(self.last)
        self.x.admit(self.b,self.last,self.w)
        self.assertEqual(self.x.results["b"].issue,"STATE_UNKNOWN:masked_prior")

    def test_room(self):
        self.x.feed(self.last)
        self.old.signal=2400
        self.old.stage="RISK_CHECK"
        self.x.external("a",2400,"RISK_CHECK",(108.,110.01,105.99))
        self.assertEqual(self.old.why,"WAVE1_ROOM_TOO_SMALL")

    def test_equal_room(self):
        self.x.feed(self.last)
        self.old.signal=2400
        self.old.stage="RISK_CHECK"
        self.x.external("a",2400,"RISK_CHECK",(108.,110.,106.))
        self.assertEqual(self.old.stage,"MATURITY_CHECK")


if __name__=="__main__":
    unittest.main()
