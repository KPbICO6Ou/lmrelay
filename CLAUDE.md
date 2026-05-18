# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Authoritative references

Before changing architecture or terminology, read:

- `CONTEXT.md` — domain glossary. Words like Provider, Channel, Candidate, Wire Protocol vs Wire Format, Capability, Cooldown vs Health Score vs Key Revocation have specific meanings here. Do not invent synonyms.
- `docs/adr/0001-canonical-form-as-routing-pivot.md` — why translators are organized as `N + M` (`<api>_to_canonical` + `canonical_to_<api>`) rather than an `N × M` matrix. Do not "simplify" by collapsing canonical types.
- `docs/architecture.md` — request flow diagram and routing principles.

## Stack

Python 3.11+, FastAPI + uvicorn, httpx (async), Pydantic v2 for the canonical types, Rich for the TUI. No Flask, no SQLAlchemy, no Celery — those appear in the user's global style guide but are not used here.

## Developer commands

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"   # dev setup
.venv/bin/python -m pytest                                   # unit + integration (e2e is excluded by default via addopts)
.venv/bin/python -m pytest tests/unit/test_router_failover.py::test_name  # single test
.venv/bin/python -m pytest -m e2e                            # real-provider tests (needs keys in ~/.freellama/.env)
.venv/bin/ruff check freellama tests                         # lint
.venv/bin/mypy freellama                                     # type check
.venv/bin/freellama serve                                    # run the gateway on :11434
```

`pytest.ini_options.addopts = "-m 'not e2e'"` — the `e2e` marker is opt-in. Adding new e2e tests requires the marker, otherwise they run in default CI.

## Architecture

One FastAPI process exposes three client-facing **Wire Protocols** on the same port:

- `/api/*` — Ollama Wire Protocol
- `/v1/*` — OpenAI Wire Protocol
- `/anthropic/v1/*` — Anthropic Wire Protocol

Every request lands in `server/routes_<protocol>.py`, is translated to **Canonical Form** (`freellama/core/types.py:ChatRequest` / `ChatResponseChunk` / `EmbeddingRequest`) via `translators/<api>_to_canonical.py`, then passed to `core/router.dispatch_chat` / `dispatch_embed`. The router never sees client-specific JSON.

`router.build_candidate_chain` resolves the **Model Reference** to an ordered list of **Candidates** = `(provider_name, api_key, provider_model_id)` triples. The resolver lives in `core/model_resolver.py` and uses the materialized **Catalog Index** (`core/catalog_index.py`) — a cached cross-provider view rebuilt only when any `provider.catalog` attribute is re-assigned. **Contract**: a Provider's `refresh_catalog` must re-assign `self.catalog = [...]`, never mutate in place — the index invalidation depends on `id(self.catalog)` changing.

Failover iterates over Candidates in health-sorted order, skipping any **Channel** = `(provider_name, api_key)` currently in **Cooldown**. On `CanonicalError` the router records a failure on the Channel's Health Score, marks Cooldown per **Error Class** (`core/errors.py`), and tries the next Candidate. `core/health.py:HealthTracker` is persisted to `~/.freellama/health.json`; `core/cooldown.py:CooldownMatrix` is in-memory only.

**Provider adapters** in `freellama/providers/`:

- Six of seven adapters (`openrouter`, `groq`, `nvidia_nim`, `huggingface`, `cerebras`, `cloudflare_wai`) call into `providers/openai_compat.py`, which serializes the canonical request via `translators/canonical_to_openai.serialize_chat_request` and parses the SSE stream. Reuse of `canonical_to_openai` for upstream serialization is intentional — same Wire Format, two edges (see ADR-0001).
- `providers/ollama_backend.py` is the only adapter for non-OpenAI upstream (a local Ollama daemon) and uses its own serialize/parse helpers.

Aliases (`free`, `fast`, `coding`, `vision`, `embed`, `quality`) are virtual Model References defined in `core/aliases.py:ALIASES`. They resolve to a ranked list of Provider Models filtered by Capability and keyword. The Catalog Index pre-computes lowercase model ids so alias filtering avoids per-request `.lower()`.

## State files

All under `~/.freellama/`:

- `.env` — provider keys (multiple keys per provider via `_2`, `_3` suffix)
- `health.json` — rolling success window per Channel (persisted)
- `catalog.json` — last-known Provider Models per Provider (warm-start cache)
- `events.jsonl` — append-only dispatch log read by `freellama dashboard`
- `watcher.json` — last probe state from `freellama-watcher`

## Branch and PR workflow

Multi-phase work uses `phase-N-<slug>` branches off `main`. Each phase = one PR via `gh pr create`. CHANGELOG.md follows Keep-a-Changelog under `## [Unreleased]`. Never mention AI assistance in commits, PR descriptions, or CHANGELOG entries — see the user's global `~/.claude/CLAUDE.md` for the full policy.

## Code style specifics for this repo

- Every Python file starts with `#!/usr/bin/env python3` shebang, `# -*- coding: utf-8 -*-`, and a one-line module docstring. Ruff's `UP009` is ignored on purpose.
- No leading underscore for "private" or "internal" names — the project follows the global rule of avoiding `_`-prefixed identifiers except for dunders. Helper modules expose plain names.
- Type hints required on new public functions; `disallow_untyped_defs` is **off** in mypy config, so internal helpers may skip annotations when the type is obvious.
- Logging via `logger = logging.getLogger(__name__)`. Error logs always include `type(exc).__name__`, message, and traceback. No `print()`.
- The line-length limit (`ruff line-length = 100`) is intentionally relaxed — `E501` is ignored for readability of long log strings and Russian comments.

## Pending refactors noted in code

- `cli/watcher.py:rotation_count` → rename to `failure_count`; docstring claims "auto-rotates" but the watcher does not rotate (see `CONTEXT.md` flagged ambiguities).
- `CooldownMatrix` and `HealthTracker` will be renamed to `ChannelCooldown` / `ChannelHealth` in a future refactor to match `CONTEXT.md` terminology.
