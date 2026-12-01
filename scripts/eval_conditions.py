#!/usr/bin/env python3
"""Score one set of visual conditions on a frozen split with the visual checker.

Each example gets the condition of its (task, macro-step). Decision rule:
  yes -> ContinueTask      no -> RequestRecovery      unclear -> abstain
Label 1 = failure (RequestRecovery) is the positive class.

Two abstention policies (report §7.5), both reported:
  strict    abstain counts as an error      <- used for gate G2
  coverage  metrics on answered examples only, plus coverage

Teacher end states as conditions (smoke test, not G2):
  python scripts/eval_conditions.py --conditions teacher --name teacher_dev
Hand-written D conditions (gate G2: strict balanced accuracy >= 0.65 on dev):
  python scripts/eval_conditions.py --conditions annotations/conditions_D.yaml --name D_dev
Quick check on a few examples:
  python scripts/eval_conditions.py --conditions teacher --name smoke --limit 10
"""
import argparse
import collections
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from visual_check import MODEL_ID, VisualCheck  # noqa: E402

G2_MIN = 0.65
TO_PRED = {"yes": 0, "no": 1, "unclear": None}


def load_conditions(spec, examples):
    if spec == "teacher":
        return {(e["task"], e["macro_step_index"]): e["end_state"] for e in examples}
    data = yaml.safe_load(Path(spec).read_text(encoding="utf-8"))
    table = {}
    for row in data["conditions"]:
        text = (row.get("condition") or "").strip()
        if not text:
            raise SystemExit(f"{spec}: empty condition for {row['task']} step {row['macro_step_index']}")
        table[(row["task"], row["macro_step_index"])] = text
    missing = {(e["task"], e["macro_step_index"]) for e in examples} - table.keys()
    if missing:
        raise SystemExit(f"{spec}: no condition for {len(missing)} step(s), e.g. {sorted(missing)[0]}")
    return table


def metrics(rows):
    """rows: list of (label, pred) with pred None for abstain."""
    out = {"n": len(rows)}
    if not rows:
        return out
    by = {0: [p for y, p in rows if y == 0], 1: [p for y, p in rows if y == 1]}
    answered = [(y, p) for y, p in rows if p is not None]
    out["coverage"] = round(len(answered) / len(rows), 4)
    out["abstain"] = len(rows) - len(answered)
    # strict: abstain = wrong
    rec = {c: (sum(p == c for p in by[c]) / len(by[c]) if by[c] else None) for c in (0, 1)}
    out["strict_recall_failure"] = None if rec[1] is None else round(rec[1], 4)
    out["strict_recall_success"] = None if rec[0] is None else round(rec[0], 4)
    present = [r for r in rec.values() if r is not None]
    out["strict_balanced_accuracy"] = round(sum(present) / len(present), 4) if present else None
    out["strict_accuracy"] = round(sum(y == p for y, p in rows) / len(rows), 4)
    # coverage: answered only
    ans = {c: [p for y, p in answered if y == c] for c in (0, 1)}
    rec_a = {c: (sum(p == c for p in ans[c]) / len(ans[c]) if ans[c] else None) for c in (0, 1)}
    present = [r for r in rec_a.values() if r is not None]
    out["coverage_balanced_accuracy"] = round(sum(present) / len(present), 4) if present else None
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--conditions", required=True, help="'teacher' or a conditions YAML")
    parser.add_argument("--name", required=True, help="run name, used for the output folder")
    parser.add_argument("--split", default="dev", choices=["dev", "test", "test_unseen"])
    parser.add_argument("--allow-test", action="store_true", help="required for test splits (only after G4 freeze)")
    parser.add_argument("--frozen-dir", type=Path, default=Path("outputs/labels/frozen"))
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/eval"))
    parser.add_argument("--cache", type=Path, default=Path("outputs/eval/visual_check_cache.jsonl"))
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--max-pixels", type=int, default=640 * 480)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--mock", action="store_true", help="random answers, no GPU (pipeline test)")
    args = parser.parse_args()

    if args.split != "dev" and not args.allow_test:
        raise SystemExit("Refusing to run on a test split without --allow-test (protocol: test only after G4).")

    examples = [json.loads(l) for l in (args.frozen_dir / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.limit:
        examples = examples[: args.limit]
    conditions = load_conditions(args.conditions, examples)

    vc = VisualCheck(args.model, args.max_pixels, cache_path=args.cache, mock=args.mock)
    run_dir = args.out_dir / args.name
    run_dir.mkdir(parents=True, exist_ok=True)

    rows, records = [], []
    with open(run_dir / "predictions.jsonl", "w", encoding="utf-8") as f:
        for i, e in enumerate(examples, 1):
            image = args.root / e["image_path"]
            cond = conditions[(e["task"], e["macro_step_index"])]
            r = vc.check(image, cond)
            pred = TO_PRED[r["answer"]]
            rec = {"example_id": e["example_id"], "rule": e["rule"], "task": e["task"],
                   "macro_step_index": e["macro_step_index"], "label": e["label"], "condition": cond,
                   "answer": r["answer"], "p_yes": round(r["p_yes"], 4), "pred": pred,
                   "correct": pred == e["label"], "latency_s": r["latency_s"], "cached": r["cached"]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            records.append(rec)
            rows.append((e["label"], pred))
            if i % 25 == 0 or i == len(examples):
                print(f"  {i}/{len(examples)}", flush=True)

    overall = metrics(rows)
    by_rule = {k: metrics([(r["label"], r["pred"]) for r in records if r["rule"] == k])
               for k in sorted({r["rule"] for r in records})}
    by_task = {k: metrics([(r["label"], r["pred"]) for r in records if r["task"] == k])
               for k in sorted({r["task"] for r in records})}
    fresh = [r["latency_s"] for r in records if not r["cached"]]
    summary = {
        "name": args.name, "split": args.split, "conditions": args.conditions,
        "model": "mock" if args.mock else args.model, "max_pixels": args.max_pixels,
        "n_conditions": len(set(conditions.values())),
        "answers": dict(collections.Counter(r["answer"] for r in records)),
        "overall": overall, "by_rule": by_rule, "by_task": by_task,
        "mean_latency_s": round(sum(fresh) / len(fresh), 4) if fresh else None,
        "peak_vram_gb": vc.peak_vram_gb(),
    }
    if args.split == "dev" and args.conditions != "teacher" and not args.limit:
        ba = overall.get("strict_balanced_accuracy")
        summary["gate_G2"] = {"rule": f"strict balanced accuracy >= {G2_MIN}", "value": ba,
                              "passed": ba is not None and ba >= G2_MIN}
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    o = overall
    print(f"\n{args.name}: n={o['n']}  strict BA={o.get('strict_balanced_accuracy')}  "
          f"(recall fail {o.get('strict_recall_failure')}, success {o.get('strict_recall_success')})  "
          f"coverage={o.get('coverage')}  answered-only BA={o.get('coverage_balanced_accuracy')}")
    print(f"  answers {summary['answers']}  latency {summary['mean_latency_s']} s  VRAM {summary['peak_vram_gb']} GB")
    for k, m in by_rule.items():
        print(f"  {k}: n={m['n']} strict acc={m.get('strict_accuracy')} coverage={m.get('coverage')}")
    if "gate_G2" in summary:
        g = summary["gate_G2"]
        print(f"  G2: {g['value']} -> {'PASS' if g['passed'] else 'FAIL'}")
    print(f"  wrote {run_dir}/summary.json and predictions.jsonl")


if __name__ == "__main__":
    main()
