PY ?= python

.PHONY: run worker test test-live lint schemas seed demo migrate

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

worker:
	$(PY) -m app.worker

test:
	$(PY) -m pytest -q

test-live:
	$(PY) -m pytest -m live -rs

lint:
	$(PY) -m ruff check . && $(PY) -m mypy app scripts tests

schemas:
	$(PY) scripts/export_schemas.py

migrate:
	$(PY) -m alembic upgrade head

seed:
	$(PY) scripts/seed_db.py

demo:
	$(PY) scripts/run_demo.py
