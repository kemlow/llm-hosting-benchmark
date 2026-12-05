# Data

All data in this folder is synthetic. It does not describe real people or real messages.

## `sample/`

Four hand-written conversations used to test the pipeline. They are too few to compare models.

They cover the main kinds of dispute where message histories are used as evidence:
family (child contact), housing, work, and everyday money between flatmates.
They also copy features of real chat exports: short bursts of messages, typos and missing
apostrophes, emoji, curly quotes from phones, `<Media omitted>` and deleted-message placeholders,
small talk mixed in with the dispute, and a group chat.

| Conversation | Scenario | Channel | Messages | Claims |
|---|---|---|---|---|
| `s001` | Separated parents arranging contact with their daughter | WhatsApp | 19 | 4 |
| `s002` | Tenant and landlord disagree about a deposit | SMS | 15 | 4 |
| `s003` | Cafe worker and manager disagree about unpaid hours | WhatsApp | 16 | 4 |
| `s004` | Three flatmates sharing an electricity bill in a group chat | WhatsApp | 19 | 4 |

## Format

The model input and the gold answers are in separate files, so the answers can never leak into a prompt.

### `conversations.jsonl` (model input, one conversation per line)

```json
{
  "conv_id": "s002",
  "scenario": "Tenant and landlord disagree about a deposit",
  "channel": "sms",
  "participants": ["Priya", "Mark"],
  "messages": [
    {"id": "s002-m001", "ts": "2026-07-01T10:00", "sender": "Priya", "text": "Hi Mark, ..."}
  ],
  "claims": [
    {"claim_id": "s002-k1", "text": "The landlord threatened Priya."}
  ]
}
```

- `channel`: `whatsapp`, `sms` or `email`.
- `text` is kept exactly as it would appear in an export, including typos, emoji and placeholders.

### `gold.jsonl` (answers, one conversation per line)

```json
{
  "conv_id": "s002",
  "tones": {"s002-m001": "calm"},
  "evidence": {
    "s002-k1": {"verdict": "supported", "required": ["s002-m014"], "acceptable": []},
    "s002-k3": {"verdict": "not_found", "required": [], "acceptable": []}
  },
  "traps": {"s002-k3": "near_miss"}
}
```

- `tones`: one label per message, following the [tone guide](../docs/tone-guide.md).
- `evidence.verdict`: the correct verdict for the claim: `supported`, `contradicted` or `not_found`.
- `evidence.required`: messages a correct answer must cite. Used for recall.
  For a `contradicted` claim, these are the messages that show the opposite.
- `evidence.acceptable`: messages that are related but not essential.
  Citing them is not counted as wrong. Used for precision.
- `traps`: claims with no support, and their kind (see [ADR 0001](../docs/adr/0001-evaluation-task.md)):
  - `near_miss` and `absent`: verdict `not_found`, empty evidence lists
  - `contradicted`: verdict `contradicted`, with the messages that show the opposite

IDs: messages are `<conv_id>-m<NNN>` and claims are `<conv_id>-k<N>`, so every ID is unique across the dataset.

## Design references

No external data is used. The design borrows ideas from published datasets:

- [FEVER](https://arxiv.org/abs/1803.05355): claims labelled as supported, refuted or not enough information,
  with the evidence sentences recorded. Our verdicts follow the same idea.
- [SAMSum](https://huggingface.co/datasets/Samsung/samsum): chat-style dialogues written by people
  to look like real messenger conversations.
- [Conversations Gone Awry](https://convokit.cornell.edu/documentation/awry.html): conversations that
  escalate into personal attacks, which our ordered tone scale tries to capture.

## Licence

The data and documentation in this repository are released under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The code is under the MIT License.
