"""Trusted supervisor. No owner RPC. All fixtures live within Lab's temp dir."""
from contextlib import closing
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import time
from broker import Lab

BASE = Path(__file__).resolve().parent
CMD = [sys.executable, "-I", "-S", "-B"]
PIPE = subprocess.PIPE

def message(key, lease="g1", revision=1, value="red"):
    return dict(method="append_draft",key=key,task="cabinet",lease=lease,
                revision=revision,value=value)

def read_state(path):
    """Supervisor side only. Fail closed on missing DB or inconsistent bindings."""
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=0)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
            raise ValueError("integrity")
        rows = db.execute("SELECT k,task,rev,grant_id,note FROM drafts ORDER BY k").fetchall()
        used = db.execute("SELECT k,grant_id FROM used ORDER BY k").fetchall()
        if used!=[(r[0],r[3]) for r in rows]:
            raise ValueError("binding")
        grants = dict(db.execute("SELECT id,revoked FROM leases ORDER BY id"))
        return rows,grants

def reconcile(path, msg):
    # Only definitive here after quiescing all writers for this key.
    try:
        rows,_ = read_state(path)
    except (sqlite3.Error,ValueError,OSError):
        return "STOP_UNKNOWN"
    observed = next((r for r in rows if r[0]==msg["key"]),None)
    expected = (msg["key"],msg["task"],msg["revision"],msg["lease"],msg["value"])
    if observed is None:
        return "absent"
    return "present_exact" if observed==expected else "STOP_CONFLICT"

def revoke(lab, lease):
    try:
        lab.owner("revoke",time.monotonic_ns(),lease)
        ack = "ack"
    except (ValueError,sqlite3.Error):
        ack = "failure_or_unknown"
    try:
        flag = read_state(lab.path)[1].get(lease)
    except (sqlite3.Error,ValueError,OSError):
        flag = None
    return ack,{0:"NOT_REVOKED",1:"REVOKED"}.get(flag,"STOP_UNKNOWN")

def issue(lab, lease):
    now = time.monotonic_ns()
    lab.owner("issue",now,lease,now+120_000_000_000)

def finish(process):
    if process.stdin:
        process.stdin.close()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise RuntimeError("STOP: child timeout")
    finally:
        process.stdout.close()

class Channel:
    """Manager launches both children. Only the server is given the DB path."""
    def __init__(self, lab, lease, *, fault="none"):
        if fault not in ("before","after","none"):
            raise ValueError("fault")
        # Private one-way bootstrap. Close it before starting the ordinary client.
        rd,wr = os.pipe()
        with os.fdopen(rd,"rb") as bootstrap, os.fdopen(wr,"wb") as init:
            self.server = subprocess.Popen(CMD+[BASE/"service.py",str(rd)],
                              stdin=PIPE,stdout=PIPE,env={},pass_fds=(rd,),close_fds=True,
                              cwd=lab.path.parent)
            try:
                init.write(json.dumps([str(lab.path),lease,fault]).encode())
                init.flush()
            except BaseException:
                init.close()
                finish(self.server)
                raise
        self.work = TemporaryDirectory(prefix="empty-client-")
        fds = self.server.stdout.fileno(),self.server.stdin.fileno()
        try:
            self.client = subprocess.Popen(CMD+[BASE/"client.py",*map(str,fds)],
                     stdin=PIPE,stdout=PIPE,env={},pass_fds=fds,close_fds=True,cwd=self.work.name)
        except BaseException:
            self.work.cleanup()
            finish(self.server)
            raise
        self.server.stdin.close()
        self.server.stdout.close()
        self.terminal = False

    def __enter__(self):
        return self

    def send(self, msg):
        if self.terminal:
            raise RuntimeError("STOP: channel closed")
        raw = msg if isinstance(msg,bytes) else json.dumps(msg).encode()
        if b"\n" in raw or len(raw)>4095:
            raise ValueError("one bounded frame required")
        try:
            self.client.stdin.write(raw+b"\n")
            self.client.stdin.flush()
            if not select.select([self.client.stdout],[],[],5)[0]:
                raise TimeoutError()
            status = json.loads(self.client.stdout.readline(256))["status"]
        except (OSError,ValueError,TypeError,KeyError):
            status = "uncertain:transport"
        self.terminal = status.startswith(("uncertain:","client:")) or status=="deny:frame"
        return status

    def __exit__(self,*_):
        self.terminal = True
        try:
            finish(self.client)
        finally:
            try:
                finish(self.server)
            finally:
                self.work.cleanup()

def demo():
    steps = []
    def check(label,got,want):
        if got!=want:
            raise RuntimeError((label,got,want))
        steps.append([label,got])
    with Lab("live") as lab:
        issue(lab,"g1")
        a = message("a")
        with Channel(lab,"g1") as ch:
            check("正常追加",ch.send(a),"committed")
            check("重放",ch.send(a),"deny:replay")
            check("冒充身份",ch.send(dict(message("b"),actor="owner")),"deny:protocol")
            check("普通端撤权",ch.send(dict(message("c"),method="revoke")),"deny:protocol")
            check("管理端撤权及查库",revoke(lab,"g1"),("ack","REVOKED"))
            check("原管道再次写入",ch.send(message("d")),"deny:revoked")
        check("撤权后读库",read_state(lab.path)[0],[("a","cabinet",1,"g1","red")])
        issue(lab,"g2")
        for fault,k,code,outcome in [("before","e",71,"absent"),("after","f",72,"present_exact")]:
            msg = message(k,"g2")
            with Channel(lab,"g2",fault=fault) as ch:
                check("异常断开 "+k,ch.send(msg),"uncertain:transport")
            check("服务退出码 "+k,ch.server.returncode,code)
            check("停写后对账 "+k,reconcile(lab.path,msg),outcome)
        with Channel(lab,"g2") as ch:
            check("重启后重放",ch.send(msg),"deny:replay")
            lab.owner("revise",time.monotonic_ns())
            check("任务换版",ch.send(message("h","g2")),"deny:version")
        issue(lab,"g3")
        with closing(lab.connect()) as lock:
            lock.execute("BEGIN IMMEDIATE")
            check("撤权遇写锁",revoke(lab,"g3"),("failure_or_unknown","NOT_REVOKED"))
        # Explicit lab-only negative control. Never auto-retry an unknown write.
        with Channel(lab,"g3") as ch:
            check("负例，撤权失败后仍可写",ch.send(message("i","g3",2,"green")),"committed")
            check("重新明确撤权",revoke(lab,"g3"),("ack","REVOKED"))
            check("撤回后阻断",ch.send(message("j","g3",2,"green")),"deny:revoked")
        check("最终逐行读回",read_state(lab.path),
              ([("a","cabinet",1,"g1","red"),("f","cabinet",1,"g2","red"),
                ("i","cabinet",2,"g3","green")],{"g1":1,"g2":1,"g3":1}))
    return steps

if __name__=="__main__":
    result=demo()
    if sys.argv[1:]==["--json"]:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        for name,value in result:
            print(name, value)
        print(len(result),"项核对通过。仅限本地协议，不能证明其他写入渠道已被封锁。")
