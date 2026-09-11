---
description: Total cost of a print — filament + electricity
---

Calculate the total cost of a print.

1. Read `data/printer-profile.md` fresh (never rely on a figure from earlier in the
   conversation). Look for the "Filament cost", "Electricity rate", and "Printer power draw"
   fields.

2. Ask the user for the two per-print numbers that always vary:
   - Filament weight used, in grams
   - Print duration, in hours (decimal is fine, e.g. 3.5)

3. For each of the three profile fields, use the value from `data/printer-profile.md` if it's
   been filled in with a real number. If a field still shows placeholder text (e.g. "*(not
   set...*") or `data/printer-profile.md` doesn't exist yet:
   - **Filament cost**: ask the user for it directly (currency per kg). Do not guess.
   - **Electricity rate**: ask the user for it directly (currency per kWh). Do not guess.
   - **Printer power draw**: if not set, don't ask — use 150W and say explicitly in the
     output that this is an assumed average FDM-printer draw, not a measured figure for
     their printer.

4. Compute:
   ```
   filament_cost = (weight_g / 1000) × price_per_kg
   electricity_cost = duration_hours × (power_draw_w / 1000) × rate_per_kwh
   total_cost = filament_cost + electricity_cost
   ```

5. Show the formula with the actual numbers substituted, then the total. Example shape (using
   made-up numbers to illustrate format only — always use the real numbers from this run):
   ```
   Filament: 42g × (R$120/kg ÷ 1000) = R$5.04
   Electricity: 3.2h × 0.15kW × R$0.95/kWh = R$0.46
   Total: R$5.50
   ```
   If the power draw was assumed rather than read from the profile, add a one-line note, e.g.
   "(power draw assumed at 150W — add a real figure to printer-profile.md for a more accurate
   number next time)".

6. Do not write this result anywhere — it's a one-off answer, not tracked project state.
