import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from audit_tool import Audit, next_example, public_view, read_decisions, second_annotator_examples, target_size


def example(number, label=1, task="t", step=0, rule="R1"):
    return {
        "example_id": f"e{number}", "task": task, "macro_step_index": step, "label": label, "rule": rule,
        "instruction": "do it", "macro_step": "step", "end_state": "done", "image_id": f"i{number}",
        "image_path": f"frames/{number}_avoid_keyframe.jpg",
        "expected_branch": "RequestRecovery" if label else "ContinueTask",
    }


class Selection(unittest.TestCase):
    def test_dev_quota_stops_a_full_stratum(self):
        items = [example(i) for i in range(3)]
        decisions = {"e0": {"decision": "accept"}, "e1": {"decision": "accept"}}
        self.assertIsNone(next_example(items, decisions, "dev", 1))

    def test_rejected_example_is_replaced(self):
        items = [example(i) for i in range(3)]
        decisions = {"e0": {"decision": "reject"}, "e1": {"decision": "accept"}}
        self.assertEqual(next_example(items, decisions, "dev", 1)["example_id"], "e2")

    def test_order_is_fixed_by_seed(self):
        items = [example(i) for i in range(20)]
        self.assertEqual(next_example(items, {}, "test_unseen", 1), next_example(list(reversed(items)), {}, "test_unseen", 1))

    def test_targets(self):
        items = [example(i) for i in range(3)] + [example(9, label=0)]
        self.assertEqual(target_size(items, "dev"), 3)
        self.assertEqual(target_size(items, "test"), 4)

    def test_second_annotator_gets_20_percent_of_decided(self):
        items = [example(i) for i in range(20)]
        chosen = second_annotator_examples(items, {f"e{i}": {} for i in range(10)}, 1)
        self.assertEqual(len(chosen), 2)
        self.assertTrue(all(int(e["example_id"][1:]) < 10 for e in chosen))

    def test_view_hides_the_frame_name(self):
        self.assertNotIn("keyframe", json.dumps(public_view(example(1))))


class Log(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "log.jsonl"
        self.audit = Audit([example(i) for i in range(4)], self.path, Path("."), "a", "test_unseen", 1, "sha")
        self.audit.state()

    def tearDown(self):
        self.folder.cleanup()

    def test_decisions_survive_a_restart(self):
        first = self.audit.current
        self.audit.decide(first, "reject", "occluded")
        self.assertEqual(read_decisions(self.path)[first]["reason"], "occluded")

    def test_undo_returns_to_the_same_example(self):
        first = self.audit.current
        self.audit.decide(first, "accept", None)
        self.audit.state()
        self.audit.undo()
        self.assertEqual(self.audit.state()["example"]["example_id"], first)
        self.assertEqual(read_decisions(self.path), {})

    def test_invalid_decisions_are_refused(self):
        first = self.audit.current
        for decision, reason in (("reject", None), ("reject", "other"), ("accept", "occluded"), ("flip", None)):
            with self.assertRaises(ValueError):
                self.audit.decide(first, decision, reason)
        with self.assertRaises(ValueError):
            self.audit.decide("not-current", "accept", None)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
