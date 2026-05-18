# ROADMAP.md — `freellama`

> **Назначение документа.** Техническое задание и одновременно roadmap нового
> отдельного проекта `freellama`. Покрывает финальное состояние v1.0:
> структуру репо, имена модулей и функций, конфиг, API-поверхность всех
> трёх протоколов, провайдеров, failover-движок, CLI, агент-launcher'ы,
> watcher, тесты, docker, distribution. Никаких отсылок к каким-либо
> существующим OSS-проектам — `freellama` пишется с нуля. Код-стиль —
> `~/.claude/CLAUDE.md` + `~/.claude/rules/python.md`.

---

## 1. Концепция и позиционирование

**`freellama` — это локальный сервер, эмулирующий Ollama, который вместо
GPU использует пул бесплатных tier'ов облачных LLM-провайдеров с
автоматическим failover'ом.**

Drop-in замена Ollama-бинарника на порту `11434`. Любой клиент,
который умеет говорить с Ollama (Open WebUI, LobeChat, Continue,
Page Assist, n8n, AnythingLLM, Cherry Studio), получает доступ к
~30+ бесплатным моделям через единый endpoint. Параллельно сервер
говорит на OpenAI- и Anthropic-протоколах, что позволяет одной
командой запустить Claude Code, OpenClaw, Aider, Continue, Cursor
без оплаты вендорам.

### Ценностное предложение в одной фразе

> Один локальный endpoint, три протокола (Ollama / OpenAI / Anthropic),
> семь бесплатных провайдеров, ноль конфигурации после установки.

### Не-цели (что `freellama` **не** делает)

- Не хостит модели локально (для этого есть настоящая Ollama, которую
  мы умеем втягивать как один из провайдеров).
- Не предоставляет облачный SaaS — local-first, BYO ключи, твоя
  машина ходит к провайдерам напрямую.
- Не управляет квотами / биллингом — провайдер сам это делает.
- Не fine-tune'ит, не тренирует, не хостит embeddings-store.
- Не пытается обходить ToS провайдеров — использует только их
  публично заявленные free tier'ы.

### Целевая аудитория

1. **Ollama-power-users** — у них уже подключены Open WebUI / LobeChat /
   Continue к локальной Ollama, GPU не тянет большие модели, хотят
   расширить каталог без покупки железа.
2. **Coding-CLI пользователи** — хотят Claude Code / OpenClaw / Aider
   без $20/мес подписки.
3. **Self-hoster'ы / homelab** — хотят единый шлюз для всей домашней
   сети с failover'ом.

---

## 2. Архитектура (поток запроса)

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
│  translators.ollama_to_openai                                        │
│                  └────►   canonical ChatRequest  ◄────┐              │
│                              (Pydantic)               │              │
│                                  │                    │              │
│   translators.openai_to_ollama   │   translators.anthropic_to_openai │
│   (back-translate response)      │                                   │
│                                  ▼                                   │
│                         core.router.dispatch_chat                    │
│                         ┌────────────────────────┐                   │
│                         │ resolve model / alias  │                   │
│                         │ build (provider,key)-  │                   │
│                         │   chain (health-sorted)│                   │
│                         └─────────┬──────────────┘                   │
│                                   ▼                                  │
│                         for pair in chain:                           │
│                            if cooldown.is_cooling(pair): skip        │
│                            try provider.send(canonical_req, key)     │
│                            classify error, mark cooldown, continue   │
│                                   │                                  │
│                                   ▼                                  │
│                            providers/<name>.py                       │
│      ┌────────┬──────────┬─────────┬──────────┬─────────┐           │
│      ▼        ▼          ▼         ▼          ▼         ▼           │
│  OpenRouter Groq    NVIDIA NIM HF Cerebras CloudflareWAI Ollama     │
│                                                            (local)  │
└──────────────────────────────────────────────────────────────────────┘

           ┌──────────────────────────────────────────┐
           │           freellama-watcher              │
           │   probe head of chain каждые 60s         │
           │   при провале → rotate, обновить health  │
           │   состояние: ~/.freellama/watcher.json   │
           └──────────────────────────────────────────┘
```

### Принципы

- **Один внутренний канонический формат** — `core.types.ChatRequest` /
  `ChatResponseChunk`. Любой входящий протокол (Ollama / OpenAI /
  Anthropic) приводится к нему на входе, любой исходящий восстанавливается
  на выходе. Это даёт N+M translator'ов вместо N×M.
- **Провайдер — это адаптер canonical-формата к одной реальной HTTP-API.**
  Никакой бизнес-логики, никакого failover'а внутри — только перевод
  туда-обратно и парсинг ошибок.
- **Failover живёт в `core/router.py`.** Один цикл по chain'у, без
  знания провайдер-специфики.
- **Cooldown — отдельная in-memory структура** с TTL по `(provider, key,
  error_class)`. Stateless между перезапусками (нет смысла переносить —
  cooldown'ы короткие).
- **Health-score** — отдельная **persistent** структура
  (`~/.freellama/health.json`), скользящее окно 50 последних запросов
  на пару `(provider, key)`.

---

## 3. Структура репозитория

```
freellama/
├── pyproject.toml
├── README.md
├── ROADMAP.md                  # этот файл
├── CHANGELOG.md                # Keep-a-Changelog
├── LICENSE                     # MIT
├── .gitignore
├── .dockerignore
├── .env.example
├── install.sh                  # curl | sh installer (POSIX)
├── Dockerfile
├── docker-compose.yml
├── .github/
│   └── workflows/
│       ├── ci.yml              # ruff + mypy + pytest по матрице 3.11/3.12/3.13
│       └── release.yml         # tag → build → PyPI + GHCR
├── docs/
│   ├── architecture.md
│   ├── providers.md            # таблица capability-матрицы
│   ├── agents.md               # claude / openclaw / codex / gemini / aider / continue / cursor
│   ├── security.md             # LAN exposure, auth, ключи
│   └── api/
│       ├── ollama.md           # /api/* endpoints с примерами curl
│       ├── openai.md           # /v1/* endpoints
│       └── anthropic.md        # /anthropic/v1/* endpoints
├── freellama/
│   ├── __init__.py             # __version__ = "0.1.0"
│   ├── __main__.py             # python -m freellama → cli.main:main
│   ├── config.py               # FreellamaConfig из env
│   ├── logging_setup.py        # LOGGING dict + setup_logging()
│   │
│   ├── cli/
│   │   ├── __init__.py
│   │   ├── main.py             # argparse, entry "freellama"
│   │   ├── cmd_serve.py
│   │   ├── cmd_init.py
│   │   ├── cmd_doctor.py
│   │   ├── cmd_keys.py
│   │   ├── cmd_list.py
│   │   ├── cmd_bench.py
│   │   ├── cmd_audit.py
│   │   ├── cmd_run.py          # run claude / openclaw / codex / gemini
│   │   ├── cmd_bind.py         # bind aider / continue / cursor / lobechat
│   │   ├── cmd_migrate_ollama.py
│   │   ├── cmd_telemetry.py
│   │   ├── cmd_dashboard.py    # TUI на rich
│   │   └── watcher.py          # entry "freellama-watcher"
│   │
│   ├── server/
│   │   ├── __init__.py
│   │   ├── app.py              # FastAPI app + lifespan
│   │   ├── middleware.py       # request logging, CORS, auth
│   │   ├── errors.py           # FastAPI error handlers
│   │   ├── routes_health.py    # /health, /metrics (prometheus text)
│   │   ├── routes_ollama.py    # /api/*
│   │   ├── routes_openai.py    # /v1/*
│   │   └── routes_anthropic.py # /anthropic/v1/messages
│   │
│   ├── translators/
│   │   ├── __init__.py
│   │   ├── ollama_to_canonical.py
│   │   ├── canonical_to_ollama.py
│   │   ├── openai_to_canonical.py
│   │   ├── canonical_to_openai.py
│   │   ├── anthropic_to_canonical.py
│   │   ├── canonical_to_anthropic.py
│   │   └── stream_framing.py   # NDJSON ↔ SSE chunk framing
│   │
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py             # BaseProvider (ABC)
│   │   ├── registry.py         # available_providers(), get_provider()
│   │   ├── openrouter.py
│   │   ├── groq.py
│   │   ├── nvidia_nim.py
│   │   ├── huggingface.py
│   │   ├── cerebras.py
│   │   ├── cloudflare_wai.py
│   │   └── ollama_backend.py   # локальная Ollama на 11435 как provider
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── types.py            # ChatRequest, ChatResponseChunk, EmbeddingRequest
│   │   ├── errors.py           # CanonicalError + ErrorClass enum
│   │   ├── keys.py             # parse_provider_keys, KeyRing
│   │   ├── cooldown.py         # CooldownMatrix
│   │   ├── health.py           # HealthTracker (persistent)
│   │   ├── router.py           # dispatch_chat, dispatch_embed
│   │   ├── model_catalog.py    # ModelCatalog (cached free-models)
│   │   ├── model_resolver.py   # resolve_model_name(name) -> Iter[(provider, model_id)]
│   │   ├── aliases.py          # virtual aliases free/fast/quality/coding
│   │   ├── events.py           # append_event() → ~/.freellama/events.jsonl
│   │   ├── auth.py             # check_bearer_token
│   │   ├── telemetry.py        # opt-in beacon
│   │   └── paths.py            # FREELLAMA_HOME, file locations
│   │
│   ├── integrations/
│   │   ├── __init__.py
│   │   ├── base.py             # BaseIntegration (run + bind интерфейсы)
│   │   ├── claude_code.py
│   │   ├── openclaw.py
│   │   ├── codex.py
│   │   ├── gemini.py
│   │   ├── aider.py
│   │   ├── continue_.py        # underscore чтобы не конфликтовать с keyword
│   │   ├── cursor.py
│   │   └── lobechat.py
│   │
│   └── tui/
│       ├── __init__.py
│       └── dashboard.py
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_keys_parsing.py
│   │   ├── test_cooldown.py
│   │   ├── test_health.py
│   │   ├── test_model_resolver.py
│   │   ├── test_aliases.py
│   │   ├── test_translator_ollama.py
│   │   ├── test_translator_openai.py
│   │   ├── test_translator_anthropic.py
│   │   ├── test_stream_framing.py
│   │   └── test_router_failover.py
│   ├── integration/
│   │   ├── test_api_ollama.py       # FastAPI TestClient + httpx-mock провайдеров
│   │   ├── test_api_openai.py
│   │   ├── test_api_anthropic.py
│   │   └── test_streaming.py
│   ├── e2e/                          # marker e2e, opt-in через FREELLAMA_E2E=1
│   │   ├── test_claude_code_launch.py
│   │   ├── test_openclaw_launch.py
│   │   └── test_openwebui_compat.py  # docker-compose с openwebui
│   └── fixtures/
│       ├── ollama_responses/
│       ├── openai_responses/
│       └── anthropic_responses/
│
└── scripts/
    ├── release.sh
    └── update_provider_catalogs.py   # обновление *_model_metadata.py
