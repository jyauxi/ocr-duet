# Agents

All agents (Claude Code, Cursor, others) share one source of truth:

- **[CLAUDE.md](CLAUDE.md)** — how to work in this repo (stack, gates, non-negotiables).
- **[STATE.md](STATE.md)** — what's active, queued, done, and **dropped** (check Dropped before proposing anything).
- **plans/** — active work items; a plan is never left `active` when work stops.
- **Merging:** `scripts/merge.sh <branch>` only (see CLAUDE.md, Merge).

Git is the arbiter for concurrent agents: check `git status` before assuming tree
changes are yours; never revert edits you didn't make.
