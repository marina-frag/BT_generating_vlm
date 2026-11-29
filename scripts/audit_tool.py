#!/usr/bin/env python3
"""Local accept/reject tool for the R1-R3 candidates (criteria: docs/audit_criteria.md).

Examples appear in a fixed random order. Decisions are appended to a JSONL log, so
closing the page loses nothing. Labels are never edited. Quotas come from report 6.4:
  dev          up to 2 accepted per (task, macro-step, label)
  test         up to 100 accepted per label, spread over (task, macro-step)
  test_unseen  every candidate
"""
import argparse
import collections
import datetime
import hashlib
import json
import math
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import yaml

REASONS = ["occluded", "out_of_frame", "unclear_image", "ambiguous_state", "label_wrong", "bad_macro_step"]
SPLITS = {"dev": "dev_pool", "test": "test", "test_unseen": "test_unseen"}
DEV_QUOTA, TEST_QUOTA, SECOND_FRACTION = 2, 100, 0.2
CRITERIA = {
    "R1": "ACCEPT only if the end state of this step has clearly NOT been achieved.",
    "R2": "ACCEPT only if the end state of this step has clearly been achieved.",
    "R3": "ACCEPT only if this step was completed and its end state still clearly holds.",
}


def rank(seed, example_id):
    return hashlib.sha256(f"{seed}|{example_id}".encode()).hexdigest()


def stratum(example):
    return example["task"], example["macro_step_index"], example["label"]