```

### Конвенции имён (из `~/.claude/rules/python.md`)

| Что | Стиль | Пример |
|---|---|---|
| Модули | `snake_case.py` | `model_resolver.py` |
| Функции | глагол + существительное | `fetch_free_models`, `dispatch_chat`, `resolve_model_name` |
| Классы | `PascalCase` | `OpenRouterProvider`, `CooldownMatrix`, `KeyRing` |
| Константы | `UPPER_CASE` | `DEFAULT_PORT`, `COOLDOWN_SECONDS`, `TRUSTED_PROVIDERS` |
| Pydantic-модели | `PascalCase`, суффикс по роли | `ChatRequest`, `ChatResponseChunk`, `EmbeddingRequest` |
| Тесты | `test_<unit>.py` + `def test_<behavior>():` | `test_router_failover.py::test_skips_cooling_key` |
| Никаких ведущих `_` | даже для «приватного» — все имена видимые | не `_test_model`, а `probe_model` |

---

## 4. Конфигурация

### 4.1. Environment variables

```bash
# Server bind
FREELLAMA_HOST=0.0.0.0            # default 0.0.0.0 (LAN-visible)
FREELLAMA_PORT=11434              # default 11434 (Ollama-compat)

# State directory
FREELLAMA_HOME=~/.freellama       # default ~/.freellama

# Security
FREELLAMA_TOKEN=                  # optional shared-secret; ПУСТАЯ или unset = auth выключен.
                                  # Если задана — требуется Bearer-заголовок для всех
                                  # /api/* /v1/* /anthropic/v1/* эндпоинтов.
                                  # /health /ready /metrics /docs всегда без auth.

# Behaviour
FREELLAMA_LOG_LEVEL=INFO          # DEBUG / INFO / WARNING / ERROR
FREELLAMA_TELEMETRY=off           # off (default) / on
FREELLAMA_COOLDOWN_SECONDS=60     # cooldown для RATE_LIMIT-классов ошибок
FREELLAMA_REQUEST_TIMEOUT=120     # таймаут запроса к провайдеру (сек)
FREELLAMA_HEALTH_WINDOW=50        # размер окна health-score
FREELLAMA_MODEL_CATALOG_TTL=21600 # 6 часов в секундах

# Local Ollama as backend
OLLAMA_BACKEND_URL=               # http://127.0.0.1:11435 если хочешь
                                  # втянуть локальную Ollama в failover

# Provider keys — одинаковая схема для всех 7 провайдеров
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_API_KEY_2=sk-or-v1-...
OPENROUTER_API_KEY_3=sk-or-v1-...

GROQ_API_KEY=gsk_...
GROQ_API_KEY_2=gsk_...

NVIDIA_NIM_API_KEY=nvapi-...
NVIDIA_NIM_API_KEY_2=nvapi-...

HUGGINGFACE_API_KEY=hf_...
HUGGINGFACE_API_KEY_2=hf_...

CEREBRAS_API_KEY=csk-...
CEREBRAS_API_KEY_2=csk-...

CLOUDFLARE_WAI_API_KEY=...        # API token
CLOUDFLARE_ACCOUNT_ID=...         # обязателен для CF
```

### 4.2. `.env` файл

Грузится из `~/.freellama/.env` через `python-dotenv` на старте.
Env-переменные процесса перебивают `.env`. Это даёт два сценария:

- **Установка для одного user'а** — `freellama init` пишет `~/.freellama/.env`,
  ничего больше делать не надо.
- **Docker / systemd** — `.env` монтируется/наследуется через unit-файл,
  user-home может вообще не существовать.

### 4.3. `freellama/config.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Single source of truth for runtime configuration."""

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Local imports
from freellama.core.paths import FREELLAMA_HOME

load_dotenv(FREELLAMA_HOME / ".env", override=False)

TRUE_VALUES = ("1", "true", "yes", "on", "enabled")


@dataclass(frozen=True)
class FreellamaConfig:
    """Runtime config. Build via `load_config()`, never instantiate directly."""

    host: str
    port: int
    home: Path
    auth_token: str | None
    log_level: str
    telemetry_enabled: bool
    cooldown_seconds: int
    request_timeout: int
    health_window: int
    model_catalog_ttl: int
    ollama_backend_url: str | None


def load_config() -> FreellamaConfig:
    """Build config from env. Called once on server startup and from CLI."""
    return FreellamaConfig(
        host=os.getenv("FREELLAMA_HOST", "0.0.0.0"),
        port=int(os.getenv("FREELLAMA_PORT", "11434")),
        home=FREELLAMA_HOME,
        auth_token=os.getenv("FREELLAMA_TOKEN") or None,
        log_level=os.getenv("FREELLAMA_LOG_LEVEL", "INFO").upper(),
        telemetry_enabled=os.getenv("FREELLAMA_TELEMETRY", "off").lower() in TRUE_VALUES,
        cooldown_seconds=int(os.getenv("FREELLAMA_COOLDOWN_SECONDS", "60")),
        request_timeout=int(os.getenv("FREELLAMA_REQUEST_TIMEOUT", "120")),
        health_window=int(os.getenv("FREELLAMA_HEALTH_WINDOW", "50")),
        model_catalog_ttl=int(os.getenv("FREELLAMA_MODEL_CATALOG_TTL", "21600")),
        ollama_backend_url=os.getenv("OLLAMA_BACKEND_URL") or None,
    )
```

---

## 5. Server (FastAPI) — три протокола на одном порту

### 5.1. Endpoint matrix

#### Ollama-протокол (`/api/*`)

| Method | Path | Поддерживается? | Заметка |
|---|---|---|---|
| GET | `/api/version` | да | возвращает `{"version": "freellama-1.0.0"}` (mock Ollama 0.5.x для совместимости клиентов) |
| GET | `/api/tags` | да | список всех доступных моделей в Ollama-shape |
| POST | `/api/show` | да | детали по модели |
| GET | `/api/ps` | да | пустой массив — мы не «держим модели в памяти» |
| POST | `/api/chat` | да | NDJSON stream / non-stream |
| POST | `/api/generate` | да | NDJSON stream / non-stream |
| POST | `/api/embed` / `/api/embeddings` | да | оба алиаса (Ollama переименовала endpoint в 0.2) |
| POST | `/api/pull` | stub | сразу `{"status":"success"}`, ничего не качаем |
| POST | `/api/push` | stub | 501 с человеческим объяснением |
| DELETE | `/api/delete` | stub | 501 |
| POST | `/api/copy` | stub | 501 |
| POST | `/api/create` | stub | 501 |

#### OpenAI-протокол (`/v1/*`)

| Method | Path |
|---|---|
| GET | `/v1/models` |
| POST | `/v1/chat/completions` (stream + non-stream) |
| POST | `/v1/completions` (legacy completions) |
| POST | `/v1/embeddings` |

#### Anthropic-протокол (`/anthropic/v1/*`)

| Method | Path |
|---|---|
| POST | `/anthropic/v1/messages` (stream + non-stream, tools, tool_use blocks) |

#### Служебное

| Method | Path | Заметка |
|---|---|---|
| GET | `/health` | liveness без auth |
| GET | `/ready` | readiness: проверяет наличие хотя бы одного валидного ключа |
| GET | `/metrics` | prometheus text format (опционально, через `FREELLAMA_METRICS=on`) |

### 5.2. `freellama/server/app.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI application factory + lifespan hooks."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Local imports
from freellama import __version__
from freellama.config import load_config
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.model_catalog import ModelCatalog
from freellama.logging_setup import setup_logging
from freellama.server import (
    middleware,
    errors,
    routes_anthropic,
    routes_health,
    routes_ollama,
    routes_openai,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Wire singletons into app.state, run startup probes, teardown on shutdown."""
    config = load_config()
    setup_logging(config.log_level)

    app.state.config = config
    app.state.key_ring = KeyRing.from_env()
    app.state.health = HealthTracker.load(config.home / "health.json", config.health_window)
    app.state.catalog = ModelCatalog.load(config.home / "catalog.json", config.model_catalog_ttl)

    logger.info(f"freellama {__version__} ready on {config.host}:{config.port}")
    logger.info(f"providers with keys: {app.state.key_ring.providers_with_keys()}")
    yield
    app.state.health.flush()
    logger.info("freellama shutdown complete")


