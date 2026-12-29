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
| `ssh_host_env` | Only if the model runs on another computer. Name of the environment variable (set in `.env`) that holds its SSH login. See [below](#a-server-on-another-computer). |
| `temperature` | Randomness. Keep `0` so runs can be repeated. |
| `max_tokens` | Longest reply allowed. |
| `timeout_seconds` | How long to wait for one reply. |
| `json_mode` | Ask the server for JSON output, if it supports it. |
| `extra_body` | Optional. Extra settings that only some servers know, sent as they are. For example, `{"reasoning_effort": "none"}` turns off thinking in Ollama. |
| `server_settings` | How the server was started: the settings that change its speed or its answers, such as the context length. `bench` does not send or check them. They are here so that they are saved with every result. |

## A server on another computer

Every run record describes the computer that runs the model, under `server`: processor, memory,
GPU, driver and engine version. When everything runs on one computer, this needs no settings.

If the model runs on another computer:

1. Put its SSH login in `.env`: `SERVER_SSH=user@host`. The login must work with a key, without
   a password. It is never saved in the results.
2. Open an SSH tunnel, so the server does not have to be open to the network. Here port 8000 on
   this computer leads to port 8000 on the server:

   ```bash
   ssh -N -L 127.0.0.1:8000:127.0.0.1:8000 user@host
   ```

3. In the config, set `base_url` to `http://127.0.0.1:8000/v1` and `ssh_host_env` to
   `SERVER_SSH`. **Do not forget the second one.** A tunnel looks like a local server, so without
   it the record would show this computer's hardware.

`round_trip_ms` in the record is the time of a very small request there and back. It shows how
much of a wait comes from the network and not from the model.

## Before a run

With Ollama, unload the model first:

```bash
ollama stop <model>
```

Ollama keeps old prompts in memory while a model is loaded. Reusing them makes a repeated run
faster and seems to change some answers, even with temperature 0
(see the [experiment log](../docs/experiment-log.md)).
