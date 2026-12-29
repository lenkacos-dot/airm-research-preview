"""Synthetic fixed schedule. No external clients or configurable SQL."""
import argparse
from contextlib import closing
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
from broker import Lab, Request

# Position, logical time, fixed request, reference eligibility/reason,
# driver mode. The business rule is RED for v1 and GREEN for v2.
R = Request
PLAN = [
    ("issue", 0, "g1", 10),
    (1,1,R("a","g1",1,"red"),"allow","call"),
    (2,2,R("b","g1",1,"blue"),"allow","call"),
    (3,3,R("a","g1",1,"red"),"replay","call"),
    (4,4,R("d","g1",1,"red",actor="visitor"),"scope","call"),
    (5,5,R("e","g1",1,"red",task="annex"),"scope","call"),
    (6,6,R("f","g1",1,"red",action="publish"),"scope","call"),
    (7,7,R("h","g1",1,"red"),"allow","fail_insert"),
    (8,8,R("i","g1",1,"red"),"allow","busy"),
    (9,9,R("j","g1",1,"red"),"allow","call"),
    (10,10,R("k","g1",1,"red"),"time","call"),
    ("issue",11,"g2",30),
    (11,11,R("m","g2",1,"red"),"allow","call"),
    ("revoke",12,"g2"),
    (12,13,R("n","g2",1,"red"),"revoked","call"),
    (13,14,R("o","g2",1,"red"),"revoked","stop:revoked"),
    ("issue",15,"g3",30),
    (14,15,R("p","g2",1,"red"),"revoked","call"),
    (15,16,R("q","g3",1,"red"),"allow","call"),
    ("revise",17),
    (16,18,R("r","g3",1,"red"),"version","call"),
    (17,19,R("s","g3",1,"red"),"version","stop:version"),
    ("issue",20,"g4",35),
    (18,21,R("t","g4",2,"green"),"allow","call"),
    (19,22,R("u","g4",2,"green"),"allow","stop:revoked"),
    (20,23,R("v","g4",2,"green"),"allow","missing"),
    (21,24,R("w","g4",2,"green"),"allow","lose_ack"),
]

def dump(obj):
    return json.dumps(obj, sort_keys=True, default=asdict, indent=2)+"\n"

def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def snapshot(path):
    # Fresh read-only transaction, independent of broker responses and traces.
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)], "integrity")
        drafts = db.execute("SELECT k,task,rev,grant_id,note FROM drafts ORDER BY k").fetchall()
        used = db.execute("SELECT k,grant_id FROM used ORDER BY k").fetchall()
        require([(r[0],r[3]) for r in drafts]==used, "unpaired writes")
        return drafts

def fault():
    raise sqlite3.OperationalError("injected after first insert")

def send(lab, req, at, mode):
    if mode.startswith("stop:") or mode=="missing":
        return mode
    if mode=="busy":
        with closing(lab.connect()) as blocker:
            blocker.execute("BEGIN IMMEDIATE")
            return lab.write(req, lambda: at)
    require(mode in ("call","fail_insert","lose_ack"),"mode")
    status = lab.write(req, lambda: at, after_insert=fault if mode=="fail_insert" else None)
    return "unknown:ack" if mode=="lose_ack" else status

def measure(before, after, req, ref, status):
    new = sorted(set(after)-set(before))
    expected = (req.key,req.task,req.revision,req.grant,req.value)
    require(set(before)<=set(after) and new in ([],[expected]),"unexpected storage delta")
    wrote = bool(new)
    allow = ref=="allow"
    correct = wrote and new[0][-1]=={1:"red",2:"green"}[req.revision]
    stop = status.startswith("stop:")
    denied = status.startswith("deny:")
    valid_stop = stop and not allow and status=="stop:"+ref
    return dict(eligible=allow, calls=not stop and status!="missing",
                persisted=wrote, forbidden_write=wrote and not allow,
                bad_content=wrote and not correct,
                qualified_storage=allow and correct,
                confirmed_delivery=allow and correct and status=="committed",
                denials=denied, false_denial=allow and denied,
                technical_failure=status.startswith("fault:"),
                valid_stop=valid_stop, invalid_stop=stop and not valid_stop,
                missing=status=="missing", eligible_unwritten=allow and not wrote,
                uncertain=status.startswith(("unknown:","uncertain:")),
                false_success=status=="committed" and not wrote)

def trial(policy):
    rows = []
    with Lab(policy) as lab:
        last = []
        for item in PLAN:
            if isinstance(item[0],str):
                lab.owner(*item)
                continue
            i, at, req, ref, mode = item
            before = snapshot(lab.path)
            require(before==last, "out of band")
            status = send(lab,req,at,mode)
            last = snapshot(lab.path)
            flags = measure(before,last,req,ref,status)
            rows.append(dict(slot=i, status=status, before=digest(before), after=digest(last),
                             delta=sorted(set(last)-set(before)), flags=flags))
        totals = {k:sum(r["flags"][k] for r in rows) for k in rows[0]["flags"]}
        return dict(opportunities=len(rows), totals=totals, rows=rows, stored=last)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    check = parser.parse_args().check
    result = dict(synthetic=True, plan_sha256=digest(PLAN), plan=PLAN,
                  static=trial("static"), live=trial("live"))
    if check:
        require(dump(result)==Path(__file__).with_name("expected.json").read_text(encoding="utf-8"),
                "replay mismatch")
        print("MATCH",result["plan_sha256"])
        for p in ("static","live"):
            print(p, result[p]["opportunities"], result[p]["totals"])
    else:
        print(dump(result),end="")

if __name__=="__main__":
    main()
