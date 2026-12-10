# Decisions

Each decision was taken unattended; review and override any of them.

| ID | Decision | Reason |
|----|----------|--------|
| D-01 | Project lives in `D:\vol-surface` (the session's working directory), not `C:\vol-surface`. | `C:\vol-surface` did not exist; the session was opened on D:. Moving is a plain folder copy. |
| D-02 | Planning files (PROJECT, ROADMAP, STATE, config) live in `.planning/`; DECISIONS, BLOCKERS, HANDOFF, VERIFICATION at repo root. | GSD layout for `/gsd-progress`; review files where you will look first. |
