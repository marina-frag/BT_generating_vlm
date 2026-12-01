1. Balanced accuracy
Για κάθε test εικόνα το δέντρο αποφασίζει ContinueTask ή RequestRecovery και η απόφαση συγκρίνεται με το label.
- Η απλή accuracy παραπλανά όταν οι κλάσεις δεν είναι ισορροπημένες. Αν οι περισσότερες εικόνες είναι «success», ένα δέντρο που λέει πάντα Continue βγάζει υψηλό σκορ χωρίς να εντοπίζει ούτε μία αποτυχία.
- Γι' αυτό παίρνουμε τον μέσο όρο του recall των δύο κλάσεων: ½·(σωστά Recovery / όλες οι αποτυχίες + σωστά Continue / όλες οι επιτυχίες).
- Π.χ. 0.80 στις αποτυχίες και 0.60 στις επιτυχίες δίνει 0.70. Το «πάντα Continue» βγάζει ½·(0 + 1) = 0.50, δηλαδή όσο η τύχη.

2. Στα ≈200 test εικόνες
Μετράμε μόνο στο test set, που δεν το έχει δει ούτε ο critic ούτε η επιλογή της C.

3. Τα invalid trees και τα unclear μετρούν ως λάθη
- Αν το δέντρο δεν φορτώνει στο BehaviorTree.CPP, ή ο visual checker απαντά unclear και δεν βγαίνει απόφαση, η εικόνα μετράει ως λάθος.
- Δεν την πετάμε. Αλλιώς μια μέθοδος θα μπορούσε να «κερδίζει» απλώς επειδή απέχει στις δύσκολες περιπτώσεις ή βγάζει άκυρα δέντρα, γιατί θα βαθμολογούνταν μόνο στις εύκολες.

4. 3 seeds
- Η παραγωγή γίνεται με sampling (temperature 0.7), οπότε κάθε τρέξιμο βγάζει διαφορετικό δέντρο.
- Τρέχουμε όλο το πείραμα με 3 διαφορετικά random seeds και, για κάθε εικόνα, παίρνουμε τον μέσο όρο τους. Έτσι το αποτέλεσμα δεν κρέμεται από ένα τυχερό ή άτυχο δέντρο.

5. Task-level bootstrap CIs
- Το CI είναι το 95% διάστημα εμπιστοσύνης, π.χ. B−A = +0.06 [0.01, 0.11].
- Το bootstrap κάνει resample tasks, όχι εικόνες: διαλέγει τυχαία ≈28 tasks με επανάθεση, παίρνει όλες τις εικόνες τους, υπολογίζει τη διαφορά, και το επαναλαμβάνει 10.000 φορές. Τα όρια του CI είναι το 2.5% και το 97.5% αυτής της κατανομής.
- Γιατί ανά task: οι εικόνες του ίδιου task μοιράζονται το ίδιο δέντρο και την ίδια σκηνή, άρα δεν είναι ανεξάρτητες. Αν κάναμε resample εικόνες, το CI θα έβγαινε ψεύτικα στενό. Γι' αυτό και το εύρος του CI το καθορίζει ο αριθμός των tasks (≈28), όχι τα seeds.

6. Holm correction
- Κάνουμε δύο κύρια τεστ, B vs A και B vs C. Το καθένα στο 5% έχει 5% πιθανότητα για ψευδώς «σημαντικό» αποτέλεσμα, και με δύο τεστ η πιθανότητα να βγει τουλάχιστον ένα ψευδές φτάνει περίπου το 10%.
- Η Holm ταξινομεί τα p-values. Το μικρότερο το ελέγχει στο 0.05/2 = 0.025 και, αν περάσει, το επόμενο στο 0.05. Έτσι το συνολικό ποσοστό ψευδών ευρημάτων μένει στο 5%.

Συνοπτικά, η λεζάντα λέει: η μετρική δεν ξεγελιέται από ανισορροπία κλάσεων ή αποχές, η τυχαιότητα της παραγωγής εξομαλύνεται με 3 seeds, και η αβεβαιότητα υπολογίζεται σωστά για εξαρτημένα δεδομένα και πολλαπλά τεστ.

----


Εξηγήσεις για τις διαφάνειες 8–11 (δεν άλλαξα τίποτα)

1. Η εικόνα συνολικά

Το ερώτημα που απαντά το σύστημα για κάθε παράδειγμα είναι:

▎ «Το ρομπότ προσπάθησε να κάνει το βήμα Χ. Βλέποντας αυτή την εικόνα, πρέπει να συνεχίσει (Continue) ή να διορθώσει (Recover);»

Άρα κάθε παράδειγμα είναι μια τριάδα: (εικόνα, βήμα, σωστή απάντηση).

