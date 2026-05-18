# OpenAI protocol (`/v1/*`)

| Method | Path                       |
|--------|----------------------------|
| GET    | `/v1/models`               |
| POST   | `/v1/chat/completions`     |
| POST   | `/v1/completions` (legacy) |
| POST   | `/v1/embeddings`           |

## Examples

```sh
curl -s http://localhost:11434/v1/chat/completions \
  -H 'Authorization: Bearer dummy' \
  -d '{
    "model": "coding",
    "messages": [{"role":"user","content":"Implement quicksort in Python."}]
  }' | jq '.choices[0].message.content'
```

Streaming:

```sh
curl -N http://localhost:11434/v1/chat/completions \
  -H 'Authorization: Bearer dummy' \
  -d '{"model":"fast","messages":[{"role":"user","content":"hi"}],"stream":true}'
```
