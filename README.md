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
SQLAlchemy's Cython helpers and psycopg's libpq DLL. asyncpg loads fine. Install mypy and SQLAlchemy
as pure Python and keep the `-p no:langsmith_plugin` pytest option in `pyproject.toml`:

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

## Routing engine (OpenTripPlanner)

`docker compose` also defines `otp` (port 8080), which reads `routing/`. The graph is built once from
the OSM extract and then served; see `routing/README.md` for details.

```powershell
docker compose run --rm --no-deps otp --build --save   # build routing/graph.obj (once, ~3 GB RAM)
docker compose up -d otp                               # serve it on http://localhost:8080
python scripts/test_otp.py                             # Hinjewadi -> Swargate, walk and car
```

## Everyday commands

| Task | PowerShell | Make |
|------|------------|------|
| Run API | `.\tasks.ps1 run` | `make run` |
| Tests (offline, no internet) | `.\tasks.ps1 test` | `make test` |
| Live tests (real Gemini / gTTS) | `.\tasks.ps1 test-live` | `make test-live` |
| Lint + types | `.\tasks.ps1 lint` | `make lint` |
| Everything (ruff, mypy, contracts, pytest) | `.\tasks.ps1 check` | |
| Export agent contracts | `.\tasks.ps1 schemas` | `make schemas` |

Underneath, every task is `python -m <tool>`; the Makefile uses the same form.

### Offline tests and live tests

`python -m pytest` (and `.\tasks.ps1 test` / `check`) never calls the internet: `pyproject.toml`
adds `-m "not live"` to every run. Tests that call the real Gemini API or gTTS carry the `live`
marker (today: `tests/integration/test_llm_live.py`) and run only when asked for:

```powershell
.\tasks.ps1 test-live          # = python -m pytest -m live -rs   (needs LLM_API_KEY in .env)
```

A live test is **skipped, not failed** when Google is busy or slow: HTTP 503, HTTP 429, or no
answer within the timeout. The skip message says so (`-rs` prints it). Any other failure (a wrong
answer, HTTP 400, a JSON error) still fails. Without `LLM_API_KEY` every live test is skipped.
The skip rule lives in `tests/live.py`, and `tests/unit/test_live_skip.py` tests it offline.
When you add a test that touches the internet, mark it `live`. Markers must be registered
(`--strict-markers`), so a typo in the marker name is an error, not a silent online test.

Shared data objects are Pydantic models in `app/schemas/`; their JSON schemas are exported to
`contracts/agents/` and change only through a pull request approved by both backend and ML.
