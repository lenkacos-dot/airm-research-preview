"""Fictional metadata only. No real answers, users, source files or signatures."""
import hashlib
import json
import sys
from preflight import audit, frame_hash

AS_OF = "2030-03-05T15:00:00Z"


def case(key, phase, issuer):
    # Local fingerprints distinguish placeholder bytes, never private documents.
    draft, source = (hashlib.sha256(("example/" + key + "/" + name).encode()).hexdigest()
                     for name in ("draft", "source"))
    binding = dict(draft_sha=draft, source_sha=source)
    row = dict(root=key, partition=phase, issuer=issuer,
               links=["org." + key, "series." + key, "template." + key],
               versions=[key + ".1", key + ".2"], draft=key + ".1", draft_sha=draft,
               sampling="consecutive", sampling_log="mock-log", cutoff_locked=True,
               s_upper="2030-03-01T09:00:00Z", cutoff="2030-03-02T15:00:00Z",
               event="2030-03-12T10:00:00Z")
    checks = "complete_scope rights deidentified no_leak independent_blind equivalent_paths retain"
    rec = dict(root=key, packet=dict(version=row["draft"], **binding), call="C",
               source=dict(sha=source, issuer="mock-origin-" + key, independent=True,
                           observed="2030-03-02T13:00:00Z", anchor="line-2"),
               proofs={k: "mock-" + k for k in checks.split()},
               conflicts=["mock-editor"], judges=[
                   dict(code=j, fact_lock="2030-03-04T10:00:00Z",
                        open_draft="2030-03-04T10:02:00Z",
                        call_lock="2030-03-04T10:04:00Z", call="C", **binding)
                   for j in ("mock-left", "mock-right")])
    return row, rec


def example(shared=False):
    first = case("map", "H", "desk-a")
    second = case("poster", "U", "desk-a" if shared else "desk-b")
    return dict(kind="synthetic", frame=[first[0], second[0]], records=[first[1], second[1]])


def demo():
    for name in ("separate", "shared_issuer", "future_lock", "changed_draft"):
        obj = example(shared=name == "shared_issuer")
        # Local fixture copy only. It cannot establish independent custody.
        pin = frame_hash(obj["frame"])
        rec = obj["records"][1]
        if name == "future_lock":
            rec["judges"][0]["call_lock"] = "2030-03-05T15:00:01Z"
        if name == "changed_draft":
            rec["packet"]["version"] = obj["frame"][1]["versions"][1]
        print(json.dumps(dict(example=name, **audit(obj, pin, AS_OF)), sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("No arguments accepted. Built-in synthetic examples only.")
    demo()
