# freellama

> One local endpoint, three protocols (Ollama / OpenAI / Anthropic),
> eight free LLM providers, zero configuration after install.

`freellama` is a drop-in replacement for the Ollama daemon on port `11434`.
It speaks three wire protocols on the same port:

- **Ollama** `/api/*` (so Open WebUI, LobeChat, Continue, Page Assist, n8n, AnythingLLM, Cherry Studio just work),
- **OpenAI** `/v1/*` (so Aider, Continue, Cursor, OpenClaw, Codex just work),
- **Anthropic** `/anthropic/v1/messages` (so Claude Code just works).

Every request is routed across **eight free-tier cloud providers** —
OpenRouter, Groq, NVIDIA NIM, HuggingFace, Cerebras, Cloudflare Workers AI,
Google Gemini, and a local Ollama you may already have — with automatic
failover, per-(provider, key) cooldown matrix, health-sorted candidate
chains, and multi-key rotation.

## Install

```sh
pipx install freellama        # recommended for end users
pip install freellama         # if pipx is unavailable
uv tool install freellama     # if you prefer uv
```

Developing freellama itself? `make install` creates `.venv` and
installs the package with dev extras; `make check` runs ruff + mypy +
pytest. See all targets with `make`.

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
| Gemini             | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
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
freellama reload         Re-read freellama.toml + .env without restart
freellama keys           Show recognised provider keys and health
freellama list           List available models (per provider / alias)
freellama doctor         Pre-flight checks (--claude / --openclaw)
freellama ping           List providers (enabled/disabled) + tiny pong probe
freellama audit-models   Probe each model with each key
freellama bench          Benchmark p50/p95 latency per provider
freellama run <agent>    Launch claude / openclaw / codex / gemini / ...
freellama bind <agent>   Write persistent agent config (aider / continue / cursor / lobechat / ...)
freellama migrate-ollama Move local Ollama to :11435 and register it as backend
freellama telemetry      on / off / status
freellama dashboard      TUI live dashboard
freellama-watcher        Background head-of-chain probe (separate binary)
```

## Configuration (freellama.toml)

freellama looks for a TOML config in two well-known locations:

1. `./freellama.toml` — when running from a checkout (already in `.gitignore`).
2. `~/.freellama/freellama.toml` — when installed via pipx / pip / docker.

Process env vars take precedence over values in the file, so Docker /
systemd / CI can override without editing it. See
[`freellama.toml.example`](./freellama.toml.example) for the full
schema. Each provider gets its own section and one
`[[provider.X.keys]]` block per credential:

```toml
[server]
host       = "0.0.0.0"
port       = 11434
log_level  = "INFO"

[runtime]
disabled_providers = ["cloudflare_wai"]

[provider.openrouter]
[[provider.openrouter.keys]]
api_key = "sk-or-v1-..."
label   = "personal"

[[provider.openrouter.keys]]
api_key = "sk-or-v1-..."
label   = "work"
```

### Per-key model filter

Each `[[provider.X.keys]]` block optionally takes a `models = [...]`
list of fnmatch globs. The router only routes a `(provider, key,
model)` triple through this key if at least one pattern matches the
resolved model id. Missing or empty → no filter. Useful when one key
has a quota only for a model family, or when different keys belong to
different paid sub-accounts:

```toml
[[provider.openrouter.keys]]
api_key = "sk-or-v1-aaa"
label   = "free-tier"
models  = ["*:free"]              # only OpenRouter free models

[[provider.openrouter.keys]]
api_key = "sk-or-v1-bbb"
label   = "work-paid"
# no `models` → this key handles everything else
```

`freellama keys` shows the filter in the `models` column.

### Free vs paid models per provider

By default each provider exposes only its **free-tier** models. Opt
into paid models with `include_paid = true`, cherry-pick specific
paid models with `include_extra`, or hide individual ones with
`exclude`:

```toml
[provider.openrouter]
include_paid  = false                       # default — free models only
include_extra = ["openai/gpt-4o-mini"]      # let one paid model through
exclude       = ["meta-llama/llama-3.2-1b:free"]
```

All four fields are optional. `include_extra` and `exclude` are
`fnmatch` globs (`*` matches anything). `exclude` wins over the
others. Only OpenRouter currently surfaces mixed free/paid tiers
— the rest of the providers tag their catalogs as `free` by default.
Use `freellama reload` after editing the file.

### Enabling and disabling providers

A provider is **enabled** when:

- at least one of its `<PROVIDER>_API_KEY[_N]` env vars is set OR its
  `[provider.X]` section in `freellama.toml` carries at least one
  `[[provider.X.keys]]` block, AND
- its name does not appear in `FREELLAMA_DISABLED_PROVIDERS` (or the
  TOML `runtime.disabled_providers` list).

`freellama ping` prints the per-provider on/off table and, unless you
pass `--no-probe`, sends a 4-token `Reply with one word: pong` request to
the first model in each enabled provider's catalog to verify it is
actually reachable:

```sh
freellama ping                       # full table + live probes
freellama ping --no-probe            # just list status, no network calls
freellama ping --provider groq       # narrow to one provider
freellama ping --json
```

To temporarily disable a provider without removing its key:

```sh
FREELLAMA_DISABLED_PROVIDERS=cloudflare_wai,huggingface freellama serve
```

Disabled providers are dropped from `app.state.providers` at startup, so
the router never picks them.

### Reload

After editing the file on a running gateway, hot-reload without restart:

```sh
freellama reload                       # local instance
sudo systemctl reload freellama        # systemd-managed
docker compose exec frl_app freellama reload
```

Reload re-reads `freellama.toml` + `.env`, rebuilds the key ring and
the active provider list, and clears the cooldown matrix. Host/port
stay bound until a full restart.

## Deploying

- **systemd**: see [`deploy/systemd/`](./deploy/systemd/) and
  [`deploy/README.md`](./deploy/README.md) for unit files and the
  install procedure (system account, `WorkingDirectory`,
  `ExecReload`).
- **Docker**: `docker compose up -d`. Drop your `freellama.toml` into
  `./.freellama/freellama.toml` (mounted at `/root/.freellama`).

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
