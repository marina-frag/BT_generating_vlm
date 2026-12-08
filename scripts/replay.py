#!/usr/bin/env python3
"""Python side of bt_replay: write the tree and the answers to temp files, call the C++ tool, read
the decisions back (report §7.5, batch mode).

    from replay import BTReplay
    rp = BTReplay()                       # finds bt_replay/build/bt_replay
    rp.check(xml)                         # -> (True, "") or (False, "message from BT.CPP")
    rp.run(xml, {"img1": {"cond A": "yes"}, "img2": {"cond A": "no"}})
        # -> {"img1": {"decision": "ContinueTask", "abstain": False}, ...}

engine="python" uses the reference ticker in bt_slots.decide instead of BT.CPP. It exists only
for tests and machines without the C++ build; the reported numbers use engine="btcpp", and
method_a.py checks that both engines agree on every case.

Build once on the laptop:
    source /opt/ros/jazzy/setup.bash
    cmake -S bt_replay -B bt_replay/build && cmake --build bt_replay/build
"""
import subprocess
import tempfile
from pathlib import Path

from bt_slots import decide

DEFAULT_BIN = Path(__file__).resolve().parents[1] / "bt_replay" / "build" / "bt_replay"


class BTReplay:
    def __init__(self, binary=DEFAULT_BIN, engine="btcpp"):
        self.engine = engine
        self.binary = Path(binary)
        if engine == "btcpp" and not self.binary.exists():
            raise SystemExit(f"{self.binary} not found. Build it (see scripts/replay.py) or use --engine python.")

    def check(self, xml):
        """Load the tree in BehaviorTree.CPP (report §7.3 step 3)."""
        if self.engine == "python":
            return True, ""
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree.xml"
            tree.write_text(xml, encoding="utf-8")
            out = subprocess.run([str(self.binary), "--check", str(tree)], capture_output=True, text=True)
        first = (out.stdout.strip().splitlines() or [""])[0]
        if out.returncode == 0 and first == "OK":
            return True, ""
        return False, first.split("\t", 1)[-1] or out.stderr.strip()

    def run(self, xml, cases):
        """cases: case_id -> {condition: yes|no|unclear}. Returns case_id -> decision dict."""
        if self.engine == "python":
            return {cid: decide(xml, answers) for cid, answers in cases.items()}
        with tempfile.TemporaryDirectory() as tmp:
            tree, table = Path(tmp) / "tree.xml", Path(tmp) / "cases.tsv"
            tree.write_text(xml, encoding="utf-8")
            with open(table, "w", encoding="utf-8") as f:
                for cid, answers in cases.items():
                    for cond, ans in answers.items():
                        f.write(f"{cid}\t{cond}\t{ans}\n")
            out = subprocess.run([str(self.binary), str(tree), str(table)], capture_output=True, text=True)
        if out.returncode != 0:
            raise RuntimeError(f"bt_replay failed ({out.returncode}): {out.stderr.strip()}")
        result = {}
        for line in out.stdout.splitlines():
            cid, decision, abstain = line.split("\t")
            result[cid] = {"decision": None if decision == "NONE" else decision, "abstain": abstain == "1"}
        return result
