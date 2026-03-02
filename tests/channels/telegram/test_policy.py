# -*- coding: utf-8 -*-
from copaw.app.channels.telegram.policy import (
    check_dm_access,
    check_group_access,
    is_mentioned,
)


def test_dm_pairing_requires_approval():
    allowed, reason = check_dm_access(
        dm_policy="pairing",
        sender_id="1001",
        allow_from=["1002"],
        paired_ids=set(),
    )
    assert allowed is False
    assert reason == "pairing_required"


def test_dm_allowlist_requires_match():
    allowed, reason = check_dm_access(
        dm_policy="allowlist",
        sender_id="1001",
        allow_from=["1002", "1003"],
        paired_ids={"1001"},
    )
    assert allowed is False
    assert reason == "dm_not_allowlisted"


def test_dm_open_requires_wildcard():
    allowed, reason = check_dm_access(
        dm_policy="open",
        sender_id="1001",
        allow_from=["1002"],
        paired_ids=set(),
    )
    assert allowed is False
    assert reason == "open_requires_wildcard"


def test_group_allowlist_uses_group_allow_from_first():
    allowed, reason = check_group_access(
        group_policy="allowlist",
        sender_id="1001",
        group_allow_from=["1002"],
        allow_from=["1001"],
    )
    assert allowed is False
    assert reason == "group_sender_not_allowlisted"


def test_group_open_allows_sender():
    allowed, reason = check_group_access(
        group_policy="open",
        sender_id="1001",
        group_allow_from=[],
        allow_from=[],
    )
    assert allowed is True
    assert reason == "ok"


def test_mention_detection_entity_and_text():
    text = "hello @CoPaw"
    entities = [{"type": "mention", "offset": 6, "length": 6}]
    assert is_mentioned(text, entities, bot_username="CoPaw") is True


def test_mention_detection_pattern():
    text = "hello copaw please help"
    assert (
        is_mentioned(
            text,
            [],
            bot_username="CoPaw",
            mention_patterns=[r"\bcopaw\b"],
        )
        is True
    )