def build_app() -> FastAPI:
    app = FastAPI(
        title="freellama",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    middleware.register(app)
    errors.register(app)

    app.include_router(routes_health.router)
    app.include_router(routes_ollama.router, prefix="/api")
    app.include_router(routes_openai.router, prefix="/v1")
    app.include_router(routes_anthropic.router, prefix="/anthropic/v1")
    return app


app = build_app()
```

### 5.3. Middleware (logging + auth)

```python
# freellama/server/middleware.py
import logging
import time
import uuid

from fastapi import FastAPI, Request, Response, HTTPException

# Local imports
from freellama.core.auth import check_bearer_token

logger = logging.getLogger(__name__)

PUBLIC_PATHS = {"/health", "/ready", "/metrics", "/docs", "/openapi.json"}


def register(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_and_authenticate(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        start = time.monotonic()

        config = request.app.state.config
        if config.auth_token and request.url.path not in PUBLIC_PATHS:
            header = request.headers.get("authorization", "")
            if not check_bearer_token(header, config.auth_token):
                logger.warning(f"{request.client.host} {request.method} {request.url.path}: 401 (auth)")
                return Response(status_code=401, content="Unauthorized")

        response: Response = await call_next(request)
        elapsed = time.monotonic() - start
        client = request.client.host if request.client else "-"
        logger.info(
            f"{client} {request.method} {request.url.path}: "
            f"{response.status_code} ({elapsed:.2f}s) [req={request_id}]"
        )
        response.headers["X-Freellama-Request-Id"] = request_id
        return response
```

---

## 6. Translators (canonical-формат)

### 6.1. `freellama/core/types.py` — canonical-модели

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Canonical request/response models. All wire formats translate to/from these."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict]                        # list для multimodal-blocks
    name: str | None = None
    tool_calls: list[dict] | None = None             # для assistant-сообщений с tool_use
    tool_call_id: str | None = None                  # для role=tool


class ToolDef(BaseModel):
    type: Literal["function"] = "function"
    function: dict                                   # {name, description, parameters(jsonschema)}


class ChatRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    tools: list[ToolDef] | None = None
    tool_choice: str | dict | None = None
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_tokens: int | None = None
    stop: list[str] | None = None
    seed: int | None = None
    response_format: dict | None = None              # structured outputs


class ChatResponseChunk(BaseModel):
    """Один streaming-chunk. Не-streaming — единичный chunk с finish_reason."""
    request_id: str
    model: str
    role: Literal["assistant"] = "assistant"
    delta_text: str = ""
    delta_tool_calls: list[dict] = Field(default_factory=list)
    finish_reason: Literal["stop", "length", "tool_calls", "content_filter"] | None = None
    usage: dict | None = None                        # {prompt_tokens, completion_tokens, total_tokens}


class EmbeddingRequest(BaseModel):
    model: str
    input: str | list[str]


class EmbeddingResponse(BaseModel):
    model: str
    embeddings: list[list[float]]
    usage: dict | None = None
```

### 6.2. Пример translator'а: Ollama → canonical

```python
# freellama/translators/ollama_to_canonical.py
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Translate incoming Ollama /api/chat body to canonical ChatRequest."""

from typing import Any

# Local imports
from freellama.core.types import ChatMessage, ChatRequest, ToolDef


def translate_chat_request(body: dict[str, Any]) -> ChatRequest:
    """Ollama /api/chat body → canonical ChatRequest.

    Ollama shape:
      {
        "model": "llama3",
        "messages": [{"role": "user", "content": "..."}],
        "tools": [...],
        "stream": true,
        "options": {"temperature": 0.7, "num_predict": 512, ...},
        "format": "json" | {jsonschema}
      }
    """
    options = body.get("options") or {}
    return ChatRequest(
        model=body["model"],
        messages=[_translate_message(m) for m in body["messages"]],
        tools=[ToolDef(**t) for t in body.get("tools", [])] or None,
        stream=body.get("stream", True),                # Ollama defaults to streaming
        temperature=options.get("temperature"),
        top_p=options.get("top_p"),
        max_tokens=options.get("num_predict"),
        stop=options.get("stop"),
        seed=options.get("seed"),
        response_format=_translate_format(body.get("format")),
    )


def _translate_message(m: dict) -> ChatMessage:
    return ChatMessage(
        role=m["role"],
        content=m.get("content", ""),
        tool_calls=m.get("tool_calls"),
        tool_call_id=m.get("tool_call_id"),
    )


def _translate_format(fmt) -> dict | None:
    if fmt is None:
        return None
    if fmt == "json":
        return {"type": "json_object"}
    if isinstance(fmt, dict):
        return {"type": "json_schema", "json_schema": {"schema": fmt}}
    return None
```

### 6.3. Пример: canonical → Ollama NDJSON stream

```python
# freellama/translators/canonical_to_ollama.py
import json
from datetime import datetime, timezone
from typing import AsyncIterator

# Local imports
from freellama.core.types import ChatResponseChunk


async def format_chat_stream(
    chunks: AsyncIterator[ChatResponseChunk],
    model: str,
) -> AsyncIterator[bytes]:
    """Canonical chunks → Ollama NDJSON stream bytes."""
    async for chunk in chunks:
        payload = {
            "model": model,
            "created_at": _now_iso(),
            "message": {
                "role": "assistant",
                "content": chunk.delta_text,
            },
            "done": chunk.finish_reason is not None,
        }
        if chunk.delta_tool_calls:
            payload["message"]["tool_calls"] = chunk.delta_tool_calls
        if chunk.finish_reason and chunk.usage:
            payload["done_reason"] = chunk.finish_reason
            payload["prompt_eval_count"] = chunk.usage.get("prompt_tokens", 0)
            payload["eval_count"] = chunk.usage.get("completion_tokens", 0)
        yield (json.dumps(payload) + "\n").encode("utf-8")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
```

### 6.4. Anthropic-translator: главные нюансы

Anthropic API использует:
- `system` как top-level string (не в messages).
- `tool_use` / `tool_result` блоки в `content` массиве (а не `tool_calls`).
- Stream events: `message_start`, `content_block_start`, `content_block_delta`,
  `content_block_stop`, `message_delta`, `message_stop`.

Translator должен:
- На входе вытащить `system` в `messages[0]` с `role=system`.
- `content` blocks разобрать на text + tool_use → `tool_calls`.
- На выходе сериализовать обратно: text-блок и tool_use-блок раздельно,
  испускать SSE-события поверх chunks.

### 6.5. Stream framing

`freellama/translators/stream_framing.py`:

```python
def ndjson_chunk(payload: dict) -> bytes:
    return (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")


def sse_event(event: str | None, data: dict | str) -> bytes:
    """OpenAI-style SSE: 'data: <json>\n\n' либо событие 'event: X\ndata: Y\n\n'."""
    body = json.dumps(data) if isinstance(data, dict) else data
    if event:
        return f"event: {event}\ndata: {body}\n\n".encode("utf-8")
    return f"data: {body}\n\n".encode("utf-8")


def sse_done() -> bytes:
    return b"data: [DONE]\n\n"
```

---

## 7. Providers

### 7.1. `freellama/providers/base.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provider abstract base class. All providers implement this contract."""

import abc
from typing import AsyncIterator, Optional

# Local imports
from freellama.core.errors import CanonicalError
from freellama.core.types import (
    ChatRequest, ChatResponseChunk,
    EmbeddingRequest, EmbeddingResponse,
)


class BaseProvider(abc.ABC):
    """One provider = one upstream HTTP API."""

    name: str                                       # "openrouter", "groq", ...

    @abc.abstractmethod
    def list_models(self) -> list[dict]:
        """Return cached list of free models. Refresh strategy is per-provider."""

    @abc.abstractmethod
    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        """Yield canonical chunks. Raise CanonicalError on failure (BEFORE first chunk yielded).

        After the first chunk is yielded, transport-level errors are logged but
        not re-raised — the client already started receiving bytes.
        """

    @abc.abstractmethod
    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        """Sync embedding request."""

    def supports(self, capability: str) -> bool:
        """capability ∈ {'chat', 'stream', 'tools', 'embed', 'vision'}."""
        return capability in {"chat", "stream"}
```

### 7.2. Capability-матрица (целевая для v1.0)

| Провайдер | chat | stream | tools | embed | vision | json-mode |
|---|---|---|---|---|---|---|
| OpenRouter | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Groq | ✓ | ✓ | ✓ | — | — | ✓ |
| NVIDIA NIM | ✓ | ✓ | ✓ (часть моделей) | ✓ | ✓ | ✓ |
| HuggingFace Router | ✓ | ✓ | ✓ (часть) | ✓ | — | частично |
| Cerebras | ✓ | ✓ | ✓ | — | — | ✓ |
| Cloudflare WAI | ✓ | ✓ | — | ✓ (отдельные модели) | — | частично |
| Ollama (backend) | ✓ | ✓ | ✓ (если модель умеет) | ✓ | ✓ (llava etc) | через `format: json` |

«—» — провайдер не поддерживает; роутер `core/router.py` пропускает таких при выборе chain'а для соответствующего запроса.

### 7.3. Пример провайдера: `freellama/providers/openrouter.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OpenRouter provider — full surface (chat, stream, tools, embed, vision)."""

import json
import logging
from typing import AsyncIterator

import httpx

# Local imports
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.types import (
    ChatRequest, ChatResponseChunk,
    EmbeddingRequest, EmbeddingResponse,
)
from freellama.providers.base import BaseProvider
from freellama.translators.canonical_to_openai import (
    serialize_chat_request, parse_chat_stream_chunk,
)

logger = logging.getLogger(__name__)

OPENROUTER_BASE = "https://openrouter.ai/api/v1"
APP_HEADERS = {
    "HTTP-Referer": "https://github.com/<owner>/freellama",
    "X-Title": "freellama",
}


class OpenRouterProvider(BaseProvider):
    name = "openrouter"

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self._catalog: list[dict] = []

    def supports(self, capability: str) -> bool:
        return capability in {"chat", "stream", "tools", "embed", "vision", "json"}

    def list_models(self) -> list[dict]:
        return self._catalog

    async def refresh_catalog(self, api_key: str) -> None:
        response = await self.http.get(
            f"{OPENROUTER_BASE}/models",
            headers={"Authorization": f"Bearer {api_key}", **APP_HEADERS},
            timeout=30,
        )
        response.raise_for_status()
        all_models = response.json().get("data", [])
        self._catalog = [m for m in all_models if is_free_model(m)]

    async def stream_chat(
        self,
        request: ChatRequest,
        api_key: str,
        provider_model_id: str,
    ) -> AsyncIterator[ChatResponseChunk]:
        body = serialize_chat_request(request, override_model=provider_model_id)
        body["stream"] = True

        headers = {"Authorization": f"Bearer {api_key}", **APP_HEADERS}
        async with self.http.stream(
            "POST", f"{OPENROUTER_BASE}/chat/completions",
            json=body, headers=headers, timeout=None,
        ) as response:
            if response.status_code != 200:
                raise classify_http_error(response)
            async for line in response.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue
                payload = line[len("data: "):]
                if payload == "[DONE]":
                    break
                try:
                    chunk_data = json.loads(payload)
                except json.JSONDecodeError:
                    logger.warning(f"openrouter: malformed SSE chunk: {payload!r}")
                    continue
                yield parse_chat_stream_chunk(chunk_data, model=provider_model_id)

    async def embed(
        self,
        request: EmbeddingRequest,
        api_key: str,
        provider_model_id: str,
    ) -> EmbeddingResponse:
        # ... OpenAI-shaped POST /embeddings ...
        raise NotImplementedError("see openrouter.embed impl")


def is_free_model(model: dict) -> bool:
    """A model is free if pricing.prompt == 0 OR model_id endswith :free."""
    model_id = model.get("id", "")
    pricing = (model.get("pricing") or {}).get("prompt")
    if pricing is not None:
        try:
            if float(pricing) == 0:
                return True
        except (TypeError, ValueError):
            pass
    return ":free" in model_id


def classify_http_error(response: httpx.Response) -> CanonicalError:
    status = response.status_code
    body_text = ""
    try:
        body = response.json()
        body_text = str(body.get("error", {}).get("message", ""))
        code = body.get("error", {}).get("code", "")
    except (ValueError, KeyError):
        code = ""

    if status == 401:
        return CanonicalError(ErrorClass.AUTH, status, body_text or "auth failed")
    if status == 429:
        return CanonicalError(ErrorClass.RATE_LIMIT, status, body_text or "rate limited")
    if status in (402, 403) and "credit" in body_text.lower():
        return CanonicalError(ErrorClass.QUOTA_EXHAUSTED, status, body_text)
    if status == 404 or code == "model_not_found" or "Unknown model" in body_text:
        return CanonicalError(ErrorClass.MODEL_NOT_FOUND, status, body_text)
    if 500 <= status < 600:
        return CanonicalError(ErrorClass.UPSTREAM_5XX, status, body_text)
    return CanonicalError(ErrorClass.UNKNOWN, status, body_text or f"HTTP {status}")
```

### 7.4. `freellama/providers/registry.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Provider registry — single place to instantiate and look up providers."""

import httpx

# Local imports
from freellama.providers.base import BaseProvider
from freellama.providers.cerebras import CerebrasProvider
from freellama.providers.cloudflare_wai import CloudflareWaiProvider
from freellama.providers.groq import GroqProvider
from freellama.providers.huggingface import HuggingFaceProvider
from freellama.providers.nvidia_nim import NvidiaNimProvider
from freellama.providers.ollama_backend import OllamaBackendProvider
from freellama.providers.openrouter import OpenRouterProvider

PROVIDER_NAMES = (
    "openrouter", "groq", "nvidia_nim", "huggingface",
    "cerebras", "cloudflare_wai", "ollama_backend",
)


def build_providers(http: httpx.AsyncClient) -> dict[str, BaseProvider]:
    return {
        "openrouter":      OpenRouterProvider(http),
        "groq":            GroqProvider(http),
        "nvidia_nim":      NvidiaNimProvider(http),
        "huggingface":     HuggingFaceProvider(http),
        "cerebras":        CerebrasProvider(http),
        "cloudflare_wai":  CloudflareWaiProvider(http),
        "ollama_backend":  OllamaBackendProvider(http),
    }
```

---

## 8. Core router / failover / cooldown / multi-key

### 8.1. Каноническая таксономия ошибок

```python
# freellama/core/errors.py
from dataclasses import dataclass
from enum import Enum


class ErrorClass(str, Enum):
    AUTH = "auth"                       # 401 → drop key до конца процесса
    RATE_LIMIT = "rate_limit"           # 429 → cooldown N секунд
    QUOTA_EXHAUSTED = "quota_exhausted" # дневной/месячный лимит → skip provider до полуночи
    MODEL_NOT_FOUND = "model_not_found" # next provider
    UPSTREAM_5XX = "upstream_5xx"       # next pair, без cooldown
    TIMEOUT = "timeout"                 # next pair
    TRANSPORT = "transport"             # сеть упала, next pair
    UNKNOWN = "unknown"                 # next pair, log WARNING


@dataclass
class CanonicalError(Exception):
    error_class: ErrorClass
    http_status: int | None
    message: str

    def __str__(self) -> str:
        return f"{self.error_class.value} (HTTP {self.http_status}): {self.message}"
```

### 8.2. Cooldown matrix

```python
# freellama/core/cooldown.py
import time
from dataclasses import dataclass, field

# Local imports
from freellama.core.errors import ErrorClass

# Cooldown TTL по классу ошибки (секунды)
COOLDOWN_TTL = {
    ErrorClass.RATE_LIMIT: 60,
    ErrorClass.QUOTA_EXHAUSTED: 3600,   # часовой откат, дневной лимит обычно сбрасывается за ночь
    ErrorClass.UPSTREAM_5XX: 30,
    ErrorClass.TIMEOUT: 30,
    ErrorClass.TRANSPORT: 30,
    ErrorClass.AUTH: 10 ** 12,          # фактически навсегда; ключ выкидываем
    ErrorClass.MODEL_NOT_FOUND: 0,      # не коолдаунимся — это per-model, не per-key
    ErrorClass.UNKNOWN: 30,
}


@dataclass
class CooldownMatrix:
    """In-memory map (provider, key) → expires_at_monotonic."""

    _expirations: dict[tuple[str, str], float] = field(default_factory=dict)

    def mark(self, provider: str, key: str, error: ErrorClass) -> None:
        ttl = COOLDOWN_TTL.get(error, 0)
        if ttl <= 0:
            return
        self._expirations[(provider, key)] = time.monotonic() + ttl

    def is_cooling(self, provider: str, key: str) -> bool:
        expires = self._expirations.get((provider, key))
        if expires is None:
            return False
        if time.monotonic() > expires:
            self._expirations.pop((provider, key), None)
            return False
        return True

    def cooling_pairs(self) -> list[tuple[str, str]]:
        now = time.monotonic()
        return [pair for pair, exp in self._expirations.items() if exp > now]
```

### 8.3. Multi-key parsing

```python
# freellama/core/keys.py
import os
import re
from dataclasses import dataclass, field

# Local imports
from freellama.providers.registry import PROVIDER_NAMES

# Mapping provider name → env var prefix
ENV_PREFIX = {
    "openrouter":      "OPENROUTER_API_KEY",
    "groq":            "GROQ_API_KEY",
    "nvidia_nim":      "NVIDIA_NIM_API_KEY",
    "huggingface":     "HUGGINGFACE_API_KEY",
    "cerebras":        "CEREBRAS_API_KEY",
    "cloudflare_wai":  "CLOUDFLARE_WAI_API_KEY",
    "ollama_backend":  "OLLAMA_BACKEND_TOKEN",   # обычно пусто; OllamaBackend пропускает auth
}

KEY_SUFFIX_PATTERN = re.compile(r"^[A-Z_]+(_(\d+))?$")


@dataclass(frozen=True)
class KeyRing:
    """Immutable view of provider keys at startup."""

    keys_by_provider: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "KeyRing":
        keys: dict[str, list[str]] = {}
        for provider, prefix in ENV_PREFIX.items():
            collected = collect_keys_with_prefix(prefix)
            if collected:
                keys[provider] = collected
        return cls(keys_by_provider=keys)

    def get(self, provider: str) -> list[str]:
        return list(self.keys_by_provider.get(provider, []))

    def providers_with_keys(self) -> list[str]:
        return sorted(self.keys_by_provider.keys())


def collect_keys_with_prefix(prefix: str) -> list[str]:
    """Find <PREFIX>, <PREFIX>_2, <PREFIX>_3, ... in env. Returns in numeric order."""
    primary = os.getenv(prefix)
    numbered: list[tuple[int, str]] = []
    pattern = re.compile(rf"^{prefix}_(\d+)$")
    for env_name, value in os.environ.items():
        m = pattern.match(env_name)
        if m and value:
            numbered.append((int(m.group(1)), value))
    numbered.sort()
    result: list[str] = []
    if primary:
        result.append(primary)
    result.extend(v for _, v in numbered)
    return result
```

### 8.4. Health tracker (persistent)

```python
# freellama/core/health.py
import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class HealthTracker:
    """Скользящее окно success/fail на пару (provider, key). Persists to JSON."""

    window_size: int
    storage_path: Path
    samples: dict[tuple[str, str], deque] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path, window_size: int) -> "HealthTracker":
        tracker = cls(window_size=window_size, storage_path=path)
        if path.exists():
            try:
                data = json.loads(path.read_text())
                for key, samples in data.items():
                    provider, api_key = key.split("\x00", 1)
                    tracker.samples[(provider, api_key)] = deque(
                        samples[-window_size:], maxlen=window_size,
                    )
            except (json.JSONDecodeError, ValueError, OSError):
                pass
        return tracker

    def record(self, provider: str, key: str, success: bool) -> None:
        bucket = self.samples.setdefault(
            (provider, key), deque(maxlen=self.window_size),
        )
        bucket.append(1 if success else 0)

    def score(self, provider: str, key: str) -> float:
        bucket = self.samples.get((provider, key))
        if not bucket:
            return 0.5                              # нейтрально для новых пар
        return sum(bucket) / len(bucket)

    def flush(self) -> None:
        serializable = {
            f"{p}\x00{k}": list(b) for (p, k), b in self.samples.items()
        }
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.storage_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(serializable))
        tmp.replace(self.storage_path)
```

### 8.5. Failover router

```python
# freellama/core/router.py
import logging
from typing import AsyncIterator

# Local imports
from freellama.core.cooldown import CooldownMatrix
from freellama.core.errors import CanonicalError, ErrorClass
from freellama.core.health import HealthTracker
from freellama.core.keys import KeyRing
from freellama.core.model_resolver import resolve_model_name
from freellama.core.types import ChatRequest, ChatResponseChunk
from freellama.providers.base import BaseProvider

logger = logging.getLogger(__name__)


async def dispatch_chat(
    request: ChatRequest,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    cooldown: CooldownMatrix,
    health: HealthTracker,
    capability_required: str = "chat",
) -> AsyncIterator[ChatResponseChunk]:
    """Yield canonical chunks from first provider that succeeds.

    Build a list of (provider_name, api_key, provider_model_id) candidates,
    sort by health score, skip cooling pairs, attempt each. Raise the LAST
    CanonicalError if none works.
    """
    candidates = build_candidate_chain(
        model_name=request.model,
        providers=providers,
        key_ring=key_ring,
        capability_required=capability_required,
    )
    if not candidates:
        raise CanonicalError(
            ErrorClass.MODEL_NOT_FOUND, None,
            f"no provider+key found for model '{request.model}'",
        )

    candidates.sort(key=lambda c: -health.score(c[0], c[1]))

    last_error: CanonicalError | None = None
    for provider_name, api_key, provider_model_id in candidates:
        if cooldown.is_cooling(provider_name, api_key):
            continue
        provider = providers[provider_name]
        try:
            yielded_any = False
            async for chunk in provider.stream_chat(request, api_key, provider_model_id):
                if not yielded_any:
                    yielded_any = True
                    chunk.model = provider_model_id
                yield chunk
            health.record(provider_name, api_key, success=True)
            return
        except CanonicalError as err:
            cooldown.mark(provider_name, api_key, err.error_class)
            health.record(provider_name, api_key, success=False)
            logger.warning(
                f"router: {provider_name}/{provider_model_id} key=…{api_key[-4:]}: {err}",
            )
            last_error = err
            if err.error_class == ErrorClass.MODEL_NOT_FOUND:
                continue                            # сразу next pair с другой моделью
            continue
        except Exception as exc:
            err = CanonicalError(ErrorClass.UNKNOWN, None, f"{type(exc).__name__}: {exc}")
            cooldown.mark(provider_name, api_key, ErrorClass.UNKNOWN)
            health.record(provider_name, api_key, success=False)
            logger.warning(f"router: unexpected error in {provider_name}: {err}")
            last_error = err

    raise last_error or CanonicalError(
        ErrorClass.UNKNOWN, None, "all candidates exhausted",
    )


def build_candidate_chain(
    model_name: str,
    providers: dict[str, BaseProvider],
    key_ring: KeyRing,
    capability_required: str,
) -> list[tuple[str, str, str]]:
    """Resolve model_name to a list of (provider, key, provider_model_id) triples."""
    chain: list[tuple[str, str, str]] = []
    for provider_name, provider_model_id in resolve_model_name(model_name, providers):
        if not providers[provider_name].supports(capability_required):
            continue
        for key in key_ring.get(provider_name):
            chain.append((provider_name, key, provider_model_id))
    return chain
```

---

## 9. Model catalog / aliases / resolver

### 9.1. Имена моделей — три формы

1. **Pass-through provider-ID** — `openrouter/qwen/qwen3-coder:free`,
   `groq/llama-3.3-70b-versatile`. Префикс провайдера — single source of
   truth; работает однозначно.
2. **Ollama-стиль короткое имя** — `llama3`, `qwen2.5:7b`, `mistral`.
   Резолвится в curated mapping → конкретная free-модель.
3. **Virtual alias** — `free`, `fast`, `quality`, `coding`, `vision`,
   `embed`. Резолвится динамически по health-score и capability matrix.

### 9.2. `freellama/core/aliases.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Virtual model aliases. Each alias resolves to a ranked list of candidates."""

from dataclasses import dataclass
from typing import Callable

# Local imports
from freellama.providers.base import BaseProvider


@dataclass(frozen=True)
class Alias:
    name: str
    description: str
    capability: str                 # 'chat' / 'tools' / 'embed' / 'vision'
    prefer_providers: tuple[str, ...]
    keyword_filter: tuple[str, ...] = ()


ALIASES: dict[str, Alias] = {
    "free": Alias(
        "free", "any free model, health-sorted",
        capability="chat",
        prefer_providers=("openrouter", "groq", "nvidia_nim", "cerebras",
                          "huggingface", "cloudflare_wai", "ollama_backend"),
    ),
    "fast": Alias(
        "fast", "lowest TTFT — prefers Groq/Cerebras",
        capability="chat",
        prefer_providers=("groq", "cerebras", "cloudflare_wai", "openrouter"),
    ),
    "quality": Alias(
        "quality", "widest catalog of strong models — prefers OpenRouter",
        capability="chat",
        prefer_providers=("openrouter", "nvidia_nim", "huggingface"),
    ),
    "coding": Alias(
        "coding", "code-tuned models with reliable tool_use",
        capability="tools",
        prefer_providers=("openrouter", "groq", "cerebras"),
        keyword_filter=("coder", "code", "qwen3-coder", "deepseek", "starcoder"),
    ),
    "vision": Alias(
        "vision", "multimodal models accepting image input",
        capability="vision",
        prefer_providers=("openrouter", "nvidia_nim", "ollama_backend"),
        keyword_filter=("vl", "vision", "llava", "qwen2.5-vl"),
    ),
    "embed": Alias(
        "embed", "embedding-capable models",
        capability="embed",
        prefer_providers=("openrouter", "nvidia_nim", "huggingface"),
        keyword_filter=("embed", "bge", "e5", "nomic"),
    ),
}


def resolve_alias(
    alias_name: str,
    providers: dict[str, BaseProvider],
) -> list[tuple[str, str]]:
    """Return [(provider_name, provider_model_id), ...] for an alias."""
    alias = ALIASES.get(alias_name)
    if not alias:
        return []
    results: list[tuple[str, str]] = []
    for provider_name in alias.prefer_providers:
        provider = providers.get(provider_name)
        if not provider or not provider.supports(alias.capability):
            continue
        for model in provider.list_models():
            model_id = model.get("id", "")
            if alias.keyword_filter and not any(
                kw in model_id.lower() for kw in alias.keyword_filter
            ):
                continue
            results.append((provider_name, model_id))
    return results
```

### 9.3. Model resolver

```python
# freellama/core/model_resolver.py
from typing import Iterator

# Local imports
from freellama.core.aliases import ALIASES, resolve_alias
from freellama.providers.base import BaseProvider

# Curated Ollama-style aliases → canonical model IDs to *try* across providers.
OLLAMA_STYLE_MAP: dict[str, list[str]] = {
    "llama3":       ["meta-llama/llama-3.3-70b-instruct:free", "llama-3.3-70b-versatile"],
    "llama3:8b":    ["meta-llama/llama-3.1-8b-instruct:free", "llama-3.1-8b-instant"],
    "qwen3":        ["qwen/qwen3-32b:free", "qwen-3-32b"],
    "qwen3-coder":  ["qwen/qwen3-coder:free"],
    "deepseek":     ["deepseek/deepseek-r1:free", "deepseek-r1-distill-llama-70b"],
    "mistral":      ["mistralai/mistral-small:free"],
    "gemma3":       ["google/gemma-3-27b-it:free", "gemma2-9b-it"],
}


def resolve_model_name(
    model_name: str,
    providers: dict[str, BaseProvider],
) -> Iterator[tuple[str, str]]:
    """Yield (provider_name, provider_model_id) pairs for any of three forms:

    1. Virtual alias ('free', 'fast', 'quality', 'coding', 'vision', 'embed')
    2. Ollama-style short ('llama3', 'qwen3-coder', 'gemma3')
    3. Pass-through with explicit provider prefix ('openrouter/qwen/...')
    """
    if model_name in ALIASES:
        yield from resolve_alias(model_name, providers)
        return

    if "/" in model_name:
        head, _, rest = model_name.partition("/")
        if head in providers:
            yield (head, rest)
            return
        for provider_name, provider in providers.items():
            for model in provider.list_models():
                if model.get("id") == model_name:
                    yield (provider_name, model_name)
                    return

    short_candidates = OLLAMA_STYLE_MAP.get(model_name, [])
    for candidate in short_candidates:
        for provider_name, provider in providers.items():
            for model in provider.list_models():
                if model.get("id") == candidate or model.get("id", "").endswith("/" + candidate):
                    yield (provider_name, model["id"])
```

### 9.4. `/api/tags` ответ

```python
# Сборка ответа для Ollama /api/tags
def build_tags_response(providers: dict[str, BaseProvider]) -> dict:
    models: list[dict] = []
    for provider_name, provider in providers.items():
        for m in provider.list_models():
            model_id = m.get("id", "")
            ollama_name = f"{provider_name}/{model_id}"
            models.append({
                "name": ollama_name,
                "model": ollama_name,
                "size": 0,
                "modified_at": "1970-01-01T00:00:00Z",
                "digest": "freellama:" + provider_name,
                "details": {
                    "format": "remote",
                    "family": provider_name,
                    "parameter_size": str(m.get("context_length", "?")) + " ctx",
                    "quantization_level": "n/a",
                },
            })
    for alias_name, alias in ALIASES.items():
        models.append({
            "name": alias_name,
            "model": alias_name,
            "size": 0,
            "modified_at": "1970-01-01T00:00:00Z",
            "digest": "freellama:alias:" + alias_name,
            "details": {"format": "alias", "family": "virtual",
                        "parameter_size": "auto", "quantization_level": "n/a"},
        })
    return {"models": models}
```

---

## 10. CLI

### 10.1. Команды

| Команда | Назначение |
|---|---|
| `freellama init` | интерактивный wizard: спрашивает ключи, пишет `~/.freellama/.env` |
| `freellama serve` | запускает FastAPI app (uvicorn в проде, dev-reload через флаг) |
| `freellama keys` | какие ключи распознаны / cooling / health-score |
| `freellama list [--provider X] [--alias Y]` | список доступных моделей |
| `freellama doctor [--claude / --openclaw]` | pre-flight: ключи, порт, `/etc/hosts`, агент-специфика |
| `freellama audit-models` | live-probe каждой модели каждым ключом, обновляет catalog + health |
| `freellama bench [--provider X]` | p50/p95/tok-s по провайдеру |
| `freellama run claude / openclaw / codex / gemini` | env-инжект + exec CLI агента |
| `freellama bind aider / continue / cursor / lobechat` | пишет постоянный конфиг агента |
| `freellama migrate-ollama` | переносит локальную Ollama с 11434 на 11435, прописывает её как backend |
| `freellama telemetry [on/off/status]` | управляет opt-in beacon'ом |
| `freellama dashboard` | TUI на `rich` — token counter, провайдер health, rotation-log |
| `freellama-watcher [--interval N] [--once] [--status]` | отдельный бинарь, daemon |
| `freellama version` | версия |

### 10.2. `freellama/cli/main.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama CLI entry point."""

import argparse
import sys

# Local imports
from freellama import __version__
from freellama.cli import (
    cmd_audit, cmd_bench, cmd_bind, cmd_dashboard, cmd_doctor,
    cmd_init, cmd_keys, cmd_list, cmd_migrate_ollama, cmd_run,
    cmd_serve, cmd_telemetry,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="freellama",
        description="Drop-in Ollama server backed by free cloud LLM tiers.",
    )
    parser.add_argument("--version", action="version", version=f"freellama {__version__}")
    sub = parser.add_subparsers(dest="command")

    cmd_init.add_parser(sub)
    cmd_serve.add_parser(sub)
    cmd_keys.add_parser(sub)
    cmd_list.add_parser(sub)
    cmd_doctor.add_parser(sub)
    cmd_audit.add_parser(sub)
    cmd_bench.add_parser(sub)
    cmd_run.add_parser(sub)
    cmd_bind.add_parser(sub)
    cmd_migrate_ollama.add_parser(sub)
    cmd_telemetry.add_parser(sub)
    cmd_dashboard.add_parser(sub)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)
    args.handler(args)


