"""Human eye check of annotations/macro_steps/*.yaml, one task at a time.

For each task: opens the 3x3 sheet, prints the subtasks, the change draft -> approved,
the macro-steps and the checklist, then asks for a decision.
  o = OK as is      e = edit in $EDITOR (re-validated after saving)
  f = open the full frames of the source episode
  s = skip for now  q = quit (progress is kept)
Decisions go to annotations/macro_steps_human_check.jsonl. Rerun to continue.
"""
import argparse
import datetime
import difflib
import json
import os
import subprocess
from pathlib import Path

import yaml

from make_candidates import validate_macro_steps

CHECKLIST = """Checklist for each macro-step:
  1. Its end state can be judged from ONE head-camera image.
  2. It is not just approach/align/grasp (those join the next step).
     But if the first step leaves a VISIBLE object change (lid lifted, drawer open), keep it separate.
  3. target / destination match what the sheet shows.
  4. expected_end_state is one short sentence about objects, answerable yes/no."""


def show(path):
    subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def read_log(path):
    done = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            done[record["task"]] = record
    return done


def print_task(task, approved_path, draft_path):
    data = yaml.safe_load(approved_path.read_text(encoding="utf-8"))
    print("\n" + "=" * 80)
    print(f"TASK: {task}")
    print(f"Instruction: {data['instruction']}\n")
    print("Subtasks (from the dataset):")
    for subtask in data["subtasks"]:
        print(f"   {subtask}")
    if draft_path.exists():
        draft = yaml.safe_load(draft_path.read_text(encoding="utf-8"))["macro_steps"]
        before = yaml.safe_dump(draft, sort_keys=False, allow_unicode=True).splitlines()
        after = yaml.safe_dump(data["macro_steps"], sort_keys=False, allow_unicode=True).splitlines()
        diff = list(difflib.unified_diff(before, after, "Gemma draft", "current (after Claude)", lineterm=""))
        print("\nChange Gemma draft -> current:")
        print("\n".join(diff) if diff else "   (none: Claude left it as Gemma wrote it)")
    print("\nCurrent macro-steps:")
    for index, macro in enumerate(data["macro_steps"]):
        print(f"  [{index}] {macro['step']}   subtasks {macro['subtasks']}")
        print(f"      target: {macro.get('target')} | destination: {macro.get('destination')}")
        print(f"      end state: {macro.get('expected_end_state')}")
    print("\n" + CHECKLIST)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--annotator", default="mf")
    args = parser.parse_args()

    approved_dir = Path("annotations/macro_steps")
    draft_dir = Path("annotations/macro_steps_draft")
    raw_dir = Path("annotations/scene_analysis_raw")
    sheet_dir = Path("outputs/scene_analysis/sheets")
    log_path = Path("annotations/macro_steps_human_check.jsonl")
    editor = os.environ.get("EDITOR", "nano")

    done = read_log(log_path)
    tasks = [p.stem for p in sorted(approved_dir.glob("*.yaml"))]
    todo = [t for t in tasks if t not in done]
    print(f"{len(tasks) - len(todo)}/{len(tasks)} already checked.")

    for position, task in enumerate(todo, 1):
        approved_path = approved_dir / f"{task}.yaml"
        show(sheet_dir / f"{task}.jpg")
        data = print_task(task, approved_path, draft_dir / f"{task}.yaml")
        edited = False
        while True:
            answer = input(f"\n[{position}/{len(todo)}] o=OK  e=edit  f=full frames  s=skip  q=quit > ").strip().lower()
            if answer == "q":
                return
            if answer == "s":
                break
            if answer == "f":
                raw = json.loads((raw_dir / f"{task}.json").read_text(encoding="utf-8"))
                episode_task, episode = raw["source_episode"].split("/")
                show(args.root / "annotated_data" / episode_task / "frames" / episode)
                continue
            if answer == "e":
                subprocess.call([editor, str(approved_path)])
                data = yaml.safe_load(approved_path.read_text(encoding="utf-8"))
                errors = validate_macro_steps(data["macro_steps"], len(data["subtasks"]))
                if errors:
                    print("INVALID, fix it: " + "; ".join(errors))
                    continue
                edited = True
                data = print_task(task, approved_path, draft_dir / f"{task}.yaml")
                continue
            if answer == "o":
                note = input("Note (optional, Enter to skip): ").strip()
                record = {
                    "task": task,
                    "decision": "edited" if edited else "ok",
                    "n_macro_steps": len(data["macro_steps"]),
                    "note": note,
                    "annotator": args.annotator,
                    "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                }
                with open(log_path, "a", encoding="utf-8") as file:
                    file.write(json.dumps(record, ensure_ascii=False) + "\n")
                break

    done = read_log(log_path)
    print(f"\n{len(done)}/{len(tasks)} checked. Edited: {sum(r['decision'] == 'edited' for r in done.values())}.")
    if len(done) == len(tasks):
        print("All checked. If anything was edited, run: python scripts/make_candidates.py")


if __name__ == "__main__":
    main()
