---
description: Layer height "magic numbers", flow rate (extrusion multiplier), and volumetric flow rate — the three numbers tuned when dialing in a new filament
---

Help dial in a filament. Ask the user which of the three sub-calculations they want (they can
ask for more than one):

## A. Magic layer heights

Layer heights that land on an exact multiple of the Z motor's full-step distance print with
less Z-banding, because the motor doesn't have to rely on microstepping accuracy for that
layer.

1. Ask the user for their Z-axis lead screw pitch (lead, in mm — the distance the nozzle
   moves per full screw rotation) and the motor's full steps per revolution. If they don't
   know these, say the common default for T8 lead screws is an 8mm lead with a 1.8°/200
   full-step motor, and use that ONLY after telling them explicitly it's an assumption, not a
   verified spec for their printer, since `data/printer-profile.md` doesn't currently record
   Z-axis mechanics.

2. Compute:
   ```
   full_step_distance_mm = lead_mm / full_steps_per_rev
   ```

3. List the "magic" layer heights as whole-number multiples of `full_step_distance_mm` that
   fall within the typical printable range of 0.08mm–0.32mm for a 0.4mm nozzle.

   Example shape with the common 8mm/200-step default (full_step_distance = 0.04mm):
   ```
   Full step distance: 8mm ÷ 200 = 0.04mm
   Magic heights in range: 0.08, 0.12, 0.16, 0.20, 0.24, 0.28, 0.32mm
   ```

## B. Flow rate (extrusion multiplier) from a calibration print

This isn't derivable from printer specs alone — it comes from measuring an actual test print
(a single-wall calibration cube is the standard test).

1. Ask the user for: the flow rate/extrusion multiplier currently set in their slicer (default
   100% if they've never changed it), the wall thickness they told the slicer to target (mm),
   and the wall thickness they actually measured with calipers (mm).

2. Compute:
   ```
   new_flow_rate_percent = current_flow_rate_percent × (target_wall_mm / measured_wall_mm)
   ```

3. Show the formula with numbers substituted, then the new value. Example shape:
   ```
   New flow rate: 100% × (0.4mm ÷ 0.42mm) = 95.2%
   ```

## C. Volumetric flow rate

1. Read `data/printer-profile.md` fresh for "Nozzle size" as the default extrusion width, if
   the user doesn't specify their slicer's extrusion width setting separately.

2. Ask the user for layer height (mm) and print speed (mm/s) for the section of the print
   they're checking.

3. Compute:
   ```
   volumetric_flow_mm3_s = extrusion_width_mm × layer_height_mm × print_speed_mm_s
   ```

4. Show the formula with numbers substituted, then the result, plus this reference context
   (explicitly labeled as commonly-cited ballpark figures, not a measured limit for this
   specific printer/hotend): stock brass hotends on a 0.4mm nozzle typically handle roughly
   10-15 mm³/s for PLA, 7-10 mm³/s for PETG, and 3-5 mm³/s for TPU before under-extrusion
   starts. If the computed value exceeds the relevant range, say so and suggest lowering
   speed or layer height.

Do not write any of these results anywhere — they're one-off answers, not tracked project
state.
