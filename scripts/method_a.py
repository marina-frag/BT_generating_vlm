#!/usr/bin/env python3
"""Method A end-to-end on dev: candidate #1 of every unit -> visual checker -> bt_replay -> metrics.
Also measures gate G3 (>= 90% valid slots on dev, report revision of 30/10).

Pipeline per dev example (image, task, macro-step, label):
  1. take candidate #1 of its (task, macro-step) from generate_slots.py
  2. invalid tree  -> the example counts as an error (never repaired, report §7.3)
  3. valid tree    -> ask the visual checker every condition of the tree on the image
                      (cached in outputs/eval/visual_check_cache.jsonl, same cache as eval_conditions.py)
  4. bt_replay ticks the tree with those answers -> ContinueTask / RequestRecovery (+ abstain flag)
  5. compare with the label (1 = failure = RequestRecovery is the positive class)

Two abstention policies, both reported (report §7.5):
  strict        abstain or invalid tree = error        <- headline number
  conservative  abstain -> RequestRecovery; invalid tree still an error

    python scripts/method_a.py --candidates outputs/generation/A_dev_s1/candidates.jsonl --name A_dev_s1
    python scripts/method_a.py --candidates outputs/generation/mock_gen/candidates.jsonl --name mock_A --mock --engine python
"""
import argparse
import collections
import json
from pathlib import Path

from bt_slots import conditions_in, decide
from eval_conditions import metrics
from replay import BTReplay
from visual_check import MODEL_ID, VisualCheck

G3_MIN = 0.90
TO_LABEL = {"ContinueTask": 0, "RequestRecovery": 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--candidate", type=int, default=1, help="which candidate is method A (default #1)")
    parser.add_argument("--frozen-dir", type=Path, default=Path("outputs/labels/frozen"))
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/eval"))
    parser.add_argument("--cache", type=Path, default=Path("outputs/eval/visual_check_cache.jsonl"))
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--max-pixels", type=int, default=640 * 480)
    parser.add_argument("--engine", default="btcpp", choices=["btcpp", "python"])
    parser.add_argument("--mock", action="store_true", help="random visual answers, no GPU (pipeline test)")
    args = parser.parse_args()

    cands = [json.loads(l) for l in args.candidates.read_text(encoding="utf-8").splitlines()]
    examples = [json.loads(l) for l in (args.frozen_dir / "dev.jsonl").read_text(encoding="utf-8").splitlines()]
    tree_of = {(c["task"], c["macro_step_index"]): c for c in cands if c["candidate"] == args.candidate}
    missing = {(e["task"], e["macro_step_index"]) for e in examples} - tree_of.keys()
    if missing:
        raise SystemExit(f"{len(missing)} dev unit(s) have no candidate #{args.candidate}, e.g. {sorted(missing)[0]}")

    # G3 is measured on units (one tree per unit), not on images.
    n_units = len(tree_of)
    n_valid_units = sum(c["valid"] for c in tree_of.values())
    all_valid = sum(c["valid"] for c in cands)

    vc = VisualCheck(args.model, args.max_pixels, cache_path=args.cache, mock=args.mock)
    replay = BTReplay(engine=args.engine)

    # Group the examples per unit so bt_replay loads each tree once.
    per_unit = collections.defaultdict(list)
    for e in examples:
        per_unit[(e["task"], e["macro_step_index"])].append(e)

    records, disagreements = [], 0
    for key, unit_examples in sorted(per_unit.items()):
        cand = tree_of[key]
        if not cand["valid"]:
            for e in unit_examples:
                records.append({"example_id": e["example_id"], "rule": e["rule"], "task": e["task"],
                                "macro_step_index": e["macro_step_index"], "label": e["label"],
                                "valid_tree": False, "answers": None, "decision": None, "abstain": False,
                                "pred_strict": None, "pred_conservative": None})
            continue
        conds = conditions_in(cand["xml"])
        cases = {}
        for e in unit_examples:
            image = args.root / e["image_path"]
            cases[e["example_id"]] = {c: vc.check(image, c)["answer"] for c in conds}
        out = replay.run(cand["xml"], cases)
        for e in unit_examples:
            r = out[e["example_id"]]
            ref = decide(cand["xml"], cases[e["example_id"]])
            if ref["decision"] != r["decision"] or ref["abstain"] != r["abstain"]:
                disagreements += 1
            decision = r["decision"]
            strict = None if r["abstain"] or decision is None else TO_LABEL[decision]
            conservative = 1 if r["abstain"] else (None if decision is None else TO_LABEL[decision])
            records.append({"example_id": e["example_id"], "rule": e["rule"], "task": e["task"],
                            "macro_step_index": e["macro_step_index"], "label": e["label"],
                            "valid_tree": True, "answers": cases[e["example_id"]], "decision": decision,
                            "abstain": r["abstain"], "pred_strict": strict, "pred_conservative": conservative})

    run_dir = args.out_dir / args.name
    run_dir.mkdir(parents=True, exist_ok=True)
    with open(run_dir / "predictions.jsonl", "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def m(pred_key, subset=None):
        rows = [(r["label"], r[pred_key]) for r in (subset or records)]
        return metrics(rows)

    summary = {
        "name": args.name, "method": "A", "candidate": args.candidate, "split": "dev",
        "candidates_file": str(args.candidates), "engine": args.engine,
        "visual_model": "mock" if args.mock else args.model,
        "units": n_units, "valid_units": n_valid_units,
        "valid_all_candidates": f"{all_valid}/{len(cands)}",
        "gate_G3": {"rule": f"valid slots on dev units >= {G3_MIN}",
                    "value": round(n_valid_units / n_units, 4), "passed": n_valid_units / n_units >= G3_MIN},
        "examples": len(records),
        "examples_with_invalid_tree": sum(not r["valid_tree"] for r in records),
        "abstained": sum(r["abstain"] for r in records),
        "overall_strict": m("pred_strict"),
        "overall_conservative": m("pred_conservative"),
        "by_rule_strict": {k: m("pred_strict", [r for r in records if r["rule"] == k])
                           for k in sorted({r["rule"] for r in records})},
        "engine_disagreements_vs_python_reference": disagreements,
        "peak_vram_gb": vc.peak_vram_gb(),
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    g = summary["gate_G3"]
    s = summary["overall_strict"]
    print(f"\n{args.name}: G3 valid units {n_valid_units}/{n_units} = {g['value']} -> {'PASS' if g['passed'] else 'FAIL'}")
    print(f"  method A on dev: strict BA={s.get('strict_balanced_accuracy')} "
          f"(recall fail {s.get('strict_recall_failure')}, success {s.get('strict_recall_success')}), "
          f"conservative BA={summary['overall_conservative'].get('strict_balanced_accuracy')}")
    print(f"  invalid-tree examples {summary['examples_with_invalid_tree']}, abstained {summary['abstained']}, "
          f"BT.CPP vs python disagreements {disagreements}")
    print(f"  wrote {run_dir}/summary.json and predictions.jsonl")


if __name__ == "__main__":
    main()