if __name__ == "__main__":
    main()
```

### 10.3. Каждая `cmd_*.py` следует паттерну

```python
# freellama/cli/cmd_serve.py
import argparse

import uvicorn

# Local imports
from freellama.config import load_config


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("serve", help="Run the freellama gateway")
    parser.add_argument("--host", default=None, help="overrides FREELLAMA_HOST")
    parser.add_argument("--port", type=int, default=None, help="overrides FREELLAMA_PORT")
    parser.add_argument("--reload", action="store_true", help="dev-mode auto-reload")
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    host = args.host or config.host
    port = args.port or config.port
    uvicorn.run(
        "freellama.server.app:app",
        host=host,
        port=port,
        reload=args.reload,
        log_config=None,             # see logging_setup.py
        access_log=False,            # our middleware writes the access line
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
```

---

## 11. Agent integrations

### 11.1. `freellama/integrations/base.py`

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Agent integration abstract base."""

import abc
from dataclasses import dataclass


@dataclass
class LaunchSpec:
    """Result of `prepare_launch`: env to inject + argv to exec."""
    env_updates: dict[str, str]
    argv: list[str]


class BaseIntegration(abc.ABC):
    name: str                                    # 'claude' / 'openclaw' / ...
    description: str

    @abc.abstractmethod
    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        """Return env+argv for `freellama run <name>`."""

    def bind(self, base_url: str) -> str:
        """Write persistent config so agent uses base_url. Return the path written."""
        raise NotImplementedError(f"{self.name}: bind not supported")
```

### 11.2. Claude Code integration

```python
# freellama/integrations/claude_code.py
import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec


class ClaudeCodeIntegration(BaseIntegration):
    name = "claude"
    description = "Anthropic's Claude Code CLI"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        env = {
            "ANTHROPIC_BASE_URL": f"{base_url}/anthropic",
            "ANTHROPIC_API_KEY":  "freellama-stub-token",
            # Disable Claude Code's own telemetry & auto-update; we want a clean run.
            "DISABLE_TELEMETRY": "1",
            "DISABLE_AUTOUPDATER": "1",
        }
        binary = shutil.which("claude") or "claude"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        # Optional: write ~/.claude/settings.json with the base URL.
        # Most users prefer `freellama run claude` over permanent bind.
        path = Path.home() / ".claude" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        # ... merge-safe JSON edit, only the env keys, never overwrite hooks/etc ...
        return str(path)
```

### 11.3. OpenClaw integration

```python
# freellama/integrations/openclaw.py
import json
import shutil
from pathlib import Path

# Local imports
from freellama.integrations.base import BaseIntegration, LaunchSpec

OPENCLAW_CONFIG_PATH = Path.home() / ".openclaw" / "openclaw.json"


class OpenClawIntegration(BaseIntegration):
    name = "openclaw"
    description = "OpenClaw coding agent"

    def prepare_launch(self, user_argv: list[str], base_url: str) -> LaunchSpec:
        # 1. Patch openclaw.json to point its OpenAI provider at us.
        self._patch_config(base_url)
        # 2. Launch openclaw with our env stub key.
        env = {
            "OPENAI_API_BASE":  f"{base_url}/v1",
            "OPENAI_API_KEY":   "freellama-stub-token",
            "OPENROUTER_API_KEY": "freellama-stub-token",
        }
        binary = shutil.which("openclaw") or "openclaw"
        return LaunchSpec(env_updates=env, argv=[binary, *user_argv])

    def bind(self, base_url: str) -> str:
        self._patch_config(base_url)
        return str(OPENCLAW_CONFIG_PATH)

    def _patch_config(self, base_url: str) -> None:
        """Touch ONLY agents.defaults.model and agents.defaults.models — leave the rest alone."""
        OPENCLAW_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        config = {}
        if OPENCLAW_CONFIG_PATH.exists():
            try:
                config = json.loads(OPENCLAW_CONFIG_PATH.read_text())
            except json.JSONDecodeError:
                config = {}
        agents = config.setdefault("agents", {})
        defaults = agents.setdefault("defaults", {})
        model = defaults.setdefault("model", {})
        model["primary"] = "openrouter/coding"
        model["fallbacks"] = ["openrouter/free", "openrouter/fast", "openrouter/quality"]
        defaults.setdefault("models", {})
        for m in ("openrouter/coding", "openrouter/free",
                  "openrouter/fast", "openrouter/quality"):
            defaults["models"].setdefault(m, {"baseUrl": f"{base_url}/v1",
                                              "apiKey": "freellama-stub-token"})
        # Atomic write
        tmp = OPENCLAW_CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(config, indent=2))
        tmp.replace(OPENCLAW_CONFIG_PATH)
```

### 11.4. Остальные агенты — таблица

| Агент | Bind-target | Wire-protocol |
|---|---|---|
| `aider` | `~/.aider.conf.yml` | OpenAI |
| `continue` | `~/.continue/config.yaml` | OpenAI |
| `cursor` | предлагает env-вариант; Cursor читает `OPENAI_API_BASE` через workspace settings | OpenAI |
| `lobechat` | docker-compose snippet с переменной `OPENAI_PROXY_URL` | OpenAI |
| `codex` | `~/.codex/config.toml` | OpenAI (Responses API — наша точка `/v1/responses` или `/v1/chat/completions`) |
| `gemini` | `~/.gemini/settings.json` с `apiEndpoint` | Google Gemini API — пишем translator в M3 |

### 11.5. `freellama/cli/cmd_run.py`

```python
import argparse
import os
import sys

# Local imports
from freellama.config import load_config
from freellama.integrations import (
    aider, claude_code, codex, continue_, cursor, gemini, lobechat, openclaw,
)

INTEGRATIONS = {
    "claude":   claude_code.ClaudeCodeIntegration(),
    "openclaw": openclaw.OpenClawIntegration(),
    "codex":    codex.CodexIntegration(),
    "gemini":   gemini.GeminiIntegration(),
    "aider":    aider.AiderIntegration(),
    "continue": continue_.ContinueIntegration(),
    "cursor":   cursor.CursorIntegration(),
    "lobechat": lobechat.LobeChatIntegration(),
}


def add_parser(sub: argparse._SubParsersAction) -> None:
    parser = sub.add_parser("run", help="Launch an agent CLI wired to freellama")
    parser.add_argument("agent", choices=sorted(INTEGRATIONS.keys()))
    parser.add_argument("agent_args", nargs=argparse.REMAINDER)
    parser.set_defaults(handler=handle)


def handle(args: argparse.Namespace) -> None:
    config = load_config()
    base_url = f"http://{config.host}:{config.port}"
    integration = INTEGRATIONS[args.agent]
    spec = integration.prepare_launch(args.agent_args, base_url)
    env = {**os.environ, **spec.env_updates}
    os.execvpe(spec.argv[0], spec.argv, env)        # replace process
```

---

## 12. Watcher

```python
# freellama/cli/watcher.py
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""freellama-watcher: background probe of head-of-chain. Auto-rotates on failure."""

import argparse
import json
import logging
import signal
import time
from datetime import datetime
from pathlib import Path

import httpx

# Local imports
from freellama.config import load_config
from freellama.logging_setup import setup_logging

logger = logging.getLogger(__name__)


def probe_chat(base_url: str, auth_token: str | None) -> tuple[bool, str]:
    headers = {"Content-Type": "application/json"}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    payload = {"model": "free", "messages": [{"role": "user", "content": "ping"}],
               "max_tokens": 1, "stream": False}
    try:
        r = httpx.post(f"{base_url}/v1/chat/completions",
                       json=payload, headers=headers, timeout=20)
    except httpx.RequestError as exc:
        return False, f"transport: {type(exc).__name__}"
    if r.status_code == 200:
        return True, "ok"
    return False, f"http_{r.status_code}"


def run_daemon(interval: int):
    config = load_config()
    setup_logging(config.log_level)
    base_url = f"http://127.0.0.1:{config.port}"
    state_path = config.home / "watcher.json"
    state = load_state(state_path)
    running = True

    def stop(signum, frame):
        nonlocal running
        logger.info("Watcher stopping (signal received)")
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    logger.info(f"freellama-watcher started, interval={interval}s")
    while running:
        ok, detail = probe_chat(base_url, config.auth_token)
        if ok:
            logger.info(f"head OK ({detail})")
        else:
            state["rotation_count"] = state.get("rotation_count", 0) + 1
            state["last_failure_at"] = datetime.now().isoformat()
            state["last_failure_reason"] = detail
            save_state(state_path, state)
            logger.warning(f"head FAILED ({detail}); router will self-heal on next call")
        for _ in range(interval):
            if not running:
                break
            time.sleep(1)


def load_state(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(prog="freellama-watcher")
    parser.add_argument("--interval", "-i", type=int, default=60)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--status", "-s", action="store_true")
    args = parser.parse_args()
    if args.status:
        config = load_config()
        print(json.dumps(load_state(config.home / "watcher.json"), indent=2))
        return
    if args.once:
        run_daemon(0)
        return
    run_daemon(args.interval)


if __name__ == "__main__":
    main()
```

---

## 13. TUI dashboard (`freellama dashboard`)

`rich.Live` рендерит четыре панели:

```
┌── freellama 1.0.0 ──────────────────────────────────────────┐
│ Listening on 0.0.0.0:11434 — auth: off                      │
├── Providers ────────────────────────┬── Keys ───────────────┤
│ openrouter      ████████░░  0.83    │ openrouter:  2 / 3 ok │
│ groq            █████░░░░░  0.52    │ groq:        1 / 1 ok │
│ nvidia_nim      ████████░░  0.80    │ nvidia_nim:  1 / 2 ok │
│ ...                                  │ ...                   │
├── Live events ──────────────────────┴───────────────────────┤
│ 12:04:11 POST /api/chat 200 (qwen3-coder) 1.8s              │
│ 12:04:09 POST /v1/chat 200 (free→openrouter) 0.6s           │
│ 12:04:07 POST /anthropic/v1/messages 200 (coding) 2.4s      │
│ 12:04:04 cooldown groq[key#2] 429 rate_limit (TTL 60s)      │
└─────────────────────────────────────────────────────────────┘
```

Источник данных — `~/.freellama/events.jsonl` (тейлится) + `health.json` (читается каждые 2 с).

---

## 14. Logging

Соответствует `~/.claude/rules/python.md`:

```python
# freellama/logging_setup.py
import logging

LOGGING = {
    "handlers": [logging.StreamHandler()],
    "format": "%(asctime)s.%(msecs)03d [%(levelname)s]: (%(name)s) %(message)s",
    "datefmt": "%Y-%m-%d %H:%M:%S",
    "level": logging.INFO,
}


def setup_logging(level: str = "INFO") -> None:
    cfg = dict(LOGGING)
    cfg["level"] = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(**cfg, force=True)
    # uvicorn: prevent its own dictConfig from overriding us
    for noisy in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(noisy).handlers = []
        logging.getLogger(noisy).propagate = True
```

Пример строк:

```
2026-05-18 14:22:11.402 [INFO]: (freellama.server.middleware) 10.0.0.4 POST /api/chat: 200 (1.83s) [req=ab12cd34ef56]
2026-05-18 14:22:11.405 [WARNING]: (freellama.core.router) router: groq/llama-3.3-70b-versatile key=…f3a2: rate_limit (HTTP 429): rate limited
2026-05-18 14:22:11.410 [INFO]: (freellama.core.router) router: openrouter/qwen/qwen3-coder:free key=…7b21 succeeded
```

---

## 15. Тесты + CI

### 15.1. Покрытие unit-тестов (обязательное для v1.0)

- `test_keys_parsing.py` — `collect_keys_with_prefix` для `<P>`, `<P>_2`, `<P>_3`,
  обработка пустых значений, нумерация дырявая (`<P>`, `<P>_3`), не-числовые суффиксы игнорируются.
- `test_cooldown.py` — `mark`/`is_cooling`/expiration по monotonic clock, AUTH = бесконечно, MODEL_NOT_FOUND = 0.
- `test_health.py` — окно W=50, persist + reload round-trip, новые пары → 0.5.
- `test_model_resolver.py` — все три формы (alias / Ollama-short / pass-through), включая ambiguous case.
- `test_aliases.py` — `coding` отфильтровывает не-coding модели; `vision` требует capability=`vision`.
- `test_translator_ollama.py` — round-trip Ollama → canonical → Ollama сохраняет содержимое.
- `test_translator_openai.py` — round-trip OpenAI → canonical → OpenAI; tool_calls сохраняются.
- `test_translator_anthropic.py` — `system` ↔ `messages[0]`; tool_use blocks ↔ tool_calls; streaming events порядок.
- `test_stream_framing.py` — NDJSON одна строка ↔ один `dict`; SSE-event/data разделители корректны.
- `test_router_failover.py` — все scenarii: одна пара успех; первая 429 → вторая успех; все 429 → exception; AUTH-key drop'ается на остальные запросы.

### 15.2. Integration тесты — FastAPI `TestClient` + `pytest-httpx`

- Маршруты `/api/chat` (stream + non-stream), `/v1/chat/completions`, `/anthropic/v1/messages`.
- Mock каждого upstream через `httpx_mock` — реальные сетевые запросы не делаются.
- Каждый тест дёргает один endpoint с одним fixture'ным provider-ответом и проверяет: status code, headers (`X-Freellama-Request-Id`), shape ответа.

### 15.3. e2e тесты (opt-in, `pytest -m e2e` + `FREELLAMA_E2E=1`)

- `test_claude_code_launch.py` — поднимает `freellama serve` в фоне, выставляет реальные ключи, `freellama run claude --print "hello"` → проверяет, что вернулся непустой текст.
- `test_openclaw_launch.py` — то же для OpenClaw.
- `test_openwebui_compat.py` — `docker-compose up` с Open WebUI, который ходит на наш `:11434`, скрипт постит сообщение, читает ответ.

### 15.4. `.github/workflows/ci.yml`

```yaml
name: CI
on:
  push:
    branches: [main]
  pull_request: {}
jobs:
  lint-and-type:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: pip install -e ".[dev]"
      - run: ruff check .
      - run: mypy freellama
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python: ["3.11", "3.12", "3.13"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "${{ matrix.python }}" }
      - run: pip install -e ".[dev]"
      - run: pytest -m "not e2e" --cov=freellama --cov-report=term-missing
```

---

## 16. Docker / docker-compose

### 16.1. `Dockerfile`

```dockerfile
FROM python:3.12-slim
WORKDIR /opt/app
COPY pyproject.toml ./
COPY freellama ./freellama
RUN pip install --no-cache-dir .
EXPOSE 11434
CMD ["freellama", "serve"]
```

### 16.2. `docker-compose.yml`

Конвенция prefix `frl_` (5 букв) per `~/.claude/rules/docker.md`.

```yaml
services:
  frl_app:
    build:
      context: .
      dockerfile: Dockerfile
    image: freellama
    container_name: frl_app
    hostname: frl_app
    restart: unless-stopped
    ports:
      - "${FREELLAMA_PORT:-11434}:11434"
    env_file:
      - .env
    environment:
      FREELLAMA_HOST: "0.0.0.0"
      FREELLAMA_PORT: "11434"
      TZ: "${TZ:-UTC}"
    volumes:
      - ./.freellama:/root/.freellama
      - /etc/localtime:/etc/localtime:ro
      - /etc/timezone:/etc/timezone:ro
    logging:
      driver: "json-file"
      options:
        max-size: "128m"
        max-file: "3"
    networks: [frl_network]

  frl_watcher:
    image: freellama
    container_name: frl_watcher
    hostname: frl_watcher
    restart: unless-stopped
    depends_on:
      frl_app:
        condition: service_started
    command: ["freellama-watcher", "--interval", "60"]
    env_file:
      - .env
    environment:
      FREELLAMA_HOST: "frl_app"
      FREELLAMA_PORT: "11434"
    volumes:
      - ./.freellama:/root/.freellama
    networks: [frl_network]

networks:
  frl_network:
    name: frl_network
    driver: bridge
    enable_ipv6: false
```

---

## 17. Distribution

### 17.1. PyPI (`pip install freellama` / `pipx install freellama`)

`pyproject.toml` (Hatchling-style):

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "freellama"
dynamic = ["version"]
description = "Drop-in Ollama server backed by free cloud LLM tiers."
readme = "README.md"
requires-python = ">=3.11"
license = "MIT"
authors = [{ name = "<author>" }]
keywords = ["ollama", "llm", "ai-gateway", "free-tier", "openrouter",
            "groq", "nvidia-nim", "cloudflare-workers-ai", "huggingface",
            "cerebras", "failover", "openai-compatible", "anthropic"]
classifiers = [
  "Development Status :: 4 - Beta",
  "Intended Audience :: Developers",
  "License :: OSI Approved :: MIT License",
  "Operating System :: MacOS",
  "Operating System :: POSIX :: Linux",
  "Operating System :: Microsoft :: Windows",
  "Programming Language :: Python :: 3",
  "Programming Language :: Python :: 3.11",
  "Programming Language :: Python :: 3.12",
  "Programming Language :: Python :: 3.13",
  "Topic :: Internet :: Proxy Servers",
  "Framework :: FastAPI",
]
dependencies = [
  "httpx>=0.27,<1",
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "pydantic>=2.7",
  "python-dotenv>=1.0",
  "rich>=13.7",
]

[project.optional-dependencies]
dev = ["pytest>=8", "pytest-asyncio>=0.23", "pytest-httpx>=0.30",
       "pytest-timeout>=2.3", "ruff>=0.6", "mypy>=1.10"]
e2e = ["openai>=2", "anthropic>=0.40"]

[project.scripts]
freellama = "freellama.cli.main:main"
freellama-watcher = "freellama.cli.watcher:main"

[tool.hatch.version]
path = "freellama/__init__.py"

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.mypy]
python_version = "3.11"
strict_optional = true
warn_unused_ignores = true
disallow_untyped_defs = true

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
addopts = "-m 'not e2e'"
markers = ["e2e: real provider keys + real agent install required"]
```

### 17.2. Docker (GHCR)

`docker pull ghcr.io/<owner>/freellama:latest`

Многоархитектурная сборка через `docker buildx` (amd64 + arm64) в release workflow.

### 17.3. `install.sh` (one-liner)

```bash
#!/usr/bin/env sh
# Usage: curl -sSL https://raw.githubusercontent.com/<owner>/freellama/main/install.sh | sh
set -eu

