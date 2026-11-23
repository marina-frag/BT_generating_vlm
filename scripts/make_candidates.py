#!/usr/bin/env python3
"""Apply label rules R1-R3 to the episodes, using the macro-step YAML of each task.

  R1  failed episode      macro-step that failed     last frame        y=1 RequestRecovery
  R2  successful episode  last macro-step            last frame        y=0 ContinueTask
  R3  failed episode      macro-step before failure  failure keyframe  y=0 ContinueTask

The output holds candidates only: each one still needs the accept/reject eye audit.
Models must receive image_id, never image_path, because frame names reveal keyframes.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path

import yaml

BRANCH = {0: "ContinueTask", 1: "RequestRecovery"}


def short_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def validate_macro_steps(macro_steps, n_subtasks):
    """Every subtask must be in exactly one macro-step, in order. Returns a list of errors."""
    if not macro_steps:
        return ["no macro-steps"]
    errors = []
    flat = []
    for index, macro in enumerate(macro_steps):
        if not str(macro.get("step", "")).strip():
            errors.append(f"macro-step {index} has no text")
        subtasks = macro.get("subtasks")
        if not subtasks or not all(type(value) is int for value in subtasks):
            errors.append(f"macro-step {index} needs a list of subtask numbers")
            continue
        flat.extend(subtasks)
    if flat != list(range(1, n_subtasks + 1)):
        errors.append(f"subtasks are {flat}, expected 1..{n_subtasks} in order")
    return errors


def macro_index(macro_steps, subtask):
    for index, macro in enumerate(macro_steps):
        if subtask in macro["subtasks"]:
            return index
    raise ValueError(f"subtask {subtask} is in no macro-step")


def make_candidate(episode, macro_steps, rule, index, image, label):
    return {
        "example_id": short_hash(f"{rule}|{episode['episode_id']}|{index}"),
        "split": episode["split"],
        "task": episode["task"],
        "episode_id": episode["episode_id"],
        "rule": rule,
        "instruction": episode["instruction"],
        "macro_step_index": index,
        "macro_step": macro_steps[index]["step"],
        "image_id": short_hash(image),
        "image_path": image,
        "label": label,
        "expected_branch": BRANCH[label],
        "failure_type": episode["failure_type"],
    }


def candidates_for_episode(episode, macro_steps):
    """Returns (candidates, reason why R3 could not apply or None)."""
    if episode["status"] == "successful":
        last = len(macro_steps) - 1
        return [make_candidate(episode, macro_steps, "R2", last, episode["last_frame"], 0)], None

    failed = macro_index(macro_steps, episode["failure_subtask"])
    candidates = [make_candidate(episode, macro_steps, "R1", failed, episode["last_frame"], 1)]
    if failed == 0:
        return candidates, "R3 skipped: failure is in the first macro-step"
    candidates.append(make_candidate(episode, macro_steps, "R3", failed - 1, episode["failure_keyframe"], 0))
    return candidates, None


def load_macro_steps(macro_dir):
    tasks = {}
    for path in sorted(macro_dir.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        tasks[data.get("task", path.stem)] = data.get("macro_steps") or []
    return tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--episodes", type=Path, default=Path("outputs/labels/episodes.jsonl"))
    parser.add_argument("--macro-dir", type=Path, default=Path("annotations/macro_steps"))
    parser.add_argument("--out", type=Path, default=Path("outputs/labels/candidates.jsonl"))
    args = parser.parse_args()

    episodes = [json.loads(line) for line in args.episodes.read_text(encoding="utf-8").splitlines()]
    episodes = [episode for episode in episodes if episode["split"] != "excluded"]
    tasks = load_macro_steps(args.macro_dir) if args.macro_dir.is_dir() else {}

    # Three episodes of one task have an empty subtask list; the other episodes set the count.
    n_subtasks = {}
    for episode in episodes:
        n_subtasks[episode["task"]] = max(n_subtasks.get(episode["task"], 0), len(episode["subtasks"]))

    invalid = {}
    for task, macro_steps in tasks.items():
        if task in n_subtasks:
            errors = validate_macro_steps(macro_steps, n_subtasks[task])
            if errors:
                invalid[task] = errors

    candidates, skipped = [], collections.Counter()
    missing = set()
    for episode in episodes:
        task = episode["task"]
        if task not in tasks:
            missing.add(task)
            continue
        if task in invalid:
            skipped["task has invalid macro-steps"] += 1
            continue
        if episode["subtasks"] and len(episode["subtasks"]) != n_subtasks[task]:
            skipped["episode has a different subtask count"] += 1
            continue
        made, reason = candidates_for_episode(episode, tasks[task])
        candidates.extend(made)
        if reason:
            skipped[reason] += 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as file:
        for candidate in candidates:
            file.write(json.dumps(candidate, ensure_ascii=False) + "\n")

    print(f"{len(candidates)} candidates -> {args.out}")
    counts = collections.Counter((c["split"], c["rule"], c["label"]) for c in candidates)
    for (split, rule, label), count in sorted(counts.items()):
        print(f"  {split:12s} {rule} y={label} {count}")
    for reason, count in skipped.most_common():
        print(f"  skipped: {reason}: {count}")
    if missing:
        print(f"  tasks without macro-step YAML: {len(missing)} of {len(n_subtasks)}")
    for task, errors in sorted(invalid.items()):
        print(f"  INVALID {task}: {'; '.join(errors)}")
    if invalid:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
