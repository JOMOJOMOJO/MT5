"""Manual boundary fixtures. No ledger or held-out label."""
import unittest
from adapter import Arm,MINIMUM,quantity,beyond,Bar
from test_phases import leg


class Rules(unittest.TestCase):
    def book(self,arm,at=2880,entry=106.,side=1):
        x=Arm(arm)
        o=leg(side)
        o.signal=at
        o.stage="RISK_CHECK"
        x.slots[side]=o
        k=o.s.key
        x.results[k]=o
        x.gates[k]=(at,"PASS")
        x.external(k,at,"RISK_CHECK",(entry,entry+side,entry-side))
        return x,o

    def test_base(self):
        x,o=self.book("base",2881)
        self.assertEqual(o.stage,"SIZE")
        x.external("L",2881,"SIZE",("49","5000",".01",".01","50"))
        self.assertEqual(o.why,MINIMUM)
        self.assertFalse(x.slots)

    def test_minimum_equal(self):
        self.assertTrue(quantity(("50","5000",".01",".01","50")))
        self.assertFalse(quantity(("49.999","5000",".01",".01","50")))

    def test_A_boundary(self):
        x,o=self.book("A")
        x.external("L",2880,"MATURITY_CHECK",(105.,4.))
        self.assertEqual(o.stage,"SIZE")
        x,o=self.book("A",2881)
        x.external("L",2881,"MATURITY_CHECK",(105.,4.))
        self.assertEqual(o.why,"W2_LATE_WEAK")

    def test_precedence(self):
        x,o=self.book("AB",2881)
        x.external("L",2881,"MATURITY_CHECK",(105.,4.))
        self.assertEqual(o.why,"W2_LATE_WEAK")

    def test_AB(self):
        x,o=self.book("AB")
        x.external("L",2880,"MATURITY_CHECK",(109.,4.))
        self.assertEqual(o.stage,"SIZE")
        x,o=self.book("AB")
        x.external("L",2880,"MATURITY_CHECK",(108.99,4.))
        self.assertEqual(o.why,"W1_BEYOND_H1_24")

    def test_short(self):
        self.assertFalse(beyond(-1,103.,104.,4.))
        self.assertTrue(beyond(-1,103.,104.1,4.))
        x,o=self.book("AB",2880,108.,-1)
        x.external("S",2880,"MATURITY_CHECK",(104.1,4.))
        self.assertEqual(o.why,"W1_BEYOND_H1_24")

    def test_inside(self):
        for quote,want in ((108.4,True),(108.5,False),(108.6,False)):
            x,o=self.book("inside")
            x.external("L",2880,"MATURITY_CHECK",(108.5,4.))
            x.external("L",2880,"H1_PREORDER",(quote,))
            self.assertEqual(bool(o.at),want)
            if not want:
                self.assertEqual(o.stage,"SIZE")

    def test_unavailable(self):
        x,o=self.book("AB")
        x.external("L",2880,"MATURITY_CHECK",(0.,0.))
        self.assertEqual(o.stage,"SIZE")

    def test_order_without_size(self):
        x,o=self.book("base")
        x.external("L",2880,"ORDER",())
        self.assertTrue(o.issue and not o.ever)

    def test_hold_and_release(self):
        for before in (False,True):
            x,o=self.book("base")
            x.external("L",2880,"SIZE",("50","5000",".01",".01","50"))
            for kind in ("ORDER","FILL"):
                x.external("L",2880,kind,())
            self.assertTrue(o.held and o.ever)
            other=leg(-1)
            x.slots[-1]=other
            x.results["S"]=other
            close=("external",("L",3000,"EXIT",()))
            bar=("bar",Bar(60,2940,3000,107.,108.,106.,107.))
            for a in ((close,bar) if before else (bar,close)):
                x.consume(a)
            self.assertEqual(list(x.slots),[-1])
            self.assertFalse(x.rivals)

    def test_pair(self):
        x=Arm("AB")
        x.slots={1:leg(1),-1:leg(-1)}
        x.results={o.s.key:o for o in x.slots.values()}
        x.consume(("bar",Bar(60,2700,2760,107.,108.,106.,107.)))
        self.assertEqual(x.rivals,{"L":"S","S":"L"})


if __name__=="__main__":
    unittest.main()
