#!/usr/bin/env python3
"""JSON slots -> BehaviorTree.CPP XML, and the parser that checks both (report §7.2-7.3, supplementary S2.4).

The generator never writes XML. It writes a short analysis and then one JSON object:

    {
      "analysis": "target: orange block; destination: pink bowl; end state: block in bowl",
      "composition": "all",
      "checks": [
        {"condition": "the orange block is inside the pink bowl", "true_means": "success"}
      ]
    }

Three steps, each one a function here:

  1. parse_slots(text)      find the JSON object in the model's raw text      -> dict or error
  2. validate_slots(slots)  fields present, 1-3 checks, allowed values         -> list of errors
  3. compile_slots(slots)   mechanical translation to XML with the 6 nodes     -> XML string
  4. validate_xml(xml)      allowed nodes/ports, <= 3 checks, depth <= 4,
                            every path ends in ContinueTask or RequestRecovery -> list of errors

Step 5, loading the XML in BehaviorTree.CPP, is done by the C++ tool bt_replay (see bt_replay/).
Nothing is ever repaired: an invalid output counts as invalid.

How the slots become a tree (root is always a Fallback whose last child is RequestRecovery):

  composition "all"  every check must pass:
      Fallback
        Sequence( check_1, check_2, ..., ContinueTask )
        RequestRecovery

  composition "any"  one passing check is enough (one branch per check, so depth stays <= 4):
      Fallback
        Sequence( check_1, ContinueTask )
        Sequence( check_2, ContinueTask )
        ...
        RequestRecovery

  a check with true_means "success" is      VisualCheck(condition)
  a check with true_means "failure" is      Inverter( VisualCheck(condition) )

So the model decides wording, composition and polarity; syntax errors are impossible.

decide(xml, answers) is a small Python reference ticker for the same 6 nodes. It is used for the
truth table and for tests. The numbers we report come from bt_replay (the real BT.CPP engine);
replay.py checks that the two agree.
"""
import itertools
import json
import xml.etree.ElementTree as ET

MAX_CHECKS = 3
MAX_DEPTH = 4
COMPOSITIONS = ("all", "any")
TRUE_MEANS = ("success", "failure")
CONTROL = {"Sequence", "Fallback"}
DECORATOR = {"Inverter"}
LEAVES = {"VisualCheck", "ContinueTask", "RequestRecovery"}
ALLOWED = CONTROL | DECORATOR | LEAVES
DECISIONS = ("ContinueTask", "RequestRecovery")


# ---------------------------------------------------------------- 1. find the JSON in raw text
def parse_slots(text):
    """Return (slots, error). Takes the LAST top-level {...} block that parses as JSON.

    The model writes its analysis first, so the JSON comes at the end. Code fences are allowed.
    """
    if not isinstance(text, str) or not text.strip():
        return None, "empty output"
    blocks, depth, start, in_str, esc = [], 0, None, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"' and depth > 0:
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                blocks.append(text[start:i + 1])
    for block in reversed(blocks):
        try:
            value = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value, None
    return None, "no JSON object found" if not blocks else "JSON object does not parse"


# ---------------------------------------------------------------- 2. check the slots
def validate_slots(slots):
    """Return a list of human-readable errors (empty list = valid). These messages are what the
    generator sees in method B when a revision is invalid (supplementary S4.1)."""
    if not isinstance(slots, dict):
        return ["slots must be a JSON object"]
    errors = []
    comp = slots.get("composition")
    if comp not in COMPOSITIONS:
        errors.append(f"composition must be 'all' or 'any', got {comp!r}")
    checks = slots.get("checks")
    if not isinstance(checks, list) or not checks:
        errors.append("checks must be a non-empty list")
        return errors
    if len(checks) > MAX_CHECKS:
        errors.append(f"{len(checks)} checks, at most {MAX_CHECKS} allowed")
    seen = set()
    for n, check in enumerate(checks, 1):
        if not isinstance(check, dict):
            errors.append(f"check {n} must be an object")
            continue
        cond = check.get("condition")
        if not isinstance(cond, str) or not cond.strip():
            errors.append(f"check {n}: condition must be non-empty text")
        elif cond.strip().lower() in seen:
            errors.append(f"check {n}: duplicate condition")
        else:
            seen.add(cond.strip().lower())
            if any(ch in cond for ch in '"<>\t\n'):
                errors.append(f"check {n}: condition must be one line without quotes or < >")
        if check.get("true_means") not in TRUE_MEANS:
            errors.append(f"check {n}: true_means must be 'success' or 'failure', got {check.get('true_means')!r}")
    return errors


# ---------------------------------------------------------------- 3. slots -> XML
def _check_node(check):
    vc = ET.Element("VisualCheck", condition=check["condition"].strip())
    if check["true_means"] == "failure":
        inv = ET.Element("Inverter")
        inv.append(vc)
        return inv
    return vc


def compile_slots(slots, tree_id="CheckStep"):
    """Mechanical translation. Call only on slots that passed validate_slots."""
    root = ET.Element("root", BTCPP_format="4", main_tree_to_execute=tree_id)
    bt = ET.SubElement(root, "BehaviorTree", ID=tree_id)
    fallback = ET.SubElement(bt, "Fallback")
    if slots["composition"] == "all":
        seq = ET.SubElement(fallback, "Sequence")
        for check in slots["checks"]:
            seq.append(_check_node(check))
        ET.SubElement(seq, "ContinueTask")
    else:
        for check in slots["checks"]:
            seq = ET.SubElement(fallback, "Sequence")
            seq.append(_check_node(check))
            ET.SubElement(seq, "ContinueTask")
    ET.SubElement(fallback, "RequestRecovery")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


