"""Turn a model's raw reply into an answer that the scoring code can read."""

import json
import re

# Reasoning models may write their thinking first, inside <think> ... </think>.
THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def parse_answer(reply: str) -> dict | None:
    """Return the answer as a dict, or None if the reply has no usable JSON object.

    Handles the common ways models wrap JSON: thinking blocks, ```json code fences,
    and short text before or after the JSON.
    """
    text = THINK_BLOCK.sub("", reply)
    decoder = json.JSONDecoder()
    # Try each "{" in turn and keep the first complete JSON object that looks like an answer.
    for match in re.finditer(r"\{", text):
        try:
            answer, _ = decoder.raw_decode(text, match.start())
        except json.JSONDecodeError:
            continue
        if isinstance(answer, dict) and ("tones" in answer or "claims" in answer):
            return clean_answer(answer)
    return None


def clean_answer(answer: dict) -> dict:
    """Keep only the parts the scoring code reads, and drop parts with the wrong shape.

    A badly shaped part is treated as missing, so it is scored as wrong instead of crashing.
    """
    tones = answer.get("tones")
    if not isinstance(tones, dict):
        tones = {}
    tones = {k: v for k, v in tones.items() if isinstance(v, str)}

    claims = answer.get("claims")
    if not isinstance(claims, dict):
        claims = {}
    cleaned_claims = {}
    for claim_id, claim in claims.items():
        if not isinstance(claim, dict):
            continue
        quotes = claim.get("quotes")
        if not isinstance(quotes, list):
            quotes = []
        cleaned_claims[claim_id] = {
            "verdict": claim.get("verdict"),
            "quotes": [
                {"message_id": q.get("message_id"), "text": str(q.get("text", ""))}
                for q in quotes
                if isinstance(q, dict)
            ],
        }
    return {"tones": tones, "claims": cleaned_claims}
