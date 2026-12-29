"""Offline synthetic counterexamples. No user records or services."""
import io
import itertools
import json
import unittest
from contextlib import redirect_stdout

from demo import AS_OF, case, demo, example
from preflight import audit, families, frame_hash


class Preview(unittest.TestCase):
    def setUp(self):
        self.data = example()
        self.row = self.data["frame"][1]
        self.rec = self.data["records"][1]
        self.pin = frame_hash(self.data["frame"])

    def check(self, *issues):
        result = audit(self.data, self.pin, AS_OF)
        self.assertFalse(result["release"])
        self.assertEqual(result["state"], "BLOCKED" if issues else "REVIEW_REQUIRED")
        self.assertEqual(set(result["rows"][1]["issues"]), set(issues))

    def test_entry_examples(self):
        stream = io.StringIO()
        with redirect_stdout(stream):
            demo()
        rows = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual([r["families"] for r in rows], [2, 1, 2, 2])
        self.assertTrue(all(r["roots"] == 2 and not r["release"] for r in rows))
        self.assertEqual([r["state"] for r in rows], ["REVIEW_REQUIRED"] + ["BLOCKED"] * 3)

    def test_same_issuer_disjoint_labels(self):
        obj = example(shared=True)
        out = audit(obj, frame_hash(obj["frame"]), AS_OF)
        for row in out["rows"]:
            self.assertEqual(row["issues"], ["family_across_partitions"])

    def test_excluded_bridge(self):
        frame = self.data["frame"]
        bridge, rec = case("bridge", "exclude", "desk-c")
        bridge["links"] += ["org.map", "series.poster"]
        frame.append(bridge)
        self.data["records"].append(rec)
        out = audit(self.data, frame_hash(frame), AS_OF)
        self.assertEqual(out["families"], 1)
        for row in out["rows"]:
            self.assertIn("family_across_partitions", row["issues"])

    def test_small_graph_oracle(self):
        # Enumerate four independent equivalence relations on three nodes.
        partitions = ("000", "001", "010", "011", "012")
        for axes in itertools.product(partitions, repeat=4):
            rows = [dict(root=str(i), issuer=axes[0][i],
                         links=[k + "." + a[i] for k, a in
                                zip(("org", "series", "template"), axes[1:])])
                    for i in range(3)]
            actual = {frozenset(ids) for ids, _ in families(rows)}
            # Independent reachability, including two-hop paths.
            direct = [{j for j in range(3) if any(a[i] == a[j] for a in axes)}
                      for i in range(3)]
            expected = {frozenset(str(k) for j in neighbors for k in direct[j])
                        for neighbors in direct}
            self.assertEqual(actual, expected, axes)

    def test_kind_and_missing_time(self):
        with self.assertRaises(ValueError):
            audit(self.data, self.pin, None)
        self.data["kind"] = "other"
        with self.assertRaises(ValueError):
            audit(self.data, self.pin, AS_OF)

    def test_frame_changed_in_parallel(self):
        self.row["draft"] = self.rec["packet"]["version"] = self.row["versions"][1]
        with self.assertRaises(ValueError):
            audit(self.data, self.pin, AS_OF)

    def test_missing_root(self):
        self.data["records"].pop()
        with self.assertRaises(ValueError):
            audit(self.data, self.pin, AS_OF)

    def test_future_and_exact_time(self):
        self.rec["judges"][1]["call_lock"] = AS_OF
        self.check()
        self.rec["judges"][1]["call_lock"] = "2030-03-05T15:00:01Z"
        self.check("future_judge_2_call_lock")

    def test_source_not_earlier(self):
        self.rec["source"]["observed"] = self.row["cutoff"]
        self.check("no_proof_before_cutoff")

    def test_wrong_bytes_and_leak(self):
        self.rec["packet"].update(draft_sha="b" * 64, title="hint")
        self.check("wrong_version_or_bytes", "packet_fields")

    def test_self_review(self):
        self.rec["conflicts"].append(self.rec["judges"][0]["code"])
        self.check("independent_pair", "no_consensus_manual")

    def test_undecided_not_a_label(self):
        self.rec["call"] = None
        self.check("no_consensus_manual")

    def test_repair_reference_required(self):
        for item in [self.rec] + self.rec["judges"]:
            item["call"] = "R"
        self.check("repair")

    def test_deferral_needs_clarification(self):
        for item in [self.rec] + self.rec["judges"]:
            item["call"] = "B"
        self.check("not_business_deferral")
        self.rec["clarification"] = dict(at=AS_OF, two_actions="demo-two",
                                         minimal_query="demo-query", clarifies_existing=True)
        self.check()
        self.rec["clarification"]["at"] = "2030-03-06T00:00:00Z"
        self.check("future_clarification")

    def test_reference_is_not_a_license(self):
        self.rec["proofs"]["rights"] = None
        self.check("rights")
        # Intentionally demonstrates the limit of a syntactic reference check.
        self.rec["proofs"]["rights"] = "plausible-but-unverified"
        self.check()


if __name__ == "__main__":
    unittest.main(verbosity=2)
