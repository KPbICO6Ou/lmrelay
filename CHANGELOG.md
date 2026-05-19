# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **Project renamed `freellama` → `lmrelay`.** Reflects the broader
  scope: balancer / gateway for LLM providers with upcoming profiles
  and tokens, not just a free-tier-only Ollama drop-in.
  - PyPI: `pip install lmrelay`
  - CLI: `lmrelay`, `lmrelay-watcher`
  - Env vars: `FREELLAMA_*` → `LMRELAY_*`
  - State dir: `~/.freellama/` → `~/.lmrelay/`
  - Config file: `freellama.toml` → `lmrelay.toml`
  - Docker prefix: `frl_*` → `lmr_*`
  - systemd: `freellama.service` → `lmrelay.service`
  - HTTP header: `X-Freellama-Request-Id` → `X-Lmrelay-Request-Id`
  - Integration stub-token: `freellama-stub-token` → `lmrelay-stub-token`
  Existing installs must migrate config + state by hand; there is no
  automatic shim.

### Added
- Google Gemini as an upstream provider via the OpenAI-compatible endpoint
  (`generativelanguage.googleapis.com/v1beta/openai`). `GEMINI_API_KEY[_N]`
  recognised on startup. Capabilities: chat, stream, tools, embed, vision,
  json. Short names `gemini`, `gemini-flash`, `gemini-pro`, `gemini-2.5`,
  `gemini-2.0`, `gemini-1.5`, `gemini-3` resolve to Gemini models; `gemini`
  is also considered by the `free`, `fast`, `quality`, `coding`, `vision`,
  and `embed` virtual aliases.
- Catalog entries from GeminiProvider carry a `task` tag (`chat` or
  `embedding`); `core.aliases.model_task()` reads it (or falls back to
  a substring heuristic for other providers). `resolve_alias` filters by
  task so chat aliases never accidentally route to an embedding model.
- `lmrelay ping` — lists every provider with its enabled/disabled
  status (key configured / explicitly disabled / ready) and, unless
  `--no-probe` is passed, sends a minimal `Reply with one word: pong`
  chat request (max_tokens=4) to the first model of each enabled
  provider. Supports `--provider`, `--no-probe`, `--json`.
- `LMRELAY_DISABLED_PROVIDERS` env var — comma-separated list of
  provider names that the router will skip even when their key is set.
  Disabled providers are dropped from `app.state.providers` at lifespan
  startup.
- Per-provider free/paid catalog toggle. Each `[provider.X]` table
  takes four optional fields:
  `include_free` (default `true`), `include_paid` (default `false`),
  `include_extra` (fnmatch globs always included), `exclude`
  (fnmatch globs always dropped — wins over the other rules).
  `BaseProvider.list_models()` is now non-abstract and returns the
  subset that `self.filter.allows()` keeps. Each catalog entry carries
  a `tier` tag (`"free"` or `"paid"`); OpenRouter classifies by the
  `pricing.prompt` field, other providers default to free.
  Added `BaseProvider.list_all_models()` that bypasses the filter.
- `core.provider_filter.ProviderFilter` + `build_provider_filter`;
  `providers.registry.load_provider_filters()` and a wiring step in
  `build_providers` that applies them.

- `lmrelay.toml` config — sectioned by `[provider.X]` with one
  `[[provider.X.keys]]` block per credential. Resolution order:
  `./lmrelay.toml` (local checkout, gitignored) →
  `~/.lmrelay/lmrelay.toml` (installed) → built-in defaults.
  Process env vars override.
- `lmrelay reload` CLI command + `POST /admin/reload` endpoint.
  Re-reads `lmrelay.toml` and `.env`, rebuilds the key ring + active
  provider list, clears the cooldown matrix. Host/port stay bound.
  Auth via the existing `Authorization: Bearer <LMRELAY_TOKEN>`.
- `lmrelay.toml.example` template.
- `deploy/systemd/lmrelay.service` and
  `deploy/systemd/lmrelay-watcher.service` with `ExecReload=`
  wired to `lmrelay reload`; `deploy/README.md` install guide.
