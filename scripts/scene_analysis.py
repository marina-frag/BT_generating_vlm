#!/usr/bin/env python3
"""Teacher Scene Analysis: group each task's subtasks into macro-steps through OpenRouter.

For each task: pick one episode, select 9 distinct frames (MobileNetV2 + K-center greedy),
build a 3x3 sheet, and ask the teacher for macro-steps as JSON.

Outputs:
  outputs/scene_analysis/sheets/<task>.jpg   sheet sent to the teacher
  annotations/scene_analysis_raw/<task>.json exact prompt, model and responses
  annotations/macro_steps_draft/<task>.yaml  draft, valid but NOT yet checked by eye

After the eye check, move a draft to annotations/macro_steps/. Only that folder feeds R1-R3.
"""
import argparse
import base64
import datetime
import io
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from make_candidates import validate_macro_steps

API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "google/gemma-4-31b-it:free"
SEED = 0
TEMPERATURE = 0
MAX_TOKENS = 8000
MAX_ATTEMPTS = 2
SECONDS_BETWEEN_CALLS = 4
MAX_RETRY_WAIT = 120

PROMPT = """You are preparing an evaluation dataset for a dual-arm robot.

The image is a 3x3 sheet of head-camera frames from one recording of the task, in chronological order (numbers 1-9). Use it only to identify the objects and the scene. The recording may not complete the task, so the instruction and the subtask list define the goal.

Instruction: {instruction}

Subtasks:
{subtasks}

Group the subtasks into macro-steps.

Rules:
1. A macro-step ends in an object state that a person can verify from one head-camera image, such as "the cup is on the shelf" or "the drawer is open".
2. Arm motions such as approaching, aligning, or grasping are not macro-steps on their own. Group them with the step whose end state they help achieve.
3. Start a new macro-step only when a new verifiable object state is achieved. Do not split or merge steps for any other reason.
4. Every subtask number must appear exactly once, in increasing order, with no gaps.
5. Describe objects by their visible appearance and use the names from the instruction.
6. expected_end_state is one short sentence about objects only. Do not mention the robot's arm unless the task requires it.

Return only this JSON:
{{"macro_steps": [{{"step": "short imperative description", "subtasks": [1, 2], "target": "object moved or changed", "destination": "where it ends up, or null", "expected_end_state": "short sentence"}}]}}"""


class ApiError(RuntimeError):
    pass


def choose_episode(episodes):
    """Prefer dev episodes and successful runs, so test episodes are used only when needed."""
    split_rank = {"dev_pool": 0, "test": 1, "test_unseen": 1}
    status_rank = {"successful": 0, "failed": 1}
    usable = [e for e in episodes if e["split"] in split_rank and e["subtasks"]]
    if not usable:
        raise ValueError("no usable episode")
    return min(usable, key=lambda e: (split_rank[e["split"]], status_rank[e["status"]], e["episode_id"]))


def k_center(embeddings, k):
    """Greedy K-center from the first frame. Returns sorted indices."""
    import torch

    k = min(k, len(embeddings))
    chosen = [0]
    distances = torch.cdist(embeddings, embeddings[[0]]).squeeze(1)
    while len(chosen) < k:
        next_index = int(distances.argmax())
        chosen.append(next_index)
        distances = torch.minimum(distances, torch.cdist(embeddings, embeddings[[next_index]]).squeeze(1))
    return sorted(chosen)


class FrameEmbedder:
    def __init__(self):
        import torch
        from torchvision.models import MobileNet_V2_Weights, mobilenet_v2

        self.torch = torch
        weights = MobileNet_V2_Weights.IMAGENET1K_V1
        self.model = mobilenet_v2(weights=weights).features.eval()
        self.transform = weights.transforms()

    def __call__(self, paths):
        batch = self.torch.stack([self.transform(Image.open(path).convert("RGB")) for path in paths])
        with self.torch.inference_mode():
            features = self.model(batch).mean(dim=(2, 3))
        return self.torch.nn.functional.normalize(features, dim=1)


