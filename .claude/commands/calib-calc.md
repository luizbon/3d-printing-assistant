---
description: E-steps, stepper-driver Vref, and acceleration distance — the three numbers tuned when calibrating printer hardware
---

Help calibrate printer hardware. Ask the user which of the three sub-calculations they want (they
can ask for more than one):

## A. E-Steps calibration

Correct the extruder's steps/mm so commanded and actual extrusion lengths match.

1. Ask the user for: the current E-steps value, the commanded extrusion length (mm), and the
   actual extrusion length (mm, measured with calipers after a test extrusion).
2. Compute:
   ```
   new_esteps = current_esteps × (commanded_mm / actual_mm)
   ```
3. Show the formula with numbers substituted, then the new value. Note the value lives in
   Marlin's `M92` (or Klipper's `rotation_distance`), and that applying it is a manual firmware/
   slicer step — this command only computes the target number. If `new_esteps` moves by more than
   ~10%, suggest re-measuring to confirm, since a small measurement error compounds.

## B. Stepper Driver Vref

Compute the reference voltage to set on a driver trimpot for a target motor current.

Vref depends on the driver family AND its sense resistor (Rsense), which varies by board — there
is no single formula. Ask the user for: driver type (A4988, DRV8825, or TMC2209), the motor's
rated RMS current (A), and the board's Rsense (Ω) if known.

Formula by driver:
- **A4988**: `Vref = I_rms × 8 × Rsense`
- **DRV8825**: `Vref = I_rms × 0.5` (this driver's Vref is half the target current; Rsense is
  normally 0.10 Ω and does not enter the simplified formula)
- **TMC2209**: `Vref = I_rms × 2.5 × (Rsense + 0.02) / 0.325`

If the user doesn't know Rsense, offer the common board defaults — 0.10 Ω for many A4988/DRV8825
boards, 0.11 Ω for many TMC2209 boards — **explicitly labeled as assumptions, not measured
values**, and tell them to verify their board's actual sense resistors before adjusting the
trimpot (sources warn this explicitly). Show the formula with numbers substituted, then the Vref
voltage. Remind them that ~80% of rated current is a common safety margin to reduce heat and
avoid skipped steps, but that this is guidance, not a hard rule.

## C. Acceleration Distance

Compute how far an axis travels before reaching its target speed.

1. Ask the user for: start velocity (mm/s), target velocity (mm/s), and acceleration (mm/s²).
2. Compute:
   ```
   distance_mm = (v_target² - v_start²) / (2 × accel)
   ```
3. Show the formula with numbers substituted, then the distance. Explain that for a move shorter
   than this distance, the axis never reaches target speed (it must decelerate early), which is
   why short moves can't hit full speed — this is the same constant-acceleration relationship
   Marlin's planner and Klipper's kinematics use.

Do not write any of these results anywhere — they're one-off answers, not tracked project state.
