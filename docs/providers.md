# Providers

## Capability matrix (v1.0 target)

| Provider           | chat | stream | tools | embed | vision | json-mode |
|--------------------|------|--------|-------|-------|--------|-----------|
| OpenRouter         | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
| Groq               | ✓    | ✓      | ✓     | —     | —      | ✓         |
| NVIDIA NIM         | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
| HuggingFace Router | ✓    | ✓      | partial | ✓   | —      | partial   |
| Cerebras           | ✓    | ✓      | ✓     | —     | —      | ✓         |
| Cloudflare WAI     | ✓    | ✓      | —     | ✓     | —      | partial   |
| Gemini             | ✓    | ✓      | ✓     | ✓     | ✓      | ✓         |
| Local Ollama       | ✓    | ✓      | ✓     | ✓     | ✓      | via format=json |

## Endpoints

| Provider           | Base URL                                                            |
|--------------------|---------------------------------------------------------------------|
| OpenRouter         | `https://openrouter.ai/api/v1`                                      |
| Groq               | `https://api.groq.com/openai/v1`                                    |
| NVIDIA NIM         | `https://integrate.api.nvidia.com/v1`                               |
| HuggingFace Router | `https://router.huggingface.co/v1`                                  |
| Cerebras           | `https://api.cerebras.ai/v1`                                        |
| Cloudflare WAI     | `https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1`  |
| Gemini             | `https://generativelanguage.googleapis.com/v1beta/openai`            |
| Local Ollama       | `OLLAMA_BACKEND_URL` (default `http://127.0.0.1:11435` after migrate) |

## Env vars

```
OPENROUTER_API_KEY[_N]
GROQ_API_KEY[_N]
NVIDIA_NIM_API_KEY[_N]
HUGGINGFACE_API_KEY[_N]
CEREBRAS_API_KEY[_N]
CLOUDFLARE_WAI_API_KEY[_N]
CLOUDFLARE_ACCOUNT_ID      # required for Cloudflare WAI
GEMINI_API_KEY[_N]         # Google AI Studio key (free tier)
OLLAMA_BACKEND_URL         # presence registers Ollama as backend
```

## Error classification

Every provider's HTTP response is mapped to a `ErrorClass`
(`core/errors.py`). The router uses the class to decide cooldown TTL and
whether to drop the key permanently (`AUTH`).
