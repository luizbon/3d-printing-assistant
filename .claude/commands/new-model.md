---
description: Take an idea from plain-language description through to a FreeCAD model and exported STL
---

Run the idea-to-model flow for a new print:

1. Dispatch the design-interpreter agent with the user's description of what they want to build.
   Iterate with it until the design brief is concrete (dimensions, shape, function, constraints
   all defined).
2. Add a new entry for this project to `data/projects.json` with the finalized brief.
3. Dispatch the cad-operator agent with the finalized brief to build the model in FreeCAD and
   export an STL. Update the `data/projects.json` entry with the resulting file paths.
4. Report back in plain language what was built and where the files live, and suggest running
   print-prep next.
