# 0002. How we test the speed of a model server

- Status: Accepted
- Date: 2026-12-16

## Context

A model can run on the user's own computer, on a GPU server that we run or rent, or behind a
provider's API. To compare these options, we need to know how long a user waits, and how many
users one server can handle.

A speed number means little without its method. It depends on the length of the input, the length
of the reply, the number of users, and what the server already has in memory.

## Decision

**Servers.** We always use the OpenAI-compatible API, so one test works for every server.

- **Ollama** first. It is easy to install and runs on an ordinary computer, with or without a GPU.
- **vLLM** later, on a GPU. It is built to serve many users at the same time.

**Users.** Each simulated user sends a request, waits for the full reply, then sends the next one.
We repeat the test with more users at the same time: 1, 2 and 4 on the laptop, up to 16 on a GPU.

**Inputs.** Two lengths, because a real message history is long:

- short: one sample conversation, about 1,200 tokens
- long: the sample messages repeated, about 6,600 tokens

**Replies** stop at 128 tokens, so every request asks for the same amount of work.

**What we measure**

| Number | Question it answers |
|---|---|
| Time to first token | How long does the user wait before text appears? |
| Time for the full reply | How long does the whole request take? |
| Tokens per second, one user | How fast does the text appear? |
| Tokens per second, all users | How much work does the server do in total? |

For the two times we report the p50 (half of the requests were faster) and the p95 (95% of the
requests were at least this fast).

**Rules for a fair test**

- Every prompt starts with a different code, so the server cannot reuse a prompt it has already
  read. The results also record how many prompt tokens the server reused.
- One request is sent before the test and not counted, because it also loads the model.
- Failed requests are counted, but their times are left out.
- The results keep one row per request, so every number can be calculated again.

## Why

- Waiting time and total work can move in opposite directions. A server can do more work in total
  while each user waits longer, so we need both.
- The first run showed that reused prompts make Ollama look faster
  (see the [experiment log](../experiment-log.md)).

## Trade-offs

- Real users do not all send requests without a break, so this test shows a busy server.
- With few requests, the p95 is close to the slowest request. We always show the number of requests.
- A reply of 128 tokens is shorter than a real answer (about 500 tokens in the first run).
  It keeps the test short on a slow computer.
- Ollama and vLLM use different file formats for small (4-bit) models. The two versions of a
  model are similar but not identical.

## Alternatives considered

- **An existing tool**, such as the benchmark that comes with vLLM. It has more features. Our own
  script is small, uses our own prompts, and saves the same run record as our quality tests.
- **Requests at random times**, like real traffic. This is more realistic, but harder to explain and
  to repeat. It can be added later.
- **Short inputs only.** This would hide the biggest cost of long message histories: reading them.
