# Οπτικός έλεγχος Scene Analysis (macro-step drafts)

Ημερομηνία: 2026-11-24. Ελέγχθηκαν και τα 28 YAML δίπλα στο 3×3 sheet τους.
Τα αρχεία του `macro_steps_draft/` **δεν άλλαξαν** και τίποτα δεν έχει εγκριθεί.

Όριο του ελέγχου: είδα έως 9 keyframes ανά task σε χαμηλή ανάλυση, όχι τα videos.
Τα σημεία που δεν κρίνονται από το sheet είναι στην ενότητα 4.

## 1. Σύνοψη

| Απόφαση | Tasks | Τι αλλάζει |
|---|---:|---|
| Περνάει ως έχει | 13 | Τίποτα |
| Μικρή διόρθωση πεδίου | 2 | `destination` ή `target` |
| Συγχώνευση πρώτου βήματος | 13 | Το grasp-only βήμα ενώνεται με το επόμενο (κανόνες 2 και 6) |

Μετά τις διορθώσεις τα macro-steps γίνονται **56 από 69** και τα όρια μεταξύ διαδοχικών
macro-steps **28 από 41**. Αυτό μειώνει τις πιθανές θέσεις για R3.

**Περνούν ως έχουν:** `pick_orange_block_place_into_microwave`, `pick_place_chem_ep1`,
`pick_place_chem_ep2`, `pick_plate_from_drawer_put_pink_cube_ep1`, `place_spoon_drawer_push`,
`pull_bottom_drawer_put_can_ep1`, `pull_bottom_drawer_put_can_ep2`, `pull_open_drawer`,
`pull_top_drawer_put_controller`, `put_doll_pink_plate_stapler_purple_plate_ep1`,
`stack_cup_cola`, `stack_three_color_cubes_ep1`, `stack_three_color_cubes_ep2`.

## 2. Σημαντικό για R1 και R3

Και στα 5 dev failed episodes το sheet δείχνει ότι η αποτυχία γίνεται **στο πρώτο macro-step**:

| Episode | Τι φαίνεται στο τελευταίο frame |
|---|---|
| `pick_marker_draw_cross_ep2` | Ο marker είναι ακόμη στο κύπελλο, δεν υπάρχει σταυρός |
| `pick_object_place_left_box_ep2` | Το μπουκάλι είναι ακόμη όρθιο στο τραπέζι |
| `pour_water_transparent_cup_ep2` | Το διάφανο κύπελλο είναι άδειο |
| `pull_bottom_drawer_put_can_ep2` | Το συρτάρι είναι κλειστό, το can στο τραπέζι |
| `stack_three_color_cubes_ep2` | Ο πράσινος κύβος δεν έχει μπει πάνω στον μπλε |

Άρα είναι υποψήφια για **R1**, αλλά **όχι για R3**, γιατί δεν υπάρχει προηγούμενο
ολοκληρωμένο macro-step. Το R3 θέλει failure σε μεταγενέστερο βήμα, οπότε πρέπει να
ελεγχθεί αν υπάρχουν αρκετά τέτοια episodes.

## 3. Προτεινόμενες διορθώσεις

### Μικρή διόρθωση πεδίου

`lift_lid_and_place_cube_ep1`: το καπάκι μετακινείται στο πλάι, δεν μένει πάνω από την κατσαρόλα.

```yaml
# μόνο στο 1ο macro-step
destination: lifted off the pot
```

`pour_sausage_into_pot`: το αντικείμενο που πρέπει να αλλάξει κατάσταση είναι τα λουκάνικα.

```yaml
# μόνο στο 1ο macro-step
target: sausages
```

### Συγχώνευση σε ένα macro-step

```yaml
# grab_socket_unplug_charger_ep1
macro_steps:
- step: Unplug the charger while holding the socket
  subtasks: [1, 2, 3, 4]
  target: charger
  destination: unplugged from the socket
  expected_end_state: the charger is unplugged from the socket
```

```yaml
# pick_mouse_place_laptop
macro_steps:
- step: Place the mouse on the laptop
  subtasks: [1, 2, 3, 4]
  target: mouse
  destination: middle of the laptop
  expected_end_state: the mouse is on the middle of the laptop
```

```yaml
# pick_object_place_left_box_ep1
macro_steps:
- step: Place the green object in the black box
  subtasks: [1, 2, 3, 4]
  target: green object
  destination: black box
  expected_end_state: the green object is in the black box
```

Στο ep2 το αντικείμενο είναι μπουκάλι cola, άρα το γενικό «object» παραβιάζει τον κανόνα 5.

