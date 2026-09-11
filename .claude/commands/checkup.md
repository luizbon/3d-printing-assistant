---
description: Full 3D printing review — dispatches all specialists in parallel and synthesises one report
---

Run a full 3D printing checkup:

1. Dispatch in parallel (single message, multiple Agent tool calls):
   - design-interpreter: any project in `data/projects.json` with a brief that's still incomplete
     or ambiguous
   - cad-operator: any project with a brief but no FreeCAD model or STL yet
   - print-prep-specialist: any project with an STL but no slicer settings recorded
   - print-troubleshooter: any project flagged with an open print issue
2. Synthesise into one report covering each specialist's findings.
3. Be candid — if something isn't working, say so directly rather than reporting activity as
   progress.
