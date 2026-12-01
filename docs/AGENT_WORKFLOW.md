# Agent Workflow & Tooling

This document describes the internal agent workflow and tooling conventions for CanIApply.

## Execution Chain
1. `/plan` -> `brainstorming` -> `writing-plans` -> `using-git-worktrees` -> `subagent-driven-development` -> `TDD` -> `systematic-debugging` (if red) -> `verification-before-completion`.
2. **UI Work:** Use `hallmark` (audit only; the design system spec wins), `modern-web-guidance`, the `browser` subagent, and `chrome-devtools`.
3. **Scope Discipline:** Do not edit files outside the current phase. Codex CLI reviews are read-only; only the primary coding agent edits.
