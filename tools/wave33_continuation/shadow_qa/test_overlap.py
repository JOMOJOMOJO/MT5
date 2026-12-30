"""Supplemental boundary checks for the observer, separate from the locked model."""
import unittest
from measures import clusters,stable,linked
from slots import eligible,Seed
from tape import Start,Bar
from test_phases import leg


class Overlap(unittest.TestCase):
    def test_reverse_chain_is_possible_without_cancelling(self):
        # Synthetic buy, shadow sell, then buy. Check both facing links separately.
        first=leg(1)
        middle=Seed("middle",Start(-1,1500,110.,2700,3000),2400)
        self.assertTrue(eligible(first,middle,3000))
        last=Seed("last",Start(1,3000,99.,4200,4500),3900)
        self.assertTrue(linked(3000,99.,3900,last.start.origin_time,last.start.origin,last.start.seen))
        self.assertFalse(linked(3000,99.,3900,last.start.origin_time,last.start.origin,3800))
        self.assertEqual(first.at,0)
        first.held=True
        self.assertFalse(eligible(first,middle,3000))

    def test_upper_then_lower(self):
        up=Bar(300,300,600,100.,101.,99.,100.).order()
        low=Bar(60,540,600,100.,101.,99.,100.).order()
        self.assertEqual(len(set(clusters({"a":(up,up),"b":(low,low)})[0].values())),2)
        self.assertEqual(len(set(clusters({"a":(up,low),"b":(low,low)})[0].values())),1)
        self.assertEqual(stable("pending","released"),"ORDER_AMBIGUOUS")


if __name__=="__main__":
    unittest.main()
