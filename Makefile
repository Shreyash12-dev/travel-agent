PY ?= python

.PHONY: run test lint schemas seed demo migrate

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest -q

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