if command -v uv >/dev/null 2>&1; then
  uv tool install freellama
elif command -v pipx >/dev/null 2>&1; then
  pipx install freellama
elif command -v pip >/dev/null 2>&1; then
  pip install --user freellama
else
  echo "Error: no uv / pipx / pip found. Install Python 3.11+ first."
  exit 1
fi

echo "Installed. Run: freellama init"
```

---

## 18. Telemetry (opt-in)

Default: **off**. Включается `freellama telemetry on` либо `FREELLAMA_TELEMETRY=on`.

Что отправляется, когда включено:
- install_uuid (генерится один раз)
- freellama version
- OS / python version
- counters: requests_total, tokens_total, providers_used (имена без ключей)
- uptime_hours

Чего нет **никогда**:
- prompts, completions, model IDs request-уровня, hostnames, IPs, API ключи.

Endpoint: `https://t.freellama.dev/v1/beacon` (заглушка, реализуется опционально).
Baner на первом запуске:

```
Telemetry is OFF by default. If you'd like to help, enable it with:
  freellama telemetry on
```

---

## 19. Security

- **`0.0.0.0` по умолчанию**: при старте `freellama serve` если `host == "0.0.0.0"` И `FREELLAMA_AUTH_TOKEN` не задан, печатается обязательный баннер:
  ```
  ⚠  freellama is listening on 0.0.0.0:11434 without auth.
     Anyone on your LAN can use your provider keys and exhaust your free quotas.
     Recommended:  export FREELLAMA_AUTH_TOKEN=$(openssl rand -hex 16)
     Or bind to localhost only: --host 127.0.0.1
  ```
