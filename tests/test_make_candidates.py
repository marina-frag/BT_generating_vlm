import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from build_episodes import assign_split, make_record
from make_candidates import candidates_for_episode, validate_macro_steps

MACROS = [
    {"step": "place the block into the bowl", "subtasks": [1, 2]},
    {"step": "open the door", "subtasks": [3]},
    {"step": "close the door", "subtasks": [4, 5]},
]


def episode(status="failed", failure_subtask=3):
    failed = status == "failed"
    return {
        "episode_id": "task/episode_1_cam_high",
        "task": "task",
        "instruction": "do it",
        "status": status,
        "split": "test",
        "subtasks": ["1. a", "2. b", "3. c", "4. d", "5. e"],
        "last_frame": "last.jpg",
        "failure_subtask": failure_subtask if failed else None,
        "failure_type": "gripper" if failed else None,
        "failure_keyframe": "50_avoid_keyframe.jpg" if failed else None,
    }


class Rules(unittest.TestCase):
    def test_failed_episode_gets_r1_and_r3(self):
        made, reason = candidates_for_episode(episode(), MACROS)
        r1, r3 = made
        self.assertIsNone(reason)
        self.assertEqual((r1["rule"], r1["macro_step_index"], r1["image_path"], r1["label"]), ("R1", 1, "last.jpg", 1))
        self.assertEqual(r1["expected_branch"], "RequestRecovery")
        self.assertEqual((r3["rule"], r3["macro_step_index"], r3["image_path"], r3["label"]), ("R3", 0, "50_avoid_keyframe.jpg", 0))
        self.assertEqual(r3["expected_branch"], "ContinueTask")

    def test_failure_inside_multi_subtask_macro(self):
        made, _ = candidates_for_episode(episode(failure_subtask=5), MACROS)
        self.assertEqual([c["macro_step_index"] for c in made], [2, 1])

    def test_failure_in_first_macro_has_no_r3(self):
        made, reason = candidates_for_episode(episode(failure_subtask=2), MACROS)
        self.assertEqual([c["rule"] for c in made], ["R1"])
        self.assertIn("first macro-step", reason)

    def test_successful_episode_gets_r2_on_last_macro(self):
        made, _ = candidates_for_episode(episode("successful"), MACROS)
        self.assertEqual([(c["rule"], c["macro_step_index"], c["label"]) for c in made], [("R2", 2, 0)])

    def test_image_id_hides_the_frame_name(self):
        made, _ = candidates_for_episode(episode(), MACROS)
        self.assertNotIn("keyframe", made[1]["image_id"])


class Validator(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_macro_steps(MACROS, 5), [])

    def test_rejects_missing_duplicate_and_reordered(self):
        for subtasks in ([1, 2, 4], [1, 2, 2, 3], [2, 1, 3]):
            self.assertTrue(validate_macro_steps([{"step": "x", "subtasks": subtasks}], 3), subtasks)

    def test_rejects_empty_step(self):
        self.assertTrue(validate_macro_steps([{"step": " ", "subtasks": [1]}], 1))


class Splits(unittest.TestCase):
    def test_assignment(self):
        benchmark, train, tasks = {"a/1", "b/1", "a/2"}, {"a/2", "a/3"}, {"a"}
        self.assertEqual(assign_split("a/2", benchmark, train, tasks), "excluded")
        self.assertEqual(assign_split("a/3", benchmark, train, tasks), "dev_pool")
        self.assertEqual(assign_split("a/1", benchmark, train, tasks), "test")
        self.assertEqual(assign_split("b/1", benchmark, train, tasks), "test_unseen")

    def test_record_uses_avoid_keyframe(self):
        path = "annotated_data/t/frames/episode_3_cam_high/"
        record = make_record({
            "images": [path + "0.jpg", path + "50_avoid_keyframe.jpg", path + "100_correct_keyframe.jpg"],
            "task": "do it", "subtasks": ["1. a"], "failure_detection": "yes", "failure_subtask": "1",
            "failure_type": "gripper",
            "keyframe": [{"avoid_keyframe": path + "50_avoid_keyframe.jpg", "correct_keyframe": path + "100_correct_keyframe.jpg"}],
        }, "test")
        self.assertEqual(record["failure_keyframe"], path + "50_avoid_keyframe.jpg")
        self.assertEqual(record["last_frame"], path + "100_correct_keyframe.jpg")


if __name__ == "__main__":
    unittest.main()
