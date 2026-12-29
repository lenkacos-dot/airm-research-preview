"""Ordinary client. Only two service pipe ends are passed by the launcher."""
import json
import os
import sys

def call(reader, writer, raw):
    if len(raw)>4096 or not raw.endswith(b"\n"):
        return "client:frame"
    try:
        writer.write(raw)
        writer.flush()
        reply = json.loads(reader.readline(256))
        return reply["status"]
    except (OSError, ValueError, KeyError, TypeError):
        return "uncertain:transport"

if __name__=="__main__":
    with os.fdopen(int(sys.argv[1]),"rb") as reader, os.fdopen(int(sys.argv[2]),"wb") as writer:
        while True:
            raw = sys.stdin.buffer.readline(4097)
            if not raw:
                break
            status = call(reader,writer,raw)
            print(json.dumps({"status":status}),flush=True)
            if status.startswith(("uncertain:","client:")) or status=="deny:frame":
                break
