# Contributing to CanIApply

Thank you for your interest in contributing to CanIApply!

## Development Setup

1. **Prerequisites:** Python 3.12+, [uv](https://github.com/astral-sh/uv), Node.js 20+, Docker.
2. **Start database & seed fixture data:**
   ```bash
   make up seed
   ```
3. **Run the full verification suite:**
   ```bash
   make check
   ```

## Standards & Conventions

- **Typing & Linting:**
  - Backend: `ruff check`, `ruff format --check`, and `mypy --strict` must pass with 0 errors.
  - Frontend: `eslint --max-warnings 0` and `tsc --noEmit` must pass with 0 errors.
- **Tests:** Every change must include unit/integration tests. No network calls in unit/integration tests (`FakeLLM`, `FakeEmbedder`, `respx`, `MSW`).
- **Commits:** Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `ci:`, `chore:`), one logical change per commit.
- **Privacy:** Never log or persist raw resume text.
