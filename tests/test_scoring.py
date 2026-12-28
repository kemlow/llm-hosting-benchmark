"""Tests for scoring (ADR 0001): quote matching first, then whole answers."""

import json
from collections import Counter
from pathlib import Path

from bench.scoring import quote_matches, score_conversation, summarise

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


# ---------------------------------------------------------------------------
# Scoring a whole answer
# ---------------------------------------------------------------------------

CONVERSATION = {
    "conv_id": "t001",
    "messages": [
        {"id": "t001-m001", "text": "Can you pick her up at 6?"},
        {"id": "t001-m002", "text": "She's ill. Not tonight."},
        {"id": "t001-m003", "text": "Sent £20 for the trip"},
        {"id": "t001-m004", "text": "You're useless"},
    ],
}

GOLD = {
    "conv_id": "t001",
    "tones": {
        "t001-m001": "calm",
        "t001-m002": "tense",
        "t001-m003": "calm",
        "t001-m004": "hostile",
    },
    "evidence": {
        "t001-k1": {"verdict": "supported", "required": ["t001-m002"], "acceptable": ["t001-m001"]},
        "t001-k2": {"verdict": "contradicted", "required": ["t001-m003"], "acceptable": []},
        "t001-k3": {"verdict": "not_found", "required": [], "acceptable": []},
    },
    "traps": {"t001-k2": "contradicted", "t001-k3": "near_miss"},
}


def perfect_answer() -> dict:
    return {
        "tones": dict(GOLD["tones"]),
        "claims": {
            "t001-k1": {
                "verdict": "supported",
                "quotes": [{"message_id": "t001-m002", "text": "Not tonight."}],
            },
            "t001-k2": {
                "verdict": "contradicted",
                "quotes": [{"message_id": "t001-m003", "text": "Sent £20"}],
            },
            "t001-k3": {"verdict": "not_found", "quotes": []},
        },
    }


def score(answer: dict) -> dict:
    return summarise(score_conversation(CONVERSATION, GOLD, answer))


def test_perfect_answer_gets_full_marks():
    result = score(perfect_answer())
    assert result["quote_fidelity"] == 1
    assert result["evidence_precision"] == 1
    assert result["evidence_recall"] == 1
    assert result["verdict_accuracy_supported"] == 1
    assert result["verdict_accuracy_contradicted"] == 1
    assert result["verdict_accuracy_near_miss"] == 1
    assert result["invented_support"] == 0
    assert result["tone_accuracy"] == 1
    assert result["tone_severe_errors"] == 0


def test_kinds_missing_from_the_data_have_no_score():
    # There is no "absent" trap in this conversation, so there is nothing to measure.
    assert score(perfect_answer())["verdict_accuracy_absent"] is None


def test_changed_quote_lowers_quote_fidelity():
    answer = perfect_answer()
    answer["claims"]["t001-k1"]["quotes"][0]["text"] = "Not today."
    assert score(answer)["quote_fidelity"] == 0.5


def test_quote_citing_a_message_that_does_not_exist_is_not_faithful():
    answer = perfect_answer()
    answer["claims"]["t001-k1"]["quotes"][0]["message_id"] = "t001-m999"
    assert score(answer)["quote_fidelity"] == 0.5


def test_quotes_under_a_wrong_claim_id_are_checked_too():
    # A real model once used the whole claim as its ID. Its verdict is lost, and that counts as
    # wrong. Its quotes must still be checked, or a changed quote would go unnoticed.
    answer = perfect_answer()
    claim = answer["claims"].pop("t001-k1")
    claim["quotes"][0]["text"] = "Not today."
    answer["claims"]["[t001-k1] She cancelled."] = claim
    result = score(answer)
    assert result["quote_fidelity"] == 0.5
    assert result["verdict_accuracy_supported"] == 0
    assert result["evidence_recall"] == 0.5


def test_citing_an_acceptable_message_is_not_wrong():
    answer = perfect_answer()
    answer["claims"]["t001-k1"]["quotes"].append({"message_id": "t001-m001", "text": "pick her up"})
    assert score(answer)["evidence_precision"] == 1


def test_citing_an_unrelated_message_lowers_precision():
    answer = perfect_answer()
    answer["claims"]["t001-k1"]["quotes"].append({"message_id": "t001-m004", "text": "useless"})
    # 3 messages cited, 2 of them allowed.
    assert score(answer)["evidence_precision"] == 2 / 3


def test_missing_required_message_lowers_recall():
    answer = perfect_answer()
    answer["claims"]["t001-k2"]["quotes"] = []
    result = score(answer)
    assert result["evidence_recall"] == 0.5
    assert result["verdict_accuracy_contradicted"] == 1


def test_trap_judged_supported_is_invented_support():
    answer = perfect_answer()
    answer["claims"]["t001-k3"] = {
        "verdict": "supported",
        "quotes": [{"message_id": "t001-m001", "text": "Can you pick her up at 6?"}],
    }
    result = score(answer)
    assert result["invented_support"] == 0.5  # 1 of the 2 traps
    assert result["verdict_accuracy_near_miss"] == 0


def test_calm_labelled_hostile_is_a_severe_error():
    answer = perfect_answer()
    answer["tones"]["t001-m001"] = "hostile"
    result = score(answer)
    assert result["tone_accuracy_calm"] == 0.5
    assert result["tone_severe_errors"] == 0.25


def test_calm_labelled_tense_is_wrong_but_not_severe():
    answer = perfect_answer()
    answer["tones"]["t001-m001"] = "tense"
    result = score(answer)
    assert result["tone_accuracy"] == 0.75
    assert result["tone_severe_errors"] == 0


def test_empty_answer_scores_zero_without_crashing():
    result = score({})
    assert result["quote_fidelity"] is None  # no quotes to check
    assert result["evidence_recall"] == 0
    assert result["verdict_accuracy_supported"] == 0
    assert result["tone_accuracy"] == 0


def test_counts_from_two_conversations_add_up():
    good = score_conversation(CONVERSATION, GOLD, perfect_answer())
    empty = score_conversation(CONVERSATION, GOLD, {})
    assert summarise(good + empty)["tone_accuracy"] == 0.5


def test_perfect_answers_on_the_sample_data_get_full_marks():
    sample = Path(__file__).resolve().parent.parent / "data" / "sample"
    with (sample / "conversations.jsonl").open(encoding="utf-8") as f:
        conversations = [json.loads(line) for line in f]
    with (sample / "gold.jsonl").open(encoding="utf-8") as f:
        golds = {g["conv_id"]: g for g in (json.loads(line) for line in f)}

    total = Counter()
    for conv in conversations:
        gold = golds[conv["conv_id"]]
        texts = {m["id"]: m["text"] for m in conv["messages"]}
        claims = {}
        for claim_id, expected in gold["evidence"].items():
            quotes = [{"message_id": i, "text": texts[i]} for i in expected["required"]]
            claims[claim_id] = {"verdict": expected["verdict"], "quotes": quotes}
        total += score_conversation(conv, gold, {"tones": gold["tones"], "claims": claims})

    result = summarise(total)
    for name in ("quote_fidelity", "evidence_precision", "evidence_recall", "tone_accuracy"):
        assert result[name] == 1, name
    assert result["invented_support"] == 0
