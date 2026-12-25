# Documentation Index

Single index for all architecture, standards, planning, and operational documentation in `clipboard_ai_assistant`.

## Start Here

Read in this order when joining the repository or starting a task:

1. [`AGENTS.md`](../AGENTS.md) — project summary and non-negotiable rules
2. [`standards/design-principles.md`](standards/design-principles.md) — applicable design principles and pre-commit self-review
3. [`standards/engineering-standards.md`](standards/engineering-standards.md) — Python, config, Git, layout, and CI rules
4. [`standards/operations-security.md`](standards/operations-security.md) — threat model, privacy, secrets, and lifecycle limits
5. [`standards/testing.md`](standards/testing.md) — test layers, commands, and `NOT RUN:` policy
6. [`standards/agent-workflow.md`](standards/agent-workflow.md) — ownership, branching, review checklist, and completion report
7. [`architecture/architecture.md`](architecture/architecture.md) — bounded contexts, diagrams, threading, and config layering
8. [`plan/roadmap.md`](plan/roadmap.md) — milestones and engineering debt register

## Folder Map

| Path | Purpose |
|---|---|
| `docs/standards/` | Binding engineering, design, security, testing, and workflow standards |
| `docs/architecture/` | System architecture documentation |
| `docs/architecture/adr/` | Architecture Decision Records (`adr-<nnn>-<topic>.md`) |
| `docs/plan/` | Roadmap, debt register, and changelog |

## Single Source of Truth

- **Plan & debt:** [`plan/roadmap.md`](plan/roadmap.md)
- **History of changes:** [`plan/changelog.md`](plan/changelog.md)
- **Design decisions:** `docs/architecture/adr/`
- **Rules & conventions:** `docs/standards/`
