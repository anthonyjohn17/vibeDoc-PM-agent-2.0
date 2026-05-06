# Contributing to VibeDoc PM Agent 2.0

Thanks for helping improve this project. It is maintained as a **portfolio-quality** codebase by [Anthony John](https://github.com/anthonyjohn17). Keep changes **small, reviewable, and well explained**.

## Ground rules

- **Do not commit secrets** (API keys, `.env`, tokens). Use `.env.example` for documentation only.
- **English-first** for user-facing strings, docs, and comments in new code (matches the product direction).
- **No drive-by refactors** — scope PRs to one concern when possible.
- **Respect existing style**: PEP 8, 4 spaces, module-level named constants instead of magic strings where it matters.

## Before you open a PR

1. **Sync** with `main` (or the default branch) and resolve conflicts locally.
2. **Run a manual smoke test** (see README): start the app, generate a plan, try an export if you touched export code.
3. **Update docs** if behavior, env vars, or setup steps change.

## Commit messages

Prefer [Conventional Commits](https://www.conventionalcommits.org/)-style prefixes:

- `feat:` — new behavior
- `fix:` — bug fix
- `docs:` — documentation only
- `refactor:` — internal change, same behavior
- `chore:` — tooling, deps, formatting

Keep the **subject ≤ 72 characters**; use the body for rationale and test notes.

## Pull requests

- Link related **issues** when applicable.
- Describe **what changed** and **why**.
- List **manual test evidence** (commands run, screenshots for UI).
- Call out **risky areas** (LLM prompts, MCP, exports).

Use the [pull request template](.github/pull_request_template.md) when opening a PR on GitHub.

## Issues

- **Bugs** → use the bug report template.
- **Features** → use the feature request template; explain the user story and acceptance criteria.

## Security

Do **not** open public issues for vulnerabilities. Use [GitHub Security Advisories](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0/security) for this repository, or follow [SECURITY.md](SECURITY.md).

## Questions

Open a **Discussion** (if enabled) or an issue labeled `question`, or reach out via [my GitHub profile](https://github.com/anthonyjohn17).

Thanks again for contributing.
