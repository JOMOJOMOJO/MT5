import unittest
from types import SimpleNamespace
from measures import room,linked,stage,stable,ownership,clusters
from observe import create
from tape import Bar,Start


class Cases(unittest.TestCase):
    def test_signed(self):
        for d in (-1,1):
            for gap,expected in ((0,"ge1"),(1,"lt1"),(2,"reward_nonpositive"),(-2,"distance_nonpositive")):
                self.assertEqual(room(d,100+d*2,100-d*2,100+d*gap)[0],expected)
        self.assertEqual(room(-1,99.9,100.1,100)[0],"ge1")

    def test_missing(self):
        self.assertEqual(room(1,100,None,99)[0],"missing")
        self.assertEqual(room(1,0,90,98)[0],"missing")

    def test_link(self):
        self.assertTrue(linked(1,99,2,1,99.005,3))
        self.assertFalse(linked(1,99,2,1,99.006,3))
        self.assertFalse(linked(1,99,2,1,99,3,True))
        self.assertFalse(linked(1,99,4,1,99,3))

    def test_overlap_chain(self):
        spans={1:(1,2),2:(2,4),3:(3,6),4:(7,9)}
        groups,neighbors=clusters(spans)
        self.assertEqual(len(set(groups.values())),2)
        self.assertEqual(neighbors[2],{1,3})
        self.assertEqual(len(set(clusters(spans,{1:1,2:2,3:3,4:1})[0].values())),1)

    def test_same_second(self):
        self.assertEqual(stable("held","free"),"ORDER_AMBIGUOUS")
        self.assertEqual(stable("watch","watch"),"watch")
        self.assertLess(Bar(300,300,600,1,2,1,2).order(),Bar(60,540,600,1,2,1,2).order())

    def test_replaced_owner(self):
        o=SimpleNamespace(held=False,pending=True,s=SimpleNamespace(key="new"))
        self.assertEqual(ownership(o,"old"),"released")
        self.assertEqual(stage(o),"pending")
        self.assertEqual(ownership(None,"old"),"released")

    def test_initial_clock(self):
        b=Bar(300,600,901,100,105,99,104)
        with self.assertRaises(ValueError):
            create([Start(1,300,99,600,900),b,{300:[],60:[]}])


if __name__=="__main__":
    unittest.main()
