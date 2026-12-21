PYTHON ?= python

.PHONY: test test-backend test-frontend test-expense lint build build-expense coverage e2e audit versions

versions:
	$(PYTHON) scripts/check_versions.py

test-backend: build-expense
	cd backend && $(PYTHON) -m pytest -q

test-frontend:
	cd frontend && npm ci && npm test

test-expense:
	cd programs/expense-tracker && npm ci && npm test

test: test-backend test-frontend test-expense

lint:
	cd frontend && npm run lint
	cd programs/expense-tracker && npm run lint

build-expense:
	cd programs/expense-tracker && npm ci && npm run build

build: build-expense
	cd frontend && npm run build

coverage:
	cd backend && $(PYTHON) -m pytest --cov=. --cov-report=term-missing --cov-report=xml --cov-fail-under=48 -q

e2e:
	cd backend && $(PYTHON) -m pytest -m e2e -q

audit:
	cd frontend && npm audit --omit=dev --audit-level=high
	cd programs/expense-tracker && npm audit --omit=dev --audit-level=high