- `docker-compose.yml`: documents `lmrelay.toml` mount via
  `./.lmrelay/`; sets `LMRELAY_HOME=/root/.lmrelay`.
- Per-key model filter — each `[[provider.X.keys]]` block may carry a
  `models = ["pattern", ...]` allow-list of fnmatch globs (e.g.
  `["*:free"]`, `["meta-llama/*"]`, `["gemini-2.5-*"]`). The router's
  candidate chain only includes a `(provider, key, model)` triple if
  the key's allow-list (when present) matches the model id. Empty /
  missing → no filter. `KeyRing` now exposes `KeyEntry` records via
  `get_entries(provider)` and `find_entry(provider, api_key)`;
  `get(provider)` still returns `list[str]` for backward compatibility.
  `lmrelay keys` shows `label` and `models` columns.
- `Makefile` with developer targets:
  `install`, `test`, `lint`, `fmt`, `typecheck`, `check`,
  `clean`, `serve`, `reload`, `ping`, `build`, `docker`,
  `compose-up`, `compose-down`. `make` (no args) prints help.
- `.gitignore`: ignores local `lmrelay.toml`, keeps
  `lmrelay.toml.example` tracked; restructured into IDE / Python
  build / type-checker / dotenv / markdown sections, with broad
  `*.md` ignore + whitelist for `README.md`, `CHANGELOG.md`,
  `CONTRIBUTING.md`, and `docs/**/*.md`.

### Changed
- All provider subclasses now call `super().__init__()` in their
  `__init__` to seed `self.catalog` and `self.filter`. Their custom
  `list_models` overrides were removed; tier tagging happens in
  `refresh_catalog`.
- Gemini chat-model whitelist is now a generation-agnostic regex
  (`gemini-<N>[.<M>]-(flash|pro)[-suffix]*`) instead of a static
  substring list. Gemini 3 (`gemini-3-flash-preview`, `gemini-3-pro`,
  ...) and any future `gemini-<N>-flash/pro` lines come online without
  code edits. Short names `gemini`, `gemini-flash`, `gemini-pro` now
  prefer 3-family first; new short name `gemini-3` resolves to the
  3 family. `coding` and `vision` keyword filters extended for
  `gemini-3-flash` / `gemini-3-pro`.

### Fixed
- `gemini-pro` short name no longer falls back to the sunsetted
  `gemini-1.5-pro`; it points at `gemini-3-pro` / `gemini-2.5-pro`.
- `vision` alias keyword filter narrowed from the over-broad `gemini-2`
  prefix to explicit family entries.
- Removed dead `model_supports_vision` helper from `providers/gemini.py`.
- `test_gemini_provider` no longer constructs `GeminiProvider(http=None)`.

### Removed
- Local-only repo-root docs untracked: `CLAUDE.md`, `CONTEXT.md`,
  `ROADMAP.md` (kept on disk, ignored going forward).
- `install.sh` — redundant with `pipx install lmrelay` /
  `pip install lmrelay` / `uv tool install lmrelay`. The README
  now points to those directly.

## [0.0.0] - 2026-05-18 (as `freellama`)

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
- CLI: `init`, `serve`, `keys`, `list`, `doctor`, `audit`, `bench`, `run`, `bind`, `telemetry`, `dashboard`, `version`
- Host helper script `scripts/migrate-ollama.py` (moves a local Ollama off :11434 and registers it as a backend)
- Agent integrations: `claude`, `openclaw`, `codex`, `gemini` (runners) and `aider`, `continue`, `cursor`, `lobechat` (binders)
- `lmrelay-watcher` daemon that probes head-of-chain on a configurable interval
- TUI dashboard (`lmrelay dashboard`) with live event tail and provider health bars
- Bearer-token auth (optional, via `LMRELAY_TOKEN`)
- Loud LAN security banner when listening on `0.0.0.0` without an auth token
- Opt-in telemetry (`LMRELAY_TELEMETRY=on`), default OFF
- Docker image + `docker-compose.yml` (`frl_app` + `frl_watcher` services)
- GitHub Actions CI: lint + mypy + pytest matrix py3.11/3.12/3.13
- MIT license
