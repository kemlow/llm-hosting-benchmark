"""Scoring for the evaluation task in ADR 0001."""

import re
from collections import Counter

# Phones often turn ' and " into curly quote marks. Treat them as the same character.
CURLY_TO_STRAIGHT = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def normalise(text: str) -> str:
    """Make text comparable: straight quote marks, lower case, single spaces."""
    text = text.translate(CURLY_TO_STRAIGHT).lower()
    return " ".join(text.split())


def quote_matches(quote: str, message_text: str) -> bool:
    """Return True if the quote appears word for word in the message.

    Case, spaces and quote marks are normalised before comparing.
    The quote must start and end at word boundaries, so "side" does not match "Outside".
    An empty quote never matches.
    """
    quote = normalise(quote)
    if not quote:
        return False
    # (?<!\w) and (?!\w): no letter or digit directly before or after the quote.
    pattern = r"(?<!\w)" + re.escape(quote) + r"(?!\w)"
    return re.search(pattern, normalise(message_text)) is not None


# ---------------------------------------------------------------------------
# Scoring a whole answer
#
# A model answer looks like this (see ADR 0001):
#
#   {
#     "tones": {"s001-m001": "calm", ...},
#     "claims": {
#       "s001-k1": {
#         "verdict": "supported",
#         "quotes": [{"message_id": "s001-m006", "text": "She's staying here tonight"}]
#       }
#     }
#   }
#
# score_conversation() counts hits and totals for one conversation. Counts from many
# conversations can be added together, and summarise() turns the totals into rates.
# ---------------------------------------------------------------------------

TONE_LEVELS = ("calm", "tense", "hostile")
VERDICT_GROUPS = ("supported", "near_miss", "contradicted", "absent")


def score_conversation(conversation: dict, gold: dict, answer: dict) -> Counter:
    """Count hits and totals for one conversation. Missing parts of the answer count as wrong."""
    counts = Counter()
    messages = {m["id"]: m["text"] for m in conversation["messages"]}
    answer_tones = answer.get("tones") or {}
    answer_claims = answer.get("claims") or {}

    # Quote fidelity: every quote must appear in the message it cites. This includes quotes under
    # a claim ID that does not exist, so a model cannot hide a changed quote behind a wrong ID.
    for claim_answer in answer_claims.values():
        for quote in claim_answer.get("quotes") or []:
            counts["quotes"] += 1
            message_text = messages.get(quote.get("message_id"))
            if message_text is not None and quote_matches(quote.get("text", ""), message_text):
                counts["quotes_faithful"] += 1

    for claim_id, expected in gold["evidence"].items():
        claim_answer = answer_claims.get(claim_id) or {}
        quotes = claim_answer.get("quotes") or []

        # Verdict, grouped by kind of claim: supported, or the kind of trap.
        group = gold["traps"].get(claim_id, "supported")
        counts[f"verdicts_{group}"] += 1
        if claim_answer.get("verdict") == expected["verdict"]:
            counts[f"verdicts_{group}_correct"] += 1
        if group != "supported":
            counts["traps"] += 1
            if claim_answer.get("verdict") == "supported":
                counts["traps_invented_support"] += 1

        # Evidence precision and recall, on message IDs.
        if expected["verdict"] != "not_found":
            cited = {quote.get("message_id") for quote in quotes}
            required = set(expected["required"])
            allowed = required | set(expected["acceptable"])
            counts["cited"] += len(cited)
            counts["cited_allowed"] += len(cited & allowed)
            counts["required"] += len(required)
            counts["required_found"] += len(cited & required)

    # Tone, grouped by the gold level.
    for message_id, level in gold["tones"].items():
        predicted = answer_tones.get(message_id)
        counts[f"tones_{level}"] += 1
        if predicted == level:
            counts[f"tones_{level}_correct"] += 1
        if {predicted, level} == {"calm", "hostile"}:
            counts["tones_severe_error"] += 1

    return counts


def rate(hits: int, total: int) -> float | None:
    """hits / total, or None when there is nothing to measure."""
    return hits / total if total else None


def summarise(counts: Counter) -> dict[str, float | None]:
    """Turn counts into the metrics in ADR 0001. Every value is a rate between 0 and 1."""
    tones_total = sum(counts[f"tones_{level}"] for level in TONE_LEVELS)
    tones_correct = sum(counts[f"tones_{level}_correct"] for level in TONE_LEVELS)
    summary = {
        "quote_fidelity": rate(counts["quotes_faithful"], counts["quotes"]),
        "evidence_precision": rate(counts["cited_allowed"], counts["cited"]),
        "evidence_recall": rate(counts["required_found"], counts["required"]),
    }
    for group in VERDICT_GROUPS:
        summary[f"verdict_accuracy_{group}"] = rate(
            counts[f"verdicts_{group}_correct"], counts[f"verdicts_{group}"]
        )
    summary["invented_support"] = rate(counts["traps_invented_support"], counts["traps"])
    summary["tone_accuracy"] = rate(tones_correct, tones_total)
    for level in TONE_LEVELS:
        summary[f"tone_accuracy_{level}"] = rate(
            counts[f"tones_{level}_correct"], counts[f"tones_{level}"]
        )
    summary["tone_severe_errors"] = rate(counts["tones_severe_error"], tones_total)
    return summary
