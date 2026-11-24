# PowerShell task runner (Windows equivalent of the Makefile).
# Usage: .\tasks.ps1 <task>    tasks: run, worker, jobs, test, test-live, lint, check, schemas, seed, demo, migrate, makemigration
#   test       offline tests only (pyproject.toml excludes the `live` marker)
#   test-live  ONLY the live tests, which call the real Gemini / gTTS (needs LLM_API_KEY in .env)
#
# Smart App Control blocks the .exe launchers inside .venv (pip.exe, pytest.exe, uvicorn.exe ...),
# so every tool is run as a module through the venv's python.exe: python -m <tool>.

param(
    [Parameter(Position = 0)]
    [ValidateSet("run", "worker", "jobs", "test", "test-live", "lint", "check", "schemas", "seed", "demo", "install", "migrate", "makemigration")]
    [string]$Task = "check"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

function Invoke-Step([string]$Label, [string[]]$Arguments) {
    Write-Host ">> $Label" -ForegroundColor Cyan
    & $py @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit $LASTEXITCODE)" }
}

switch ($Task) {
    "install" { Invoke-Step "pip install" @("-m", "pip", "install", "-r", "requirements.txt") }
    "run"     { Invoke-Step "uvicorn" @("-m", "uvicorn", "app.main:app", "--reload", "--port", "8000") }
    "worker"  { Invoke-Step "arq worker" @("-m", "app.worker") }
    "jobs"    { Invoke-Step "retention jobs once" @("-m", "app.worker", "--once") }
    "test"    { Invoke-Step "pytest" @("-m", "pytest", "-q") }
    "test-live" { Invoke-Step "pytest live (real Gemini / gTTS)" @("-m", "pytest", "-m", "live", "-rs") }
    "lint" {
        Invoke-Step "ruff check" @("-m", "ruff", "check", ".")
        Invoke-Step "ruff format --check" @("-m", "ruff", "format", "--check", ".")
        Invoke-Step "mypy" @("-m", "mypy", "app", "scripts", "tests")
    }
    "check" {
        Invoke-Step "ruff check" @("-m", "ruff", "check", ".")
        Invoke-Step "ruff format --check" @("-m", "ruff", "format", "--check", ".")
        Invoke-Step "mypy" @("-m", "mypy", "app", "scripts", "tests")
        Invoke-Step "contracts up to date" @("scripts/export_schemas.py", "--check")
        Invoke-Step "pytest" @("-m", "pytest", "-q")
    }
    "schemas" { Invoke-Step "export contracts" @("scripts/export_schemas.py") }
    "migrate" { Invoke-Step "alembic upgrade head" @("-m", "alembic", "upgrade", "head") }
    "makemigration" {
        $msg = if ($args.Count -gt 0) { $args[0] } else { "auto" }
        Invoke-Step "alembic revision" @("-m", "alembic", "revision", "--autogenerate", "-m", $msg)
    }
    "seed"    { Invoke-Step "seed_db" @("scripts/seed_db.py") }
    "demo"    { Invoke-Step "run_demo" @("scripts/run_demo.py") }
}
Write-Host "OK: $Task" -ForegroundColor Green
