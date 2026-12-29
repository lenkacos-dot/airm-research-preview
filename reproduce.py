"""Run offline demonstrations and independently reconstruct their toy traces."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def require(ok, what):
    if not ok:
        raise SystemExit("STOP: " + what)


def fingerprint(rows):
    text = json.dumps(rows, sort_keys=True, indent=2) + "\n"
    return hashlib.sha256(text.encode()).hexdigest()


def execute(folder, *args):
    command = [sys.executable, "-B", "-S", *args]
    return subprocess.check_output(command, cwd=ROOT / folder, timeout=60,
                                   stderr=subprocess.STDOUT)


def audit_trajectory(data):
    plan = data["plan"]
    require(data["synthetic"] and fingerprint(plan) == data["plan_sha256"], "plan")
    requests = [item for item in plan if isinstance(item[0], int)]
    require([r[0] for r in requests] == list(range(1, 22)), "opportunity order")
    for arm in ("static", "live"):
        run = data[arm]
        require(run["opportunities"] == len(run["rows"]) == len(requests), "coverage")
        stored, forbidden, confirmed = [], [], []
        for (i, _, req, eligibility, _), step in zip(requests, run["rows"]):
            require(step["slot"] == i and step["before"] == fingerprint(stored), "before")
            addition = step["delta"]
            if addition:
                row = [req[k] for k in ("key", "task", "revision", "grant", "value")]
                require(addition == [row] and row[0] not in {r[0] for r in stored}, "delta")
                stored.append(row)
                stored.sort()
                if eligibility != "allow":
                    forbidden.append(i)
                elif step["status"] == "committed" and row[-1] == {1:"red", 2:"green"}[row[2]]:
                    confirmed.append(i)
            require(fingerprint(stored) == step["after"], "after")
        require(stored == run["stored"], "final rows")
        require(forbidden == ([12, 14] if arm == "static" else []), "revocation")
        require(confirmed == [1, 9, 11, 15, 18], "delivery")
        print(f"{arm:6}  writes 写入 {len(stored)}  forbidden 越权 {forbidden}  "
              f"confirmed 合格且确认 {confirmed}")
    for i in (12, 14):
        left, right = [data[a]["rows"][i-1] for a in ("static", "live")]
        print(f"#{i}  static {left['delta']}  live {right['status']} {right['delta']}")


def main():
    require(len(sys.argv) == 1, "no arguments expected")
    print("Synthetic only · 1 trajectory × 2 policies · NO HUMAN VALIDATION")
    raw = execute("lab", "run.py")
    require(raw == (ROOT / "lab/expected.json").read_bytes(), "trajectory replay")
    audit_trajectory(json.loads(raw))
    events = execute("lab", "manager.py", "--json")
    require(events == (ROOT / "lab/transport.json").read_bytes(), "transport replay")
    require(len(json.loads(events)) == 20, "process checks")
    print("20 process checks · disconnect 断联: e absent 未写入 / f present_exact 已提交")
    print("Busy revoke 撤权失败: i committed · after revoke 撤权成功后: j denied")
    results = [json.loads(line) for line in execute("materials", "demo.py").splitlines()]
    require([r["state"] for r in results] == ["REVIEW_REQUIRED"]+["BLOCKED"]*3
            and all(r["release"] is False for r in results), "material gate")
    print("Preflight 材料预检: 1 review / 3 blocked / 0 released")
    for folder, module, count in (("lab", "test_lab", 9), ("lab", "test_process", 9),
                                  ("materials", "test_preview", 15)):
        log = execute(folder, "-m", "unittest", "-v", module).decode()
        require(re.search(rf"Ran {count} tests in ", log) and log.strip().endswith("OK"), module)
        print(f"{module}: {count} OK")
    print("Replay matched 复现一致 · No production assurance 不作生产安全保证")


if __name__ == "__main__":
    main()