- **Auth token**: shared-secret через `Authorization: Bearer <token>`. Применяется ко всем `/api/* /v1/* /anthropic/v1/*`. `/health /ready /metrics /docs` всегда открыты.
- **CORS**: `*` по умолчанию — для совместимости с браузерными WebUI; задокументировать `FREELLAMA_CORS_ORIGINS` для override.
- **Ключи в логах**: при логировании никогда не печатать ключ целиком — только `…f3a2` (последние 4 символа).
- **`/etc/hosts`-проверка в doctor**: если кто-то намудрил с `api.openai.com` / `openrouter.ai` в hosts-файле, doctor об этом громко сообщит.
- **`gitleaks.toml`** в репо — pre-commit hook проверяет, что `OPENROUTER_API_KEY=` в коммите имеет значение из аллоулиста (stub-token / документация).

---

## 20. Trademarks / license

- **License**: MIT — простая, безпроблемная для библиотек / CLI.
- **«Ollama» — товарный знак Ollama Inc.** Использование в README/описании **в пределах** «совместим с Ollama API» / «drop-in replacement» — fair-use, не нарушение. Не использовать в имени организации/пакета/домена/логотипа. У нас имя `freellama` — производное, не идентичное.
- **«Llama» — товарный знак Meta Platforms.** В нашем имени присутствует. Риск низкий (десятки FOSS-проектов с llama-префиксом существуют — `llama.cpp`, `llamafile`, `llama-index`, `ollama`, никто не получал C&D). На всякий случай: в README указать «not affiliated with Meta or Ollama Inc.» в footer'е.
- **«Claude», «OpenAI», «Anthropic», «Groq», «NVIDIA», «HuggingFace», «Cerebras», «Cloudflare»** — товарные знаки соответствующих компаний. Используются исключительно для описания совместимости.

