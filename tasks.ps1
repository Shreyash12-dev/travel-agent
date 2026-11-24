# PowerShell task runner (Windows equivalent of the Makefile).
# Usage: .\tasks.ps1 <task> [extra arguments]
#
# Local Windows tasks (the venv's python.exe):
#   run, worker, jobs, test, test-live, lint, check, schemas, seed, demo, install, migrate,
#   makemigration "message"
#   test       offline tests only (pyproject.toml excludes the `live` marker)
#   test-live  ONLY the live tests, which call the real Gemini / gTTS (needs LLM_API_KEY in .env)
#
# Docker tasks (everything runs in Linux containers, so Smart App Control is not involved):
#   up         build and start api, worker, postgres, redis, otp; waits until all are healthy
#              (.\tasks.ps1 up --profile ml   also starts the ML placeholder on port 9000)
#   down       stop and remove the containers (the database volume is kept)
#   logs       follow the logs (.\tasks.ps1 logs api   for one service)
#   dtest      pytest inside the api container, with a coverage report
#              (.\tasks.ps1 dtest tests/unit -x   passes arguments to pytest)
#   dlint      ruff check, ruff format --check, mypy, contracts check inside the api container
#   dmigrate   alembic upgrade head inside the api container (also runs on every api start)
#   dseed      scripts/seed_db.py inside the api container (demo user, gazetteer, GTFS, headways)
#   ddemo      scripts/run_demo.py inside the api container, against the running api
#
# Smart App Control blocks the .exe launchers inside .venv (pip.exe, pytest.exe, uvicorn.exe ...),
# so every local tool is run as a module through the venv's python.exe: python -m <tool>.

# A plain (not "advanced") script on purpose: no [Parameter()] attributes, so everything after the
# task name reaches $args unchanged, including flags such as -p, -v or -x that an advanced script
# would take as its own common parameters (-PipelineVariable, -Verbose ...).
param(
    [ValidateSet("run", "worker", "jobs", "test", "test-live", "lint", "check", "schemas", "seed", "demo",
        "install", "migrate", "makemigration",
        "up", "down", "logs", "dtest", "dlint", "dmigrate", "dseed", "ddemo")]
    [string]$Task = "check"
)
$Rest = @($args)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

function Invoke-Step([string]$Label, [string[]]$Arguments) {
    Write-Host ">> $Label" -ForegroundColor Cyan
    & $py @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit $LASTEXITCODE)" }
}

function Invoke-Compose([string]$Label, [string[]]$Arguments) {
    Write-Host ">> $Label" -ForegroundColor Cyan
    & docker compose @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit $LASTEXITCODE)" }
}

# a command inside the running api container (start it first with .\tasks.ps1 up)
function Invoke-InApi([string]$Label, [string[]]$Arguments) {
    Invoke-Compose $Label (@("exec", "api") + $Arguments)
}

switch ($Task) {
    "install" { Invoke-Step "pip install" @("-m", "pip", "install", "-r", "requirements.txt") }
    "run"     { Invoke-Step "uvicorn" @("-m", "uvicorn", "app.main:app", "--reload", "--port", "8000") }
    "worker"  { Invoke-Step "arq worker" @("-m", "app.worker") }
    "jobs"    { Invoke-Step "retention jobs once" @("-m", "app.worker", "--once") }
    "test"    { Invoke-Step "pytest" (@("-m", "pytest", "-q") + $Rest) }
    "test-live" { Invoke-Step "pytest live (real Gemini / gTTS)" (@("-m", "pytest", "-m", "live", "-rs") + $Rest) }
    "lint" {
        Invoke-Step "ruff check" @("-m", "ruff", "check", ".")
        Invoke-Step "ruff format --check" @("-m", "ruff", "format", "--check", ".")
        Invoke-Step "mypy" @("-m", "mypy", "app", "scripts", "tests", "deploy")
    }
    "check" {
        Invoke-Step "ruff check" @("-m", "ruff", "check", ".")
        Invoke-Step "ruff format --check" @("-m", "ruff", "format", "--check", ".")
        Invoke-Step "mypy" @("-m", "mypy", "app", "scripts", "tests", "deploy")
        Invoke-Step "contracts up to date" @("scripts/export_schemas.py", "--check")
        Invoke-Step "pytest" @("-m", "pytest", "-q")
    }
    "schemas" { Invoke-Step "export contracts" @("scripts/export_schemas.py") }
    "migrate" { Invoke-Step "alembic upgrade head" @("-m", "alembic", "upgrade", "head") }
    "makemigration" {
        $msg = if ($Rest.Count -gt 0) { $Rest[0] } else { "auto" }
        Invoke-Step "alembic revision" @("-m", "alembic", "revision", "--autogenerate", "-m", $msg)
    }
    "seed"    { Invoke-Step "seed_db" @("scripts/seed_db.py") }
    "demo"    { Invoke-Step "run_demo" @("scripts/run_demo.py") }

    # ---------------------------------------------------------------- Docker
    "up" {
        # $Rest may hold compose options that go before `up`, e.g. --profile ml
        Invoke-Compose "docker compose up (build, wait for health checks)" ($Rest + @("up", "-d", "--build", "--wait", "--wait-timeout", "300"))
        & docker compose ps
    }
    "down"    { Invoke-Compose "docker compose down" (@("--profile", "ml", "down") + $Rest) }
    "logs"    { Invoke-Compose "docker compose logs" (@("logs", "-f", "--tail", "200") + $Rest) }
    "dtest" {
        Invoke-InApi "pytest in the api container" (@("python", "-m", "pytest", "-q",
                "--cov=app", "--cov=scripts", "--cov-report=term:skip-covered") + $Rest)
    }
    "dlint" {
        Invoke-InApi "ruff check" @("python", "-m", "ruff", "check", ".")
        Invoke-InApi "ruff format --check" @("python", "-m", "ruff", "format", "--check", ".")
        Invoke-InApi "mypy" @("python", "-m", "mypy", "app", "scripts", "tests", "deploy")
        Invoke-InApi "contracts up to date" @("python", "scripts/export_schemas.py", "--check")
    }
    "dmigrate" { Invoke-InApi "alembic upgrade head" @("python", "-m", "alembic", "upgrade", "head") }
    "dseed"    { Invoke-InApi "seed_db" @("python", "scripts/seed_db.py") }
    "ddemo"    { Invoke-InApi "run_demo" (@("python", "scripts/run_demo.py") + $Rest) }
}
Write-Host "OK: $Task" -ForegroundColor Green
