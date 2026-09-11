---
description: Spool-remaining estimate, filament length<->weight conversion, and shrinkage compensation
---

Help with day-to-day filament bookkeeping. Ask the user which of the three sub-calculations
they want.

All three use this material density reference table (g/cm³), clearly presented as commonly-
cited reference values, not measured for the user's specific filament brand:

```
PLA:   1.24
PETG:  1.27
ABS:   1.04
TPU:   1.21
Nylon: 1.14
```

Read `data/printer-profile.md` fresh for "Materials on hand" — if the user's material isn't in
the table above, ask them for its density directly rather than guessing.

## A. Spool remaining

1. Ask for: the total weight of spool + remaining filament (grams, from a kitchen/postal
   scale), and the empty spool's weight (grams). If they don't know the empty spool weight,
   say a typical plastic 1kg spool is roughly 200g empty and a cardboard one roughly 150g —
   explicitly flagged as a typical estimate, not their specific spool's measured weight —
   and ask them to weigh an empty one if they want an exact figure.

2. Compute:
   ```
   remaining_filament_g = total_weight_g - empty_spool_g
   ```

3. Show the subtraction with real numbers, then the result in both grams and as a percentage
   of a standard 1kg spool (`remaining_filament_g / 1000 × 100`).

## B. Length <-> weight conversion

1. Ask which direction: length-to-weight or weight-to-length. Ask for the filament diameter
   (default 1.75mm if not given) and material (to look up density from the table above).

2. Compute (diameter `d_mm`, density `rho_g_cm3`):
   ```
   cross_section_area_mm2 = π × (d_mm / 2)²
   weight_g = length_mm × cross_section_area_mm2 × (rho_g_cm3 / 1000)
   ```
   For weight-to-length, solve the same equation for `length_mm`:
   ```
   length_mm = weight_g / (cross_section_area_mm2 × (rho_g_cm3 / 1000))
   ```

3. Show the formula with numbers substituted, then the result (convert mm to meters in the
   final answer if the length is over 1000mm, for readability).

## C. Shrinkage compensation

1. Ask for: the target finished dimension (mm), and the material. If the user knows a
   measured shrinkage percentage from their own calibration print, use it. Otherwise offer
   this reference table of commonly-cited approximate shrinkage percentages, explicitly
   flagged as general ranges that vary by brand and cooling setup, not a guarantee:
   ```
   PLA:   0.2-0.5%
   PETG:  0.3-0.8%
   ABS:   1.5-2.0%
   TPU:   1.0-2.0%
   Nylon: 1.0-2.0%
   ```
   If offering a range, use the midpoint of the range for the calculation and say so.

2. Compute:
   ```
   compensated_dimension_mm = target_dimension_mm / (1 - shrinkage_percent / 100)
   ```

3. Show the formula with numbers substituted, then the result — this is the dimension to
   model/scale to in CAD so the finished, shrunk print comes out at the target size.

Do not write any of these results anywhere — they're one-off answers, not tracked project
state.
