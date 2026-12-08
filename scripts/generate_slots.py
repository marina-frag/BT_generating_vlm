#!/usr/bin/env python3
"""Generator: (instruction, macro-step) -> JSON slots, with the same local Qwen2.5-VL-3B (report §7.1).

One unit = one (task, macro-step) of the split. For every unit we sample N candidates with
temperature 0.7 and a fixed seed, so a run can be repeated exactly. Candidate #1 is method A;
the same candidates are later reused by B (starts from #1) and C (best of #1..#N), so the
comparison stays paired (report §8.1).

What the generator sees: the task instruction, the macro-step text, the node/slot definitions
and one example from a task that is NOT in ViFailback. It does NOT see the teacher's
expected_end_state, any image, or any label (report §6.3: A-C must not get the condition).

Output: outputs/generation/<name>/candidates.jsonl, one line per (unit, candidate), with the raw
text, the parsed slots, the parser errors, the compiled XML and whether BT.CPP loads it.

    python scripts/generate_slots.py --name A_dev_s1 --seed 1 --n 3
    python scripts/generate_slots.py --name smoke_gen --limit 3 --n 1          # quick look
    python scripts/generate_slots.py --name mock_gen --mock --engine python    # no GPU, pipeline test
"""
import argparse
import json
import random
import time
from pathlib import Path

from bt_slots import process
from replay import BTReplay
from visual_check import MODEL_ID

SYSTEM = "You write the decision check of a robot behavior tree. Reply with one JSON object only."

PROMPT = """A robot has just finished one step of a task.
Task instruction: {instruction}
Step that has just finished: {step}

Now the robot looks at ONE image from its head camera and must decide:
- ContinueTask if the step succeeded,
- RequestRecovery if the step failed.

The decision is made by a behavior tree. Each check in the tree asks a vision model whether one
statement is true in the image, and the vision model answers yes or no. You choose the checks.

Reply with one JSON object with exactly these fields:
- "analysis": one sentence naming the target object, the destination (if any) and what the image shows if the step succeeded.
- "composition": "all" if every check must pass to continue, or "any" if one passing check is enough.
- "checks": a list of 1 to 3 objects, each with
    "condition": one statement about what is visible in the image,
    "true_means": "success" if the statement being true means the step succeeded, or "failure" if it means the step failed.

Example for a different task:
Task instruction: Put the apple in the basket.
Step that has just finished: Place the apple into the basket
{{"analysis": "target: apple; destination: basket; success: the apple is inside the basket", "composition": "all", "checks": [{{"condition": "the apple is inside the basket", "true_means": "success"}}]}}

Now write the JSON object for the step above."""

GEN = {"do_sample": True, "temperature": 0.7, "top_p": 1.0, "top_k": 0,
       "repetition_penalty": 1.0, "max_new_tokens": 256}


