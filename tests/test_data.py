"""Data checks: the sample dataset follows the format in data/README.md.

These tests protect the gold answers. If a conversation and its gold file
disagree (for example a gold answer points to a message that does not exist),
every score computed from them would be wrong.
"""

import json
import re
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"
TONES = {"calm", "tense", "hostile"}
TRAP_KINDS = {"near_miss", "contradicted", "absent"}
# The correct verdict for each kind of trap. Claims that are not traps are "supported".
TRAP_VERDICTS = {"near_miss": "not_found", "absent": "not_found", "contradicted": "contradicted"}
CHANNELS = {"whatsapp", "sms", "email"}


def load_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


CONVERSATIONS = load_jsonl(DATA_DIR / "conversations.jsonl")
GOLD = {g["conv_id"]: g for g in load_jsonl(DATA_DIR / "gold.jsonl")}


def ids(conv: dict) -> str:
    return conv["conv_id"]


def test_every_conversation_has_gold_and_vice_versa() -> None:
    assert {c["conv_id"] for c in CONVERSATIONS} == set(GOLD)


def test_ids_are_unique_across_the_dataset() -> None:
    message_ids = [m["id"] for c in CONVERSATIONS for m in c["messages"]]
    claim_ids = [k["claim_id"] for c in CONVERSATIONS for k in c["claims"]]
    assert len(message_ids) == len(set(message_ids))
    assert len(claim_ids) == len(set(claim_ids))


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_ids_follow_the_naming_rule(conv: dict) -> None:
    cid = conv["conv_id"]
    for m in conv["messages"]:
        assert re.fullmatch(rf"{cid}-m\d{{3}}", m["id"])
    for k in conv["claims"]:
        assert re.fullmatch(rf"{cid}-k\d+", k["claim_id"])


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_size_matches_adr_0001(conv: dict) -> None:
    assert 12 <= len(conv["messages"]) <= 30
    assert 2 <= len(conv["claims"]) <= 4


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_channel_is_known(conv: dict) -> None:
    assert conv["channel"] in CHANNELS


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_messages_are_in_time_order_and_senders_are_participants(conv: dict) -> None:
    times = [m["ts"] for m in conv["messages"]]
    assert times == sorted(times)
    assert {m["sender"] for m in conv["messages"]} <= set(conv["participants"])


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_every_message_has_one_valid_tone(conv: dict) -> None:
    gold_tones = GOLD[conv["conv_id"]]["tones"]
    assert set(gold_tones) == {m["id"] for m in conv["messages"]}
    assert set(gold_tones.values()) <= TONES


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_evidence_points_to_real_messages(conv: dict) -> None:
    gold = GOLD[conv["conv_id"]]
    message_ids = {m["id"] for m in conv["messages"]}
    assert set(gold["evidence"]) == {k["claim_id"] for k in conv["claims"]}
    for ev in gold["evidence"].values():
        assert set(ev["required"]) <= message_ids
        assert set(ev["acceptable"]) <= message_ids
        assert not set(ev["required"]) & set(ev["acceptable"])


@pytest.mark.parametrize("conv", CONVERSATIONS, ids=ids)
def test_verdicts_match_traps_and_evidence(conv: dict) -> None:
    gold = GOLD[conv["conv_id"]]
    assert gold["traps"], "every conversation needs at least one trap claim"
    assert set(gold["traps"].values()) <= TRAP_KINDS
    for claim_id, ev in gold["evidence"].items():
        kind = gold["traps"].get(claim_id)
        if kind is None:
            expected = "supported"
        else:
            expected = TRAP_VERDICTS[kind]
        assert ev["verdict"] == expected, claim_id
        if expected == "not_found":
            assert ev["required"] == [] and ev["acceptable"] == [], claim_id
        else:
            assert ev["required"], f"{claim_id} is {expected}, so it needs evidence"


def test_all_trap_kinds_appear_in_the_sample() -> None:
    kinds = {kind for g in GOLD.values() for kind in g["traps"].values()}
    assert kinds == TRAP_KINDS
