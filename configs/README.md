# Run configs

Each file describes one model on one server. `bench.run` copies the whole config into the
run's `.meta.json`, so never put a secret in it.

```json
{
  "name": "ollama-example-model",
  "base_url": "http://127.0.0.1:11434/v1",
  "model": "example-model:4b",
  "api_key_env": null,
  "temperature": 0,
  "max_tokens": 4096,
  "timeout_seconds": 600,
  "json_mode": true
}
```

| Field | Meaning |
|---|---|
| `name` | Short name used in result file names: machine, engine, model. Letters, digits and `-` only. |
| `base_url` | Address of an OpenAI-compatible API, ending in `/v1`. For a local server, write `127.0.0.1`, not `localhost`: on Windows, `localhost` can add about 2 seconds to each new connection, which would spoil speed results. |
| `model` | Model name as the server knows it. |
| `api_key_env` | Name of the environment variable (set in `.env`) that holds the API key. `null` for local servers. |
| `temperature` | Randomness. Keep `0` so runs can be repeated. |
| `max_tokens` | Longest reply allowed. |
| `timeout_seconds` | How long to wait for one reply. |
| `json_mode` | Ask the server for JSON output, if it supports it. |
| `extra_body` | Optional. Extra settings that only some servers know, sent as they are. For example, `{"reasoning_effort": "none"}` turns off thinking in Ollama. |

## Before a run

With Ollama, unload the model first:

```bash
ollama stop <model>
```

Ollama keeps old prompts in memory while a model is loaded. Reusing them makes a repeated run
faster and seems to change some answers, even with temperature 0
(see the [experiment log](../docs/experiment-log.md)).
