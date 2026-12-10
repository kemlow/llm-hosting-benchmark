"""Tests for building the prompt and reading the model's reply."""

from bench.parse import parse_answer
from bench.prompt import build_messages, format_conversation

CONVERSATION = {
    "conv_id": "t001",
    "messages": [
        {"id": "t001-m001", "ts": "2026-03-06T17:02", "sender": "Jess", "text": "Outside"},
        {"id": "t001-m002", "ts": "2026-03-06T17:05", "sender": "Dan", "text": "👍"},
    ],
    "claims": [{"claim_id": "t001-k1", "text": "Jess was outside."}],
}

ANSWER_JSON = (
    '{"tones": {"t001-m001": "calm"}, "claims": {"t001-k1": {"verdict": "supported", '
    '"quotes": [{"message_id": "t001-m001", "text": "Outside"}]}}}'
)

EXPECTED = {
    "tones": {"t001-m001": "calm"},
    "claims": {
        "t001-k1": {
            "verdict": "supported",
            "quotes": [{"message_id": "t001-m001", "text": "Outside"}],
        }
    },
}


# Prompt


def test_conversation_shows_every_message_id_and_claim_id():
    text = format_conversation(CONVERSATION)
    assert "[t001-m001] 2026-03-06 17:02 Jess: Outside" in text
    assert "[t001-m002] 2026-03-06 17:05 Dan: 👍" in text
    assert "[t001-k1] Jess was outside." in text


def test_prompt_never_contains_gold_answers():
    # Only the conversation goes into the prompt. Gold answers live in another file.
    content = " ".join(m["content"] for m in build_messages(CONVERSATION))
    assert "required" not in content
    assert "near_miss" not in content


# Parsing


def test_plain_json_is_parsed():
    assert parse_answer(ANSWER_JSON) == EXPECTED


def test_code_fence_is_removed():
    assert parse_answer("```json\n" + ANSWER_JSON + "\n```") == EXPECTED


def test_thinking_block_is_removed():
    reply = '<think>Maybe {"tones": "wrong"} ... no.</think>\n' + ANSWER_JSON
    assert parse_answer(reply) == EXPECTED


def test_text_around_the_json_is_ignored():
    assert parse_answer("Here is the answer:\n" + ANSWER_JSON + "\nHope this helps!") == EXPECTED


def test_reply_without_json_gives_none():
    assert parse_answer("Sorry, I can't help with that.") is None


def test_broken_json_gives_none():
    assert parse_answer('{"tones": {"t001-m001": "calm"') is None


def test_json_that_is_not_an_answer_gives_none():
    assert parse_answer('{"message": "hello"}') is None


def test_badly_shaped_parts_are_dropped_not_crashing():
    reply = '{"tones": ["calm"], "claims": {"t001-k1": "supported", "t001-k2": {"quotes": "x"}}}'
    assert parse_answer(reply) == {
        "tones": {},
        "claims": {"t001-k2": {"verdict": None, "quotes": []}},
    }