# ---------------------------------------------------------------- 4. check the XML
def _tree_body(xml_text):
    root = ET.fromstring(xml_text)
    if root.tag != "root" or root.get("BTCPP_format") != "4":
        raise ValueError("top element must be <root BTCPP_format=\"4\">")
    trees = root.findall("BehaviorTree")
    if len(trees) != 1 or len(trees[0]) != 1:
        raise ValueError("need exactly one <BehaviorTree> with exactly one child")
    return trees[0][0]


def validate_xml(xml_text):
    """Report §7.3 step 2. Used for compiled trees and for the free-XML run of RQ1."""
    try:
        body = _tree_body(xml_text)
    except (ET.ParseError, ValueError) as exc:
        return [f"XML: {exc}"]
    errors, n_checks = [], 0

    def walk(node, depth):
        nonlocal n_checks
        if node.tag not in ALLOWED:
            errors.append(f"node <{node.tag}> is not allowed")
            return
        if depth > MAX_DEPTH:
            errors.append(f"depth {depth} > {MAX_DEPTH}")
        kids = list(node)
        if node.tag == "VisualCheck":
            n_checks += 1
            cond = node.get("condition", "").strip()
            if not cond:
                errors.append("VisualCheck without condition")
            if set(node.attrib) - {"condition", "name"}:
                errors.append("VisualCheck has unknown ports")
        if node.tag in LEAVES and kids:
            errors.append(f"<{node.tag}> must have no children")
        if node.tag in DECORATOR and len(kids) != 1:
            errors.append("<Inverter> needs exactly one child")
        if node.tag in CONTROL and not kids:
            errors.append(f"<{node.tag}> needs children")
        for kid in kids:
            walk(kid, depth + 1)

    walk(body, 1)
    if n_checks > MAX_CHECKS:
        errors.append(f"{n_checks} VisualCheck nodes, at most {MAX_CHECKS}")
    if errors:
        return errors
    conds = conditions_in(xml_text)
    for combo in itertools.product(("yes", "no"), repeat=len(conds)):
        if decide(xml_text, dict(zip(conds, combo)))["decision"] not in DECISIONS:
            errors.append("some yes/no combination reaches no ContinueTask/RequestRecovery")
            break
    return errors


# ---------------------------------------------------------------- reference ticker + truth table
def conditions_in(xml_text):
    """Distinct conditions in document order."""
    out = []
    for node in ET.fromstring(xml_text).iter("VisualCheck"):
        c = node.get("condition", "").strip()
        if c not in out:
            out.append(c)
    return out


def decide(xml_text, answers):
    """Tick the tree once. answers: condition -> 'yes' | 'no' | 'unclear'.

    VisualCheck: yes -> SUCCESS, no -> FAILURE, unclear -> FAILURE and the abstain flag is set
    (report §7.5: the flag, not the branch, decides; the executor records an abstention).
    Returns {"decision": ContinueTask | RequestRecovery | None, "abstain": bool}.
    """
    state = {"decision": None, "abstain": False}

    def tick(node):
        tag = node.tag
        if tag == "VisualCheck":
            ans = answers[node.get("condition", "").strip()]
            if ans == "unclear":
                state["abstain"] = True
            return ans == "yes"
        if tag in DECISIONS:
            if state["decision"] is None:
                state["decision"] = tag
            return True
        if tag == "Inverter":
            return not tick(node[0])
        if tag == "Sequence":
            return all(tick(k) for k in node)  # all() stops at the first False, like BT.CPP
        if tag == "Fallback":
            return any(tick(k) for k in node)  # any() stops at the first True
        raise ValueError(f"unknown node {tag}")

    tick(_tree_body(xml_text))
    return state


def truth_table(xml_text):
    """All yes/no combinations (<= 8 rows) -> decision. Given to the critic in method B (S4.1)."""
    conds = conditions_in(xml_text)
    rows = []
    for combo in itertools.product(("yes", "no"), repeat=len(conds)):
        answers = dict(zip(conds, combo))
        rows.append({"answers": answers, "decision": decide(xml_text, answers)["decision"]})
    return rows


def process(raw_text):
    """Full parser for one generator output. Never repairs anything."""
    slots, err = parse_slots(raw_text)
    if err:
        return {"slots": None, "errors": [err], "xml": None, "valid_slots": False}
    errors = validate_slots(slots)
    if errors:
        return {"slots": slots, "errors": errors, "xml": None, "valid_slots": False}
    xml = compile_slots(slots)
    xml_errors = validate_xml(xml)
    return {"slots": slots, "errors": xml_errors, "xml": xml, "valid_slots": not xml_errors}


if __name__ == "__main__":
    example = {"analysis": "end state: block in bowl", "composition": "all",
               "checks": [{"condition": "the orange block is outside the pink bowl", "true_means": "failure"}]}
    xml = compile_slots(example)
    print(xml)
    for row in truth_table(xml):
        print(row)
