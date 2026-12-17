# Sculta / Forma Integration & Fork Workflow

We use our configured fork of `wrong-nebula/forma` (pinned via `forma_repo` and `forma_rev` in
`justfile`; upstream rebranded from `forma` to `sculta`) as our headless 3D CAD modelling engine
(`sculta eval`), 4-view studio preview renderer (`sculta render`), and print-readiness DFM checker
(`sculta-print check`). `scripts/print_check/forma.py` prefers `sculta` / `sculta-print` and falls
back to legacy `forma` / `forma-print`.

## Fork & Branch Model

- **Fork repository:** configured via `forma_repo` in `justfile`, and checked out locally for
  development via `FORMA_SRC` (defaults to `../forma`, overridable via `FORMA_SRC=/path/to/forma`)
- **`main`:** mirrors upstream `wrong-nebula/forma`
- **Topic branches (e.g. `feat/<printer-model>`):** one branch per fix off `main`, kept clean so
  it can be proposed upstream as an independent PR
- **`assistant`:** integration branch collecting all local fixes; **`justfile` always pins a commit
  on `assistant`** via `forma_rev`

## Syncing Upstream

To pull new commits from upstream `wrong-nebula/forma` into your local Forma checkout (`FORMA_SRC`,
defaulting to `../forma`):

1. Run `just forma-fetch` — clones the fork if missing, configures `upstream`, fetches
   `wrong-nebula/forma` and `origin`, and lists incoming commits against local `main` and
   `assistant`.
2. Run `just forma-fetch --sync-main` — fast-forwards local `main` to `upstream/main` (refusing to
   overwrite uncommitted changes or diverged history).
3. Merge or rebase `main` into `assistant` inside your Forma checkout, verify with
   `just forma-test` and `just forma-dev`, then update `forma_rev` and run `just forma-install`.

## Fix-Immediately Loop

1. Create a topic branch off `main` in your local Forma checkout and implement the fix with Rust tests.
2. Run `just forma-test` (or `FORMA_SRC=/abs/path/to/forma just forma-test` from a worktree).
3. Build release binaries locally for immediate testing with `just forma-dev`, then export the
   printed `FORMA_BIN_DIR` path (`FormaToolchain.locate` prefers `$FORMA_BIN_DIR` over
   `.tools/forma/bin`).
4. Merge the topic branch into `assistant` and push `origin assistant`.
5. Update `forma_rev` in `justfile` to the new `assistant` SHA and run `just forma-install`.
6. Record generic findings and SHAs in the log below (keep personal printer settings in `data/`, not here).

## Licence Boundary

Sculta/Forma is licensed under **GPL-3.0-or-later**, while this repository is **MIT**. Both `sculta`
(`forma`) and `sculta-print` (`forma-print`) are invoked strictly as external subprocesses on CLI
arguments and JSON stdout. Never vendor their source code or link their crates into Python extensions here.

## Findings Log

| Date | Finding | Resolution / Status | Ref |
|---|---|---|---|
| 2026-12-04 | Custom printers not yet in upstream `forma-print` printer profiles | Add new printer specs with aliases and Rust unit tests on topic branches off `main` in the Forma fork for upstream PR candidacy | `02da1b20` |
| 2026-12-04 | Trimesh-centred STLs keep negative-Z placement (e.g. `z = -10`) in `forma-print` stats | Note only — `forma-print` evaluates meshes in their exported coordinates; bed-contact stats reflect Forma's own placement | — |
| 2026-12-04 | `forma-print` models TPU only as 95A, while `data/printer-profile.md` may list stiffer TPU grades (e.g. `TPU <grade>` other than `TPU 95A`) | `scripts/print_check/profile.py` maps `TPU*` to `TPU` and emits a plain-language stiffness warning | — |
| 2026-12-18 | Upstream `wrong-nebula/forma` rebranded crates/binaries to `sculta` / `sculta-print` (`0.4.8-dev` / `0.4.2`) | Synced `main` (`bdf8553`) into `assistant` (`5911af8`), updated `justfile`/`setup.sh`/docs, and added `sculta` + `forma` fallback in `scripts/print_check/forma.py` | `5911af8f` |
