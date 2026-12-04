forma_repo := "https://github.com/luizbon/forma"
forma_rev := "02da1b20ae3a89521a819baa3bc4faa84aaf19d6"
forma_src := env_var_or_default("FORMA_SRC", "../forma")

# Install pinned Forma binaries from our fork into .tools/forma
forma-install:
    cargo install --locked --git {{forma_repo}} --rev {{forma_rev}} --root .tools/forma forma-cli forma-print

# Build local fork binaries for immediate testing (set FORMA_BIN_DIR as printed)
forma-dev:
    cargo build --release -p forma-cli -p forma-print --manifest-path {{forma_src}}/Cargo.toml
    @echo "export FORMA_BIN_DIR={{forma_src}}/target/release"

# Run forma-print Rust tests in the local fork
forma-test:
    cargo test -p forma-print --manifest-path {{forma_src}}/Cargo.toml

# Lint Python sources and tests
lint:
    .venv/bin/ruff check scripts tests

# Run unit and integration tests (excluding browser e2e)
test:
    .venv/bin/python -m pytest -q

# Compute CRAP scores and enforce <= 30 on every function/method
crap:
    .venv/bin/coverage run -m pytest -q
    .venv/bin/coverage json -o coverage.json
    .venv/bin/python scripts/dev/crap.py coverage.json

# Run mutation tests and fail if any mutant survives
mutation:
    #!/usr/bin/env bash
    set -euo pipefail
    .venv/bin/mutmut run
    results="$(.venv/bin/mutmut results)"
    printf '%s\n' "$results"
    if printf '%s\n' "$results" | grep -Eiq '(^|[[:space:]])survived([[:space:]:]|$)'; then
        echo "Mutation check failed: surviving mutants found." >&2
        exit 1
    fi

# Run Playwright end-to-end browser tests
e2e:
    #!/usr/bin/env bash
    set -euo pipefail
    if ! .venv/bin/python -c "import playwright" >/dev/null 2>&1; then
        echo "Playwright missing. Run: .venv/bin/pip install -r requirements-dev.txt && .venv/bin/playwright install chromium" >&2
        exit 1
    fi
    .venv/bin/python -m pytest -m e2e -q

# Full preflight validation
preflight: lint test crap
