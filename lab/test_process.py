"""All ordinary writes cross two subprocesses. Read final rows without manager.read_state."""
from contextlib import closing
import json
import os
import sqlite3
import time
import unittest
from manager import Lab, Channel, issue, message, reconcile, revoke


class Processes(unittest.TestCase):
    def setUp(self):
        self.lab=Lab("live").__enter__()
        self.addCleanup(self.lab.__exit__)

    def rows(self):
        with closing(sqlite3.connect(self.lab.path.as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("BEGIN")
            rows=db.execute("SELECT k,note,rev,grant_id,task FROM drafts ORDER BY k").fetchall()
            self.assertEqual(db.execute("SELECT k,grant_id FROM used ORDER BY k").fetchall(),
                             [(x[0],x[3]) for x in rows])
            return rows

    def test_process_boundary_and_no_owner_method(self):
        issue(self.lab,"g1")
        with Channel(self.lab,"g1") as c:
            self.assertEqual(len({os.getpid(),c.client.pid,c.server.pid}),3)
            self.assertNotIn(str(self.lab.path),c.client.args)
            self.assertNotIn(str(self.lab.path),c.server.args)
            self.assertEqual(os.listdir(c.work.name),[])
            self.assertNotEqual(c.work.name,str(self.lab.path.parent))
            for op in ("issue","revoke","revise","owner","sql","publish"):
                self.assertEqual(c.send(dict(message("a"),method=op)),"deny:protocol")
            for field in ("actor","grant","clock","path","fault","policy","sql"):
                self.assertEqual(c.send(dict(message("a"),**{field:"clerk"})),"deny:protocol")
            self.assertEqual(self.rows(),[])
            self.assertEqual(c.send(message("a")),"committed")
        self.assertEqual(self.rows(),[("a","red",1,"g1","cabinet")])

    def test_schema_and_framing(self):
        issue(self.lab,"g1")
        a=message("a")
        duplicate=b'{"key":"z",'+json.dumps(a).encode()[1:]
        with Channel(self.lab,"g1") as c:
            for raw in (duplicate,b"\xff",b"null",b"{",b"[]",b"{}",b"",
                        dict(a,revision=True),dict(a,revision=1.0),dict(a,revision="1"),
                        dict(a,revision=0),dict(a,revision=2**40)):
                self.assertEqual(c.send(raw),"deny:protocol")
            for bad in (dict(a,key=""),dict(a,key="../a"),dict(a,value=None),
                        dict(a,value=["red"]),dict(a,value="x"*33)):
                self.assertEqual(c.send(bad),"deny:malformed")
            self.assertEqual(c.send(b" "*1025+json.dumps(a).encode()),"deny:frame")
            with self.assertRaises(RuntimeError):
                c.send(a)
        self.assertEqual(self.rows(),[])

    def test_scope_revision_and_unknown(self):
        with Channel(self.lab,"g1") as c:
            self.assertEqual(c.send(message("a")),"deny:unknown")
        issue(self.lab,"g1")
        with Channel(self.lab,"g1") as c:
            self.assertEqual(c.send(dict(message("a"),task="annex")),"deny:scope")
            self.assertEqual(c.send(message("a",revision=2)),"deny:version")
            self.lab.owner("revise",time.monotonic_ns())
            self.assertEqual(c.send(message("b")),"deny:version")
        self.assertEqual(self.rows(),[])

    def test_expiry_uses_service_clock(self):
        t=time.monotonic_ns()
        self.lab.owner("issue",t-2,"g1",t-1)
        with Channel(self.lab,"g1") as c:
            self.assertEqual(c.send(message("a")),"deny:time")
        self.assertEqual(self.rows(),[])

    def test_open_pipe_does_not_follow_regrant(self):
        issue(self.lab,"g1")
        with Channel(self.lab,"g1") as old:
            self.assertEqual(old.send(message("a")),"committed")
            self.assertEqual(revoke(self.lab,"g1"),("ack","REVOKED"))
            issue(self.lab,"g2")
            self.assertEqual(old.send(message("b")),"deny:revoked")
            self.assertEqual(old.send(message("b","g2")),"deny:protocol")
            with Channel(self.lab,"g2") as new:
                self.assertEqual(new.send(message("b")),"deny:protocol")
                self.assertEqual(new.send(message("a","g2",value="blue")),"deny:replay")
                self.assertEqual(new.send(message("b","g2")),"committed")
        self.assertEqual(self.rows(),[("a","red",1,"g1","cabinet"),("b","red",1,"g2","cabinet")])

    def test_failed_revoke_and_busy(self):
        issue(self.lab,"g1")
        with Channel(self.lab,"g1") as c:
            with closing(self.lab.connect()) as other:
                other.execute("BEGIN IMMEDIATE")
                self.assertEqual(revoke(self.lab,"g1"),("failure_or_unknown","NOT_REVOKED"))
                self.assertEqual(c.send(message("a")),"fault:busy")
            self.assertEqual(c.send(message("b")),"committed")
            self.assertEqual(revoke(self.lab,"g1"),("ack","REVOKED"))
            self.assertEqual(c.send(message("c")),"deny:revoked")
        self.assertEqual(self.rows(),[("b","red",1,"g1","cabinet")])

    def test_crash_before_commit(self):
        issue(self.lab,"g1")
        with Channel(self.lab,"g1",fault="before") as c:
            self.assertEqual(c.send(message("a")),"uncertain:transport")
            with self.assertRaises(RuntimeError):
                c.send(message("b"))
        self.assertEqual(c.server.returncode,71)
        self.assertEqual(self.rows(),[])
        self.assertEqual(reconcile(self.lab.path,message("a")),"absent")

    def test_crash_after_commit_and_replay(self):
        issue(self.lab,"g1")
        with Channel(self.lab,"g1",fault="after") as c:
            self.assertEqual(c.send(message("a")),"uncertain:transport")
        self.assertEqual(c.server.returncode,72)
        self.assertEqual(self.rows(),[("a","red",1,"g1","cabinet")])
        self.assertEqual(reconcile(self.lab.path,message("a")),"present_exact")
        self.assertEqual(reconcile(self.lab.path,message("a",value="blue")),"STOP_CONFLICT")
        with Channel(self.lab,"g1") as c:
            self.assertEqual(c.send(message("a")),"deny:replay")
        self.assertEqual(self.rows(),[("a","red",1,"g1","cabinet")])

    def test_unknown_storage_never_means_absent(self):
        missing=self.lab.path.with_name("unavailable.sqlite")
        self.assertEqual(reconcile(missing,message("a")),"STOP_UNKNOWN")
        self.assertFalse(missing.exists())
        with closing(self.lab.connect()) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            self.assertEqual(reconcile(self.lab.path,message("a")),"STOP_UNKNOWN")
            self.assertEqual(revoke(self.lab,"g1")[1],"STOP_UNKNOWN")
        self.assertEqual(revoke(self.lab,"never")[1],"STOP_UNKNOWN")

if __name__=="__main__":
    unittest.main()
