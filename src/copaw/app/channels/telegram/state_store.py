# -*- coding: utf-8 -*-
"""Persistent state files for Telegram channel runtimes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional


class TelegramStateStore:
    """Stores polling offsets and session target mapping per account."""

    def __init__(self, *, offset_path: Path, session_path: Path):
        self._offset_path = Path(offset_path)
        self._session_path = Path(session_path)

    @staticmethod
    def _load_json(path: Path, default: dict) -> dict:
        if not path.is_file():
            return dict(default)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return dict(default)
            out = dict(default)
            out.update(data)
            return out
        except Exception:
            return dict(default)

    @staticmethod
    def _save_json(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def get_offset(self, account_id: str) -> Optional[int]:
        state = self._load_json(self._offset_path, {"offsets": {}})
        offsets = state.get("offsets", {})
        raw = offsets.get(str(account_id))
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    def set_offset(self, account_id: str, offset: int) -> None:
        state = self._load_json(self._offset_path, {"offsets": {}})
        offsets = state.setdefault("offsets", {})
        offsets[str(account_id)] = int(offset)
        self._save_json(self._offset_path, state)

    def save_session_target(
        self,
        *,
        account_id: str,
        session_id: str,
        chat_id: str,
        thread_id: Optional[int],
        message_id: Optional[int],
    ) -> None:
        state = self._load_json(self._session_path, {"sessions": {}})
        sessions = state.setdefault("sessions", {})
        sessions[f"{account_id}:{session_id}"] = {
            "account_id": str(account_id),
            "session_id": str(session_id),
            "chat_id": str(chat_id),
            "thread_id": int(thread_id) if thread_id is not None else None,
            "message_id": int(message_id) if message_id is not None else None,
        }
        self._save_json(self._session_path, state)

    def get_session_target(
        self,
        *,
        account_id: str,
        session_id: str,
    ) -> Optional[Dict[str, Any]]:
        state = self._load_json(self._session_path, {"sessions": {}})
        sessions = state.get("sessions", {})
        out = sessions.get(f"{account_id}:{session_id}")
        if isinstance(out, dict):
            return out
        return None
