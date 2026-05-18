# Anthropic protocol (`/anthropic/v1/messages`)

The Anthropic translator handles:

- top-level `system` (string or `[{type:text, text:...}]`)
- `tool_use` / `tool_result` content blocks
- `stop_sequences` → canonical `stop`
- streaming events: `message_start`, `content_block_start`,
  `content_block_delta`, `content_block_stop`, `message_delta`, `message_stop`

## Examples

Non-streaming:

```sh
curl -s http://localhost:11434/anthropic/v1/messages \
  -H 'x-api-key: dummy' \
  -d '{
    "model": "claude-3-5-sonnet-20240620",
    "system": "Be concise.",
    "messages": [{"role":"user","content":"hi"}],
    "max_tokens": 64
  }' | jq '.content[0].text'
```

Streaming:

```sh
curl -N http://localhost:11434/anthropic/v1/messages \
  -d '{"model":"coding","messages":[{"role":"user","content":"factorial in Go"}],"max_tokens":256,"stream":true}'
```

## Claude Code

```sh
freellama run claude
```

Sets `ANTHROPIC_BASE_URL=<base>/anthropic` for the child process.
