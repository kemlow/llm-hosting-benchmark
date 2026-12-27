# Experiment log

What was run, what came out and what was learned, including failures. Newest first.

## 2026-12-16: First real run, Ministral 3 3B on the laptop CPU

**Question.** Does the whole pipeline work with a real model on an ordinary laptop?

**Setup**

- Laptop: Intel i5-1155G7, 16 GB RAM, no discrete GPU
- Ollama 0.40.22, with a context length of 8,192 tokens, cloud features off and one request at a time
- `ministral-3:3b`: 3.8B parameters, 4-bit (Q4_K_M), Apache-2.0, no thinking mode
- Data: the 4 sample conversations, with 16 claims and 69 messages
- Config: [laptop-ollama-ministral-3-3b.json](../configs/laptop-ollama-ministral-3-3b.json)

**Results**

| Metric | Run A: model just loaded | Run B: same run again |
|---|---|---|
| Quote fidelity | 92% (11 of 12 quotes) | 92% (11 of 12 quotes) |
| Evidence precision | 90% | 88% |
| Evidence recall | 67% | 50% |
| Invented support | 1 of 8 traps | 1 of 8 traps |
| Tone accuracy | 75% | 75% |
| Median time per conversation | 57 s | 44 s |

Run A is the main result:
[record](../results/raw/20261216-140205-laptop-ollama-ministral-3-3b.meta.json),
[scores](../results/scores/20261216-140205-laptop-ollama-ministral-3-3b.json).
Run B shows the caching problem below:
[record](../results/raw/20261216-141701-laptop-ollama-ministral-3-3b.meta.json),
[scores](../results/scores/20261216-141701-laptop-ollama-ministral-3-3b.json).

The pipeline works: every reply was readable and none was cut off.
In run A, Ollama's log shows that the model wrote about 11 tokens per second.

Four conversations are too few to judge the model. The mistakes are still useful.

**Mistakes in run A**

- **It corrected typos inside a quote.** The message says "youll get nothing back", but the quote
  says "you'll get nothing back". The prompt forbids this. The app must check every quote with
  code and not trust the model. Run B changed the same quote in the same way.
- **It invented support.** It said the messages show that Jess asked for mediation.
  Nobody mentions mediation.
- **It judged tone too mildly.** It labelled 9 of the 19 tense messages as calm.
- **It mixed up the labels.** It gave three messages the tone `not_found`, which is a verdict and
  not a tone. Forcing the server to allow only valid answers could prevent this.

**The same question can get a different answer**

Temperature was 0, so we expected the same replies every time. One of the four replies changed
between run A and run B. In run B the model wrote the claim IDs in the wrong format, so the scoring
code could not find its verdicts for that conversation.

**Correction, 2026-12-26.** This table first showed a quote fidelity of 100% for run B. The scoring
code skipped the quotes under the wrong claim IDs, and one of them was the changed quote. It now
checks every quote, and both runs were scored again. No other number changed.

The most likely cause is Ollama's prompt cache. While a model stays loaded, Ollama keeps the prompts it has
already read. In run B it reused them, which also made it faster. We checked this with more runs:

- two runs with the model just loaded gave exactly the same replies
- three runs with the prompts in the cache gave exactly the same replies as each other

**What changes**

- Every scored run starts with a freshly loaded model
  (see [Before a run](../configs/README.md#before-a-run)).
- Speed tests must not send the same prompt twice, or the cache makes the server look faster than it is.