Οι εικόνες χρησιμοποιούνται σε δύο ρόλους:
- Την ώρα που τρέχει το δέντρο: το VisualCheck κοιτάζει την εικόνα και απαντά yes/no/unclear. Αυτό το έχεις καταλάβει σωστά.
- Για να μετρήσουμε αν το δέντρο αποφασίζει σωστά: χρειαζόμαστε εικόνες για τις οποίες ξέρουμε ήδη τη σωστή απάντηση. Το data preprocessing υπάρχει για να φτιάξει αυτές τις εικόνες με τις απαντήσεις τους.
┌────────────┬───────────────────────────────────────────────────────────────────────────────────────────────────┬────────────────────┐
│            │                                              Τι λέει                                              │   Σε τι επίπεδο    │
├────────────┼───────────────────────────────────────────────────────────────────────────────────────────────────┼────────────────────┤
│ ViFailback │ Πέτυχε ή απέτυχε το επεισόδιο; Ποιο subtask απέτυχε; Σε ποιο καρέ ξεκίνησε η αποτυχία (keyframe); │ ανά επεισόδιο      │
├────────────┼───────────────────────────────────────────────────────────────────────────────────────────────────┼────────────────────┤
│ Δικά μας   │ Continue ή Recover                                                                                │ ανά (εικόνα, βήμα) │
└────────────┴───────────────────────────────────────────────────────────────────────────────────────────────────┴────────────────────┘

----


Πού χρησιμοποιούν εικόνα
Multimodal-BT (Battistini, Izzo et al.): Μόνο στην
παραγωγή: εικόνα + εντολή → BT
VLM-driven BT (Wake et al.): Και στην
εκτέλεση: οι συνθήκες του δέντρου
ελέγχονται πάνω σε εικόνες την ώρα που
τρέχει
2. Data preprocessing, βήμα-βήμα

#: 1
Βήμα: Λήψη μεμονωμένων frames από το
annotated_data/ (περίπου 300 MB, όχι τα 513
 GB HDF5)
Ποιος: script
Έλεγχος από άνθρωπο: —
────────────────────────────────────────
#: 2
Βήμα: Καθαρισμός: αφαίρεση των 9 επεισοδίων
που είναι και στα δύο splits, μετονομασία
αρχείων σε hash (τα ονόματα προδίδουν
keyframes)
Ποιος: script
Έλεγχος από άνθρωπο: —
────────────────────────────────────────
#: 3
Βήμα: Scene Analysis: ο teacher (Nemotron 3.5
Super VL) παίρνει εντολή + λίστα υποστόχων +
3×3 sheet με 9 frames και δίνει YAML με macro-steps και
expected_end_state
Ποιος: teacher
Έλεγχος από άνθρωπο: Ναι, οπτικός έλεγχος του
YAML (περίπου 30 λεπτά)
────────────────────────────────────────
#: 4
Βήμα: Programmatic validator: κάθε υποστόχος
σε ακριβώς ένα macro-step, σωστή σειρά
Ποιος: script
Έλεγχος από άνθρωπο: —
────────────────────────────────────────
#: 5
Βήμα: Παραγωγή υποψήφιων παραδειγμάτων
(εικόνα, macro-step, label) με τους κανόνες
 R1–R3 από τα annotations του ViFailback
