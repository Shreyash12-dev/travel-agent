# AI Multimodal Travel Decision Agent — backend

FastAPI + 9 agents + LangGraph orchestrator for Pune, Mumbai and Nashik (Pune first).
Guides live in `docs/`; `docs/Backend_Guide_AI_Multimodal_Travel_Decision_Agent.md` is the source of truth.

## Setup (Windows, PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d          # Postgres (PostGIS) + Redis
```

### Windows note (Smart App Control)

Smart App Control blocks the `.exe` launchers inside `.venv` (pip.exe, uvicorn.exe, pytest.exe ...),
so always run tools as modules: `python -m pip`, `python -m uvicorn`, `python -m pytest`,
`python -m ruff`, `python -m mypy`, `python -m alembic`. `tasks.ps1` does this for you.

It also blocks some compiled extensions: mypy's C extension, xxhash (used by langsmith),
SQLAlchemy's Cython helpers and psycopg's libpq DLL. Install mypy and SQLAlchemy as pure Python,
keep the `-p no:langsmith_plugin` pytest option in `pyproject.toml`, and use the pure-Python
`pg8000` driver (`DATABASE_URL=postgresql+pg8000://...`):

```powershell
python -m pip install --force-reinstall --no-deps --no-binary mypy "mypy>=1.11"
python -m pip install --force-reinstall --no-deps --no-binary sqlalchemy "sqlalchemy>=2.0"
```

## Start the server

```powershell
docker compose up -d                      # Postgres (PostGIS) + Redis
.\tasks.ps1 run                           # = python -m uvicorn app.main:app --reload --port 8000
```

Then open http://127.0.0.1:8000/health, http://127.0.0.1:8000/v1/models/status or the interactive
docs at http://127.0.0.1:8000/docs. Every response carries an `X-Request-ID` header, and every log
line shows the same id in brackets.

## Everyday commands

| Task | PowerShell | Make |
|------|------------|------|
| Run API | `.\tasks.ps1 run` | `make run` |
| Tests | `.\tasks.ps1 test` | `make test` |
| Lint + types | `.\tasks.ps1 lint` | `make lint` |
| Everything (ruff, mypy, contracts, pytest) | `.\tasks.ps1 check` | |
| Export agent contracts | `.\tasks.ps1 schemas` | `make schemas` |

Underneath, every task is `python -m <tool>`; the Makefile uses the same form.

Shared data objects are Pydantic models in `app/schemas/`; their JSON schemas are exported to
`contracts/agents/` and change only through a pull request approved by both backend and ML.
