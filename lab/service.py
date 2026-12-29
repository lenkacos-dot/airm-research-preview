"""One private stdio endpoint. Its process is started only by the supervisor."""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from broker import Lab, Request

def unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate key")
    return out

def parse(raw, grant):
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if type(obj) is not dict or set(obj) != {"method","key","revision","task","value","lease"}:
        raise ValueError("schema")
    if obj["method"] != "append_draft" or obj["lease"] != grant:
        raise ValueError("method")
    if type(obj["revision"]) is not int or not 1 <= obj["revision"] <= 2147483647:
        raise ValueError("revision")
    # Session, principal and action never come from worker fields.
    return Request(obj["key"],grant,obj["revision"],obj["value"],
                   task=obj["task"],actor="clerk",action="append_draft")

def serve(db, grant, fault):
    lab = Lab("live")
    lab.path = Path(db)
    while True:
        line = sys.stdin.buffer.readline(1025)
        if not line:
            return
        if len(line)>1024 or not line.endswith(b"\n"):
            print('{"status":"deny:frame"}',flush=True)
            return  # never parse an overlong suffix as the next request
        try:
            req = parse(line,grant)
        except (ValueError, RecursionError):
            status = "deny:protocol"
        else:
            hook = (lambda: os._exit(71)) if fault=="before" else None
            status = lab.write(req,time.monotonic_ns,after_insert=hook)
            if fault=="after" and status=="committed":
                os._exit(72)
        print(json.dumps({"status":status}),flush=True)
        if status=="uncertain:commit":
            return

if __name__=="__main__":
    fd = int(sys.argv[1])
    if fd < 3:
        raise SystemExit("missing supervisor bootstrap")
    with os.fdopen(fd,"rb") as boot:
        params = json.load(boot)
    serve(*params)
