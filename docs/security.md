# Security

## LAN exposure

By default `lmrelay serve` binds to `0.0.0.0:11434` (consistent with Ollama).
When `LMRELAY_TOKEN` is unset, a loud banner is printed at startup:

```
============================================================
  lmrelay is listening on 0.0.0.0:11434 without auth.
  Anyone on your LAN can use your provider keys and exhaust
  your free quotas.
============================================================
```

Recommended setup for multi-user environments:

```
export LMRELAY_TOKEN=$(openssl rand -hex 16)
```

Or bind to localhost only:

```
lmrelay serve --host 127.0.0.1
```

## Auth

When `LMRELAY_TOKEN` is set, all `/api/*`, `/v1/*`, `/anthropic/v1/*`
endpoints require `Authorization: Bearer <token>`. Constant-time compare,
no token leakage in error responses.

Always-open: `/health`, `/ready`, `/metrics`, `/docs`, `/openapi.json`.

## Keys in logs

API keys are never logged in full — only the last 4 characters
(`…f3a2`). Use `lmrelay keys` to audit recognised keys.

## /etc/hosts

`lmrelay doctor` scans `/etc/hosts` for overrides of provider hostnames
(`api.openai.com`, `openrouter.ai`, `api.groq.com`, ...). A non-empty result
indicates a misconfigured host file or a redirection setup that may conflict.

## CORS

Default `*` (so browser-based WebUIs work). Override with
`LMRELAY_CORS_ORIGINS=https://example.com,https://other.example.com`.
