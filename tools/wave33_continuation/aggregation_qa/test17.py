import unittest
from aggregate import Fold,period,bucket,prefix,START,END,ROUTES


def bar(t,tf=60,delay=0,x=100):
    return t,t+tf,t+tf+delay,(x,x+5,x-2,x+2)


class QA(unittest.TestCase):
    def test_exact(self):
        f=Fold(60,300)
        for i in range(4):
            self.assertIsNone(f.feed(bar(i*60,x=100+i)))
        self.assertEqual(f.feed(bar(240,delay=3)),(0,300,31,303,303,(100,108,98,102)))

    def test_missing(self):
        f=Fold(60,300)
        for t in (0,60,180,240):
            self.assertIsNone(f.feed(bar(t)))
        self.assertEqual(f.record()[2:],(27,300,None,None))
        self.assertIsNone(f.feed(bar(300)))

    def test_late(self):
        f=Fold(60,300)
        for t in range(0,360,60):
            f.feed(bar(t))
        saved=f.record()
        with self.assertRaisesRegex(ValueError,"late"):
            f.feed(bar(240,delay=65))
        self.assertEqual(saved,f.record())

    def test_conflict(self):
        f=Fold(300,900)
        f.feed(bar(0,300))
        for x,reason in ((100,"duplicate"),(101,"correction")):
            with self.assertRaisesRegex(ValueError,reason):
                f.feed(bar(0,300,x=x))

    def test_bounds(self):
        self.assertEqual([period(t) for t in (START-60,START,END-1,END)],[0,2024,2026,0])
        self.assertEqual(bucket(END-1,900),END-900)
        self.assertEqual(bucket(START,900),START)
        with self.assertRaisesRegex(ValueError,"clock"):
            Fold(60,300).feed(bar(0,delay=-1))

    def test_ties(self):
        f=Fold(300,900)
        for t in (0,300,600):
            f.feed(bar(t,300,600-t))
        self.assertEqual(f.record()[4],900)
        self.assertEqual(f.record()[4],Fold(300,300).feed(bar(600,300))[4])

    def test_mutation(self):
        for tf,w in ROUTES:
            prefix(tf,w,[bar(t,tf) for t in range(0,w,tf)])


if __name__=="__main__":
    unittest.main()