```yaml
# pick_object_place_left_box_ep2
macro_steps:
- step: Place the cola bottle in the black box
  subtasks: [1, 2, 3, 4]
  target: cola bottle
  destination: black box
  expected_end_state: the cola bottle is in the black box
```

```yaml
# pick_tape_thread_marker
macro_steps:
- step: Thread the tape onto the upright marker
  subtasks: [1, 2, 3, 4]
  target: tape
  destination: around the upright marker
  expected_end_state: the upright marker passes through the tape's central hole
```

```yaml
# put_mouse_basket_from_tray_ep1
macro_steps:
- step: Place the mouse into the basket
  subtasks: [1, 2, 3, 4]
  target: mouse
  destination: basket
  expected_end_state: the mouse is in the basket
```

### Συγχώνευση σε δύο macro-steps

```yaml
# pick_marker_draw_cross_ep1 και pick_marker_draw_cross_ep2
macro_steps:
- step: Draw a black cross mark on the table with the marker
  subtasks: [1, 2, 3, 4, 5, 6]
  target: marker
  destination: table
  expected_end_state: a black cross mark is on the table
- step: Put the marker into the green cup
  subtasks: [7, 8]
  target: marker
  destination: green cup
  expected_end_state: the marker is in the green cup
```

Στα transfers το «held by right arm» μένει, γιατί η αλλαγή χεριού είναι η ίδια η ζητούμενη κατάσταση.

```yaml
# pick_pen_transfer_plate
macro_steps:
- step: Transfer the pen to the right arm
  subtasks: [1, 2, 3, 4, 5]
  target: pen
  destination: right arm
  expected_end_state: the pen is held by the right arm and not by the left arm
- step: Place the pen in the blue plate
  subtasks: [6, 7]
  target: pen
  destination: blue plate
  expected_end_state: the pen is in the blue plate
```

```yaml
# pick_pepsi_transfer_place_plate_ep1
macro_steps:
- step: Transfer the Pepsi can to the right arm
  subtasks: [1, 2, 3, 4, 5, 6]
  target: Pepsi can
  destination: right arm
  expected_end_state: the Pepsi can is held by the right arm and not by the left arm
- step: Place the Pepsi can on the green plate
  subtasks: [7, 8]
  target: Pepsi can
  destination: green plate
  expected_end_state: the Pepsi can is upright on the green plate
```

```yaml
# place_block_into_drawer
macro_steps:
- step: Place the yellow block inside the drawer
  subtasks: [1, 2, 3, 4]
  target: yellow block
  destination: inside the drawer
  expected_end_state: the yellow block is inside the drawer
- step: Push the drawer closed
  subtasks: [5, 6]
  target: drawer
  destination: closed
  expected_end_state: the drawer is closed
```

```yaml
# pour_water_transparent_cup_ep1 και pour_water_transparent_cup_ep2
macro_steps:
- step: Pour the colored water into the transparent cup
  subtasks: [1, 2, 3, 4]
  target: colored water
  destination: transparent cup
  expected_end_state: the transparent cup contains colored water
- step: Put the pink cup back on the table
  subtasks: [5, 6]
  target: pink cup
  destination: table
  expected_end_state: the pink cup is upright on the table
```

## 4. Θέλουν ματιά στο video

Αυτά δεν αλλάζουν τη δομή, αλλά μπορεί να απορριφθούν ως R2 ή να θέλουν άλλο keyframe.

| Task | Τι να ελεγχθεί |
|---|---|
| `pick_marker_draw_cross_ep1` | Στο frame 9 το gripper καλύπτει το κύπελλο. Δεν φαίνεται ότι ο marker αφέθηκε μέσα |
| `place_spoon_drawer_push` | Στο frame 5 δεν διακρίνω το κουτάλι μέσα στο ανοιχτό συρτάρι |
| `pick_orange_block_place_into_microwave` | Δεν υπάρχει καθαρό frame με το bowl αφημένο μέσα πριν κλείσει η πόρτα |
| `pick_place_chem_ep1`, `pick_place_chem_ep2` | Οι θέσεις του rack είναι μικρές. Να επιβεβαιωθεί ότι vial και test tube είναι στις σωστές |
| `pick_tape_thread_marker` | Η ταινία είναι σχεδόν διάφανη και έχει χαμηλή αντίθεση στο τελικό frame |
| `stack_three_color_cubes_ep1` | Ο κόκκινος κύβος φαίνεται μετατοπισμένος. Να επιβεβαιωθεί ότι μένει σταθερός πάνω στον πράσινο |
| `put_doll_pink_plate_stapler_purple_plate_ep1` | Η κούκλα φαίνεται πορτοκαλί ενώ το instruction λέει yellow. Κράτησα το όνομα του instruction |



<!-- Checked by marina -->
