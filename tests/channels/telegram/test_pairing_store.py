# -*- coding: utf-8 -*-
from datetime import datetime, timedelta, timezone

from copaw.app.channels.telegram.pairing_store import TelegramPairingStore


def test_issue_and_approve_code(tmp_path):
    path = tmp_path / "telegram_pairing.json"
    store = TelegramPairingStore(path)

    code = store.issue_code(account_id="default", sender_id="1001")
    assert len(code) == 8
    assert store.is_approved("default", "1001") is False

    approved = store.approve(code=code, account_id="default")
    assert approved is not None
    assert approved["sender_id"] == "1001"
    assert store.is_approved("default", "1001") is True


def test_reject_code(tmp_path):
    path = tmp_path / "telegram_pairing.json"
    store = TelegramPairingStore(path)
    code = store.issue_code(account_id="ops", sender_id="2002")

    rejected = store.reject(code=code, account_id="ops")
    assert rejected is not None
    assert rejected["sender_id"] == "2002"
    assert store.approve(code=code, account_id="ops") is None


def test_pending_excludes_expired(tmp_path):
    path = tmp_path / "telegram_pairing.json"
    store = TelegramPairingStore(path)
    code = store.issue_code(account_id="default", sender_id="1001")

    # Expire manually
    state = store._load()  # pylint: disable=protected-access
    state["pending"][0]["expires_at"] = (
        datetime.now(timezone.utc) - timedelta(seconds=1)
    ).isoformat()
    store._save(state)  # pylint: disable=protected-access

    pending = store.list_pending(account_id="default")
    assert pending == []
    assert store.approve(code=code, account_id="default") is None


def test_account_isolation(tmp_path):
    path = tmp_path / "telegram_pairing.json"
    store = TelegramPairingStore(path)
    code_a = store.issue_code(account_id="a", sender_id="1001")
    code_b = store.issue_code(account_id="b", sender_id="1001")

    assert store.approve(code=code_a, account_id="b") is None
    assert store.approve(code=code_b, account_id="b") is not None
    assert store.is_approved("a", "1001") is False
    assert store.is_approved("b", "1001") is True
