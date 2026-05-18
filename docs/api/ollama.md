# Ollama protocol (`/api/*`)

| Method | Path                                | Supported | Notes                                |
|--------|-------------------------------------|-----------|--------------------------------------|
| GET    | `/api/version`                      | yes       | returns `{"version":"freellama-1.0.0"}` |
| GET    | `/api/tags`                         | yes       | all upstream models + virtual aliases  |
| POST   | `/api/show`                         | yes       | per-model metadata                   |
| GET    | `/api/ps`                           | yes       | empty array (we don't load to GPU)   |
| POST   | `/api/chat`                         | yes       | NDJSON stream / non-stream           |
| POST   | `/api/generate`                     | yes       | NDJSON stream / non-stream           |
| POST   | `/api/embed` / `/api/embeddings`    | yes       | both aliases                         |
| POST   | `/api/pull`                         | stub      | returns `{"status":"success"}`       |
| POST   | `/api/push`                         | 501       | not hosting models locally           |
| DELETE | `/api/delete`                       | 501       |                                      |
| POST   | `/api/copy`                         | 501       |                                      |
| POST   | `/api/create`                       | 501       |                                      |

## Examples

```sh
curl -s http://localhost:11434/api/tags | jq '.models[].name' | head

curl -N http://localhost:11434/api/chat -d '{
  "model": "free",
  "messages": [{"role":"user","content":"hi"}]
}'

curl -s http://localhost:11434/api/generate -d '{
  "model": "fast",
  "prompt": "Reply with one short sentence.",
  "stream": false
}'
```
