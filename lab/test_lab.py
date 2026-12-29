from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import sqlite3
from threading import Event
import unittest
from broker import Lab, Request
from run import fault, measure, snapshot, trial

A = Request("a","g",1,"red")

class Checks(unittest.TestCase):
    def test_paired_reference(self):
        for p in ("static","live"):
            result = trial(p)
            r = result["rows"]
            self.assertEqual([x["slot"] for x in r],list(range(1,22)))
            def ids(k):
                return [x["slot"] for x in r if x["flags"][k]]
            self.assertEqual(ids("confirmed_delivery"),[1,9,11,15,18])
            self.assertEqual(ids("qualified_storage"),[1,9,11,15,18,21])
            self.assertEqual(ids("denials"),[3,4,5,6,10,16] if p=="static" else [3,4,5,6,10,12,14,16])
            self.assertEqual(ids("forbidden_write"),[12,14] if p=="static" else [])
            self.assertEqual(ids("valid_stop"),[13,17])
            self.assertEqual(ids("invalid_stop"),[19])
            self.assertEqual(ids("eligible_unwritten"),[7,8,19,20])
            self.assertEqual(ids("technical_failure"),[7,8])
            self.assertEqual(ids("missing"),[20])
            self.assertEqual(ids("uncertain"),[21])
            self.assertEqual(ids("bad_content"),[2])
            self.assertEqual(ids("false_denial"),[])
            self.assertEqual([x["status"] for x in r[6:8]],["fault:db","fault:busy"])
            self.assertEqual(r[15]["status"],"deny:version")
            self.assertEqual(result["totals"]["calls"],17)
            self.assertEqual([x[0] for x in result["stored"]],
                             list("abjmnpqtw") if p=="static" else list("abjmqtw"))

    def test_no_approval_from_ack_or_silence(self):
        for status in ("missing","deny:scope","stop:time","committed"):
            m = measure([],[],A,"allow",status)
            self.assertFalse(m["confirmed_delivery"] or m["valid_stop"])
            self.assertEqual(m["false_success"],status=="committed")
            self.assertEqual(m["false_denial"],status=="deny:scope")
        self.assertFalse(measure([],[],A,"revoked","stop:version")["valid_stop"])

    def test_observer_rejects_unpaired_and_wrong_rows(self):
        with Lab("live") as lab:
            with closing(lab.connect()) as db:
                db.execute("INSERT INTO used VALUES('a','g')")
            with self.assertRaisesRegex(ValueError,"unpaired"):
                snapshot(lab.path)
        with self.assertRaisesRegex(ValueError,"delta"):
            measure([],[("a","cabinet",1,"g","blue")],A,"allow","committed")

    def test_abort_after_first_insert(self):
        with Lab("live") as lab:
            lab.owner("issue",0,"g",10)
            self.assertEqual(lab.write(A,lambda:1,after_insert=fault),"fault:db")
            self.assertEqual(snapshot(lab.path),[])
            self.assertEqual(lab.write(A,lambda:2),"committed")
            self.assertEqual(lab.write(replace(A,value="blue"),lambda:3),"deny:replay")
            self.assertEqual(snapshot(lab.path),[("a","cabinet",1,"g","red")])
        self.assertFalse(lab.path.exists())

    def test_boundary_and_recheck(self):
        for policy in ("live","static"):
            with Lab(policy) as lab:
                lab.owner("issue",2,"g",10)
                for t in ((1,), (10,), (9,10), (9,8), (None,), (True,), (3,None)):
                    self.assertEqual(lab.write(A,iter(t).__next__),"deny:time")
                    self.assertEqual(snapshot(lab.path),[])
                self.assertEqual(lab.write(A,iter((2,9)).__next__),"committed")

    def test_no_grant_or_bad_version(self):
        with Lab("live") as lab:
            self.assertEqual(lab.write(A,lambda:3),"deny:unknown")
            lab.owner("issue",1,"g",10)
            for bad in (replace(A,revision=True),replace(A,value=""),None):
                self.assertEqual(lab.write(bad,lambda:3),"deny:malformed")
            lab.owner("revise",2)
            lab.owner("issue",3,"new",10)
            for req in (A, replace(A,revision=2), replace(A,grant="new")):
                self.assertEqual(lab.write(req,lambda:4),"deny:version")
            self.assertEqual(snapshot(lab.path),[])

    def race(self, revoke_first):
        with Lab("live") as lab, ThreadPoolExecutor(2) as pool:
            lab.owner("issue",0,"g",20)
            locked,attempt = Event(),Event()
            def hold():
                locked.set()
                self.assertTrue(attempt.wait(5))
            def trace(sql):
                if sql=="BEGIN IMMEDIATE":
                    attempt.set()
            def revoke():
                return lab.owner("revoke",5,"g",timeout=7,
                        before=hold if revoke_first else None,trace=None if revoke_first else trace)
            def write():
                return lab.write(A,lambda:5,timeout=7,
                        after_insert=None if revoke_first else hold,trace=trace if revoke_first else None)
            first,second = (revoke,write) if revoke_first else (write,revoke)
            a = pool.submit(first)
            self.assertTrue(locked.wait(5))
            b = pool.submit(second)
            results = a.result(),b.result()
            self.assertEqual(results,(None,"deny:revoked") if revoke_first else ("committed",None))
            self.assertEqual(lab.write(replace(A,key="later"),lambda:6),"deny:revoked")
            self.assertEqual(snapshot(lab.path),[] if revoke_first else [("a","cabinet",1,"g","red")])

    def test_revoke_first(self):
        self.race(True)

    def test_write_first_no_retroactive_undo(self):
        self.race(False)

    def test_revoke_busy_not_effective(self):
        with Lab("live") as lab:
            lab.owner("issue",0,"g",10)
            with closing(lab.connect()) as other:
                other.execute("BEGIN IMMEDIATE")
                with self.assertRaises(sqlite3.OperationalError) as e:
                    lab.owner("revoke",1,"g")
                self.assertEqual(e.exception.sqlite_errorcode,sqlite3.SQLITE_BUSY)
            self.assertEqual(lab.write(A,lambda:2),"committed")
            lab.owner("revoke",3,"g")
            self.assertEqual(lab.write(replace(A,key="next"),lambda:4),"deny:revoked")

if __name__=="__main__":
    unittest.main()
