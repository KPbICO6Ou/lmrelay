# Agent integrations

`lmrelay` wires popular coding agents to its OpenAI / Anthropic endpoints.
There are two operations:

- `lmrelay run <agent>` — sets env vars and execs the agent.
- `lmrelay bind <agent>` — writes a persistent config so the agent uses
  lmrelay from then on.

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
| `lobechat` | `./lobechat-lmrelay.docker-compose.yml` |

All bound configs use the stub key `lmrelay-stub-token` — lmrelay is
auth-open by default; if you set `LMRELAY_TOKEN`, replace the stub with
your real token in the bound config.
