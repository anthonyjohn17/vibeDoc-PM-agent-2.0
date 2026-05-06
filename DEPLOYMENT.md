# Deployment guide — VibeDoc PM Agent 2.0

This document covers **local development**, **Docker**, and optional **cloud** patterns. Maintained for [anthonyjohn17/vibeDoc-PM-agent-2.0](https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0).

## Prerequisites

- **Python 3.11+** recommended  
- **SiliconFlow API key** — sign up at [siliconflow.cn](https://siliconflow.cn), create a key, set `SILICONFLOW_API_KEY` in `.env`

## Local development

```bash
git clone https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0.git
cd vibeDoc-PM-agent-2.0
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env — at minimum SILICONFLOW_API_KEY
python app.py
```

Default port in `config.py` is **7860** unless `PORT` overrides it. Open the URL shown in the terminal.

## Environment variables

### Required for full functionality

| Variable | Description |
|----------|-------------|
| `SILICONFLOW_API_KEY` | Chat completions API key (SiliconFlow) |

### Common optional variables

| Variable | Description |
|----------|-------------|
| `PORT` | HTTP port (default `7860`) |
| `ENVIRONMENT` | e.g. `development` / `production` |
| `DEBUG` | `true` / `false` |
| `LOG_LEVEL` | e.g. `INFO` |
| `API_TIMEOUT` | LLM request timeout (seconds) |
| `MCP_TIMEOUT` | MCP client timeout (seconds) |

MCP service URLs are wired in `config.py` / `enhanced_mcp_client.py`; override patterns via env only if your fork adds explicit URL env vars.

## Docker Compose

From the repo root (after creating `.env` with `SILICONFLOW_API_KEY`):

```bash
docker compose up --build
```

The bundled `docker-compose.yml` exposes the app port and optional Redis/Nginx stubs — adjust for your stack. Compose may reference legacy env names in places; align with `.env.example` (`SILICONFLOW_API_KEY`) for consistency.

### Docker (image only)

```bash
docker build -t vibedoc-pm-agent-2.0 .
docker run --rm -p 7860:7860 \
  -e SILICONFLOW_API_KEY=your_key \
  -e PORT=7860 \
  vibedoc-pm-agent-2.0
```

Match `EXPOSE` / `CMD` in the `Dockerfile` to how you pass `PORT`.

## Optional: third-party Gradio hosts (e.g. ModelScope)

If you deploy to a managed Gradio workspace:

1. Point the import at this repo URL: `https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0.git`
2. Set **`SILICONFLOW_API_KEY`** in the host’s secret / env UI
3. Set **`app.py`** as the entry file and install from `requirements.txt`

Exact UI steps depend on the provider; mirror their Python 3.11 + Gradio guidance.

## Troubleshooting

| Symptom | Checks |
|---------|--------|
| `ModuleNotFoundError` | `pip install -r requirements.txt` in the active venv |
| API errors / 401 | `SILICONFLOW_API_KEY` set and valid |
| Port in use | Change `PORT` or stop the conflicting process (`lsof -i :7860`) |
| MCP errors | MCP is optional; plans still generate without live MCP. Check network and timeouts |

## Production hints

- Run behind HTTPS and restrict who can reach the instance  
- Do not log request bodies containing secrets  
- Pin dependency versions when you stabilize a release  

## More

- **Security:** [SECURITY.md](SECURITY.md)  
- **Maintainer workflow:** [AGENTS.md](AGENTS.md)
