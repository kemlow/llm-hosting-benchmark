"""Scoring for the evaluation task in ADR 0001."""

import re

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
