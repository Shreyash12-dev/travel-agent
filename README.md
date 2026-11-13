# AI Multimodal Travel Decision Agent — backend

FastAPI + 9 agents + LangGraph orchestrator for Pune, Mumbai and Nashik (Pune first).
Guides live in `docs/`; `docs/Backend_Guide_AI_Multimodal_Travel_Decision_Agent.md` is the source of truth.

## Setup (Windows, PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d          # Postgres (PostGIS) + Redis
```

### Windows App Control note

This machine blocks some compiled wheels (mypy's C extension, xxhash used by langsmith). Install
mypy as pure Python and keep the `-p no:langsmith_plugin` pytest option in `pyproject.toml`:

```powershell
pip install --force-reinstall --no-deps --no-binary mypy "mypy>=1.11"
```

## Everyday commands

| Task | Command |
|------|---------|
| Run API | `python -m uvicorn app.main:app --reload` |
| Tests | `python -m pytest -q` |
| Lint + types | `python -m ruff check . ; python -m mypy app scripts tests` |
| Export agent contracts | `python scripts/export_schemas.py` |

Shared data objects are Pydantic models in `app/schemas/`; their JSON schemas are exported to
`contracts/agents/` and change only through a pull request approved by both backend and ML.
