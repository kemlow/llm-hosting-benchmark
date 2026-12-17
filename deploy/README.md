# Serving proof of concept

Runs a language model as a service in Docker, with one command.
The service has an OpenAI-compatible API, so `bench.run` can use it like any other server:
only the config file changes.

It runs on the CPU, so it works on an ordinary computer. It does not use a GPU.
Tested on Kubuntu 26.04 with Docker 29.10.2 and Docker Compose 5.8.1.

## Start it

You need Docker with Docker Compose, about 5 GB of free memory, 12 GB of free disk space
and an internet connection for the first start.

Run the commands on this page from the main folder of the repo.

```bash
docker compose -f deploy/ollama/compose.yaml up -d
docker compose -f deploy/ollama/compose.yaml logs -f --no-log-prefix download-model
```

The first command starts the server. The second one shows the model download, and ends when the
download is complete. Later starts are quick, because the model is kept on disk.

## Use it

```bash
curl http://127.0.0.1:11435/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model": "ministral-3:3b", "messages": [{"role": "user", "content": "In one sentence, what is a contract?"}]}'
```

Run the benchmark on it:

```bash
python -m bench.run --config configs/laptop-docker-ollama-ministral-3-3b.json
```

Before another scored run, unload the model
(the reason is in [configs/README.md](../configs/README.md#before-a-run)):

```bash
docker compose -f deploy/ollama/compose.yaml exec ollama ollama stop ministral-3:3b
```

## Stop it

```bash
docker compose -f deploy/ollama/compose.yaml down      # stop, keep the model on disk
docker compose -f deploy/ollama/compose.yaml down -v   # stop and delete the model too
```

## What is in the compose file

| Choice | Reason |
|---|---|
| Image fixed to one version and one digest (a fingerprint of the image) | Everyone runs exactly the same server. |
| Port open on `127.0.0.1` only | Only programs on this computer can reach the model. The server has no password, so it must not be open to the network. |
| Port 11435, not Ollama's usual 11434 | It can run next to an Ollama that is installed directly on the computer. |
| Ollama's cloud features are off | Messages stay on this computer. |
| The memory for old prompts is turned off | By default, Ollama can use up to 8 GB to remember prompts it has read. With long inputs, this used all the memory of a 16 GB laptop and the model crashed. It also keeps fewer private messages in memory. |
| A health check | The model download starts only when the server is ready. |
| A volume (disk space managed by Docker) for the model | The model is still there after a restart or an update. |

## What is missing for real users

This is a proof of concept for one user on one computer. A shared server would also need
logins, encrypted connections (HTTPS), monitoring, and a GPU to answer many users at once.
