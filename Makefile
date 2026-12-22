.PHONY: install start dev build test test-backend test-frontend test-live e2e lint clean

install:            ## install backend (venv) and frontend dependencies
	cd backend && (command -v uv >/dev/null && uv venv -q .venv && uv pip install -q --python .venv/bin/python -e ".[dev]" \
	  || (python3 -m venv .venv && .venv/bin/pip install -q -e ".[dev]"))
	cd frontend && npm ci --no-audit --no-fund

start:              ## build if needed and serve the terminal on http://127.0.0.1:8000
	./scripts/start.sh

dev:                ## API with reload (:8000) + Vite HMR (:5173)
	./scripts/dev.sh

build:              ## production build of the frontend (served by the API)
	cd frontend && npm run build

test: test-backend test-frontend   ## offline unit / integration tests

test-backend:
	cd backend && .venv/bin/pytest -q

test-frontend:
	cd frontend && npm test -s

test-live:          ## smoke tests against the real free APIs (network required)
	cd backend && .venv/bin/pytest -m live -q

e2e:                ## browser navigation test (needs `make dev` running)
	cd frontend && npm run -s e2e

lint:
	cd backend && .venv/bin/ruff check app tests
	cd frontend && npm run -s typecheck

clean:
	rm -rf frontend/dist backend/.pytest_cache backend/.ruff_cache
