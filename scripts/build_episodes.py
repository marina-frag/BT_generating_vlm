#!/usr/bin/env python3
"""Build one clean record per ViFailback episode and assign its split.

Splits:
  dev_pool     train JSON episodes
  test         benchmark episodes of tasks that also appear in train
  test_unseen  benchmark episodes of benchmark-only tasks
  excluded     episodes in both JSON files (never used)
"""
import argparse
import collections
import json
from pathlib import Path


def episode_id(image_path):
    """annotated_data/<task>/frames/<episode>/<frame>.jpg -> <task>/<episode>"""
    parts = image_path.split("/")
    return f"{parts[1]}/{parts[3]}"


def assign_split(episode, benchmark, train, train_tasks):
    in_benchmark, in_train = episode in benchmark, episode in train
    if in_benchmark and in_train:
        return "excluded"
    if in_train:
        return "dev_pool"
    if in_benchmark:
        return "test" if episode.split("/")[0] in train_tasks else "test_unseen"
    raise ValueError(f"{episode} is in neither VQA file")


def make_record(annotation, split):
    failed = annotation["failure_detection"] == "yes"
    record = {
        "episode_id": episode_id(annotation["images"][0]),
        "task": episode_id(annotation["images"][0]).split("/")[0],
        "instruction": annotation["task"],
        "status": "failed" if failed else "successful",
        "split": split,
        "subtasks": annotation["subtasks"],
        "frames": annotation["images"],
        "last_frame": annotation["images"][-1],
        "failure_subtask": None,
        "failure_type": None,
        "failure_keyframe": None,
    }
    if failed:
        record["failure_subtask"] = int(annotation["failure_subtask"])
        record["failure_type"] = annotation["failure_type"]
        # The VQA "failure just began" answer matches avoid_keyframe in every episode.
        record["failure_keyframe"] = annotation["keyframe"][0]["avoid_keyframe"]
    return record


def vqa_episodes(path):
    with open(path, encoding="utf-8") as file:
        return {episode_id(image) for row in json.load(file) for image in row["images"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--vqa-dir", type=Path, default=None, help="default: <root>/VQA")
    parser.add_argument("--out", type=Path, default=Path("outputs/labels/episodes.jsonl"))
    args = parser.parse_args()

    vqa_dir = args.vqa_dir or args.root / "VQA"
    benchmark = vqa_episodes(vqa_dir / "ViFailback_VQA_benchmark.json")
    train = vqa_episodes(vqa_dir / "ViFailback_VQA_train.json")
    train_tasks = {episode.split("/")[0] for episode in train}

    files = sorted((args.root / "annotated_data").glob("*/*_annotations.json"))
    if not files:
        raise SystemExit(f"No annotation files under {args.root / 'annotated_data'}")

    records = []
    for file in files:
        for annotation in json.loads(file.read_text(encoding="utf-8")):
            episode = episode_id(annotation["images"][0])
            records.append(make_record(annotation, assign_split(episode, benchmark, train, train_tasks)))

    found = {record["episode_id"] for record in records}
    if len(found) != len(records):
        raise SystemExit("Duplicate episode ids in the annotations")
    missing = (benchmark | train) - found
    if missing:
        raise SystemExit(f"{len(missing)} VQA episodes have no annotation (is the download finished?)")

    records.sort(key=lambda record: record["episode_id"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    counts = collections.Counter((record["split"], record["status"]) for record in records)
    print(f"{len(records)} episodes -> {args.out}")
    for (split, status), count in sorted(counts.items()):
        print(f"  {split:12s} {status:10s} {count}")


if __name__ == "__main__":
    main()
