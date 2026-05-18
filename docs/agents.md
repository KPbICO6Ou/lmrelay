# Agent integrations

`freellama` wires popular coding agents to its OpenAI / Anthropic endpoints.
There are two operations:

- `freellama run <agent>` — sets env vars and execs the agent.
- `freellama bind <agent>` — writes a persistent config so the agent uses
  freellama from then on.

## Runners

| Agent     | Protocol  | Notes                                                  |
|-----------|-----------|--------------------------------------------------------|
| `claude`  | Anthropic | `ANTHROPIC_BASE_URL` → `<base>/anthropic`              |
| `openclaw`| OpenAI    | patches `~/.openclaw/openclaw.json` with model aliases |
| `codex`   | OpenAI    | writes `~/.codex/config.toml` provider entry           |
| `gemini`  | OpenAI    | best-effort; uses OpenAI-compat shim                   |

## Binders

| Agent      | File written                       |
|------------|------------------------------------|
| `aider`    | `~/.aider.conf.yml`                |
| `continue` | `~/.continue/config.yaml`          |
| `cursor`   | (manual — Cursor has no CLI conf)  |
| `lobechat` | `./lobechat-freellama.docker-compose.yml` |

All bound configs use the stub key `freellama-stub-token` — freellama is
auth-open by default; if you set `FREELLAMA_TOKEN`, replace the stub with
your real token in the bound config.
