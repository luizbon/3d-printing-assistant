---
description: Generate a scannable 3D QR code from a link, wifi credentials, or text via cad-operator
---

Build a 3D-printable QR code.

1. Read `data/printer-profile.md` fresh for the "Nozzle size" field. If it's been filled in with
   a real number, use it below; if it still shows placeholder text or the file doesn't exist yet,
   fall back to 0.4mm and say explicitly in the final report that this is an assumed nozzle size,
   not a measured figure for their printer.

2. Ask the user for:
   - Content type: URL, wifi credentials (SSID + password + security type), or plain text
   - The actual content/data for that type
   - Module size — the size of one QR "pixel" in mm — default 2mm if not specified (readable
     by most phone cameras at a typical 15-20cm scan distance, while still cleanly resolvable
     by the nozzle size read in Step 1), flagged as a default if used
   - Raised or engraved: raised means QR modules stick up from a base plate; engraved means
     QR modules are recessed into it
   - Optional stand or frame around the code

3. Generate the actual QR code module grid from the content — this needs a QR-encoding
   library (e.g. Python's `qrcode` package). Tell cad-operator to do this itself as the first
   step of its work, since it has Bash access to run Python; if the library isn't available
   locally, cad-operator should say so clearly rather than guess at a workaround, matching its
   own stated practice for missing FreeCAD.

4. Compose a design brief: the content type and data, the module size, raised/engraved
   choice, base plate dimensions sized to the module grid plus a quiet-zone margin (QR codes
   need a blank border at least 4 modules wide on every side to scan reliably, per the QR
   specification), and any optional stand/frame, flagging any defaults used.

5. Add a new entry to `data/projects.json` with this brief, `status: "brief_in_progress"`.

6. Dispatch the cad-operator agent with the finalized brief (including instructions to
   generate the module grid itself per Step 3 above) to build the model in FreeCAD — one
   small raised or recessed prism per "on" module — and export an STL. Update the
   `data/projects.json` entry with the resulting file paths and `status: "ready_to_slice"`.

7. Report back in plain language what was built, the default choices made (and why), and
   where the files live. Explicitly remind the user to test-scan the finished print before
   relying on it — QR codes on physical objects can fail to scan due to lighting, contrast, or
   surface finish even when the geometry is correct. Suggest running print-prep next.