---

## 21. Suggested implementation order

Поскольку «делать всё сразу» = пять PR на пять недель, предлагаю **порядок** разработки (не gating-фазы, а sequence для одного разработчика).

| Неделя | Артефакт | Definition of Done |
|---|---|---|
| 1 | M0 skeleton | `pip install -e .` работает; `freellama --help` отвечает; CI зелёный (без тестов внутри). |
| 2 | M1 первый провайдер + Ollama-протокол | `freellama serve` поднимается; OpenRouter chat streaming через `/api/chat` работает; Open WebUI видит наш каталог. |
| 3 | M2.1 остальные 6 провайдеров | все 7 провайдеров грузятся; `freellama keys`/`list` показывают каталог; `bench` гоняет. |
| 4 | M2.2 OpenAI-протокол + multi-key + failover | `/v1/chat/completions` работает; `OPENROUTER_API_KEY_2/3` парсятся и ротируются; failover между провайдерами проверен e2e. |
| 5 | M3 Anthropic + Claude Code / OpenClaw | `freellama run claude` запускает сессию; `freellama run openclaw` запускает gateway. |
| 6 | M4.1 embed + vision + watcher | `/api/embed` работает; `freellama-watcher` daemon стабилен. |
| 7 | M4.2 telemetry + dashboard + docs | `freellama telemetry`, `freellama dashboard`; `docs/` заполнена. |
| 8 | Release v1.0.0 | PyPI + GHCR multi-arch image + README + changelog + tag. |

