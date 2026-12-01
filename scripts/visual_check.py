#!/usr/bin/env python3
"""visual checker: (image, condition) -> yes / no / unclear and p_yes.

Report §7.2: the visual checker produces no free text. One forward pass, then we read the
next-token logits for the answer words and take a softmax over them. The answer is
always valid and deterministic.

Single check:
  python scripts/visual_check.py --image path.jpg --condition "the vial is inside a slot of the rack"
Mock mode (no GPU, random answers) for testing the pipeline:
  python scripts/visual_check.py --mock --image path.jpg --condition "..."
"""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path

MODEL_ID = "Qwen/Qwen2.5-VL-3B-Instruct"
ANSWERS = ("yes", "no", "unclear")
SYSTEM = "You check one visual condition in a robot camera image. Answer with exactly one word."
PROMPT = (
    "Is the following statement true in this image?\n"
    "Statement: {condition}\n"
    "Answer yes if it is clearly true, no if it is clearly false, "
    "or unclear if the image does not show enough to decide."
)


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cache_key(condition, image_hash, model_id, max_pixels):
    raw = json.dumps([condition.strip(), image_hash, model_id, max_pixels, PROMPT, SYSTEM, "size-v2"])
    return hashlib.sha256(raw.encode()).hexdigest()


class VisualCheck:
    def __init__(self, model_id=MODEL_ID, max_pixels=640 * 480, cache_path=None, mock=False, seed=0):
        self.model_id, self.max_pixels, self.mock = model_id, max_pixels, mock
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache = {}
        if self.cache_path and self.cache_path.exists():
            for line in self.cache_path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                self.cache[record["key"]] = record
        self.rng = random.Random(seed)
        if not mock:
            self._load()

    def _load(self):
        import torch
        from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

        self.torch = torch
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                   bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True)
        self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            self.model_id, quantization_config=quant, device_map="auto", torch_dtype=torch.float16)
        self.model.eval()
        # transformers >= 5.23: image size limits go in `size` (pixel counts), not max_pixels.
        self.processor = AutoProcessor.from_pretrained(
            self.model_id, size={"shortest_edge": 56 * 56, "longest_edge": self.max_pixels})
        tok = self.processor.tokenizer
        # First token of each answer, lower and capitalised. The first tokens must differ.
        self.answer_ids = {}
        for word in ANSWERS:
            ids = set()
            for variant in (word, word.capitalize()):
                ids.add(tok.encode(variant, add_special_tokens=False)[0])
            self.answer_ids[word] = sorted(ids)
        flat = [i for ids in self.answer_ids.values() for i in ids]
        if len(flat) != len(set(flat)):
            raise SystemExit(f"Answer words share a first token: {self.answer_ids}")

    def _infer(self, image_path, condition):
        from PIL import Image

        torch = self.torch
        image = Image.open(image_path).convert("RGB")
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": [
                {"type": "image"},
                {"type": "text", "text": PROMPT.format(condition=condition.strip())},
            ]},
        ]
        text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self.processor(text=[text], images=[image], return_tensors="pt").to(self.model.device)
        with torch.no_grad():
            logits = self.model(**inputs).logits[0, -1].float()
        scores = torch.stack([torch.logsumexp(logits[ids], dim=0) for ids in self.answer_ids.values()])
        probs = torch.softmax(scores, dim=0).tolist()
        return dict(zip(ANSWERS, probs))

    def check(self, image_path, condition):
        image_hash = file_sha256(image_path)
        key = cache_key(condition, image_hash, "mock" if self.mock else self.model_id, self.max_pixels)
        if key in self.cache:
            return {**self.cache[key], "cached": True}
        start = time.perf_counter()
        if self.mock:
            raw = [self.rng.random() for _ in ANSWERS]
            probs = dict(zip(ANSWERS, [r / sum(raw) for r in raw]))
        else:
            probs = self._infer(image_path, condition)
        latency = time.perf_counter() - start
        answer = max(probs, key=probs.get)
        record = {"key": key, "condition": condition.strip(), "image_sha256": image_hash,
                  "answer": answer, "p_yes": probs["yes"], "p_no": probs["no"],
                  "p_unclear": probs["unclear"], "latency_s": round(latency, 4),
                  "model": "mock" if self.mock else self.model_id, "max_pixels": self.max_pixels}
        self.cache[key] = record
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        return {**record, "cached": False}

    def peak_vram_gb(self):
        if self.mock:
            return None
        return round(self.torch.cuda.max_memory_allocated() / 1024 ** 3, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--model", default=MODEL_ID)
    parser.add_argument("--max-pixels", type=int, default=640 * 480)
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    vc = VisualCheck(args.model, args.max_pixels, mock=args.mock)
    result = vc.check(args.image, args.condition)
    result["peak_vram_gb"] = vc.peak_vram_gb()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
