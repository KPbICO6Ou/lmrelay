# freellama

A local LLM gateway that emulates Ollama, OpenAI, and Anthropic on one port and
fails over across free-tier cloud providers. This document fixes the domain
vocabulary so code, docs, and conversations stay aligned.

## Language

### Model identity

**Model Reference**:
The string a client sends in `model` field of a request. Must be resolved
before dispatch. Accepts four syntactic forms:

- an **Alias** — `"free"`, `"fast"`, `"coding"`;
- a fully-qualified `"<provider>/<provider_model_id>"` — `"openrouter/qwen/qwen3-coder:free"`;
- an Ollama-style short name — `"llama3"`, `"qwen3-coder"`, mapped via `OLLAMA_STYLE_MAP`;
- a bare **Provider Model** id — `"llama-3.3-70b-versatile"`, searched across all providers.

_Avoid_: "model name" or bare "model" as variable names in new code; prefer
`model_reference`.

**Provider Model**:
A concrete model offered by one provider, identified by `provider_model_id`.
Unique only in the pair `(provider, provider_model_id)` — the same id may not
exist on a different provider, and equal short suffixes on different providers
are different Provider Models.

_Avoid_: "model id" or "model name" when the provider is not obvious from
context; prefer `provider_model_id`.

**Alias**:
A virtual name with no upstream anchor. Resolves to a ranked list of Provider
Models drawn from a fixed `prefer_providers` order plus an optional
`keyword_filter`. Lives in `freellama/core/aliases.py:ALIASES`.

_Avoid_: "virtual model", "meta model".

### Providers and routing

**Provider**:
A Python adapter object (subclass of `BaseProvider`) that translates the
canonical request into one upstream HTTP API and back. One Provider = one
upstream service.

_Avoid_: "client" (overloaded with API client), "backend" (used for the local
Ollama upstream case only).

**Provider Name**:
The stable string identifier of a Provider (`"openrouter"`, `"groq"`,
`"nvidia_nim"`, …). Acts as the key in `providers: dict[str, BaseProvider]`,
in `KeyRing`, and everywhere a Channel is addressed.

_Avoid_: a bare `provider: str` parameter — use `provider_name: str`.

**Channel**:
The pair `(provider_name, api_key)`. One Channel = one possible failover route
to one upstream through one specific credential. A Channel owns its own
health score (rolling window of successes) and its own cooldown state (per
error class). It does **not** own the Provider Model — see Candidate below.

_Avoid_: "credential pair", "(provider, key) tuple" in prose. _Pending_: class
names `CooldownMatrix` / `HealthTracker` will be renamed to use this term in a
later refactor; not in scope now.

**Candidate**:
The triple `(provider_name, api_key, provider_model_id)` = a Channel plus a
Provider Model. The failover loop iterates over an ordered list of Candidates.

_Avoid_: "attempt" (used loosely for one failed try inside the loop).

## Relationships

- A **Model Reference** resolves to zero or more **Provider Models**.
- An **Alias** resolves to a ranked list of **Provider Models** at request time
  (order = `prefer_providers` × catalog order, filtered by capability + keyword).
- A **Provider Model** is owned by exactly one **Provider**.
- A **Channel** belongs to exactly one **Provider**; a Provider has 0..N
  Channels (one per available API key).
- A **Candidate** = **Channel** + **Provider Model**. Failover iterates over
  Candidates, health-sorted by their Channel.

### Reliability mechanisms

**Error Class**:
The domain-level classification of an upstream failure. An enum (`AUTH`,
`RATE_LIMIT`, `QUOTA_EXHAUSTED`, `MODEL_NOT_FOUND`, `UPSTREAM_5XX`, `TIMEOUT`,
`TRANSPORT`, `UNKNOWN`) defined in `core/errors.py`. Every provider classifies
its failures into this taxonomy; failover policy reads from it.

_Avoid_: "error code", "failure type" in domain prose.

**Cooldown**:
A temporal block applied to a Channel after a runtime failure. TTL is decided
by the failure's Error Class (seconds to an hour). The failover loop **skips**
a Channel whose Cooldown has not expired. State is in-memory only and resets
on process restart.

_Avoid_: "ban", "blacklist", "circuit breaker" — Cooldown is per-Channel and
strictly time-based.

**Health Score**:
A rolling success rate over a Channel's last N outcomes. Affects **only the
order** in which Candidates are tried — never blocks. State is persisted to
`health.json` and survives restarts.

_Avoid_: "uptime", "reliability score" — neither term captures the rolling
window or the sort-only effect.

**Key Revocation**:
The state of a Channel whose key has been declared invalid for the rest of the
process lifetime (typically after `AUTH`). Implemented today as a Cooldown with
an effectively-infinite TTL, but conceptually a distinct mechanism — it is
not "try later", it is "never until restart". Process-local, not persisted on
purpose: an externally-restored key gets retried after restart.

_Avoid_: "permaban", "key disabled" — both lose the "until restart" nuance.

### Request shape across layers