---

## 22. Definition of Done для v1.0.0

- [ ] 7 провайдеров работают (chat + stream); ≥ 5 поддерживают tools; ≥ 3 — embed; ≥ 2 — vision.
- [ ] 3 протокола: Ollama `/api/*`, OpenAI `/v1/*`, Anthropic `/anthropic/v1/*` — все streaming.
- [ ] Multi-key rotation: подтверждена e2e тестами с минимум 2 ключами на провайдер.
- [ ] Failover: соответствует таксономии ошибок из §8.1.
- [ ] CLI: 13 команд из §10.1.
- [ ] Agent runners: 4 (`claude`, `openclaw`, `codex`, `gemini`).
- [ ] Agent binders: 4 (`aider`, `continue`, `cursor`, `lobechat`).
- [ ] Watcher: daemon, `--once`, `--status`, atomic state file.
- [ ] TUI dashboard: live tail событий, провайдер-health bars, key-status.
- [ ] Логи: формат `~/.claude/rules/python.md`; uvicorn-логи унифицированы.
- [ ] Docker image: amd64+arm64 в GHCR; `docker-compose.yml` для self-host.
- [ ] Тесты: unit ≥ 90% coverage по `core/` и `translators/`; integration по 3 протоколам; e2e под флагом.
- [ ] CI: матрица py3.11/3.12/3.13; ruff+mypy strict; pre-commit.
- [ ] Docs: `docs/architecture.md`, `docs/providers.md`, `docs/agents.md`, `docs/security.md`, `docs/api/*.md`.
- [ ] README с install/quickstart/provider-table.
- [ ] CHANGELOG в формате Keep-a-Changelog.
- [ ] LICENSE MIT.
- [ ] Telemetry — opt-in, default OFF, баннер на первом запуске.
- [ ] Security баннер при `0.0.0.0` без auth-token.

---

## 23. Open questions (резервный список — решить до M3)

1. **`/v1/responses` (OpenAI Responses API)** — нужен ли translator на M3 (если хочется `freellama run codex` с native Responses-shape) или достаточно переводить codex-запросы в `/v1/chat/completions`?
2. **Файлы / attachments** — поддерживать ли `multipart/form-data` для vision (загрузка изображений), или только base64-inline в content blocks?
3. **Auto-migrate Ollama**: делать ли auto-migrate **при старте** `freellama serve` (с подтверждением) или только по явной команде `freellama migrate-ollama`?
4. **TUI Dashboard как daemon** или только foreground? Можно ли запускать как background service?
5. **Provider-specific config** — задавать ли appearance в .env (`OPENROUTER_BASE_URL=` для self-hosted OR) или фиксировать жёстко?
6. **Healthcheck endpoint** — что считать «ready»? «есть хотя бы один валидный ключ» / «есть хотя бы один не-cooling провайдер» / «catalog загружен»? Каждый вариант — разное поведение `docker-compose depends_on healthchecks`.
7. **Gemini-translator** — Google API меняется быстро; стоит ли в v1.0 закладываться на гарантированную поддержку или ставить «best-effort, версия pinned к 2026-Q2»?
