"""Build the prompt for the evaluation task in ADR 0001.

The same prompt is sent to every model and every serving setup, so results can be compared.
"""

SYSTEM_PROMPT = """\
You help prepare a report about a dispute. You will get a message history and some claims.

For each claim, decide a verdict:
- "supported": the messages show the claim is true
- "contradicted": the messages show the opposite of the claim
- "not_found": the messages do not show it either way. Use this when a topic is discussed
  but the claim itself is never stated.

For "supported" and "contradicted", quote the messages that show it. For "not_found",
give no quotes. Each quote has the message ID and the exact words from that message:
copy them character for character, including typos. Never change, fix or invent words.

Also label the tone of every message:
- "calm": polite or neutral, including short replies like "ok" and placeholders
  like <Media omitted>
- "tense": annoyance, pressure, sarcasm or blame, without attacking the person
- "hostile": insults, belittling, or threats of harm or revenge
Legal or formal steps (a solicitor, HR, a deposit scheme) are never "hostile".
When unsure between two levels, choose the lower one.

Reply with JSON only, in this format:
{
  "tones": {"<message id>": "calm" | "tense" | "hostile"},
  "claims": {
    "<claim id>": {
      "verdict": "supported" | "contradicted" | "not_found",
      "quotes": [{"message_id": "<message id>", "text": "<exact words>"}]
    }
  }
}"""


def format_conversation(conversation: dict) -> str:
    """Show the messages and claims as plain text, one message per line."""
    lines = ["Messages:"]
    for m in conversation["messages"]:
        time = m["ts"].replace("T", " ")
        lines.append(f"[{m['id']}] {time} {m['sender']}: {m['text']}")
    lines.append("")
    lines.append("Claims:")
    for k in conversation["claims"]:
        lines.append(f"[{k['claim_id']}] {k['text']}")
    return "\n".join(lines)


def build_messages(conversation: dict) -> list[dict]:
    """The chat messages to send to an OpenAI-compatible API."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": format_conversation(conversation)},
    ]