def load_examples(candidates_path, macro_dir, split):
    macros = {}
    for path in sorted(macro_dir.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        macros[data["task"]] = data["macro_steps"]
    examples = []
    for line in candidates_path.read_text(encoding="utf-8").splitlines():
        example = json.loads(line)
        if example["split"] == SPLITS[split]:
            steps = macros[example["task"]]
            index = example["macro_step_index"]
            if index >= len(steps) or steps[index]["step"] != example["macro_step"]:
                raise SystemExit(
                    f"{candidates_path} is out of date for {example['task']} (macro-step {index} changed).\n"
                    "Run: python scripts/make_candidates.py"
                )
            example["end_state"] = steps[index]["expected_end_state"]
            examples.append(example)
    return examples


def read_decisions(path):
    """Replay the log. The latest decision wins and an undo removes the newest one."""
    decisions = {}
    if not path.exists():
        return decisions
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record["decision"] == "undo":
            if decisions:
                decisions.popitem()
        else:
            decisions.pop(record["example_id"], None)
            decisions[record["example_id"]] = record
    return decisions


def second_annotator_examples(examples, first_decisions, seed):
    decided = [e for e in examples if e["example_id"] in first_decisions]
    decided.sort(key=lambda e: rank(f"second|{seed}", e["example_id"]))
    return decided[: math.ceil(len(decided) * SECOND_FRACTION)]


def target_size(examples, split):
    if split == "dev":
        counts = collections.Counter(stratum(e) for e in examples)
        return sum(min(count, DEV_QUOTA) for count in counts.values())
    if split == "test":
        counts = collections.Counter(e["label"] for e in examples)
        return sum(min(count, TEST_QUOTA) for count in counts.values())
    return len(examples)


def next_example(examples, decisions, split, seed, use_quota=True):
    accepted = [e for e in examples if decisions.get(e["example_id"], {}).get("decision") == "accept"]
    per_stratum = collections.Counter(stratum(e) for e in accepted)
    per_label = collections.Counter(e["label"] for e in accepted)

    def allowed(example):
        if example["example_id"] in decisions:
            return False
        if use_quota and split == "dev":
            return per_stratum[stratum(example)] < DEV_QUOTA
        if use_quota and split == "test":
            return per_label[example["label"]] < TEST_QUOTA
        return True

    open_examples = [e for e in examples if allowed(e)]
    if not open_examples:
        return None
    if use_quota and split in ("dev", "test"):
        return min(open_examples, key=lambda e: (per_stratum[stratum(e)], rank(seed, e["example_id"])))
    return min(open_examples, key=lambda e: rank(seed, e["example_id"]))


def public_view(example):
    """Only what the annotator needs. The file name is hidden because it reveals keyframes."""
    return {
        "example_id": example["example_id"],
        "image": f"/image/{example['example_id']}",
        "rule": example["rule"],
        "criterion": CRITERIA[example["rule"]],
        "instruction": example["instruction"],
        "macro_step": example["macro_step"],
        "end_state": example["end_state"],
        "expected_branch": example["expected_branch"],
    }


class Audit:
    def __init__(self, examples, log_path, root, annotator, split, seed, candidates_sha, use_quota=True):
        self.examples, self.log_path, self.root = examples, log_path, root
        self.annotator, self.split, self.seed, self.candidates_sha = annotator, split, seed, candidates_sha
        self.use_quota = use_quota
        self.by_id = {e["example_id"]: e for e in examples}
        self.decisions = read_decisions(log_path)
        self.current = None

    def _append(self, record):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    def state(self):
        if self.current is None or self.current in self.decisions:
            example = next_example(self.examples, self.decisions, self.split, self.seed, self.use_quota)
            self.current = example["example_id"] if example else None
        accepted = sum(r["decision"] == "accept" for i, r in self.decisions.items() if i in self.by_id)
        target = target_size(self.examples, self.split) if self.use_quota else len(self.examples)
        return {
            "example": public_view(self.by_id[self.current]) if self.current else None,
            "decided": sum(i in self.by_id for i in self.decisions),
            "accepted": accepted,
            "target": target,
            "split": self.split,
            "annotator": self.annotator,
            "reasons": REASONS,
        }

    def decide(self, example_id, decision, reason):
        if example_id not in self.by_id or example_id != self.current:
            raise ValueError("this is not the current example")
        if decision == "accept" and reason is not None:
            raise ValueError("accept takes no reason")
        if decision == "reject" and reason not in REASONS:
            raise ValueError("reject needs one reason code")
        if decision not in ("accept", "reject"):
            raise ValueError("unknown decision")
        record = {
            "example_id": example_id,
            "decision": decision,
            "reason": reason,
            "annotator": self.annotator,
            "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "candidates_sha256": self.candidates_sha,
        }
        self._append(record)
        self.decisions[example_id] = record

    def undo(self):
        if not self.decisions:
            return
        example_id = next(reversed(self.decisions))
        self._append({"example_id": example_id, "decision": "undo", "annotator": self.annotator,
                      "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
        del self.decisions[example_id]
        self.current = example_id


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>R1-R3 Audit</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--text:#17212f;--muted:#5d6978;--line:#d8dee6;--ok:#176b45;--bad:#a33a22}
@media(prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b222b;--text:#e8edf3;--muted:#a2adba;--line:#334050;--ok:#55c592;--bad:#ee8a70}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 system-ui,sans-serif}
main{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:16px;padding:16px;max-width:1500px;margin:auto}
figure{margin:0;background:#000;border-radius:8px;overflow:hidden;display:flex;justify-content:center}
img{display:block;max-width:100%;max-height:calc(100vh - 32px);object-fit:contain}
aside{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px}
h1{font-size:15px;margin:0}.muted,small{color:var(--muted)}.label{font-size:12px;color:var(--muted);margin-top:14px}
.state{font-size:18px;font-weight:650}.criterion{border-left:3px solid var(--line);padding-left:10px;margin-top:14px}
button{width:100%;padding:9px 10px;margin-top:6px;border:1px solid var(--line);border-radius:6px;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
button:focus-visible{outline:2px solid var(--ok);outline-offset:1px}#accept{border-color:var(--ok);color:var(--ok);font-weight:650;margin-top:16px}
.reason{color:var(--bad)}kbd{float:right;font-size:12px;color:var(--muted)}
@media(max-width:800px){main{grid-template-columns:1fr}img{max-height:60vh}}
</style></head><body><main><figure><img id="image" alt="Frame under audit"></figure><aside>
<h1 id="progress"></h1><div class="label">Rule</div><div id="rule"></div>
<div class="label">Instruction</div><div id="instruction"></div>
<div class="label">Macro-step</div><div id="step"></div>
<div class="label">End state to judge</div><div id="end" class="state"></div>
<div class="label">Label</div><div id="branch"></div><div id="criterion" class="criterion"></div>
<button id="accept">Accept<kbd>A</kbd></button><div id="reasons"></div>
<button id="undo">Undo last<kbd>U</kbd></button><small id="error" role="alert"></small></aside></main><script>
const $=id=>document.getElementById(id);let current=null,busy=false,reasons=[];
function render(s){current=s.example;$('progress').textContent=`${s.split} · ${s.annotator} · ${s.decided} decided · ${s.accepted}/${s.target} accepted`;
if(!reasons.length){reasons=s.reasons;reasons.forEach((r,i)=>{const b=document.createElement('button');b.className='reason';b.textContent=r;const k=document.createElement('kbd');k.textContent=i+1;b.append(k);b.onclick=()=>send('/api/decide',{example_id:current.example_id,decision:'reject',reason:r});$('reasons').append(b)})}
document.querySelectorAll('aside button').forEach(b=>{if(b.id!=='undo')b.disabled=!current});
if(!current){$('image').removeAttribute('src');['rule','instruction','step','branch','criterion'].forEach(i=>$(i).textContent='');$('end').textContent='Audit complete for this split.';return}
$('image').src=current.image;$('rule').textContent=current.rule;$('instruction').textContent=current.instruction;$('step').textContent=current.macro_step;$('end').textContent=current.end_state;$('branch').textContent=current.expected_branch;$('criterion').textContent=current.criterion}
async function send(url,body){if(busy)return;busy=true;$('error').textContent='';try{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});const d=await r.json();if(!r.ok)throw new Error(d.error);render(d)}catch(e){$('error').textContent=e.message}finally{busy=false}}
$('accept').onclick=()=>send('/api/decide',{example_id:current.example_id,decision:'accept',reason:null});$('undo').onclick=()=>send('/api/undo');
addEventListener('keydown',e=>{if(e.ctrlKey||e.metaKey||e.altKey)return;const k=e.key.toLowerCase();if(k==='u')send('/api/undo');if(!current)return;if(k==='a')$('accept').click();if(reasons[+k-1])$('reasons').children[+k-1].click()});
fetch('/api/state').then(r=>r.json()).then(render);
</script></body></html>"""


def make_handler(audit):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, code, body, content_type="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self.reply(200, audit.state())
            elif self.path.startswith("/image/") and self.path[7:] in audit.by_id:
                self.reply(200, (audit.root / audit.by_id[self.path[7:]]["image_path"]).read_bytes(), "image/jpeg")
            else:
                self.reply(404, {"error": "not found"})

        def do_POST(self):
            if self.headers.get("Content-Type") != "application/json":
                self.reply(415, {"error": "JSON only"})
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if self.path == "/api/decide":
                    audit.decide(body.get("example_id"), body.get("decision"), body.get("reason"))
                elif self.path == "/api/undo":
                    audit.undo()
                else:
                    self.reply(404, {"error": "not found"})
                    return
                self.reply(200, audit.state())
            except (ValueError, json.JSONDecodeError) as error:
                self.reply(400, {"error": str(error)})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--split", choices=sorted(SPLITS), required=True)
    parser.add_argument("--annotator", required=True, help="short id stored with each decision")
    parser.add_argument("--second-of", type=Path, help="first annotator's test log: audit a blind random 20%%")
    parser.add_argument("--root", type=Path, default=Path("~/data/vifailbac").expanduser())
    parser.add_argument("--candidates", type=Path, default=Path("outputs/labels/candidates.jsonl"))
    parser.add_argument("--macro-dir", type=Path, default=Path("annotations/macro_steps"))
    parser.add_argument("--out-dir", type=Path, default=Path("annotations/audit"))
    parser.add_argument("--seed", type=int, default=20261124)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    examples = load_examples(args.candidates, args.macro_dir, args.split)
    use_quota = True
    suffix = ""
    if args.second_of:
        if args.split != "test":
            parser.error("--second-of is only for --split test")
        examples = second_annotator_examples(examples, read_decisions(args.second_of), args.seed)
        use_quota, suffix = False, "_second"
    sha = hashlib.sha256(args.candidates.read_bytes()).hexdigest()
    log = args.out_dir / f"{args.split}{suffix}_{args.annotator}.jsonl"
    audit = Audit(examples, log, args.root, args.annotator, args.split, args.seed, sha, use_quota)
    print(f"{len(examples)} candidates, log: {log}\nOpen http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        HTTPServer(("127.0.0.1", args.port), make_handler(audit)).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
