# Repository guidelines (AI / human maintainers)

**VibeDoc PM Agent 2.0** — project by [Anthony John](https://github.com/anthonyjohn17). This file orients agents and contributors working in this repo.

## Layout

- **`app.py`** — Gradio UI, LLM orchestration, validation, formatting.  
- **`plan_editor.py`** — Plan segmentation / edit helpers.  
- **`explanation_manager.py`** — Processing trace and narrative.  
- **`prompt_optimizer.py`** — Idea refinement.  
- **`enhanced_mcp_client.py`** — Async MCP integration.  
- **`export_manager.py`** — Markdown, HTML, DOCX, PDF exports.  
- **`config.py`** — Environment-driven settings.  
- **`docs/HandVoice_Development_Plan.md`** — Sample-style plan artifact for manual tests.

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Manual smoke: **Generate plan → export → prompt optimizer** before large changes (no automated suite yet).

## Style

- PEP 8, 4 spaces.  
- Prefer small functions; avoid deep nesting.  
- Promote magic strings/numbers to named constants next to use.  
- **English** for new user-facing strings and comments unless a file is explicitly localized.

## Tests

Until a harness exists, document manual steps and evidence in PR descriptions (screenshots or exported files when UI/output changes).

## Commits / PRs

Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, …), subject ≤ 72 chars, body with rationale and testing notes. Link issues; avoid force-pushing shared branches.

## Security

Never commit `.env` or API keys. MCP and `SILICONFLOW_API_KEY` must come from the environment in CI and production.

## Contributing

See **CONTRIBUTING.md** and **SECURITY.md**.
