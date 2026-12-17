forma_repo := "https://github.com/luizbon/forma"
forma_upstream := "https://github.com/wrong-nebula/forma"
forma_rev := "5911af8f5ee77b0af65a5c1be20ffef4081d4109"
forma_src := env_var_or_default("FORMA_SRC", "../forma")

# Install pinned Sculta/Forma binaries from our fork into .tools/forma
forma-install:
    cargo install --locked --git {{forma_repo}} --rev {{forma_rev}} --root .tools/forma sculta-cli sculta-print

# Build local fork binaries for immediate testing (set FORMA_BIN_DIR as printed)
forma-dev:
    cargo build --release -p sculta-cli -p sculta-print --manifest-path {{forma_src}}/Cargo.toml
    @echo "export FORMA_BIN_DIR={{forma_src}}/target/release"

# Run sculta-print Rust tests in the local fork
forma-test:
    cargo test -p sculta-print --manifest-path {{forma_src}}/Cargo.toml

# Fetch upstream wrong-nebula/forma into the local fork checkout (pass --sync-main to ff-only main)
forma-fetch *args:
    .venv/bin/python3 scripts/forma_upstream.py --src {{forma_src}} --origin {{forma_repo}} --upstream {{forma_upstream}} {{args}}

# Lint Python sources and tests
lint:
    .venv/bin/ruff check scripts tests

# Run unit and integration tests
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

# Full preflight validation
preflight: lint test crap
