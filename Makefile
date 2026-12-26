.DEFAULT_GOAL := setup
UV ?= uv
PYTHON ?= python3
FIREBASE ?= npx --yes firebase-tools@15.4.0
DEMO = FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 FIREBASE_PROJECT_ID=demo-firebase-mcp
RUN = $(UV) run --locked
SUITE = python -m pytest

.PHONY: setup dev test test-integration test-mcp lint format typecheck check emulator seed docker-build docker-up docker-down
.PHONY: offline-check verify-lock test-redis test-container release-check

uv.lock:
	$(UV) lock

setup: uv.lock
	$(UV) sync --locked
	$(RUN) python scripts/setup_env.py

dev: uv.lock
	$(RUN) python -m app.main

test: uv.lock
	$(RUN) $(SUITE) -m 'not emulator and not redis' --cov --cov-report=term-missing

test-integration: uv.lock
	$(DEMO) $(RUN) python -m scripts.seed_emulator
	$(DEMO) RUN_EMULATOR_TESTS=1 $(RUN) $(SUITE) tests/integration -m "not redis"

test-mcp: uv.lock
	$(RUN) $(SUITE) tests/e2e

lint: uv.lock
	$(RUN) ruff check app scripts tests

format: uv.lock
	$(RUN) ruff check --fix app scripts tests
	$(RUN) ruff format app scripts tests

typecheck: uv.lock
	$(RUN) mypy

check: lint typecheck test

emulator:
	$(FIREBASE) emulators:start --only firestore --project demo-firebase-mcp

seed: uv.lock
	$(DEMO) $(RUN) python -m scripts.seed_emulator

docker-build: uv.lock
	docker compose build api

docker-up: uv.lock
	docker compose up --build -d

docker-down:
	docker compose --profile redis down

offline-check:
	$(PYTHON) -B -m unittest -v tests.unit.test_boundaries tests.security.test_static \
		tests.security.test_transport tests.security.test_identity tests.security.test_target
	sh -n scripts/test_redis.sh
	sh -n scripts/smoke_container.sh

verify-lock:
	@git cat-file -e HEAD:uv.lock 2>/dev/null || { echo "Release blocked. Generate, review and commit uv.lock first." >&2; exit 1; }
	git diff --quiet HEAD -- pyproject.toml uv.lock
	$(UV) lock --check --offline

test-redis: uv.lock
	UV="$(UV)" sh scripts/test_redis.sh

test-container: uv.lock
	docker build -t firebase-reader:ci .
	sh scripts/smoke_container.sh firebase-reader:ci

release-check: verify-lock
	$(UV) sync --locked
	$(MAKE) check
	$(FIREBASE) emulators:exec --only firestore --project demo-firebase-mcp "make test-integration"
	$(MAKE) test-redis
	$(MAKE) test-container
