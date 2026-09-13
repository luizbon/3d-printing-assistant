---
description: Generate an exactly 180°-symmetric 3D ambigram (text flip) from a word
---

Turn a word into a printable rotational ambigram: text that reads the same when rotated 180°.

1. Ask the user for:
   - The word (lowercase a-z; single word)
   - Font — default to a sans-serif, flagged if used
   - Text height (mm) — default 40mm, flagged
   - Extrusion depth (mm) — default 8mm (chunky so it reads both ways), flagged
   - Optional backing plate — default off

2. Validate the word against the letter-pair table (see `scripts/text_flip.py`). If any letter
   has no rotation partner, say exactly which position fails and suggest a supported alternative —
   do not proceed to a bad output.

3. Run the script:
   `models/triposr/venv/bin/python scripts/text_flip.py <word> --output-dir <dir> --font <ttf>
   --height-mm <H> --depth-mm <D>`
   It produces `ambigram.stl` and prints the letter-pair mapping.

4. Add a `data/projects.json` entry with the brief, the STL path, and `status: "ready_to_slice"`.

5. (Optional) Dispatch the cad-operator agent to save a `.FCStd` editable source.

6. Report back: the letter-pair mappings, the symmetry guarantee (exact 180°), the legibility
   caveat (a geometric ambigram bounded by the pair table — not designer/diffusion quality), and
   where files live. Suggest print-prep next.
