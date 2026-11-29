#!/usr/bin/env python3
"""Freeze the audited splits (dev, test, test_unseen).

Reads the audit logs with the same replay as audit_tool.py, keeps the accepted
examples, and writes:
  outputs/labels/frozen/<split>.jsonl   accepted examples, one per line
  outputs/labels/frozen/MANIFEST.json   counts, reject reasons, gate G1, SHA-256 of every input

Nothing is edited. Run after every audit is finished, then commit and tag:
  python scripts/freeze_splits.py
  git add annotations/ outputs/labels/ docs/audit_criteria.md
  git commit -m "Freeze audited splits"
  git tag data-freeze-v1
"""
import argparse
import collections
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_tool import load_examples, read_decisions  # noqa: E402

SPLITS = ("dev", "test", "test_unseen")
G1_MIN_TEST = 150
KEEP = ("example_id", "split", "rule", "task", "episode_id", "macro_step_index", "macro_step",
        "end_state", "label", "expected_branch", "failure_type", "image_path")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def git_head():
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
        return out.stdout.strip(), bool(dirty)
    except (OSError, subprocess.CalledProcessError):
        return None, None


def freeze_split(split, args):
    log = args.audit_dir / f"{split}_{args.annotator}.jsonl"
    examples = load_examples(args.candidates, args.macro_dir, split)
    if not log.exists():
        return None, f"{split}: no audit log at {log}"
    decisions = read_decisions(log)
    by_id = {e["example_id"]: e for e in examples}
    unknown = [k for k in decisions if k not in by_id]
    if unknown:
        raise SystemExit(f"{log}: {len(unknown)} decisions refer to examples not in {split} (e.g. {unknown[0]})")

    accepted = [by_id[k] for k, d in decisions.items() if d["decision"] == "accept"]
    accepted.sort(key=lambda e: e["example_id"])
    rejected = [d for d in decisions.values() if d["decision"] == "reject"]

    out = args.out_dir / f"{split}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for e in accepted:
            f.write(json.dumps({k: e.get(k) for k in KEEP}, ensure_ascii=False) + "\n")

    summary = {
        "audit_log": str(log),
        "audit_log_sha256": sha256(log),
        "frozen_file": str(out),
        "frozen_sha256": sha256(out),
        "decided": len(decisions),
        "candidates": len(examples),
        "accepted": len(accepted),
        "rejected": len(rejected),
        "accepted_by_label": dict(collections.Counter(str(e["label"]) for e in accepted)),
        "accepted_by_rule": dict(sorted(collections.Counter(e["rule"] for e in accepted).items())),
        "accepted_by_task": dict(sorted(collections.Counter(e["task"] for e in accepted).items())),
        "reject_reasons": dict(collections.Counter(d["reason"] for d in rejected).most_common()),
        "corrected_records": sum(1 for d in decisions.values() if d.get("corrected")),
    }
    return summary, None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidates", type=Path, default=Path("outputs/labels/candidates.jsonl"))
    parser.add_argument("--macro-dir", type=Path, default=Path("annotations/macro_steps"))
    parser.add_argument("--audit-dir", type=Path, default=Path("annotations/audit"))
    parser.add_argument("--criteria", type=Path, default=Path("docs/audit_criteria.md"))
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/labels/frozen"))
    parser.add_argument("--annotator", default="mf")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "frozen_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "annotator": args.annotator,
        "inputs": {
            "candidates": {"path": str(args.candidates), "sha256": sha256(args.candidates)},
            "audit_criteria": {"path": str(args.criteria), "sha256": sha256(args.criteria)},
            "macro_steps": {p.name: sha256(p) for p in sorted(args.macro_dir.glob("*.yaml"))},
        },
        "splits": {},
        "warnings": [],
    }
    head, dirty = git_head()
    manifest["git_head_before_freeze"] = head
    if dirty:
        manifest["warnings"].append("working tree had uncommitted changes when freezing")

    for split in SPLITS:
        summary, warning = freeze_split(split, args)
        if warning:
            manifest["warnings"].append(warning)
        if summary:
            manifest["splits"][split] = summary

    test = manifest["splits"].get("test")
    n_test = test["accepted"] if test else 0
    manifest["gate_G1"] = {"rule": f"test accepted >= {G1_MIN_TEST}", "test_accepted": n_test,
                           "passed": n_test >= G1_MIN_TEST}
    unseen = manifest["splits"].get("test_unseen")
    if unseen and unseen["decided"] < unseen["candidates"]:
        manifest["warnings"].append(
            f"test_unseen: {unseen['decided']}/{unseen['candidates']} decided (should be all)")

    path = args.out_dir / "MANIFEST.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"Wrote {path}")
    for split, s in manifest["splits"].items():
        print(f"  {split:12s} accepted {s['accepted']:4d} / decided {s['decided']:4d}"
              f"  labels {s['accepted_by_label']}  rules {s['accepted_by_rule']}")
    g1 = manifest["gate_G1"]
    print(f"  G1: {g1['test_accepted']} clean test examples -> {'PASS' if g1['passed'] else 'FAIL'}")
    for w in manifest["warnings"]:
        print(f"  WARNING: {w}")
    print("\nNext:\n  git add annotations/ outputs/labels/ docs/audit_criteria.md scripts/freeze_splits.py\n"
          '  git commit -m "Freeze audited splits"\n  git tag data-freeze-v1')


if __name__ == "__main__":
    main()
