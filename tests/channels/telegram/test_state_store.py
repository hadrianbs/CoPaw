# -*- coding: utf-8 -*-
from copaw.app.channels.telegram.state_store import TelegramStateStore


def test_offsets_roundtrip(tmp_path):
    store = TelegramStateStore(
        offset_path=tmp_path / "telegram_offsets.json",
        session_path=tmp_path / "telegram_sessions.json",
    )
    assert store.get_offset("default") is None
    store.set_offset("default", 123)
    assert store.get_offset("default") == 123


def test_session_mapping_roundtrip(tmp_path):
    store = TelegramStateStore(
        offset_path=tmp_path / "telegram_offsets.json",
        session_path=tmp_path / "telegram_sessions.json",
    )
    store.save_session_target(
        account_id="default",
        session_id="telegram:acct:default:grp:-10001:topic:12",
        chat_id="-10001",
        thread_id=12,
        message_id=333,
    )
    target = store.get_session_target(
        account_id="default",
        session_id="telegram:acct:default:grp:-10001:topic:12",
    )
    assert target is not None
    assert target["chat_id"] == "-10001"
    assert target["thread_id"] == 12
    assert target["message_id"] == 333
