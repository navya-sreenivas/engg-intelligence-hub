# Engineering Intelligence Hub 2.0 - Codebase Intelligence Edition

Scan a repository, search it semantically, ask questions with file/line citations,
debug tracebacks, map architecture, analyse commits - from the CLI or a REST API.

## Setup (Windows / PowerShell)
    python -m venv .venv
    .venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    python -m pytest -v

## Commands
    python -m app.cli scan --repo-path sample_repo
    python -m app.cli scan --repo-url https://github.com/owner/repo
    python -m app.cli search --query "Where is multiplication implemented?"
    python -m app.cli ask "Which part calculates the total cost?"
    python -m app.cli debug --file examples\trace_zero_division.txt
    python -m app.cli graph --save data\architecture.md
    python -m app.cli graph --module billing
    python -m app.cli commits ; python -m app.cli impact HEAD
    python -m app.cli serve        # http://127.0.0.1:8000/docs

Set `ANTHROPIC_API_KEY` in `.env` to switch `ask`, `debug`, `graph --module` and `impact`
from retrieval-only mode to LLM-written answers.

## Docker
    copy .env.example .env
    docker compose up --build
