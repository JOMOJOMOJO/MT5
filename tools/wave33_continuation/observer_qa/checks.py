"""Read only. Mutations and synthetic protocol records exist only in memory."""
import csv
from io import StringIO
import json
import unittest

import compare as c
import preflight
import source

REF=json.loads((c.QA/"reference.json").read_text())
TAG="w33obs7_01234567"


class Memory:
    def __init__(self,text):
        self.text=text

    def open(self,**kwargs):
        return StringIO(self.text)

    def read_text(self,**kwargs):
        return self.text

    def stat(self):
        return self

    @property
    def st_size(self):
        return len(self.text.encode())


def text(rows):
    out=StringIO()
    csv.writer(out,delimiter=";").writerows(rows)
    return Memory(out.getvalue())


def mock():
    # A single artificial month, ten matched boundaries, one tracked signal.
    data=[]
    for poll in range(1,11):
        t=c.START+poll*300
        for f,span in [(2,300),(3,60)]:
            data.append(f"W;{poll};{poll};{t};{f};{t-span};{t};{t};2;0;{t-span};{t};1;0")
        data.append(f"S;{poll};0;{t};1;2")
        data.append(f"B;{poll};2;3;{t};1;{t};PROCESSED")
    data.append(f"E;10;10;{t};1;2;{t};{t};PROCESSED;SIGNAL;case;0;1;10;1")
    for f in range(4):
        data.append(f"M;0;{f};10;10;0;0;0;10;0;0;0;0;0;{10 if f==3 else 0}")
    s="".join(f"{i};{r}\n" for i,r in enumerate(data,1))+f"END;{len(data)};0;10;1;COMPLETE;{TAG}\n"
    return s,{1:(t,"SIGNAL","case","0")}


class Checks(unittest.TestCase):
    def test_source(self):
        source.check()

    def test_stop(self):
        gates=json.loads((c.QA/"gates.json").read_text(encoding="utf-8"))
        self.assertEqual(len(preflight.review(gates)),9)
        preflight.public_inputs()
        gates.pop("network_denied")
        with self.assertRaises(ValueError):
            preflight.review(gates)

    def test_deals(self):
        path=c.BASE/(c.TAG+"_raw_deals.csv")
        ref=REF["raw_deals"]
        c.match(ref,c.table(path,"raw_deals")[0])
        with path.open(encoding="utf-8-sig") as f:
            rows=list(csv.reader(f,delimiter=";"))
        for col in ("price","volume","time_msc","reason","setup_id","order_ticket","position_id","type"):
            with self.subTest(col=col):
                i=rows[0].index(col)
                old=rows[2][i]
                rows[2][i]=str(int(old)+1) if col=="time_msc" else old+"1"
                with self.assertRaises(ValueError):
                    c.match(ref,c.table(text(rows),"raw_deals")[0])
                rows[2][i]=old
        rows[2][rows[0].index("profit")]="ignored"
        c.match(ref,c.table(text(rows),"raw_deals")[0])
        with self.assertRaises(ValueError):
            c.table(text(rows[:-1]),"raw_deals")
        rows[1:3],rows[3:5]=rows[3:5],rows[1:3]
        with self.assertRaises(ValueError):
            c.match(ref,c.table(text(rows),"raw_deals")[0])

    def test_events(self):
        # Artificial full count, never used as baseline evidence.
        rows=[["event_at","event_type","reason_kind","reason","setup_id","wave1_revision",
               "sl_price","tp_price","entry_price","trigger_bar_time","realized_r"]]
        for k,n in c.EXPECT.items():
            kind,why={"room":("SKIP","WAVE1_ROOM_TOO_SMALL"),"A":("SKIP","W2_LATE_WEAK"),
                      "inside":("SKIP","W1_BEYOND_H1_INSIDE"),
                      "expired":("INVALIDATE","INITIAL_MOVE_MISSED")}.get(k,(k,""))
            rows.extend([["2024.01.02 03:04:05",kind,"",why,str(i),"1","1","3","2","03:03",""]
                         for i in range(n)])
        ref,_=c.table(text(rows),"events")
        for col in ("event_at","sl_price","tp_price","entry_price","wave1_revision","setup_id","trigger_bar_time"):
            with self.subTest(col=col):
                i=rows[0].index(col)
                old=rows[1][i]
                rows[1][i]="2024.01.02 03:04:06" if i==0 else old+"1"
                with self.assertRaises(ValueError):
                    c.match(ref,c.table(text(rows),"events")[0])
                rows[1][i]=old
        with self.assertRaises(ValueError):
            c.table(text(rows[:-1]),"events")

    def test_observer(self):
        s,keys=mock()
        self.assertEqual(c.inspect(Memory(s),TAG,keys,1,1),{})
        for x in (s.split("END;")[0],s.replace("COMPLETE","INCOMPLETE"),s.replace(";case;",";other;"),
                  s.replace("END;45;0;","END;45;1;"),s.split("\n",1)[1],
                  s.replace(";PROCESSED;SIGNAL",";UNKNOWN;SIGNAL"),
                  s.replace(";S;1;0;",";S;1;1;"),s.replace(";W;1;",";W;0;"),
                  s.replace(";1;10;1\n",";1;10;2\n")):
            with self.assertRaises(ValueError):
                c.inspect(Memory(x),TAG,keys,1,1)


if __name__=="__main__":
    unittest.main(verbosity=2)
