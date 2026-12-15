.PHONY: verify test lint replay corpus sweep

PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest
RUFF ?= .venv/bin/ruff
UNDEROATH ?= .venv/bin/underoath

lint:
	$(RUFF) check packages/engine/

test:
	$(PYTEST) -v packages/engine/tests/

verify: lint test replay

replay:
	$(PYTHON) -m underoath.cli replay --receipts-dir receipts --findings apps/web/public/data/findings.json

corpus:
	$(UNDEROATH) build-corpus

sweep:
	$(UNDEROATH) sweep $(DIR)
