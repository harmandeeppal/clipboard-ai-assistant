# Changelog

All notable changes to `clipboard_ai_assistant` are recorded here in reverse chronological order.

## Unreleased

### Added (`P0-01`)
- Added root `AGENTS.md` as single-source project memory for coding agents.
- Added tailored standards under `docs/standards/`: `design-principles.md`, `engineering-standards.md`, `operations-security.md`, `testing.md`, and `agent-workflow.md`.
- Added `docs/README.md`, `docs/architecture/architecture.md`, `docs/architecture/adr/adr-001-modular-protocol-architecture.md`, `docs/architecture/adr/adr-002-security-and-prompt-isolation.md`, and `docs/plan/roadmap.md`.
- Added `.env.example` (placeholders only) and `.gitattributes` line-ending policy.

### Security (`P0-01`)
- Untracked `.env` from Git index (`git rm --cached .env`) while preserving the local file on disk.
- Removed accidental `*` wildcard and blanket `*.json` ignore from `.gitignore` while keeping `.env` and `config/credentials/` ignored.