def load_units(frozen_dir, split, episodes_path):
    """Distinct (task, macro_step_index) of the split, with the macro-step text and the instruction."""
    examples = [json.loads(l) for l in (frozen_dir / f"{split}.jsonl").read_text(encoding="utf-8").splitlines()]
    instruction = {}
    with open(episodes_path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            instruction.setdefault(r["task"], r["instruction"])
    units = {}
    for e in examples:
        key = (e["task"], e["macro_step_index"])
        units.setdefault(key, {"task": e["task"], "macro_step_index": e["macro_step_index"],
                               "macro_step": e["macro_step"], "instruction": instruction[e["task"]]})
    return [units[k] for k in sorted(units)]


class Generator:
    def __init__(self, model_id=MODEL_ID, mock=False):
        self.mock, self.model_id = mock, model_id
        if mock:
            return
        # Same loading as the visual checker (NF4 4-bit), so the three roles share one model setup.
        import torch
        from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration
        self.torch = torch
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                   bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True)
        self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            model_id, quantization_config=quant, device_map="auto", torch_dtype=torch.float16)
        self.model.eval()
        self.processor = AutoProcessor.from_pretrained(model_id)

    def generate(self, unit, seed):
        prompt = PROMPT.format(instruction=unit["instruction"], step=unit["macro_step"])
        if self.mock:
            rng = random.Random(seed)
            if rng.random() < 0.1:
                return "I think the step is fine.", {"input_tokens": 0, "output_tokens": 0}
            cond = f"the {unit['macro_step'].split()[-1].lower()} is in place"
            slots = {"analysis": "mock", "composition": rng.choice(["all", "any"]),
                     "checks": [{"condition": cond, "true_means": rng.choice(["success", "failure"])}]}
            return json.dumps(slots), {"input_tokens": 0, "output_tokens": 0}
        from transformers import set_seed
        set_seed(seed)
        messages = [{"role": "system", "content": SYSTEM},
                    {"role": "user", "content": [{"type": "text", "text": prompt}]}]
        text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.processor(text=[text], return_tensors="pt").to(self.model.device)
        with self.torch.no_grad():
            out = self.model.generate(**inputs, **GEN)
        new = out[0, inputs["input_ids"].shape[1]:]
        raw = self.processor.tokenizer.decode(new, skip_special_tokens=True)
        return raw, {"input_tokens": int(inputs["input_ids"].shape[1]), "output_tokens": int(new.shape[0])}


def candidate_seed(seed, unit_index, k):
    """Fixed, distinct seed per (run seed, unit, candidate)."""
    return seed * 1_000_003 + unit_index * 101 + k


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True)
    parser.add_argument("--split", default="dev", choices=["dev", "test", "test_unseen"])
    parser.add_argument("--allow-test", action="store_true", help="required for test splits (only after G4 freeze)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--n", type=int, default=3, help="candidates per unit (#1 = method A)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--frozen-dir", type=Path, default=Path("outputs/labels/frozen"))
    parser.add_argument("--episodes", type=Path, default=Path("outputs/labels/episodes.jsonl"))
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/generation"))
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--engine", default="btcpp", choices=["btcpp", "python"])
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    if args.split != "dev" and not args.allow_test:
        raise SystemExit("Refusing to run on a test split without --allow-test (protocol: test only after G4).")

    units = load_units(args.frozen_dir, args.split, args.episodes)
    if args.limit:
        units = units[: args.limit]
    gen = Generator(args.model, mock=args.mock)
    replay = BTReplay(engine=args.engine)
    run_dir = args.out_dir / args.name
    run_dir.mkdir(parents=True, exist_ok=True)

    n_valid = n_total = 0
    with open(run_dir / "candidates.jsonl", "w", encoding="utf-8") as f:
        for ui, unit in enumerate(units):
            for k in range(1, args.n + 1):
                seed = candidate_seed(args.seed, ui, k)
                start = time.perf_counter()
                raw, tokens = gen.generate(unit, seed)
                latency = round(time.perf_counter() - start, 3)
                parsed = process(raw)
                loads, load_error = (False, "")
                if parsed["valid_slots"]:
                    loads, load_error = replay.check(parsed["xml"])
                valid = parsed["valid_slots"] and loads
                errors = parsed["errors"] + ([f"BT.CPP: {load_error}"] if parsed["valid_slots"] and not loads else [])
                rec = {**unit, "candidate": k, "seed": seed, "raw": raw, "slots": parsed["slots"],
                       "errors": errors, "xml": parsed["xml"], "valid": valid,
                       "latency_s": latency, **tokens}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n_total += 1
                n_valid += valid
            print(f"  {ui + 1}/{len(units)} units, valid so far {n_valid}/{n_total}", flush=True)

    meta = {"name": args.name, "split": args.split, "seed": args.seed, "n": args.n, "units": len(units),
            "model": "mock" if args.mock else args.model, "generation": GEN, "engine": args.engine,
            "system": SYSTEM, "prompt": PROMPT, "valid": n_valid, "total": n_total}
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nwrote {run_dir}/candidates.jsonl  valid {n_valid}/{n_total}")


if __name__ == "__main__":
    main()