Ποιος: script
Έλεγχος από άνθρωπο: —
────────────────────────────────────────
#: 6
Βήμα: Accept/reject κάθε dev και test
παραδείγματος. Απορρίπτεις αν δεν φαίνεται
καθαρά ή αν το label είναι λάθος. Labels
δεν αλλάζεις ποτέ
Ποιος: εσύ
Έλεγχος από άνθρωπο: Ναι, όλα (+ 20% από
δεύτερο annotator, Cohen's κ)
────────────────────────────────────────
#: 7
Βήμα: Splits: dev (περίπου 150–250), test
(περίπου 200, 50/50), test-unseen (τα 5
tasks που υπάρχουν μόνο στο benchmark).
Πάγωμα των test IDs με SHA-256
Ποιος: script
Έλεγχος από άνθρωπο: —

Υπενθύμιση για τους κανόνες: R1 = τελευταίο frame αποτυχημένου επεισοδίου, label 1. R2 = τελευταίο frame επιτυχημένου, label 0. R3 = failure keyframe, με macro-step το προηγούμενο από αυτό που απέτυχε, label 0.

Το expected_end_state του teacher δεν το βλέπουν οι A–C, γιατί θα ήταν έτοιμη η συνθήκη. Χρησιμοποιείται μόνο ως αφετηρία για το D.

3. Πού χρειάζεται ανθρώπινος έλεγχος

4. Έξοδος του teacher (YAML): ναι, γρήγορο.
5. Κάθε dev/test παράδειγμα: ναι, είναι η μεγαλύτερη δουλειά. Τα labels του test βγαίνουν από τα ανθρώπινα annotations του ViFailback, όχι από τον teacher.
6. Συνθήκες του D: τις γράφεις εσύ, με βάση μόνο τα dev.
7. 30 συνθήκες με τυφλή βαθμολόγηση: σχετική / απαντήσιμη / σωστή πολικότητα.
8. Critic (νέο): δες με το μάτι περίπου 15–20 feedback του critic στο dev, στις εβδομάδες 5–7. Ελέγχεις αν εντοπίζει το πραγματικό πρόβλημα και αν η αναθεώρηση ακολουθεί το feedback. Μετά τον αφήνεις να δουλέψει μόνος του.

   Δύο προσοχές για το 5:
   - Όχι σε test δεδομένα, και όχι αλλαγές στο prompt του critic μετά το πάγωμα (εβδ. 8). Αλλιώς ο critic κουρδίζεται στο αποτέλεσμα.
   - Αυτός ο έλεγχος είναι sanity check, όχι αξιολόγηση. Το αν ο critic βοηθά το απαντούν αυτόματα τα B−A και B−C. Οι κατηγορίες της §8.4 (διόρθωσε / χάλασε / καμία αλλαγή / άκυρη αναθεώρηση) μετριούνται κι αυτές αυτόματα από τις αποφάσεις στο dev.


---


Αυτό που κάνουμε:
- Κύρια μέτρηση (αυτόματη): τρέχεις το δέντρο σε κάθε test εικόνα και συγκρίνεις την απόφαση με το label (balanced accuracy). Αυτό είναι αντικειμενικό και κλιμακώνεται.
- D = χειροκίνητο reference, όχι ground truth. Χρησιμεύει μόνο για να χωρίσουμε τα λάθη: αν το D αποφασίζει σωστά εκεί που η μέθοδος κάνει λάθος, φταίει η συνθήκη ή η σύνδεση. Αν κάνει λάθος και το D, φταίει η αντίληψη.
----

# Supplementary Material
**Can Small VLMs Write Useful Visual Conditions for Behavior Trees?**
Marina Fragkouli — Artificial Intelligence and Learning Systems Laboratory (AILS), NTUA

This document explains the proposal with small worked examples. Section numbers in brackets refer to the main proposal.

**Thematic area:** Multimodal and Vision-Language Models. A robot acts on the VLM's yes/no answers, so the project studies whether those answers, and the decisions built on them, rest on visual evidence rather than on wording or language priors (S7.5, S7.6).

- S1. Behavior Trees in one page
- S2. The trees in this project: correct, wrong condition, wrong wiring, and how the generator writes them (JSON slots)
- S3. Free-form visual conditions and the fixed VisualCheck model
- S4. The critic: what it sees, what the parser adds, and what it returns
- S5. Data pipeline, labels and augmentation
- S6. Methods A–D and the sampling seeds
- S7. Metrics and statistics with toy numbers, the wording analysis, the grounding check and trace figures
- S8. Decision gates, fallback plan and the QLoRA option
- S9. Glossary

---

## S1. Behavior Trees in one page

A Behavior Tree (BT) is a tree that is **ticked** from the root many times per second. Every node that receives a tick returns one of three statuses: **SUCCESS**, **FAILURE** or **RUNNING**.

| Node      | Symbol | Rule                                                                                                                                        |
| --------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Sequence  | →      | Ticks children left to right. Stops and returns FAILURE at the first child that fails. SUCCESS only if all succeed. ("do all of these")     |
| Fallback  | ?      | Ticks children left to right. Stops and returns SUCCESS at the first child that succeeds. FAILURE only if all fail. ("try until one works") |
| Inverter  | ¬      | Has one child. Turns SUCCESS into FAILURE and vice versa.                                                                                   |
| Condition | (oval) | Checks something, never changes the world. Returns SUCCESS or FAILURE.                                                                      |
| Action    | (box)  | Does something. May return RUNNING while it is still working.                                                                               |

**Example: picking up a ball** (adapted from the classic textbook example of Colledanchise and Ögren).

At the top level the task is just a sequence of three actions:

```mermaid
flowchart TD
    S["→ Sequence"] --> F["Find Ball"]
    S --> P["Pick Ball"]
    S --> PL["Place Ball"]
```

"Pick Ball" can itself be expanded into a sub-tree. Each Fallback first **checks** whether the goal already holds and only **acts** if it does not:

```mermaid
flowchart TD
    S["→ Sequence"] --> F["Find Ball"]
    S --> PB["→ Sequence (Pick Ball)"]
    S --> PL["Place Ball"]
    PB --> FB1["? Fallback"]
    PB --> FB2["? Fallback"]
    FB1 --> C1(["Ball Close?"])
    FB1 --> A1["Approach Ball"]
    FB2 --> C2(["Ball Grasped?"])
    FB2 --> A2["Grasp Ball"]
```

**One tick, step by step** (ball is far away, not grasped):

1. Root Sequence ticks *Find Ball* → SUCCESS, moves on to *Pick Ball*.
2. First Fallback ticks condition *Ball Close?* → FAILURE, so it tries the next child, *Approach Ball* → RUNNING.
3. RUNNING travels up; the tree waits. On later ticks, once the ball is close, *Ball Close?* returns SUCCESS and the Fallback skips *Approach Ball*.
4. The same pattern repeats for *Ball Grasped?* / *Grasp Ball*, then *Place Ball* runs.

**Why BTs for robots:** the decision logic is explicit (you can read which check leads where), modular (sub-trees can be reused), and BehaviorTree.CPP, the BT engine used in ROS 2, loads them directly from XML.

---

## S2. The trees in this project

We do **not** build full task trees. For each macro-step (e.g., "place the orange block into the bowl") the model generates one small **check tree** that runs after the step and chooses one of two outcomes:

- `ContinueTask`: the step succeeded, go on.
- `RequestRecovery`: the step failed, ask for recovery (logged only; no recovery is executed).

Allowed nodes: `Sequence`, `Fallback`, `Inverter`, `VisualCheck`, `ContinueTask`, `RequestRecovery`. At most 3 `VisualCheck` nodes.

### S2.1 A correct tree

```mermaid
flowchart TD
    FB["? Fallback"] --> SQ["→ Sequence"]
    FB --> RR["RequestRecovery"]
    SQ --> VC(["VisualCheck: the orange block is inside the pink bowl"])
    SQ --> CT["ContinueTask"]
```

```xml
<root BTCPP_format="4">
  <BehaviorTree ID="CheckStep">
    <Fallback>
      <Sequence>
        <VisualCheck condition="the orange block is inside the pink bowl"/>
        <ContinueTask/>
      </Sequence>
      <RequestRecovery/>
    </Fallback>
  </BehaviorTree>
</root>
```

How to read it: if the check says **yes**, the Sequence continues to `ContinueTask`. If it says **no**, the Sequence fails, and the Fallback tries its second child, `RequestRecovery`.

### S2.2 Three things the generator decides

| Choice | Meaning | Example |
|---|---|---|
| **Wording** | The text of each condition | "the block is visible" vs "the block is inside the bowl" |
| **Composition** | How several checks combine | all must hold (`Sequence`) or one is enough (`Fallback`) |
| **Wiring (polarity)** | Which branch a **yes** leads to | yes → `ContinueTask`, or yes → `RequestRecovery` (directly or via `Inverter`) |

"Wiring" in the proposal means composition + polarity: how the result of the condition is connected to the two decisions.

### S2.3 Same images, four trees

Two head-camera images for the step "place the orange block into the bowl":

- **I1**: the block is inside the bowl → step achieved, correct decision `ContinueTask` (y = Continue).
- **I2**: the block lies next to the bowl (as in ViFailback episode 62) → step failed, correct decision `RequestRecovery` (y = Recover).

Assume the VisualCheck model answers every question correctly.

| Tree | Condition | I1: answer → decision | I2: answer → decision |
|---|---|---|---|
| **Correct** (S2.1) | "the block is inside the bowl" | yes → Continue ✅ | no → Recovery ✅ |
| **Wrong condition** | "the block is visible" | yes → Continue ✅ | yes → Continue ❌ |
| **Wrong wiring** | "the block is outside the bowl", yes → Continue | no → Recovery ❌ | yes → Continue ❌ |
| **Fixed with Inverter** | "the block is outside the bowl", wrapped in `Inverter` | no → inverted → Continue ✅ | yes → inverted → Recovery ✅ |

The wrong-wiring tree:

```mermaid
flowchart TD
    FB["? Fallback"] --> SQ["→ Sequence"]
    FB --> RR["RequestRecovery"]
    SQ --> VC(["VisualCheck: the block is OUTSIDE the bowl"])
    SQ --> CT["ContinueTask"]
    VC -. "yes = failure, but leads to Continue" .-> CT
```

The repaired tree with an `Inverter`:

```mermaid
flowchart TD
    FB["? Fallback"] --> SQ["→ Sequence"]
    FB --> RR["RequestRecovery"]
    SQ --> INV["¬ Inverter"]
    SQ --> CT["ContinueTask"]
    INV --> VC(["VisualCheck: the block is outside the bowl"])
```

**Important.** Episode 62 is a real failure in ViFailback. The *wrong condition* and *wrong wiring* trees are **illustrative error types we expect**, not errors already reported in the two base papers. How often they actually happen is exactly what RQ1 and RQ4 measure. The wrong-condition tree is still right on I1, which is why these errors are easy to miss without testing on failures.

### S2.4 How the generator writes a tree: JSON slots compiled to XML

Izzo et al. report that, without fine-tuning, no base model produced a valid BehaviorTree.CPP tree. Instead of training, the generator here does **not** write XML. After a short analysis it fills three slots, and a script turns them into XML with the 6 allowed nodes:

```json
{
  "analysis": "target: orange block; destination: pink bowl; end state: block in bowl",
  "composition": "all",
  "checks": [
    {"condition": "the orange block is outside the pink bowl", "true_means": "failure"}
  ]
}
```

| Slot | Values | Compiled to |
|---|---|---|
| `condition` (≤ 3) | free text | one `VisualCheck` each |
| `true_means` | `success` / `failure` | `failure` → the check is wrapped in an `Inverter` |
| `composition` | `all` / `any` | `Sequence` / `Fallback` of the checks, then `ContinueTask`; `RequestRecovery` as the alternative branch |

The example above compiles to the "Fixed with Inverter" tree of S2.3. If the model had written `"true_means": "success"`, it would compile to the wrong-wiring tree: **syntax errors become impossible, but wording, composition and polarity errors stay possible**, and these are what RQ2–RQ4 measure.

A **parser** checks the slots (fields present, ≤ 3 checks, allowed values), the compiled XML and that BehaviorTree.CPP loads it. Nothing is repaired.

**RQ1 still measures free XML.** In a separate run (candidate #1 of every (task, macro-step)), the generator writes XML directly, and we only count how often it is valid. A result near 0% would confirm Izzo et al. and is reported as a finding.

---

## S3. Free-form visual conditions and the fixed VisualCheck model

**Free-form** means the condition is ordinary text written by the model, not a choice from a fixed list of detector predicates.

| Fixed predicate (classic) | Free-form condition (this project, as in Wake et al.) |
|---|---|
| `is_inside(block, bowl)`, needs a detector trained for exactly that | "the orange block is inside the pink bowl" |
| New situation → new detector | New situation → new sentence |

Wake et al. call this **self-prompting**: the text the model wrote at generation time becomes part of the prompt at run time.

**How a `VisualCheck` is evaluated.** The condition is inserted into one fixed template together with the image:

```text
[image]
Look at the image. Is the following statement true?
Statement: "the orange block is inside the pink bowl"
Answer with one word: yes, no, or unclear.
```

We do not let the model write a free answer. We read the probabilities of the next token:

| Token | Probability |
|---|---|
| yes | 0.81 |
| no | 0.15 |
| unclear | 0.04 |

→ answer **yes**, with p_yes = 0.81. One forward pass, always a valid answer, and deterministic (same input → same output). `unclear` is logged as an abstention.

**"Fixed VisualCheck model"** means that this VisualCheck model (same Qwen2.5-VL-3B model, same template, same image resolution) is **identical for all methods A–D**. Methods differ only in the trees they produce, so any difference in decisions comes from the conditions and wiring, not from the VisualCheck model.

---

## S4. The critic

The critic is **the same local Qwen2.5-VL-3B with a different prompt**. It uses **no knowledge base** and no external model. Its extra information is an execution report: what the candidate tree decided on a few **development (dev) images** whose correct answer we already know. The **parser** adds two exact inputs (S4.1).

```mermaid
flowchart LR
    G["Generator: JSON slots"] --> V{"Parser: valid slots, compiled XML loads in BehaviorTree.CPP?"}
    V -- "no: error message" --> G2
    V -- "no, after 2 rounds" --> K["Keep last valid tree"]
    V -- yes --> R["Run tree on 2-4 dev images of the same task and macro-step"]
    V -- yes --> TT["Parser: truth table of the tree"]
    TT --> C
    R --> C["Critic: reads conditions, truth table, decisions and dev labels"]
    C -- "no problem found" --> D["Final tree"]
    C -- "JSON feedback" --> G2["Generator revises the tree"]
    G2 --> V
```

At most 2 feedback rounds. The critic **never** sees test images or test labels.

**Example critic input** (text, no pixels):

```text
Instruction: pick the orange block and place it into the microwave
Macro-step: place the orange block into the bowl
Candidate condition: "the orange block is visible" (yes -> ContinueTask)

Truth table (from the parser):
  visible=yes -> ContinueTask
  visible=no  -> RequestRecovery

Dev results:
  dev_1  answer=yes  decision=ContinueTask  correct=ContinueTask     OK
  dev_2  answer=yes  decision=ContinueTask  correct=RequestRecovery  WRONG
  dev_3  answer=yes  decision=ContinueTask  correct=RequestRecovery  WRONG
  dev_4  answer=yes  decision=ContinueTask  correct=ContinueTask     OK
```

**Example critic output:**

```json
{
  "problem": "The condition is true on both successful and failed dev images.",
  "cause": "It checks visibility, not the end state of the macro-step.",
  "fix": "Check whether the orange block is inside the pink bowl."
}
```

The generator then writes a new tree, which is validated and tested again.

**Why dev images and not just reading the XML?** Without a signal from outside the model, self-correction often does not help (Huang et al., ICLR 2024). Running the tree on labelled dev images gives the critic concrete evidence ("dev_2 failed but the tree continued").

### S4.1 What the parser gives the critic

1. **Truth table.** With ≤ 3 checks there are at most 2³ = 8 yes/no combinations. `bt_replay` ticks the tree once for each and lists the decision. A 3B model is weak at following `Inverter` and `Fallback` by itself; the truth table states exactly where each answer leads. So **wiring is read, not guessed**, and the critic spends its effort on what needs judgement: is the condition about the end state of the step, and can the head camera see it?
2. **Error messages.** If a revision is invalid, the generator gets the parser's message (e.g., "4 checks, at most 3 allowed", "`true_means` must be success or failure") instead of silence. After 2 rounds the last valid tree is kept.

**Fairness with C (best-of-N).** The truth table is computed from the tree itself, so it adds no information that C does not have; B and C still see the same dev images and labels. Error messages help B recover invalid revisions, while C simply drops invalid candidates; slot validity is reported per method so this difference is visible.

---

## S5. Data pipeline, labels and augmentation

### S5.1 Pipeline

```mermaid
flowchart TD
    A["ViFailback episodes (frames + episode annotations)"] --> B["MobileNetV2 embeddings + K-center greedy: 9 distinct frames"]
    B --> C["3x3 frame sheet"]
    C --> D["Teacher (GPT model): Scene Analysis YAML with macro-steps"]
    D --> E{"Validator: every subtask in exactly one macro-step, in order"}
    E --> F["Eye check of every YAML"]
    F --> G["Label rules R1-R3"]
    G --> H["Eye audit: accept or reject each example"]
    H --> I["Dev / Test / Test-unseen splits, test IDs frozen with SHA-256"]
    F --> J["Augmentation: structural + lexical (dev only)"]
    J --> K["Checked by bt_replay and by eye"]
```

Where each model runs:

| Model | Where | When | Role |
|---|---|---|---|
| MobileNetV2 | local, light (≈14 MB) | preparation, once | frame selection only |
| Teacher (GPT model) | API (or a local 7B model) | preparation, once | macro-steps and paraphrases; always checked by eye |
| Qwen2.5-VL-3B | local | the system under test | generator, critic, VisualCheck model |

### S5.2 Scene Analysis example (teacher output)

```yaml
task: pick_orange_block_place_into_microwave
macro_steps:
  - step: "place the orange block into the bowl"
    subtasks: [1, 2, 3, 4]
    target: "orange block"
    destination: "pink bowl"
    expected_end_state: "the orange block is inside the pink bowl"
  - step: "open the microwave door"
    subtasks: [5, 6]
```

The `expected_end_state` is **never shown** to methods A–C (it would hand them the answer). It is only a starting point for the hand-written reference conditions of method D.

### S5.3 Label rules, worked example

Task: block into bowl → open microwave → bowl into microwave → close microwave. In one failed episode, the failure happens during "open the microwave door".

| Rule | Episode | Macro-step g | Image I | y | Why |
|---|---|---|---|---|---|
| R1 | failed | "open the microwave door" (the one that failed) | last frame | Recover | The door is still closed at the end |
| R2 | successful | last macro-step | last frame | Continue | Everything was achieved |
| R3 | failed | "place the block into the bowl" (the one before) | failure keyframe | Continue | The previous step was done before the failure started |

The three rules give **two** classes, not three: R1 gives Recover, while R2 and R3 both give Continue. R3 is needed for two reasons:

1. **Balance.** The benchmark has only 55 successful episodes, so R1 and R2 alone would give far more Recover than Continue examples. R3 adds Continue examples from failed episodes and brings the test set close to 100/100.
2. **Harder examples.** An R3 image comes from the same scene and episode as an R1 image. A condition cannot score well by noticing that a scene "looks failed": in the same episode the answer is Continue for "place the block into the bowl" and Recover for "open the microwave door", so it must check the specific step.

Because R2 and R3 are different kinds of Continue, accuracy is also reported **per rule**. Good results on R2 but poor ones on R3 would show that decisions follow the scene, not the step. Balanced accuracy handles any imbalance that remains.

Every example is accepted or rejected by eye; a label is never changed, only rejected (e.g., the arm hides the bowl). For R3 the check is that the previous step is visibly complete in the failure keyframe.

### S5.4 Splits

```mermaid
flowchart LR
    T["Train split: 104 tasks"] --- O["81 train-only tasks"]
    T --- SH["23 shared tasks"]
    B["Benchmark split: 28 tasks"] --- SH
    B --- U["5 benchmark-only tasks"]
```

- **Dev** (≈200 examples): from the train split.
- **Test** (≈200 examples): from the 28 benchmark tasks.
- **Test-unseen**: the 5 benchmark-only tasks (no dev data from the same task).
- 9 episodes that appear in both splits are removed.

### S5.5 Augmentation (adapted from Izzo et al.)

| Type | In Izzo et al. | Here | Check |
|---|---|---|---|
| Structural | Add a `RetryUntilSuccessful` and update the instruction | Rewrite a reference tree into an **equivalent** tree (negated condition + `Inverter`, swapped branches) | `bt_replay` must give identical decisions on all dev images |
| Lexical | Replace action names with synonyms (GRASP → GRAB) | Paraphrase conditions ("inside the bowl" → "in the bowl") | Eye check; the VisualCheck model should give the same answer to both |

Augmented items are never training data and never test labels. They have two uses: on **dev**, to test `bt_replay` and the VisualCheck model; and, applied to D's hand-written conditions, as the **controlled wording test** of RQ4 (S7.5).

---

## S6. Methods A–D and the seeds

| Method | What it does | Generator calls |
|---|---|---|
| **A** single | One candidate tree (#1) | 1 |
| **B** critic | Starts from #1, up to 2 rounds of critic → revision | ≤ 3 (+ ≤ 2 critic) |
| **C** best-of-N | Candidates #1..#3, keep the one with the best dev balanced accuracy; no feedback | N = 3 (same generator calls as B) |
| **D** reference | Tree written by hand | — |

**Why C matters.** B makes more calls and sees dev data. If B beats A, it could just be "more tries + dev data". C gets the same tries and the same dev data, but no feedback. If B ≈ C, the feedback adds nothing; if B > C, it does.

**Seeds.** Generation uses sampling (temperature 0.7), so the same prompt can give different trees. A **random seed** fixes the random draws, making each run reproducible. We repeat everything with 3 different sampling seeds and average, so a result does not depend on one lucky or unlucky draw. Three are enough because the confidence intervals are set mainly by the ≈ 28 tasks (S7.3), not by the seeds; this halves the final GPU time and fits the 13-week plan. The seeds have nothing to do with the SHA-256 hashes, which only anonymise file names and freeze the list of test IDs. The VisualCheck model needs no seed (it is deterministic).

---

## S7. Metrics and statistics with toy numbers

### S7.1 Balanced accuracy

Out of 100 **Recover** cases (failures), the tree requests recovery on 80 → rec_R = 0.80. Out of 100 **Continue** cases (successes), it continues on 60 → rec_C = 0.60.

Balanced accuracy = ½ (rec_R + rec_C) = ½ (0.80 + 0.60) = **0.70**.

It weighs failures and successes equally, so a tree that always says "recovery" gets 0.50, not a misleadingly high score. Invalid trees and abstentions count as errors.

### S7.2 Holm correction

We run two main tests: B vs A and B vs C. Each test at the 5% level has a 5% chance of a false "significant" result; with two tests, the chance of at least one false finding rises towards 10%. Holm keeps it at 5%:

1. Sort the p-values: e.g., 0.01 (B vs A), 0.04 (B vs C).
2. Smallest must be < 0.05 / 2 = 0.025 → 0.01 passes ✅
3. Next must be < 0.05 / 1 = 0.05 → 0.04 passes ✅
4. If a step fails, it and all later tests are not significant.

In code: `statsmodels.stats.multitest.multipletests(pvals, method="holm")`.

### S7.3 Task-level cluster bootstrap confidence interval

We have ≈200 test images but only ≈28 tasks. Images of the same task share the scene and the same tree, so they are **not independent**: treating them as 200 independent points would make the results look more certain than they are.

The bootstrap estimates uncertainty by resampling **tasks**, not images:

1. Draw 28 tasks at random **with replacement** (some appear twice, some not at all).
2. Take all images of the drawn tasks and compute the difference, e.g., balanced accuracy of B minus A.
3. Repeat 10,000 times → 10,000 differences.
4. The middle 95% of them (2.5th to 97.5th percentile) is the 95% confidence interval.

Example: B − A = +0.06, 95% CI [+0.01, +0.11] → B is better. If the CI were [−0.02, +0.12] (it contains 0), the result would be reported as inconclusive.

### S7.4 Error decomposition (RQ4)

For every wrong decision of a method X on an image:

- If the hand-written reference D is **right** on that image → the problem was X's **condition or wiring**.
- If D is **also wrong** → even a good condition fails, so the problem is the VisualCheck model's **perception**.

### S7.5 Wording analysis (RQ4)

The question "how does wording affect decisions?" is answered in two ways. Correlation is not used: the outcome is right/wrong and the wording features are categories.

**(1) Descriptive: accuracy per tag.** Every generated condition (methods A–C) gets tags:

| Tag | Values | Source |
|---|---|---|
| Content | end state ("block inside the bowl") / visibility only ("block is visible") / other | teacher model, blind to method and outcome; checked by eye on the 30 blind-rated conditions |
| Negation | yes / no | teacher model, same check |
| Number of checks | 1 / 2 / 3 | read from the JSON slots |

Balanced accuracy is reported per tag with the task-level bootstrap CI (S7.3). Toy example: end-state conditions 0.74 [0.66, 0.81], visibility-only 0.55 [0.47, 0.63].

This shows **association, not cause**: the model chooses its own wording, so hard tasks may also attract poor conditions.

**(2) Controlled: change one thing.** Each hand-written D condition is rewritten into variants that change **only** the wording. Image, VisualCheck model and everything else stay fixed:

| Variant | Example for "the block is inside the bowl" | What it isolates |
|---|---|---|
| V0 original | "the block is inside the bowl" | reference |
| V1 paraphrase | "the block is in the bowl" | sensitivity to surface wording |
| V2 negation + `Inverter` | "the block is not inside the bowl", wrapped in `Inverter` (same logic) | handling of negation |
| V3 visibility only | "the block is visible" | checking presence instead of the end state |

For each variant, on the **same test images**, we report the change in balanced accuracy against V0 (paired, task-level bootstrap CI) and the **flip rate**, i.e. the share of images whose decision changes. Because only the wording changes, a difference is caused by the wording.

The variants are written from D's conditions only (no test images seen), checked by eye (V1 and V2 must mean the same as V0), and fixed in the week-8 protocol freeze. Cost: about 2,000 extra image checks, one forward pass each.

### S7.6 Grounding check (RQ4)

A VLM can answer "yes, the block is inside the bowl" because the question sounds likely, not because it looked. To test this, each hand-written D condition is also run on two **counterfactual images** of the same size:

| Image | What it is | Expected if the model looks |
|---|---|---|
| Original | the real test frame | the correct answer |
| Blank | a uniform grey image | "unclear", or an answer that differs from the original |
| Mismatched | a frame from another task, with no block or bowl | "no" or "unclear" |

We report, per condition type, the **unchanged-answer rate**: the share of images where the answer stays the same on the blank or mismatched image. A high rate means the answer comes from the text (a language prior), not the image. Conditions with a high rate are also checked in the RQ4 error split: a "perception error" there may in fact be a grounding failure.

Toy example: on 200 test images, "the block is inside the bowl" keeps its answer on 12% of blank images but "the block is visible" keeps it on 41%, so the visibility check leans on the prior.

Cost: about 2 × 1,000 extra image checks, cached like all others. The counterfactual images and their pairing are fixed in the week-8 freeze.

### S7.7 Trace figures

A small Python script reads a tree's XML and the per-node log of `bt_replay` and draws, with Graphviz, the tree beside the image. Nodes on the path taken are coloured, and each `VisualCheck` shows its yes/no/unclear answer. Typical figures:

- ViFailback episode 62 with the wrong wiring ("block outside the bowl", True → `ContinueTask`), before and after the critic.
- One condition error and one perception error from S7.4.

Check: the drawn path must match the `bt_replay` log on every figure.

---

## S8. Decision gates, fallback plan and the QLoRA option

### S8.1 Gates

A gate is a checkpoint with a measurable criterion. Pass → continue. Fail → apply the fallback decided in advance.

| Gate | When | Criterion |
|---|---|---|
| G0 | week 1 | Qwen2.5-VL-3B runs locally with < 7 GB VRAM |
| G1 | week 2 | ≥ 150 valid test examples after the eye audit |
| G2 | week 2 | VisualCheck model with hand-written conditions (D): dev balanced accuracy ≥ 0.65 |
| G3 | week 4 | ≥ 90% valid JSON slots on dev |
| G4 | week 8 | All methods run end to end on dev; protocol frozen |

The gates come one week earlier than in a 16-week plan, so that the fallback for G2 (a 7B VisualCheck model) can be decided by the end of week 2.

### S8.2 Fallback ladder for the generator

JSON slots (S2.4) are the **main path from the start**, so the syntax problem reported by Izzo et al. is removed by design and no longer needs a ladder of fixes.

```mermaid
flowchart TD
    S["Week 4: valid JSON slots on dev"] -->|"at least 90%"| OK["Continue as planned"]
    S -->|"below 90%"| F1["3 examples in the prompt"]
    F1 -->|"still below 90%"| F2["Grammar-constrained decoding of the slot schema"]
    OK --> Q{"Trees valid but A near chance while D passes G2?"}
    Q -->|yes| M["Swap generator and critic: Qwen2.5-VL-7B 4-bit or Qwen3-VL-4B"]
    M -->|"still fails"| RQ["Report as RQ1/RQ4 findings"]
```

**Grammar-constrained decoding** restricts the model *while it writes*: at each step only tokens that keep the output valid against the slot schema are allowed, so an invalid output cannot be produced. The parser, by contrast, checks the output *after* it is written.

These steps fix only the syntax. The model still chooses condition wording, composition and polarity, which RQ2–RQ4 measure. All fallbacks are decided on dev, before the week-8 freeze, applied to all methods and reported. A free-XML validity near 0% needs no fallback: it is reported as an RQ1 finding.

### S8.3 QLoRA on the laptop: minimum changes from Izzo et al.

QLoRA is **outside the 13-week plan** and is kept here as a possible extension; the "All fail" row of the fallback table only points here, it does not trigger a training run. It is not needed for the syntax problem, which the JSON slots solve, and it would cost ≈ 3–4 weeks, mostly to write and eye-check teacher trees with visual conditions as training data. If used, the research question becomes "does the critic help on top of a fine-tuned generator?". The adapter released by Izzo et al. was trained on linear action trees without `VisualCheck` or `RequestRecovery`, so it is not expected to help directly.

| Setting | Izzo et al. (NVIDIA L4, 24 GB) | This laptop (RTX 4060, 8 GB) |
|---|---|---|
| Base weights | 4-bit NF4 | same |
| LoRA rank / alpha / dropout | 16 / 16 / 0 | same |
| LoRA targets | all linear layers, incl. vision encoder and projector | same; if out of memory, freeze the vision encoder |
| Adapter precision | bfloat16 | same (supported by the RTX 4060) |
| Batch size | 16 | 1, with 16 gradient-accumulation steps (same effective batch) |
| Learning rate / epochs | 2e-4 / 3 | same |
| Extra memory savers | — | gradient checkpointing, paged 8-bit AdamW, capped image resolution |

These are estimates: peak memory ≈ 5–7 GB for the 3B model, and a few hours per training run. They are verified at G0 before any decision.

**Training data without leakage.** Only the **81 train-only tasks**, which never appear in the benchmark. Training targets are teacher-written trees checked by eye; test labels stay human.

---

## S9. Glossary

| Term | Meaning |
|---|---|
| Macro-step | A step of the instruction with a visible end state ("place the block into the bowl"), made by grouping the dataset's fine-grained subtasks |
| Dev set | Labelled images used for prompt design, the critic and best-of-N selection; never used for final results |
| Test set | Images used only once, for the final results |
| Abstention | The VisualCheck model answered "unclear", timed out or failed; counted as an error |
| `bt_replay` | Our C++ tool that loads each tree in BehaviorTree.CPP and ticks it on each image, using cached VisualCheck model answers; logs each node's status for the trace figures |
| ROS 2 demo | The same trees run through ROS 2 on a test subset: images published on a topic, the model as a `/visual_check` service, mock actions logging the decision; must agree 100% with `bt_replay` |
| JSON slots | The generator's output: condition texts, polarity (`true_means`) and composition; a script compiles them into XML (S2.4) |
| Parser | Checks slots, compiled XML and BehaviorTree.CPP loading after generation; gives the critic the truth table and error messages (S4.1) |
| Truth table | The tree's decision for every yes/no combination of its checks (≤ 8 rows) |
| Wording test | D's conditions rewritten into variants that change only the wording (paraphrase, negation + `Inverter`, visibility only), run on the same test images (S7.5) |
| Flip rate | Share of images whose decision changes between two versions of a condition |
| Grounding check | D's conditions run on a blank and on a mismatched image; an answer that does not change reveals a language prior (S7.6) |
| Trace figure | The tree drawn beside an image, with the path taken and each check's answer coloured (S7.7) |
| Grammar-constrained decoding | Restricts the model's tokens during generation so the output always matches the schema (fallback only, S8.2) |
| Coverage | Share of examples that received a valid continue/recover decision |
| AUROC | How well p_yes separates success from failure images, independent of a threshold |
| Protocol freeze | Prompts, thresholds, metrics and tests saved in a git tag before any test run, so nothing is tuned on the test set |
