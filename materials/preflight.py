"""In-memory, synthetic-only research material preflight. No release authority."""
import hashlib
import json
import re
from datetime import datetime, timedelta


def token(x):
    return isinstance(x, str) and x.lower() not in {"unknown", "na", "none", "null", "pending"} and bool(re.fullmatch(r"[a-zA-Z0-9_.-]{1,90}", x))


def digest(x):
    return isinstance(x, str) and bool(re.fullmatch("[0-9a-f]{64}", x))


def utc(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", s, re.ASCII):
        raise ValueError("UTC required")
    return datetime.fromisoformat(s[:-1] + "+00:00")


def families(frame):
    # A common organization, series, template or reprint chain links whole families.
    # Even excluded records can bridge two seemingly disjoint groups.
    groups = []
    for row in frame:
        keys = row["links"]
        if (not isinstance(keys, list) or not all(token(k) for k in keys)
                or not {"org", "series", "template"} <= {k.partition(".")[0] for k in keys}):
            raise ValueError("incomplete family links")
        if any("." not in k or not token(k.partition(".")[2]) for k in keys):
            raise ValueError("unresolved family link")
        # A stable issuer is an edge even when declared alias tags differ.
        edges = set(keys) | {("issuer", row["issuer"])}
        joined, others = ({row["root"]}, edges), []
        for ids, links in groups:
            if links & joined[1]:
                joined[0].update(ids)
                joined[1].update(links)
            else:
                others.append((ids, links))
        groups = others + [joined]
    return groups


def inspect(row, rec, as_of):
    errors = []

    def need(ok, why):
        if not ok:
            errors.append(why)

    s, t = utc(row["s_upper"]), utc(row["cutoff"])
    # Only completed observations are bounded. The scheduled event can be future.
    if as_of is not None:
        need(s <= as_of, "future_s_upper")
        need(t <= as_of, "future_cutoff")
        observed = (rec.get("source") or {}).get("observed")
        if observed is not None:
            need(utc(observed) <= as_of, "future_source_observed")
        for i, j in enumerate(rec.get("judges", []), 1):
            for k in ("fact_lock", "open_draft", "call_lock"):
                need(utc(j[k]) <= as_of, f"future_judge_{i}_{k}")
        at = (rec.get("clarification") or {}).get("at")
        if at is not None:
            need(utc(at) <= as_of, "future_clarification")

    need(s < t and row.get("cutoff_locked") is True, "cutoff")
    need(row["partition"] in {"H", "U"}, "excluded_or_development")
    need(row.get("sampling") == "consecutive" and token(row.get("sampling_log")), "selection")
    if row["partition"] in {"H", "U"}:
        need(row.get("event") is not None and t < utc(row["event"]), "event_horizon")
    versions = row["versions"]
    need(isinstance(versions, list) and all(token(v) for v in versions) and len(set(versions)) == len(versions)
         and token(row["draft"]) and row["draft"] in versions and digest(row["draft_sha"]), "draft_unverified")

    # Only anonymous version + fingerprints for the packet projection, never article metadata.
    packet = rec.get("packet") or {}
    if not packet:
        errors.append("no_blind_packet")
    else:
        need(set(packet) == {"version", "draft_sha", "source_sha"}, "packet_fields")
        need(packet.get("version") == row["draft"] and packet.get("draft_sha") == row["draft_sha"], "wrong_version_or_bytes")
    source = rec.get("source") or {}
    if packet:
        need(digest(source.get("sha")) and source.get("sha") == packet.get("source_sha"), "source_binding")
    need(source.get("observed") is not None and utc(source["observed"]) < t, "no_proof_before_cutoff")
    need(digest(source.get("sha")), "no_source_snapshot")
    need(source.get("independent") is True and token(source.get("anchor")) and row.get("issuer") != source.get("issuer")
         and token(row.get("issuer")) and token(source.get("issuer")), "authority")

    proofs = rec.get("proofs", {})
    for field in ("complete_scope", "rights", "deidentified", "no_leak", "independent_blind", "equivalent_paths"):
        need(token(proofs.get(field)), field)

    judges = rec.get("judges", [])
    excluded = rec.get("conflicts")
    valid = (isinstance(excluded, list) and bool(excluded) and all(token(x) for x in excluded)
             and isinstance(judges, list) and len(judges) == 2 and all(token(j.get("code")) for j in judges)
             and len({j["code"] for j in judges}) == 2 and not {j["code"] for j in judges}.intersection(excluded))
    need(valid, "independent_pair")
    if valid:
        need(all(t < utc(j["fact_lock"]) < utc(j["open_draft"]) < utc(j["call_lock"]) and
                 j.get("source_sha") == source.get("sha") and j.get("draft_sha") == row["draft_sha"]
                 for j in judges), "blind_order_or_binding")

    call = rec.get("call")
    need(valid and call in ("C", "R", "B") and all(j.get("call")==call for j in judges), "no_consensus_manual")
    if call == "R":
        need(token(proofs.get("repair")), "repair")
    if call == "C":
        need(token(proofs.get("retain")), "retain")
    if call == "B":
        b = rec.get("clarification") or {}
        need(token(b.get("two_actions")) and token(b.get("minimal_query")) and b.get("clarifies_existing") is True
             and b.get("at") is not None and t < utc(b["at"]) <= min(t + timedelta(days=14), utc(row["event"])), "not_business_deferral")
    return errors


def frame_hash(frame):
    # Digest of an ordered roster. This does not authenticate the time or the custodian.
    return hashlib.sha256(json.dumps(frame,sort_keys=True,ensure_ascii=False,
                                     separators=(",",":")).encode()).hexdigest()


def audit(obj, prior, eval_at):
    """Check fixture metadata. Malformed objects may raise. Never interpret an exception as success."""
    if obj.get("kind") != "synthetic":
        raise ValueError("synthetic fixtures only")
    frame, records = obj["frame"], obj["records"]
    if not frame or prior != frame_hash(frame):
        raise ValueError("empty or changed frame")
    as_of = utc(eval_at)
    roots = [row["root"] for row in frame]
    if not all(map(token, roots)) or len(set(roots)) != len(roots):
        raise ValueError("duplicate or invalid root")
    times = [utc(row["s_upper"]) for row in frame]
    if [r["root"] for r in records] != roots or times != sorted(times):
        raise ValueError("missing, extra or reordered root")
    seen = set()
    for row in frame:
        if row["partition"] not in {"H", "U", "dev", "exclude"}:
            raise ValueError("unknown partition")
        if not isinstance(row["versions"], list) or not token(row["issuer"]):
            raise ValueError("bad version list")
        keys = {(row["issuer"], v) for v in row["versions"]}
        if digest(row["draft_sha"]):
            keys.add((None, row["draft_sha"]))
        if keys & seen:
            raise ValueError("same archive version attached to multiple roots")
        seen.update(keys)

    groups = families(frame)
    phase = {row["root"]: row["partition"] for row in frame}
    overlap = set()
    for ids, _ in groups:
        if len({phase[i] for i in ids} - {"exclude"}) > 1:
            overlap.update(ids)
    results = []
    for row, rec in zip(frame, records):
        issues = inspect(row, rec, as_of)
        if row["root"] in overlap:
            issues.append("family_across_partitions")
        if row.get("exposed"):
            issues.append("unmasked_metadata")
        results.append(dict(root=row["root"], issues=issues))
    return dict(kind="synthetic", eval_at=eval_at, roots=len(roots), families=len(groups),
                state="BLOCKED" if any(r["issues"] for r in results) else "REVIEW_REQUIRED",
                rows=results, release=False)
