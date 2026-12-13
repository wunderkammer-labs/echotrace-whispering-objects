VENV ?= .venv
PYTHON := $(abspath $(VENV)/bin/python)
PYTHON_DIRS := hub nodes shared sim scripts $(wildcard tests/unit tests/integration)

unexport PYTHONHOME PYTHONPATH PYTEST_ADDOPTS PYTEST_PLUGINS
export PYTHONNOUSERSITE := 1
export PYTEST_DISABLE_PLUGIN_AUTOLOAD := 1

.PHONY: verify lint test slow browser isolation visual tokens bench bench-ten
verify: lint test isolation visual

lint:
	UV_PROJECT_ENVIRONMENT="$(abspath $(VENV))" uv sync --check --inexact --locked --offline --no-install-project --python "$(PYTHON)"
	npm ls --depth=0 --silent > /dev/null
	"$(PYTHON)" -I -m ruff check $(PYTHON_DIRS)
	"$(PYTHON)" -I -m flake8 $(PYTHON_DIRS)
	"$(PYTHON)" -I -m mypy $(PYTHON_DIRS)
	node_modules/.bin/eslint --no-error-on-unmatched-pattern eslint.config.mjs scripts \
		'hub/dashboard/**/*.js' 'tests/e2e/**/*.mjs'

test:
	"$(PYTHON)" -I -m pytest -q -m 'not slow'

slow: browser
	"$(PYTHON)" -I -m pytest -q

browser:
	node_modules/.bin/playwright test
	node scripts/visual-diff.mjs
	node scripts/visual-components.mjs

isolation:
	"$(PYTHON)" -I scripts/verify_isolation.py

visual:
	node scripts/tokens.mjs --check
	node scripts/visual-seed.mjs

tokens:
	node scripts/tokens.mjs

bench:
	"$(PYTHON)" -m sim.memory --limit-mib 160 -- "$(PYTHON)" -m sim.bench

bench-ten:
	"$(PYTHON)" -m sim.memory --limit-mib 160 -- "$(PYTHON)" -m sim.rig --trace sim/traces/ten-objects.trace