def make_sheet(paths, cell=(320, 240)):
    sheet = Image.new("RGB", (cell[0] * 3, cell[1] * 3), "black")
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(paths):
        x, y = (index % 3) * cell[0], (index // 3) * cell[1]
        sheet.paste(Image.open(path).convert("RGB").resize(cell), (x, y))
        draw.rectangle((x, y, x + 22, y + 16), fill="black")
        draw.text((x + 7, y + 2), str(index + 1), fill="white")
    buffer = io.BytesIO()
    sheet.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def build_prompt(episode):
    return PROMPT.format(instruction=episode["instruction"], subtasks="\n".join(episode["subtasks"]))


def parse_response(text):
    """Returns (macro_steps, errors)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None, ["response has no JSON object"]
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        return None, [f"invalid JSON: {error}"]
    macro_steps = data.get("macro_steps") if isinstance(data, dict) else None
    if not isinstance(macro_steps, list) or not all(isinstance(m, dict) for m in macro_steps):
        return None, ["macro_steps must be a list of objects"]
    return macro_steps, []


def check_macro_steps(macro_steps, n_subtasks):
    errors = validate_macro_steps(macro_steps, n_subtasks)
    for index, macro in enumerate(macro_steps):
        for field in ("target", "expected_end_state"):
            if not str(macro.get(field) or "").strip():
                errors.append(f"macro-step {index} has no {field}")
    return errors


def clean_macro_steps(macro_steps):
    fields = ("step", "subtasks", "target", "destination", "expected_end_state")
    return [{field: macro.get(field) for field in fields} for macro in macro_steps]


def load_api_key(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("OPENROUTER_API_KEY="):
            key = line.split("=", 1)[1].strip()
            if key:
                return key
    raise SystemExit(f"OPENROUTER_API_KEY is missing from {path}")


def post_chat(key, model, prompt, jpeg):
    image_url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
    body = {
        "model": model,
        "temperature": TEMPERATURE,
        "seed": SEED,
        "max_tokens": MAX_TOKENS,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]}],
    }
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-Title": "BT_generating_vlm"}
    for attempt in range(1, 5):
        request = urllib.request.Request(API_URL, json.dumps(body).encode("utf-8"), headers)
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                payload = json.load(response)
            if "error" in payload:
                raise ApiError(str(payload["error"])[:300])
            return payload
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            if error.code not in (429, 500, 502, 503, 504) or attempt == 4:
                raise ApiError(f"HTTP {error.code}: {detail}") from error
            retry_after = error.headers.get("Retry-After")
            wait = int(retry_after) if retry_after and retry_after.isdigit() else 20 * attempt
            if wait > MAX_RETRY_WAIT:
                raise ApiError(f"HTTP {error.code}, retry only after {wait} s: {detail}") from error
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == 4:
                raise ApiError(f"network error: {error}") from error
            wait = 20 * attempt
        print(f"  temporary error, retrying in {wait} s", flush=True)
        time.sleep(wait)
    raise ApiError("no response")


def analyse_task(key, model, prompt, jpeg, n_subtasks):
    """Returns (macro_steps or None, attempt logs). A failed validation gets one corrected retry."""
    attempts = []
    current = prompt
    for _ in range(MAX_ATTEMPTS):
        payload = post_chat(key, model, current, jpeg)
        choice = payload["choices"][0]
        message = choice.get("message") or {}
        text = message.get("content") or ""
        macro_steps, errors = parse_response(text)
        if macro_steps is not None:
            errors = check_macro_steps(macro_steps, n_subtasks)
        attempts.append({
            "prompt": current,
            "response_text": text,
            "errors": errors,
            "finish_reason": choice.get("finish_reason"),
            "response_id": payload.get("id"),
            "model_used": payload.get("model"),
            "provider": payload.get("provider"),
            "usage": payload.get("usage"),
        })
        if not errors:
            return clean_macro_steps(macro_steps), attempts
        current = prompt + "\n\nYour previous answer was rejected: " + "; ".join(errors) + "\nReturn corrected JSON only."
        time.sleep(SECONDS_BETWEEN_CALLS)
    return None, attempts


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--episodes", type=Path, default=Path("outputs/labels/episodes.jsonl"))
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--tasks", nargs="*", help="default: the 28 benchmark tasks")
    parser.add_argument("--limit", type=int, help="process only the first N remaining tasks")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--env", type=Path, default=Path(".env"))
    parser.add_argument("--draft-dir", type=Path, default=Path("annotations/macro_steps_draft"))
    parser.add_argument("--raw-dir", type=Path, default=Path("annotations/scene_analysis_raw"))
    parser.add_argument("--sheet-dir", type=Path, default=Path("outputs/scene_analysis/sheets"))
    parser.add_argument("--force", action="store_true", help="redo tasks that already have a draft")
    parser.add_argument("--dry-run", action="store_true", help="build sheets and prompts, call no API")
    args = parser.parse_args()

    episodes = [json.loads(line) for line in args.episodes.read_text(encoding="utf-8").splitlines()]
    by_task = {}
    for episode in episodes:
        by_task.setdefault(episode["task"], []).append(episode)

    tasks = args.tasks or sorted({e["task"] for e in episodes if e["split"] in ("test", "test_unseen")})
    unknown = [task for task in tasks if task not in by_task]
    if unknown:
        raise SystemExit(f"Unknown tasks: {unknown}")
    approved = args.draft_dir.parent / "macro_steps"
    if not args.force:
        tasks = [t for t in tasks if not (args.draft_dir / f"{t}.yaml").exists() and not (approved / f"{t}.yaml").exists()]
    if args.limit is not None:
        tasks = tasks[: args.limit]
    if not tasks:
        print("Nothing to do.")
        return

    key = None if args.dry_run else load_api_key(args.env)
    for folder in (args.draft_dir, args.raw_dir, args.sheet_dir):
        folder.mkdir(parents=True, exist_ok=True)

    embedder = FrameEmbedder()
    done, failed = [], []
    for position, task in enumerate(tasks, 1):
        print(f"[{position}/{len(tasks)}] {task}", flush=True)
        episode = choose_episode(by_task[task])
        paths = [args.root / frame for frame in episode["frames"]]
        absent = [path for path in paths if not path.exists()]
        if absent:
            print(f"  skipped: {len(absent)} frames are not downloaded yet")
            failed.append(task)
            continue

        selected = k_center(embedder(paths), 9)
        jpeg = make_sheet([paths[index] for index in selected])
        (args.sheet_dir / f"{task}.jpg").write_bytes(jpeg)
        prompt = build_prompt(episode)
        if args.dry_run:
            print(f"  sheet ready from {episode['episode_id']} ({episode['split']}, {episode['status']})")
            done.append(task)
            continue

        try:
            macro_steps, attempts = analyse_task(key, args.model, prompt, jpeg, len(episode["subtasks"]))
        except ApiError as error:
            print(f"  stopped: {error}")
            failed.extend(tasks[position - 1 :])
            break

        raw = {
            "task": task,
            "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "model_requested": args.model,
            "temperature": TEMPERATURE,
            "seed": SEED,
            "source_episode": episode["episode_id"],
            "source_split": episode["split"],
            "source_status": episode["status"],
            "sheet_frames": [episode["frames"][index] for index in selected],
            "valid": macro_steps is not None,
            "attempts": attempts,
        }
        (args.raw_dir / f"{task}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        if macro_steps is None:
            print(f"  invalid after {len(attempts)} attempts: {attempts[-1]['errors']}")
            failed.append(task)
        else:
            draft = {"task": task, "instruction": episode["instruction"], "subtasks": episode["subtasks"], "macro_steps": macro_steps}
            text = yaml.safe_dump(draft, sort_keys=False, allow_unicode=True, width=120)
            (args.draft_dir / f"{task}.yaml").write_text(text, encoding="utf-8")
            print(f"  {len(macro_steps)} macro-steps ({len(attempts)} call(s))")
            done.append(task)
        if position < len(tasks):
            time.sleep(SECONDS_BETWEEN_CALLS)

    print(f"Done: {len(done)}. Not done: {len(failed)}.")
    if failed:
        print("Not done: " + " ".join(failed))


if __name__ == "__main__":
    main()
