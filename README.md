# VibeDoc PM Agent 2.0

**Turn a product idea into a development plan, diagrams, and paste-ready AI coding prompts — in one sitting.**

A portfolio project by [Anthony John](https://github.com/anthonyjohn17): a **Gradio** app that calls a SiliconFlow-hosted LLM (**Qwen 2.5** line) to generate structured Markdown plans with **Mermaid** (architecture, flows, Gantt), optional **MCP** enrichment from URLs, segment editing, multi-format **export** (Markdown / HTML / Word / PDF), and a **prompt optimizer** for stronger inputs.

Repository: [github.com/anthonyjohn17/vibeDoc-PM-agent-2.0](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0)

---

## Why this exists

I built this as a **practical PM + architect assistant**: something I can demo in interviews and reuse on real side projects. It is not a toy chat UI — it emphasizes **traceable steps** (explainability), **exportable artifacts**, and **guardrails** in the system prompt (no fake URLs, English-first output, visual deliverables).

---

## What you get

| Output | Description |
|--------|-------------|
| **Development plan** | Overview, technical approach, timelines, deployment, go-to-market-style sections |
| **Mermaid diagrams** | Architecture, flowcharts, Gantt-style schedules where relevant |
| **AI coding prompts** | Per-area prompts formatted for Copilot / ChatGPT / Claude / Cursor |
| **Exports** | `.md`, `.html`, `.docx`, `.pdf` via `export_manager.py` |

Optional **DeepWiki / Fetch MCP** paths (configured in code / env patterns in `DEPLOYMENT.md`) improve plans when you supply a reference URL.

---

## Quick start (local)

```bash
git clone https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0.git
cd vibeDoc-PM-agent-2.0
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env — set SILICONFLOW_API_KEY
python app.py
```

Open **http://localhost:7860** (or the port in your `.env`).

---

## Configuration

| Variable | Required | Notes |
|----------|----------|--------|
| `SILICONFLOW_API_KEY` | **Yes** | [SiliconFlow](https://siliconflow.cn) chat API key |
| `PORT` | No | Defaults to `7860` in app config |
| `ENVIRONMENT`, `DEBUG`, `LOG_LEVEL` | No | See `.env.example` |

Never commit `.env` or keys. MCP URLs are documented in `DEPLOYMENT.md` / `docker-compose.yml` patterns.

---

## Repository layout

```
├── app.py                    # Gradio UI, orchestration, LLM prompts
├── config.py                  # Env-backed configuration
├── plan_editor.py             # Plan segmentation / editing helpers
├── explanation_manager.py      # Processing trace / “why this output” narrative
├── prompt_optimizer.py        # Idea refinement via LLM
├── export_manager.py          # Markdown, HTML, DOCX, PDF, ZIP bundles
├── enhanced_mcp_client.py     # Async MCP (Fetch / DeepWiki style) client
├── docs/
│   └── HandVoice_Development_Plan.md   # Sample generated-style artifact
├── Dockerfile
├── docker-compose.yml
├── DEPLOYMENT.md
├── SECURITY.md
├── CONTRIBUTING.md
└── AGENTS.md                  # Maintainer notes for AI coding agents
```

---

## Deployment

- **Docker:** see `DEPLOYMENT.md` and `docker compose up --build`.
- **ModelScope / other hosts:** optional; `DEPLOYMENT.md` summarizes patterns if you mirror this repo externally.

---

## Manual smoke test (before a PR)

1. Run `python app.py`.
2. Enter a substantive product idea; optional reference URL.
3. Generate a plan; confirm Mermaid renders and exports download.
4. Try **Optimize idea** and **Process trace** if you touched those paths.

There is no automated test suite yet; describe what you ran in PRs (see `CONTRIBUTING.md`).

---

## Security

See [SECURITY.md](SECURITY.md). Report vulnerabilities via **GitHub Security Advisories** for this repository (preferred).

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Small, focused PRs with Conventional Commit-style subjects are welcome.

---

## License

MIT — see [LICENSE](LICENSE).

---

## Connect

- **GitHub:** [anthonyjohn17](https://github.com/anthonyjohn17)  
- **This repo:** [vibeDoc-PM-agent-2.0](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0)

If this project helped you, a star on the repo is appreciated.
