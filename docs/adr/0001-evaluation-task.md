# 0001. Evaluation task: evidence first, tone second

- Status: Accepted
- Date: 2026-11-29
- Amended: 2026-12-05, added a verdict for each claim (see [Changes](#changes))

## Context

The app turns a message history into a report for a dispute. In that report, a model has three jobs:

1. Check each claim against the messages, and quote the messages that support it,
   or that show the opposite, word for word.
2. Judge the tone of each message.
3. Show how the tone changes over time.

A wrong or invented quote is the most harmful error, because the report may be used in court.
Tone is partly subjective: people often disagree on fine-grained emotion labels.
Job 3 can be computed by code from the tone of each message, so the model does not need to do it.

We need one task that every model and every serving setup can run, with scores that code can compute.

## Decision

Each test case is a short conversation (12–30 messages, each with an ID) and 2–4 claims.
The model returns JSON with:

- `tones`: one tone per message, on a 3-level scale: `calm`, `tense`, `hostile`
- `claims`: for each claim, a `verdict` and a list of quotes, each with a `message_id`
  and the exact words:
  - `supported`: quotes of the messages that support the claim
  - `contradicted`: quotes of the messages that show the opposite
  - `not_found`: no quotes

Every conversation has at least one trap claim with no support. There are three kinds:

- **near miss**: the topic is discussed, but the claim is never stated. Correct verdict: `not_found`
- **contradicted**: the conversation says the opposite. Correct verdict: `contradicted`
- **absent**: the topic never comes up. Correct verdict: `not_found`

Scoring:

| Metric | Role |
|---|---|
| Quote fidelity: every quote in the reply appears word for word in the cited message, after normalising case, spaces and quote marks | primary |
| Evidence precision and recall on message IDs, for `supported` and `contradicted` claims | primary |
| Verdict accuracy, for supported claims and for each kind of trap | primary |
| Invented support: a trap claim judged `supported` (the worst error) | primary |
| Tone accuracy, overall and for each level | secondary |
| Severe tone errors: `calm` confused with `hostile` | secondary |

The gold answers are built by construction. We first write a plan: the claims, which messages
will support them, and the intended tone of each message. Then we generate the conversation
from the plan. A person checks that each conversation matches its plan.

For tone, I label the same 20 messages again a few days later and report my own agreement.
This is the noise ceiling: model scores close to it cannot be told apart.

Long conversations that need chunking are left for a later, separate experiment.

## Why

- Evidence scores are objective, and they measure the most harmful error in the product.
- A 3-level ordered scale is easier to label consistently than 7 categories,
  and code can use it to detect escalation (`calm` → `tense` → `hostile`).
- In a dispute, a message that shows the opposite of a claim matters as much as one that
  supports it: the other side will find it. The three verdicts follow the FEVER fact-checking
  dataset (supported, refuted, not enough information).
- Near-miss and contradicted traps are where models are most likely to invent evidence.
  Absent traps are an easy control: a model that fails them has a basic problem.
- Building the gold answers from a plan is faster and less subjective than labelling from scratch.
- Short conversations give a first score quickly.

## Trade-offs

- The 3-level scale loses detail such as apologies or worry. Important acts, like an apology,
  can still be tested as claims (for example "Ben admitted he was late").
- Synthetic conversations are cleaner than real ones (fewer typos, less slang),
  so scores may be higher than on real data.
- If the model that generates the data is also tested, it may have an advantage.
- Short conversations do not test chunking, which drives memory use and cost for real histories.

## Alternatives considered

- **Equal weight for tone and evidence**: rejected, because tone scores are noisy
  and could hide real differences in evidence quality.
- **7 tone labels** (from an earlier draft): rejected, because labels this fine-grained
  are unreliable when one person labels them.
- **Labelling generated conversations from scratch**: replaced by gold answers built by construction.
- **Long conversations from the start**: postponed, to get a first result sooner.
- **Supporting evidence only** (the first version of this ADR): replaced, see Changes.

## Changes

- 2026-12-05: Added a `verdict` for each claim. In the first version the model only quoted
  supporting messages, so for a contradicted claim an empty answer got full marks, and the
  scores could not tell "the chat says the opposite" from "the chat does not mention it".
  Contradicted claims now need the messages that show the opposite.
- 2026-12-26: Quote fidelity now checks quotes under a wrong claim ID too. Before, a model that
  wrote the ID in the wrong format could hide a changed quote and get a better score. The verdict
  under a wrong ID still counts as wrong.
