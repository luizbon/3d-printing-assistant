# Forma Integration & Fork Workflow

We use [Forma](https://github.com/luizbon/forma) (our fork of `wrong-nebula/forma`) for headless
4-view studio preview rendering (`forma render`) and print-readiness DFM checks (`forma-print check`)
on exported STLs. FreeCAD remains the CAD modelling engine.

## Fork & Branch Model

- **Fork repository:** `https://github.com/luizbon/forma` (cloned locally as a sibling directory,
  `../forma`)
- **`main`:** mirrors upstream `wrong-nebula/forma`
- **Topic branches (e.g. `feat/anycubic-kobra-s1`):** one branch per fix off `main`, kept clean so
  it can be proposed upstream as an independent PR
- **`assistant`:** integration branch collecting all local fixes; **`justfile` always pins a commit
  on `assistant`** (currently `02da1b20ae3a89521a819baa3bc4faa84aaf19d6`)

## Fix-Immediately Loop

1. Create a topic branch off `main` in `../forma` and implement the fix with Rust tests.
2. Run `just forma-test` (or `FORMA_SRC=/abs/path/to/forma just forma-test` from a worktree).
3. Build release binaries locally for immediate testing with `just forma-dev`, then export the
   printed `FORMA_BIN_DIR` path (`FormaToolchain.locate` prefers `$FORMA_BIN_DIR` over
   `.tools/forma/bin`).
4. Merge the topic branch into `assistant` and push `origin assistant`.
5. Update `forma_rev` in `justfile` to the new `assistant` SHA and run `just forma-install`.
6. Record the finding and SHA in the log below.

## Licence Boundary

Forma is licensed under **GPL-3.0-or-later**, while this repository is **MIT**. Both `forma` and
`forma-print` are invoked strictly as external subprocesses on CLI arguments and JSON stdout. Never
vendor Forma source code or link Forma crates into Python extensions here.

## Findings Log

| Date | Finding | Resolution / Status | Ref |
|---|---|---|---|
| 2026-12-04 | Anycubic Kobra S1 missing from `forma-print` printer profiles | Added `anycubic_kobra_s1` (250×250×250 CoreXY, 320 °C nozzle, 120 °C bed, 4-slot ACE Pro) with aliases and tests in fork (candidate upstream PR) | `02da1b20` (`feat/anycubic-kobra-s1`) |
| 2026-12-04 | Trimesh-centred STLs keep negative-Z placement (e.g. `z = -10`) in `forma-print` stats | Note only — `forma-print` evaluates meshes in their exported coordinates; bed-contact stats reflect Forma's own placement | — |
| 2026-12-04 | `forma-print` models TPU only as 95A, while owner profile lists TPU 68D | Mapped `TPU*` to `TPU` with a plain-language stiffness warning; possible future fork material addition | — |
