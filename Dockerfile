# VibeDoc PM Agent 2.0 — container image
# https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0

FROM python:3.11-slim

LABEL org.opencontainers.image.title="VibeDoc PM Agent 2.0"
LABEL org.opencontainers.image.description="Gradio app — product plans, diagrams, AI coding prompts"
LABEL org.opencontainers.image.version="2.0.0"
LABEL org.opencontainers.image.source="https://github.com/anthonyjohn17/vibeDoc-PM-agent-2.0"

WORKDIR /app

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PORT=7860

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:7860/ || exit 1

CMD ["python", "app.py"]
