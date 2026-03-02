# -*- coding: utf-8 -*-
"""Telegram channel access policy helpers."""
from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence, Tuple


_DM_POLICIES = {"pairing", "allowlist", "open", "disabled"}
_GROUP_POLICIES = {"allowlist", "open", "disabled"}


def _normalize_id(raw: object) -> str:
    s = str(raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"^(telegram|tg):", "", s, flags=re.IGNORECASE)
    return s


def normalize_allow_from(values: Optional[Iterable[object]]) -> list[str]:
    if not values:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = _normalize_id(value)
        if not item:
            continue
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def check_dm_access(
    *,
    dm_policy: str,
    sender_id: str,
    allow_from: Optional[Sequence[object]],
    paired_ids: Optional[set[str]] = None,
) -> Tuple[bool, str]:
    """Validate DM access according to policy and allowlist.

    Returns ``(allowed, reason)`` where reason is stable for logs/telemetry.
    """
    policy = (dm_policy or "pairing").strip().lower()
    if policy not in _DM_POLICIES:
        policy = "pairing"

    if policy == "disabled":
        return False, "dm_disabled"

    normalized_allow = normalize_allow_from(allow_from)
    sender = _normalize_id(sender_id)
    paired = paired_ids or set()

    if policy == "open":
        if "*" not in normalized_allow:
            return False, "open_requires_wildcard"
        return True, "ok"

    if policy == "allowlist":
        if sender in normalized_allow or "*" in normalized_allow:
            return True, "ok"
        return False, "dm_not_allowlisted"

    # pairing (default)
    if sender in paired:
        return True, "ok"
    if sender in normalized_allow or "*" in normalized_allow:
        # Configured allow_from should bypass pairing challenges.
        return True, "ok"
    return False, "pairing_required"


def check_group_access(
    *,
    group_policy: str,
    sender_id: str,
    group_allow_from: Optional[Sequence[object]],
    allow_from: Optional[Sequence[object]],
) -> Tuple[bool, str]:
    """Validate group sender access according to policy and allowlists."""
    policy = (group_policy or "allowlist").strip().lower()
    if policy not in _GROUP_POLICIES:
        policy = "allowlist"

    if policy == "disabled":
        return False, "group_disabled"
    if policy == "open":
        return True, "ok"

    # allowlist: prefer explicit group_allow_from and fallback to allow_from
    normalized_group = normalize_allow_from(group_allow_from)
    normalized_dm = normalize_allow_from(allow_from)
    effective = normalized_group if normalized_group else normalized_dm
    sender = _normalize_id(sender_id)
    if "*" in effective or sender in effective:
        return True, "ok"
    return False, "group_sender_not_allowlisted"


def is_mentioned(
    text: str,
    entities: Optional[Sequence[dict]],
    *,
    bot_username: str,
    mention_patterns: Optional[Sequence[str]] = None,
) -> bool:
    """Check whether a message mentions the bot.

    We accept native entities and plain-text ``@username`` fallback.
    """
    username = (bot_username or "").lstrip("@").strip().lower()
    if not username:
        return False

    for ent in entities or []:
        if not isinstance(ent, dict):
            continue
        ent_type = str(ent.get("type", "")).strip().lower()
        if ent_type not in {"mention", "text_mention"}:
            continue
        offset = ent.get("offset")
        length = ent.get("length")
        if isinstance(offset, int) and isinstance(length, int) and text:
            mention = text[offset : offset + length].strip().lower()
            if mention == f"@{username}":
                return True

    if text:
        if f"@{username}" in text.lower():
            return True
        for pattern in mention_patterns or []:
            pat = str(pattern or "").strip()
            if not pat:
                continue
            try:
                if re.search(pat, text, flags=re.IGNORECASE):
                    return True
            except re.error:
                continue
    return False
