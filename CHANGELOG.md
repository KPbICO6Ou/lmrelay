# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.0.1] - 2026-05-18

### Added
- Drop-in Ollama-compatible server on port 11434
- Three wire protocols on one port: Ollama `/api/*`, OpenAI `/v1/*`, Anthropic `/anthropic/v1/*`
- Seven providers: OpenRouter, Groq, NVIDIA NIM, HuggingFace, Cerebras, Cloudflare Workers AI, local Ollama backend
- Canonical request/response model (`ChatRequest`, `ChatResponseChunk`, `EmbeddingRequest`)
- Translators ↔ canonical for all three wire protocols, plus NDJSON/SSE stream framing
- Failover router with canonical error taxonomy (auth, rate_limit, quota_exhausted, model_not_found, upstream_5xx, timeout, transport, unknown)
- Per-(provider, key) cooldown matrix with per-class TTL
- Persistent health tracker (sliding window of 50, JSON-on-disk)
- Multi-key parsing (`OPENROUTER_API_KEY`, `OPENROUTER_API_KEY_2`, `_3`, ...)
- Model resolver supporting virtual aliases (`free`, `fast`, `quality`, `coding`, `vision`, `embed`), Ollama-style short names, and pass-through provider IDs
- CLI: `init`, `serve`, `keys`, `list`, `doctor`, `audit-models`, `bench`, `run`, `bind`, `migrate-ollama`, `telemetry`, `dashboard`, `version`
- Agent integrations: `claude`, `openclaw`, `codex`, `gemini` (runners) and `aider`, `continue`, `cursor`, `lobechat` (binders)
- `freellama-watcher` daemon that probes head-of-chain on a configurable interval
- TUI dashboard (`freellama dashboard`) with live event tail and provider health bars
- Bearer-token auth (optional, via `FREELLAMA_TOKEN`)
- Loud LAN security banner when listening on `0.0.0.0` without an auth token
- Opt-in telemetry (`FREELLAMA_TELEMETRY=on`), default OFF
- Docker image + `docker-compose.yml` (`frl_app` + `frl_watcher` services)
- GitHub Actions CI: lint + mypy + pytest matrix py3.11/3.12/3.13
- MIT license