**Canonical Form**:
The Pydantic models in `core/types.py` (`ChatRequest`, `ChatResponseChunk`,
`EmbeddingRequest`, `EmbeddingResponse`) that every wire format translates
to/from. The router and `BaseProvider.stream_chat` are defined only on these
types — they never see client- or upstream-specific JSON.

_Avoid_: "internal model", "DTO", "intermediate format". As an adjective:
`canonical request`, `canonical chunk`.

**Wire Protocol**:
The REST surface of one client-facing API (URLs, methods, endpoint semantics).
freellama exposes three: **Ollama Wire Protocol** (`/api/*`), **OpenAI Wire
Protocol** (`/v1/*`), and **Anthropic Wire Protocol** (`/anthropic/v1/*`).
Upstream providers each have their own Wire Protocol, which freellama does
not publish.

_Avoid_: bare "API" — overloaded with REST API, Python API, provider API.

**Wire Format**:
The JSON body shape, independent of direction or endpoint. Three families:
**OpenAI Wire Format**, **Anthropic Wire Format**, **Ollama Wire Format**. One
Wire Format may live on both edges — OpenAI Wire Format is used by both the
client-facing `/v1/*` and by every OpenAI-compatible upstream
(`providers/openai_compat.py`).

_Avoid_: "JSON shape", "request body schema", "payload format".

### Relationship between the three

- A **Wire Protocol** has exactly one **Wire Format** for its requests and one
  for its responses; in freellama the request and response Wire Format match
  by family.
- The same **Wire Format** may serve multiple edges — client and upstream.
  Translator files (`translators/<family>_to_canonical.py`,
  `translators/canonical_to_<family>.py`) are direction-agnostic with respect
  to which edge they serve.
- **Canonical Form** is the only format that crosses the router and the
  Provider boundary. Everything outside that boundary is a Wire Format.

### Capability

**Capability**:
A statically declared flag about what a Provider, in principle, can do. The
fixed set is `chat`, `stream`, `tools`, `embed`, `vision`, `json`. A Provider
declares its set via `BaseProvider.supports()`. The resolver uses Capability
as a **hard filter** at chain-build time — a Provider that does not support
the required Capability is dropped before Cooldown and Health Score are even
consulted.

_Avoid_: "feature", "modality", "support flag".

_Known limitation_: Capability is per-**Provider**, not per-**Provider Model**.
A Provider that advertises `tools` may still have individual Provider Models
without tool-calling support; this is not modelled today. Introducing a
per-model variant would warrant a new term (e.g. _Model Capability_) — out of
scope for now.

### Catalog

**Catalog**:
The list of Provider Models declared by one Provider. Lives on the Provider
object as `self.catalog`; refreshed via `refresh_catalog(api_key)` which issues
an HTTP request to the upstream. A snapshot is mirrored on disk
(`~/.freellama/catalog.json`) so a fresh process can start without an upstream
roundtrip.

_Contract_: A Catalog refresh **must re-assign** `self.catalog = [...]` rather
than mutate the existing list in place. Downstream code (the in-memory model
index, cached `/v1/models` and `/api/tags` payloads) uses the identity of the
list to detect changes; in-place mutation would silently leave consumers stale.

_Avoid_: "model list", "models catalog".

### Keys

**Key**:
One API credential issued to a user by an upstream Provider. A string. Read
from `~/.freellama/.env` into the Key Ring at process start. Never written to
logs in full — always masked via `mask_key(...)`.

_Avoid_: "API key" in code/CONTEXT prose; "secret"; "token" (overloaded with
the response token concept).

**Key Ring**:
The ordered pool of Keys belonging to one Provider. May be empty — a Provider
with an empty Key Ring has no Channels and is excluded from failover entirely.
The order of Keys in the Key Ring is preserved and serves as the tie-breaker
when two Channels have the same Health Score.

_Rationale_: multiple Keys per Provider is a first-class feature, not a
deployment convenience. Each Key typically corresponds to a separate free-tier
account, so a multi-Key Provider multiplies the free quota available. This is
why Health Score and Cooldown live on the **Channel**, not the Provider.

_Avoid_: "key pool", "credentials list".

### Background subsystem

**Watcher**:
A separate CLI process (`freellama-watcher`) that periodically sends a tiny
chat request through the gateway. Purpose: keep **Health Score** fresh during
idle periods so the failover sort does not rely on stale samples. State is
written to `~/.freellama/watcher.json` (`last_probe_at`, `last_probe_ok`,
`last_probe_detail`, `failure_count`). The Watcher itself does not modify
Cooldown or Health Score — those are updated as the normal side effect of the
probe request passing through the router.

_Avoid_: "health monitor", "uptime checker".

## Flagged ambiguities

- **"rotation"** appears in `cli/watcher.py` (`rotation_count`, the docstring
  "Auto-rotates on failure") but the Watcher does not rotate anything — it is
  a failure counter. As a domain term, **Rotation** refers exclusively to
  multi-Key Channel rotation within the failover loop (README "multi-key
  rotation"). _Pending fix_: rename the Watcher field to `failure_count` and
  correct the docstring at next refactor.
