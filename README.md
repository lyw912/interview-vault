# Job Intel Knowledge Agent

Personal local-first knowledge base for job search, interview preparation, and engineering capability intelligence.

This is not a resume project. It is a private tool for discovering, collecting, filtering, archiving, and synthesizing high-value interview posts, learning paths, engineering writeups, framework issues, papers, code repositories, and related evidence.

## Start Here

- Product and architecture source of truth: [docs/README.md](docs/README.md)
- Agent/development rules: [AGENTS.md](AGENTS.md)
- Environment setup: [docs/15-environment-and-setup.zh-CN.md](docs/15-environment-and-setup.zh-CN.md)
- Development contract: [docs/14-development-contract.zh-CN.md](docs/14-development-contract.zh-CN.md)
- Planning/context governance: [docs/16-planning-and-context-governance.zh-CN.md](docs/16-planning-and-context-governance.zh-CN.md)
- Operational failure model: [docs/17-operational-failure-model.zh-CN.md](docs/17-operational-failure-model.zh-CN.md)
- Preparation outcome metrics: [docs/18-preparation-outcome-metrics.zh-CN.md](docs/18-preparation-outcome-metrics.zh-CN.md)
- Slice execution workflow: [docs/19-slice-execution-workflow.zh-CN.md](docs/19-slice-execution-workflow.zh-CN.md)
- P0 implementation plan: [docs/13-priority-implementation-plan.zh-CN.md](docs/13-priority-implementation-plan.zh-CN.md)

The old `preplan-job-intel-knowledge-agent/` folder is historical input only. Future development should read from root `docs/`, root `.codex/skills/`, and root configuration.

## Current Stack

- Python 3.12+
- `uv` for Python, virtualenv, dependencies, and commands
- SQLite + SQLite FTS5 as the v1 source of truth
- File archive under `data/archive/`
- FastAPI local API
- Typer CLI
- SQLModel / SQLAlchemy 2.x
- Pydantic / pydantic-settings
- httpx, trafilatura, APScheduler
- Playwright only as a fallback for login repair or JS-rendered pages

## Quick Commands

```powershell
uv sync
uv run pytest
uv run ruff check .
uv run ruff format .
uv run job-intel --help
uv run job-intel import-manual --url "https://example.com/post" --title "Example" --text "Source text"
uv run uvicorn job_intel.app.api:app --reload
```

SQLite is embedded; no Docker database is required for v1 development.
