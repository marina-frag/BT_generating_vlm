import sys
import unittest
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from scene_analysis import build_prompt, check_macro_steps, choose_episode, clean_macro_steps, k_center, parse_response

GOOD = {"step": "put cup on shelf", "subtasks": [1, 2], "target": "cup", "destination": "shelf", "expected_end_state": "the cup is on the shelf"}


def episode(name, split, status, subtasks=("1. a",)):
    return {"episode_id": name, "split": split, "status": status, "subtasks": list(subtasks), "instruction": "do it"}


class ChooseEpisode(unittest.TestCase):
    def test_prefers_dev_then_success(self):
        episodes = [episode("t", "test", "successful"), episode("f", "dev_pool", "failed"), episode("s", "dev_pool", "successful")]
        self.assertEqual(choose_episode(episodes)["episode_id"], "s")

    def test_dev_failure_beats_test_success(self):
        episodes = [episode("t", "test", "successful"), episode("f", "dev_pool", "failed")]
        self.assertEqual(choose_episode(episodes)["episode_id"], "f")

    def test_never_uses_excluded_or_empty_subtasks(self):
        episodes = [episode("x", "excluded", "successful"), episode("e", "dev_pool", "successful", ()), episode("u", "test_unseen", "failed")]
        self.assertEqual(choose_episode(episodes)["episode_id"], "u")


class KCenter(unittest.TestCase):
    def test_picks_distinct_points_in_order(self):
        points = torch.tensor([[0.0], [0.1], [10.0], [10.1], [5.0]])
        self.assertEqual(k_center(points, 3), [0, 3, 4])

    def test_fewer_frames_than_k(self):
        self.assertEqual(k_center(torch.eye(4), 9), [0, 1, 2, 3])


class Parsing(unittest.TestCase):
    def test_accepts_fenced_json(self):
        macro_steps, errors = parse_response('```json\n{"macro_steps": [{"step": "x", "subtasks": [1]}]}\n```')
        self.assertEqual((len(macro_steps), errors), (1, []))

    def test_rejects_bad_answers(self):
        for text in ("no json", "{broken}", '{"steps": []}', '{"macro_steps": [1]}'):
            self.assertIsNone(parse_response(text)[0], text)

    def test_check_requires_end_state_and_full_cover(self):
        self.assertEqual(check_macro_steps([GOOD], 2), [])
        self.assertTrue(check_macro_steps([GOOD], 3))
        self.assertTrue(check_macro_steps([{**GOOD, "expected_end_state": ""}], 2))

    def test_clean_drops_extra_fields(self):
        self.assertNotIn("note", clean_macro_steps([{**GOOD, "note": "x"}])[0])


class Prompt(unittest.TestCase):
    def test_prompt_has_no_outcome_information(self):
        data = episode("e", "dev_pool", "failed", ("1. grasp", "2. place"))
        data["failure_subtask"] = 2
        data["failure_type"] = "gripper"
        prompt = build_prompt(data)
        self.assertIn("1. grasp", prompt)
        self.assertNotIn("gripper", prompt)
        self.assertNotIn("failure", prompt.lower())


if __name__ == "__main__":
    unittest.main()
