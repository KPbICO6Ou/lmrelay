# Canonical Form as the only router-level type

freellama exposes three client-facing **Wire Protocols** (Ollama, OpenAI,
Anthropic) and dispatches to seven upstream Providers, most of which speak the
OpenAI **Wire Format** and one of which (local Ollama) speaks the Ollama Wire
Format. To avoid an N×M matrix of direct translators (~42 files on the current
roster, growing with each new client API or upstream family), every request is
translated to a single in-process **Canonical Form** (`ChatRequest`,
`ChatResponseChunk`, `EmbeddingRequest`, `EmbeddingResponse` in
`core/types.py`) on entry, and the router plus every `BaseProvider.stream_chat`
implementation is defined solely on these types. Each client edge needs one
`<api>_to_canonical` + one `canonical_to_<api>` file; each upstream family
needs one serialize/parse pair shared across all Providers in that family — so
the count is **N + M**, not N × M.

## Status

accepted

## Considered alternatives

- **Direct N×M translators** between every client format and every upstream
  format. Rejected: combinatorial explosion, no place to put failover logic
  that is format-agnostic, every new client API or upstream family multiplies
  work.
- **Drop the unified `BaseProvider.stream_chat` signature** and let each
  Provider expose its own native types, with router branching on Provider
  identity. Rejected: removes the only natural seam for shared concerns —
  cooldown, health score, key rotation, event logging — and pushes them into
  every adapter.
- **One Wire Format wins (OpenAI) and everything is "translated" to it.**
  Rejected: ties the internal model to one vendor's evolving schema, makes it
  hard to support Anthropic-only features (typed content blocks, tool_result
  shape) without leaks.

## Consequences

- **Translator files are direction-agnostic with respect to which edge they
  serve.** `translators/canonical_to_openai.serialize_chat_request` is reused
  by `providers/openai_compat.py` to encode upstream requests; this is the
  pattern, not duplication.
- **New OpenAI-compatible upstream = one ~70-line adapter file**, no new
  translators. Adding a new client Wire Protocol = two translator files
  (`*_to_canonical`, `canonical_to_*`) plus a routes module; all Providers
  light up automatically.
- **The Canonical Form is the public contract for every Provider author.**
  Any feature a Provider cannot represent in Canonical Form is silently lost
  on that path; conversely, any future enrichment (e.g. structured reasoning
  tokens) must extend the Canonical types first, then translators, then
  Providers. The Canonical types in `core/types.py` are the single point of
  evolution for the wire surface.
