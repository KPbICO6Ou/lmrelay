# freellama

> One local endpoint, three protocols (Ollama / OpenAI / Anthropic),
> seven free LLM providers, zero configuration after install.

`freellama` is a drop-in replacement for the Ollama daemon on port `11434`.
It speaks three wire protocols on the same port:

- **Ollama** `/api/*` (so Open WebUI, LobeChat, Continue, Page Assist, n8n, AnythingLLM, Cherry Studio just work),
- **OpenAI** `/v1/*` (so Aider, Continue, Cursor, OpenClaw, Codex just work),
- **Anthropic** `/anthropic/v1/messages` (so Claude Code just works).

Every request is routed across **seven free-tier cloud providers** —
OpenRouter, Groq, NVIDIA NIM, HuggingFace, Cerebras, Cloudflare Workers AI, and
a local Ollama you may already have — with automatic failover, per-(provider,
key) cooldown matrix, health-sorted candidate chains, and multi-key rotation.

## Install

```sh
pipx install freellama
# or
pip install freellama
# or
curl -sSL https://raw.githubusercontent.com/freellama/freellama/main/install.sh | sh
```

## Quickstart

```sh
freellama init           # interactive wizard: writes ~/.freellama/.env
freellama serve          # starts the gateway on :11434

# In another terminal — point any Ollama client at us:
curl http://localhost:11434/api/tags

# Claude Code with a free backend:
freellama run claude

# OpenClaw / Aider / Continue:
freellama bind aider
freellama bind continue
```

## Providers

| Provider           | chat | stream | tools | embed | vision | json-mode |
|--------------------|------|--------|-------|-------|--------|-----------|
| OpenRouter         | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
| Groq               | ✓    | ✓      | ✓     | —     | —      | ✓         |
| NVIDIA NIM         | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
| HuggingFace Router | ✓    | ✓      | partial | ✓   | —      | partial   |
| Cerebras           | ✓    | ✓      | ✓     | —     | —      | ✓         |
| Cloudflare WAI     | ✓    | ✓      | —     | ✓     | —      | partial   |
| Local Ollama       | ✓    | ✓      | ✓     | ✓     | ✓      | via format=json |

## Virtual aliases

Instead of typing a full model id, use:

- `free`    — any free model, health-sorted
- `fast`    — lowest TTFT (Groq / Cerebras first)
- `quality` — widest catalog of strong models (OpenRouter first)
- `coding`  — code-tuned models with reliable tool use
- `vision`  — multimodal models accepting image input
- `embed`   — embedding models

## CLI

```
freellama init           Interactive wizard: write ~/.freellama/.env
freellama serve          Run the gateway
freellama keys           Show recognised provider keys and health
freellama list           List available models (per provider / alias)
freellama doctor         Pre-flight checks (--claude / --openclaw)
freellama audit-models   Probe each model with each key
freellama bench          Benchmark p50/p95 latency per provider
freellama run <agent>    Launch claude / openclaw / codex / gemini / ...
freellama bind <agent>   Write persistent agent config (aider / continue / cursor / lobechat / ...)
freellama migrate-ollama Move local Ollama to :11435 and register it as backend
freellama telemetry      on / off / status
freellama dashboard      TUI live dashboard
freellama-watcher        Background head-of-chain probe (separate binary)
```

## Multi-key rotation

Every provider's env var accepts `_2`, `_3`, ... suffixes:

```
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_API_KEY_2=sk-or-v1-...
OPENROUTER_API_KEY_3=sk-or-v1-...
```

When the active key hits a 429 / quota, the router automatically rotates to
the next key and puts the offender in cooldown.

## Security

- Default bind is `0.0.0.0:11434` so the LAN can see it (consistent with Ollama).
  When `FREELLAMA_TOKEN` is **not** set, a loud banner is printed at startup.
- Set `FREELLAMA_TOKEN=$(openssl rand -hex 16)` to require
  `Authorization: Bearer <token>` for `/api/*`, `/v1/*`, `/anthropic/v1/*`.
  `/health`, `/ready`, `/metrics`, `/docs` always remain open.
- API keys are never logged in full — only the last 4 characters.

## Telemetry

**Off by default.** `freellama telemetry on` enables sending install_uuid,
freellama version, OS, python version, and aggregate counters. Never prompts,
completions, hostnames, IPs, or API keys.

## Docker

```sh
docker compose up -d
```

`docker-compose.yml` runs two services:

- `frl_app` — the gateway on `:11434`
- `frl_watcher` — the head-of-chain probe daemon

## License

MIT — see [LICENSE](./LICENSE).

`freellama` is not affiliated with Meta, Ollama Inc., OpenAI, Anthropic, Groq,
NVIDIA, HuggingFace, Cerebras, or Cloudflare. All trademarks are property of
their respective owners.
