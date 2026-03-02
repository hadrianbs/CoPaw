# -*- coding: utf-8 -*-
"""Persistent pairing store for Telegram DM authorization."""
from __future__ import annotations

import json
import secrets
import string
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

PAIRING_TTL_SECONDS = 3600


@dataclass
class _PairingRecord:
    code: str
    account_id: str
    sender_id: str
    username: str
    created_at: str
    expires_at: str


class TelegramPairingStore:
    """File-backed store for pending pairing codes and approved senders."""

    def __init__(self, path: Path):
        self._path = Path(path)

    def _now(self) -> datetime:
        return datetime.now(timezone.utc)

    def _default_state(self) -> Dict[str, Any]:
        return {"version": 1, "pending": [], "approved": {}}

    def _load(self) -> Dict[str, Any]:
        if not self._path.is_file():
            return self._default_state()
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                return self._default_state()
            state = self._default_state()
            state.update(raw)
            if not isinstance(state.get("pending"), list):
                state["pending"] = []
            if not isinstance(state.get("approved"), dict):
                state["approved"] = {}
            return state
        except Exception:
            return self._default_state()

    def _save(self, state: Dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)

    def _trim_expired(self, state: Dict[str, Any]) -> bool:
        changed = False
        now = self._now()
        keep = []
        for item in state.get("pending", []):
            expires_at = str(item.get("expires_at", ""))
            try:
                dt = datetime.fromisoformat(expires_at)
            except ValueError:
                changed = True
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt <= now:
                changed = True
                continue
            keep.append(item)
        if len(keep) != len(state.get("pending", [])):
            state["pending"] = keep
            changed = True
        return changed

    def issue_code(
        self,
        *,
        account_id: str,
        sender_id: str,
        username: str = "",
    ) -> str:
        state = self._load()
        self._trim_expired(state)

        alphabet = string.ascii_uppercase + string.digits
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        now = self._now()
        rec = _PairingRecord(
            code=code,
            account_id=str(account_id or "default"),
            sender_id=str(sender_id),
            username=str(username or ""),
            created_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=PAIRING_TTL_SECONDS)).isoformat(),
        )
        state.setdefault("pending", []).append(rec.__dict__)
        self._save(state)
        return code

    def list_pending(self, *, account_id: Optional[str] = None) -> list[dict]:
        state = self._load()
        changed = self._trim_expired(state)
        if changed:
            self._save(state)
        pending = state.get("pending", [])
        if account_id:
            pending = [p for p in pending if p.get("account_id") == account_id]
        return [dict(p) for p in pending]

    def _approve_sender(self, *, state: Dict[str, Any], account_id: str, sender_id: str) -> None:
        approved = state.setdefault("approved", {})
        arr = approved.setdefault(account_id, [])
        if sender_id not in arr:
            arr.append(sender_id)

    def approve(self, *, code: str, account_id: Optional[str] = None) -> Optional[dict]:
        state = self._load()
        changed = self._trim_expired(state)
        code = str(code or "").strip()
        if not code:
            return None

        pending = state.get("pending", [])
        for idx, item in enumerate(pending):
            if str(item.get("code", "")).strip() != code:
                continue
            if account_id and item.get("account_id") != account_id:
                return None
            self._approve_sender(
                state=state,
                account_id=str(item.get("account_id") or "default"),
                sender_id=str(item.get("sender_id") or ""),
            )
            approved_item = dict(item)
            del pending[idx]
            state["pending"] = pending
            self._save(state)
            return approved_item

        if changed:
            self._save(state)
        return None

    def reject(self, *, code: str, account_id: Optional[str] = None) -> Optional[dict]:
        state = self._load()
        changed = self._trim_expired(state)
        code = str(code or "").strip()
        if not code:
            return None

        pending = state.get("pending", [])
        for idx, item in enumerate(pending):
            if str(item.get("code", "")).strip() != code:
                continue
            if account_id and item.get("account_id") != account_id:
                return None
            rejected_item = dict(item)
            del pending[idx]
            state["pending"] = pending
            self._save(state)
            return rejected_item

        if changed:
            self._save(state)
        return None

    def is_approved(self, account_id: str, sender_id: str) -> bool:
        state = self._load()
        approved = state.get("approved", {})
        arr = approved.get(str(account_id or "default"), [])
        return str(sender_id) in {str(x) for x in arr}

    def approved_ids(self, account_id: str) -> set[str]:
        state = self._load()
        approved = state.get("approved", {})
        arr = approved.get(str(account_id or "default"), [])
        return {str(x) for x in arr if str(x).strip()}
