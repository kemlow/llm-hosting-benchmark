# llm-hosting-benchmark

![CI](https://github.com/kemlow/llm-hosting-benchmark/actions/workflows/ci.yml/badge.svg)

Choosing, serving and costing an LLM for privacy-sensitive message analysis.

> **Status: work in progress.** This README will grow into the final report as each step is finished.

## The question

A privacy-first desktop app (Windows and macOS) reads a user's message history
(email, WhatsApp, SMS) and produces a structured report for a dispute.
Every quote in the report must link back to the original message.

Which model should power it, where should that model run, and what will it cost?

## What this project measures

1. **Quality**: can the model find the right evidence and quote it word for word,
   without inventing anything? How well does it judge the tone of messages?
2. **Serving**: a model can run in three places:
   - on the user's own computer (one user, ordinary hardware, best for privacy)
   - on a GPU server that we run or rent (many users at the same time)
   - on a provider's servers, through their API (no servers to manage)

   How fast is each option, and what hardware does it need?
3. **Cost**: how the monthly cost of each option changes as the number of users grows.
4. **Privacy**: what UK data protection law (UK GDPR) means for each option.

## Approach

- **One step at a time.** The goal and principles are fixed. Specific choices
  (models, serving engines, data source) are made at decision points, based on earlier results.
- **Written decisions.** Each major decision is recorded as a short
  Architecture Decision Record (ADR) with the options, reasons and trade-offs.
- **Synthetic data only.** No real messages are used or stored.
- **Reproducible.** Every result records the commit, machine, model version and settings.
- **Sourced numbers.** Every price and licence has a source link and a date.
- **No extra spending.** Only my own hardware, free tiers, and credits and subscriptions I already have.

## How to run

Requires Python 3.12 and a server with an OpenAI-compatible API (for example Ollama).
To start one in Docker with one command, see [deploy/README.md](deploy/README.md).

```bash
python -m venv .venv
# activate it: .venv\Scripts\activate on Windows, source .venv/bin/activate on macOS or Linux
pip install -r requirements.txt -r requirements-dev.txt

pytest                                                     # tests, using a mock server
python -m bench.run --config configs/<name>.json --limit 2 # run a model and score it
python -m bench.score results/raw/<run_id>.jsonl           # score saved replies again
python -m bench.speed --config configs/<name>.json         # speed with 1, 2 and 4 users at once (slow)
```

Each run saves the raw replies, a record of the setup (commit, machine, settings, data)
and the scores in `results/`. See [configs/README.md](configs/README.md) for the config format
and [ADR 0002](docs/adr/0002-speed-test.md) for how the speed test works.

## Roadmap

- [x] Define the evaluation task and metrics ([ADR 0001](docs/adr/0001-evaluation-task.md))
- [x] Build the evaluation pipeline (client, scoring, tests with a mock server)
- [x] First run: a small model on a laptop CPU, on the 4 sample conversations ([experiment log](docs/experiment-log.md))
- [x] Serving proof of concept: a model server in Docker, reached through the same OpenAI-compatible API ([how to run it](deploy/README.md))
- [ ] First speed test on a desktop GPU: Ollama vs vLLM, 1 to 16 users at once, short and long inputs
- [ ] Create a synthetic dataset (60–80 conversations) with answers built by construction
- [ ] Compare models: small and larger open models, and hosted APIs, with confidence intervals
- [ ] Full speed tests: laptop CPU, desktop GPU and a cloud GPU
- [ ] Build the cost model: hosted API vs rented GPU vs own server vs the user's computer
- [ ] Write up privacy and UK GDPR notes
- [ ] Final recommendation
- [ ] Extras: deploy the proof of concept on Kubernetes; test a fast "decision model" for tone labels

## Hardware

| Machine | Represents |
|---|---|
| Laptop: Intel i5-1155G7, 16 GB RAM, no discrete GPU | a typical user's computer |
| Desktop: NVIDIA RTX 5070 (12 GB VRAM), 32 GB RAM | a small self-hosted GPU server |
| Cloud notebooks (e.g. Kaggle, Colab) | rented cloud GPUs |

## License

Code is released under the [MIT License](LICENSE).
