# Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                          freellama serve                             │
│                        :11434 (FastAPI app)                          │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│   /api/*           /v1/*           /anthropic/v1/*    /health        │
│   (Ollama)         (OpenAI)        (Anthropic)        (probes)       │
│      │                │                  │                           │
│      ▼                ▼                  ▼                           │
│            translators.*_to_canonical                                │
│                  └────►   canonical ChatRequest  ◄────┐              │
│                              (Pydantic)               │              │
│                                  │                    │              │
│                                  ▼                    │              │
│                         core.router.dispatch_chat                    │
│                         ┌────────────────────────┐                   │
│                         │ resolve model / alias  │                   │
│                         │ build (provider,key)-  │                   │
│                         │   chain (health-sorted)│                   │
│                         └─────────┬──────────────┘                   │
│                                   ▼                                  │
│                         for pair in chain:                           │
│                            if cooldown.is_cooling(pair): skip        │
│                            try provider.stream_chat(...)             │
│                            classify error, mark cooldown, continue   │
│                                   │                                  │
│                                   ▼                                  │
│                            providers/<name>.py                       │
│      ┌────────┬──────────┬─────────┬──────────┬─────────┐           │
│      ▼        ▼          ▼         ▼          ▼         ▼           │
│  OpenRouter Groq    NVIDIA HF Cerebras  CF-WAI  Local Ollama        │
│                                                                      │
│             translators.canonical_to_* renders the chunks back       │
└──────────────────────────────────────────────────────────────────────┘
```

## Principles

- **One canonical format.** `core/types.py` defines `ChatRequest`,
  `ChatResponseChunk`, `EmbeddingRequest`. Every wire protocol translates
  to/from these on the edges — `N + M` translators instead of `N × M`.
- **Provider = pure adapter.** No failover logic, no business rules; just
  serialize canonical, parse upstream errors into `ErrorClass`.
- **Failover lives in `core/router.py`.** A single ordered loop over
  `(provider, key, model_id)` triples. Per-class cooldown decides what to
  skip; health-score decides the order.
- **State files** live under `~/.freellama/`:
  - `health.json` — sliding success window per `(provider, key)`
  - `catalog.json` — cached upstream model lists
  - `events.jsonl` — append-only dispatch log for the dashboard
  - `watcher.json` — last probe state from `freellama-watcher`
