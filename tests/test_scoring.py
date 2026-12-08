"""Tests for quote matching (quote fidelity in ADR 0001)."""

from bench.scoring import quote_matches

# Should match: the quote appears word for word, after normalising case,
# spaces and quote marks.


def test_same_text_matches():
    assert quote_matches("Outside", "Outside")


def test_part_of_message_matches():
    assert quote_matches("Outside", "Outside is a good place to be.")


def test_case_is_ignored():
    assert quote_matches("Outside", "outside")
    assert quote_matches("outside", "Outside is a good place to be.")


def test_curly_and_straight_quotes_match():
    assert quote_matches("I've emailed you", "I’ve emailed you the inventory photos.")


def test_extra_spaces_are_ignored():
    assert quote_matches("She's  not feeling   well", "She's not feeling well. She's staying here")


def test_quote_ending_with_punctuation_matches():
    assert quote_matches(
        "Can you confirm the refund of £900?",
        "It’s been a week. Can you confirm the refund of £900?",
    )


# Should not match: a court report needs the exact words.


def test_changed_word_does_not_match():
    assert not quote_matches("She's not feeling good", "She's not feeling well. She's staying here")


def test_corrected_typo_does_not_match():
    # Fixing a typo changes the record, even when the meaning looks the same.
    assert not quote_matches("don't lecture me about rules", "dont lecture me about rules")


def test_cut_word_does_not_match():
    # "side" is part of "Outside", but it is not a word in the message.
    assert not quote_matches("side", "Outside")


def test_empty_quote_does_not_match():
    # An empty string is inside every string, so a careless check would accept it.
    assert not quote_matches("", "Outside")
