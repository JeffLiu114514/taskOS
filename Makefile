dev-web:
	pnpm --filter @taskos/web dev

dev-desktop:
	pnpm --filter @taskos/desktop dev

build-web:
	pnpm --filter @taskos/web build

build-desktop:
	pnpm --filter @taskos/desktop build

build-desktop-macos:
	pnpm build:desktop:macos

build-desktop-windows:
	pnpm build:desktop:windows

build-desktop-linux:
	pnpm build:desktop:linux

typecheck-web:
	pnpm --filter @taskos/web typecheck

test-web:
	pnpm --filter @taskos/web test

dev-core:
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test-core:
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run pytest

test-core-generated:
	python3 scripts/generate_taskos_test_set.py
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run pytest tests/test_generated_test_set.py tests/test_google_live_simulated_test_set.py

test-google-simulated:
	python3 scripts/generate_taskos_test_set.py
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run pytest tests/test_google_live_simulated_test_set.py

format-core:
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run ruff format .

lint-core:
	cd services/core && UV_CACHE_DIR=../../.uv-cache uv run ruff check .

check-i18n:
	node scripts/check-i18n.mjs

generate-test-set:
	python3 scripts/generate_taskos_test_set.py

validate-test-set:
	python3 skills/local-first-endstate-pairs/scripts/validate_case_file.py .local/generated-test-sets/taskos-mvp-minimal.json

validate-google-test-set:
	python3 skills/local-first-endstate-pairs/scripts/validate_case_file.py .local/generated-test-sets/taskos-v01-google-live-simulated.json

test-e2e:
	pnpm --filter @taskos/web test:e2e
