# Engineering instructions — tunebox

Shared entry point for every coding agent (Claude Code, Antigravity/Gemini, Codex, Grok).
Agent-specific overlays (`CLAUDE.md`, `GEMINI.md`) only add deltas for that agent.

Before making changes, read this file and `README.md` (if present), and check `git status`.

## Scope & Stack
- **Purpose:** Measure, auto-EQ, fine-tune, and switch speakers and headphones on Linux.
- **Stack:** Python package (`pyproject.toml`, Hatchling build).

## Non-negotiables
- Smallest testable change; verify before handing back.
- Never commit secrets, `.env` files, credentials, or local machine state.
- Never weaken checks or force-push to `main`/`master`.

## Commands
- Tests: `pytest -q` (using the repo virtualenv if present)
- Lint: `ruff check .` (if installed)

## Before handing back
Summary; files changed; checks run with results; open questions or risks.
