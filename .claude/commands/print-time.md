---
description: Rough print duration estimate from model volume, layer height, speed, and infill
---

Give a rough print-time estimate. State clearly in the output that this is a ballpark figure
based on a simplified physical model, not a substitute for your slicer's own time estimate —
the slicer accounts for travel moves, retraction, acceleration, and per-layer shell/infill
geometry that this quick estimate deliberately ignores. This estimate is a lower bound —
because it scales the whole model's volume by the infill percentage rather than modeling
solid perimeters and top/bottom shells separately, real print times commonly run 2-3x higher
than this number.

1. Read `data/printer-profile.md` fresh for "Nozzle size" (used as the default extrusion
   width if the user doesn't give one).

2. Ask the user for:
   - Estimated model volume, in cm³ (from their CAD tool or slicer's model info panel)
   - Infill percentage (e.g. 20)
   - Layer height, in mm (e.g. 0.2)
   - Print speed, in mm/s (e.g. 60)

3. Compute:
   ```
   volumetric_flow_mm3_s = nozzle_diameter_mm × layer_height_mm × print_speed_mm_s
   extruded_volume_mm3 = model_volume_cm3 × 1000 × (infill_percent / 100)
   time_seconds = extruded_volume_mm3 / volumetric_flow_mm3_s
   time_hours = time_seconds / 3600
   ```
   Note in the output that scaling the whole model volume by the infill percentage is a
   simplification — it treats the whole part as one uniform density rather than modeling
   solid outer shells separately from a sparser infill core, which is why this is a rough
   estimate rather than a precise one.

4. Show the formula with the actual numbers substituted, then the result in hours and
   minutes. Example shape (illustrative numbers only):
   ```
   Volumetric flow: 0.4mm × 0.2mm × 60mm/s = 4.8 mm³/s
   Extruded volume: 15cm³ × 1000 × 20% = 3,000 mm³
   Time: 3,000 mm³ ÷ 4.8 mm³/s = 625s ≈ 10.4 minutes
   ```

5. Do not write this result anywhere — it's a one-off answer, not tracked project state.
