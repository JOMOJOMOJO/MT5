"""Supplement after seal. No ledger. Actual Lane transitions plus manual slot boundaries."""
import unittest
from slots import Book,Seed,PAIR
from tape import Start,Bar
from test_slots import bar


def invert(b):
    return Bar(b.tf,b.t,b.at,200-b.o,200-b.l,200-b.h,200-b.c)


class Interactions(unittest.TestCase):
    def setUp(self):
        self.x=Book()
        self.w={300:[bar(t) for t in range(300,1500,300)],60:[]}

    def ready(self,side=1):
        a=Seed("a",Start(side,600,100.,1500,1800),1200)
        conv=invert if side==-1 else lambda x:x
        w={300:list(map(conv,self.w[300])),60:[]}
        first=conv(bar(1500,110))
        self.x.feed(first)
        self.x.admit(a,first,w)
        self.x.feed(conv(bar(1800)))
        self.last=conv(bar(2100))
        self.x.feed(self.last)

    def test_reverse(self):
        self.ready(-1)
        self.x.admit(Seed("b",Start(1,1500,90.,2100,2400),2400),self.last,self.w)
        self.assertEqual([o.why for o in self.x.results.values()],[PAIR,PAIR])
        self.assertFalse(self.x.slots)

    def test_same_side(self):
        self.ready()
        a=self.x.slots[1]
        before=list(a.events)
        self.x.admit(Seed("dup",Start(1,900,101.,2100,2400),2100),self.last,self.w,False)
        self.assertIs(self.x.slots[1],a)
        self.assertEqual(a.events,before)
        self.assertNotIn("dup",self.x.results)

    def test_same_second(self):
        self.ready()
        b=Seed("b",Start(-1,1500,110.,2100,2400),2400)
        self.x.admit(b,self.last,self.w)
        self.x.feed(Bar(60,2340,2400,109,109,108,109))
        self.assertFalse(self.x.slots)
        self.assertEqual(self.x.results["b"].events,[(2400,"INVALIDATE",0,(PAIR,))])

    def test_boundary_expiry(self):
        self.x.opaque[-1]=(300,94)
        self.x.feed(bar(28800))
        self.assertEqual(self.x.opaque[-1][1],95)
        self.x.feed(bar(29100))
        self.assertFalse(self.x.opaque)

    def test_signal_release(self):
        self.ready()
        # Lower pivot at 2520, reaction at 2700 known at 2880. Break at 2940.
        path=[(108.5,107,108),(108,106,107),(107,105,106),(107.1,106,106.5),
              (107.3,106.2,106.6),(108,106.5,107.5),(107.9,107,107.3),
              (107.7,106.8,107.6),(109,107.5,108.5)]
        for i,(h,l,c) in enumerate(path):
            t=2400+i*60
            if i==4:
                self.x.feed(bar(2400,108.5,105,106.6))
            self.x.feed(Bar(60,t,t+60,c,h,l,c))
        o=self.x.slots[1]
        self.assertEqual((o.signal,o.events[-1][1]),(2940,"SIGNAL"))
        self.x.external("a",2940,"RISK_CHECK",(108.5,112.1,104.9))
        self.assertEqual((o.at,o.why),(2940,"WAVE1_ROOM_TOO_SMALL"))
        self.assertFalse(self.x.slots)
        b=bar(2700,109,106.5,108.5)
        self.x.feed(b)
        self.x.admit(Seed("c",Start(1,2100,108.,2700,3000),3000),b,self.w)
        self.assertEqual(self.x.slots[1].s.key,"c")
        self.assertTrue(self.x.slots[1].ext)


if __name__=="__main__":
    unittest.main()
