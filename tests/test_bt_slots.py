import itertools
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from bt_slots import compile_slots, decide, parse_slots, process, truth_table, validate_slots, validate_xml
from replay import DEFAULT_BIN, BTReplay


def slots(composition, *checks):
    return {"composition": composition, "checks": [{"condition": c, "true_means": t} for c, t in checks]}


class Parse(unittest.TestCase):
    def test_takes_last_json_after_analysis(self):
        raw = 'Analysis: block in bowl.\n```json\n{"composition": "all", "checks": [{"condition": "a {b}", "true_means": "success"}]}\n```'
        value, err = parse_slots(raw)
        self.assertIsNone(err)
        self.assertEqual(value["checks"][0]["condition"], "a {b}")

    def test_no_json(self):
        self.assertEqual(parse_slots("the step looks fine")[1], "no JSON object found")

    def test_broken_json_is_not_repaired(self):
        self.assertFalse(process('{"composition": "all", "checks": [}')["valid_slots"])


class Validate(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_slots(slots("all", ("x", "success"))), [])

    def test_errors_are_specific(self):
        errs = validate_slots(slots("most", ("a", "success"), ("b", "maybe"), ("c", "failure"), ("d", "success")))
        self.assertIn("composition must be 'all' or 'any', got 'most'", errs)
        self.assertIn("4 checks, at most 3 allowed", errs)
        self.assertTrue(any("true_means" in e for e in errs))

    def test_empty_and_duplicate(self):
        self.assertIn("checks must be a non-empty list", validate_slots({"composition": "all", "checks": []}))
        self.assertTrue(any("duplicate" in e for e in validate_slots(slots("any", ("a", "success"), ("A", "failure")))))


class Compile(unittest.TestCase):
    def test_compiled_trees_pass_xml_checks(self):
        for comp, polarity in itertools.product(("all", "any"), ("success", "failure")):
            xml = compile_slots(slots(comp, ("a", polarity), ("b", "success"), ("c", "failure")))
            self.assertEqual(validate_xml(xml), [], (comp, polarity))

    def test_polarity_flips_the_decision(self):
        good = compile_slots(slots("all", ("block in bowl", "success")))
        wired_wrong = compile_slots(slots("all", ("block in bowl", "failure")))
        self.assertEqual(decide(good, {"block in bowl": "yes"})["decision"], "ContinueTask")
        self.assertEqual(decide(wired_wrong, {"block in bowl": "yes"})["decision"], "RequestRecovery")

    def test_all_vs_any(self):
        a = compile_slots(slots("all", ("p", "success"), ("q", "success")))
        o = compile_slots(slots("any", ("p", "success"), ("q", "success")))
        ans = {"p": "yes", "q": "no"}
        self.assertEqual(decide(a, ans)["decision"], "RequestRecovery")
        self.assertEqual(decide(o, ans)["decision"], "ContinueTask")

    def test_unclear_sets_abstain(self):
        xml = compile_slots(slots("all", ("p", "success")))
        self.assertEqual(decide(xml, {"p": "unclear"}), {"decision": "RequestRecovery", "abstain": True})

    def test_truth_table_size(self):
        xml = compile_slots(slots("any", ("p", "success"), ("q", "failure"), ("r", "success")))
        self.assertEqual(len(truth_table(xml)), 8)

    def test_free_xml_with_unknown_node_is_invalid(self):
        bad = '<root BTCPP_format="4"><BehaviorTree ID="X"><Fallback><MoveArm/><RequestRecovery/></Fallback></BehaviorTree></root>'
        self.assertIn("node <MoveArm> is not allowed", validate_xml(bad))


@unittest.skipUnless(DEFAULT_BIN.exists(), "bt_replay not built")
class BTCPPAgreesWithReference(unittest.TestCase):
    def test_every_answer_combination(self):
        rp = BTReplay()
        for comp in ("all", "any"):
            xml = compile_slots(slots(comp, ("p", "success"), ("q", "failure"), ("r", "success")))
            self.assertEqual(rp.check(xml), (True, ""))
            cases = {f"c{i}": dict(zip("pqr", combo))
                     for i, combo in enumerate(itertools.product(("yes", "no", "unclear"), repeat=3))}
            got = rp.run(xml, cases)
            for cid, answers in cases.items():
                self.assertEqual(got[cid], decide(xml, answers), (comp, answers))

    def test_btcpp_rejects_unknown_node(self):
        ok, msg = BTReplay().check('<root BTCPP_format="4"><BehaviorTree ID="X"><Foo/></BehaviorTree></root>')
        self.assertFalse(ok)
        self.assertIn("Foo", msg)


if __name__ == "__main__":
    unittest.main()
