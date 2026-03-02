# -*- coding: utf-8 -*-
# pylint: disable=too-many-instance-attributes,too-many-lines,too-many-public-methods
"""Telegram channel implementation (multi-account, polling + webhook)."""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import aiohttp
from agentscope_runtime.engine.schemas.agent_schemas import (
    AudioContent,
    ContentType,
    FileContent,
    ImageContent,
    TextContent,
    VideoContent,
)

from ....config.config import (
    TelegramAccountConfig,
    TelegramConfig,
)
from ....config.utils import get_config_path
from ..base import BaseChannel, OnReplySent, OutgoingContentPart, ProcessHandler
from ..utils import file_url_to_local_path
from .pairing_store import TelegramPairingStore
from .policy import check_dm_access, check_group_access, is_mentioned
from .state_store import TelegramStateStore

logger = logging.getLogger(__name__)


_ALLOWED_UPDATES = [
    "message",
    "edited_message",
    "callback_query",
    "message_reaction",
]


@dataclass
class _ResolvedAccount:
    account_id: str
    enabled: bool
    bot_prefix: str
    bot_token: str
    dm_policy: str
    allow_from: List[Any]
    group_allow_from: List[Any]
    group_policy: str
    require_mention: bool
    mention_patterns: List[str]
    groups: Dict[str, Any]
    reply_to_mode: str
    text_chunk_limit: int
    chunk_mode: str
    streaming: str
    media_max_mb: int
    timeout_seconds: int
    webhook_url: str
    webhook_secret: str
    webhook_path: str
    webhook_host: str
    webhook_port: int
    custom_commands: List[dict]
    actions: Dict[str, Any]
    reaction_notifications: str
    reaction_level: str
    link_preview: bool


class TelegramChannel(BaseChannel):
    """Telegram channel with multi-account polling and webhook ingestion."""

    channel = "telegram"

    def __init__(
        self,
        process: ProcessHandler,
        enabled: bool,
        bot_prefix: str,
        bot_token: str,
        token_file: str,
        default_account: str,
        accounts: Optional[Dict[str, TelegramAccountConfig]] = None,
        dm_policy: str = "pairing",
        allow_from: Optional[List[Any]] = None,
        group_allow_from: Optional[List[Any]] = None,
        group_policy: str = "allowlist",
        require_mention: bool = True,
        mention_patterns: Optional[List[str]] = None,
        groups: Optional[Dict[str, Any]] = None,
        reply_to_mode: str = "off",
        text_chunk_limit: int = 4000,
        chunk_mode: str = "length",
        streaming: str = "off",
        media_max_mb: int = 5,
        timeout_seconds: int = 20,
        webhook_url: str = "",
        webhook_secret: str = "",
        webhook_path: str = "/telegram-webhook",
        webhook_host: str = "127.0.0.1",
        webhook_port: int = 8787,
        custom_commands: Optional[List[Any]] = None,
        actions: Optional[Any] = None,
        reaction_notifications: str = "off",
        reaction_level: str = "ack",
        link_preview: bool = True,
        on_reply_sent: OnReplySent = None,
        show_tool_details: bool = True,
    ):
        super().__init__(
            process,
            on_reply_sent=on_reply_sent,
            show_tool_details=show_tool_details,
        )
        self.enabled = enabled
        self.bot_prefix = bot_prefix or ""
        self.bot_token = bot_token or ""
        self.token_file = token_file or ""
        self.default_account = (default_account or "default").strip() or "default"
        self.accounts = accounts or {}
        self.dm_policy = dm_policy
        self.allow_from = allow_from or []
        self.group_allow_from = group_allow_from or []
        self.group_policy = group_policy
        self.require_mention = bool(require_mention)
        self.mention_patterns = mention_patterns or []
        self.groups = groups or {}
        self.reply_to_mode = reply_to_mode
        self.text_chunk_limit = int(text_chunk_limit or 4000)
        self.chunk_mode = chunk_mode
        self.streaming = streaming
        self.media_max_mb = int(media_max_mb or 5)
        self.timeout_seconds = int(timeout_seconds or 20)
        self.webhook_url = webhook_url or ""
        self.webhook_secret = webhook_secret or ""
        self.webhook_path = webhook_path or "/telegram-webhook"
        self.webhook_host = webhook_host or "127.0.0.1"
        self.webhook_port = int(webhook_port or 8787)
        self.custom_commands = custom_commands or []
        self.actions = actions
        self.reaction_notifications = reaction_notifications
        self.reaction_level = reaction_level
        self.link_preview = bool(link_preview)

        base_dir = get_config_path().parent
        self._pairing = TelegramPairingStore(base_dir / "telegram_pairing.json")
        self._state_store = TelegramStateStore(
            offset_path=base_dir / "telegram_offsets.json",
            session_path=base_dir / "telegram_sessions.json",
        )
        self._poll_tasks: Dict[str, asyncio.Task[None]] = {}
        self._stop_event = asyncio.Event()
        self._account_usernames: Dict[str, str] = {}

    @classmethod
    def from_env(
        cls,
        process: ProcessHandler,
        on_reply_sent: OnReplySent = None,
    ) -> "TelegramChannel":
        return cls(
            process=process,
            enabled=os.getenv("TELEGRAM_CHANNEL_ENABLED", "0") == "1",
            bot_prefix=os.getenv("TELEGRAM_BOT_PREFIX", "[BOT] "),
            bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            token_file=os.getenv("TELEGRAM_TOKEN_FILE", ""),
            default_account=os.getenv("TELEGRAM_DEFAULT_ACCOUNT", "default"),
            on_reply_sent=on_reply_sent,
        )

    @classmethod
    def from_config(
        cls,
        process: ProcessHandler,
        config: TelegramConfig,
        on_reply_sent: OnReplySent = None,
        show_tool_details: bool = True,
    ) -> "TelegramChannel":
        return cls(
            process=process,
            enabled=config.enabled,
            bot_prefix=config.bot_prefix,
            bot_token=config.bot_token,
            token_file=config.token_file,
            default_account=config.default_account,
            accounts=config.accounts,
            dm_policy=config.dm_policy,
            allow_from=config.allow_from,
            group_allow_from=config.group_allow_from,
            group_policy=config.group_policy,
            require_mention=config.require_mention,
            mention_patterns=config.mention_patterns,
            groups=config.groups,
            reply_to_mode=config.reply_to_mode,
            text_chunk_limit=config.text_chunk_limit,
            chunk_mode=config.chunk_mode,
            streaming=config.streaming,
            media_max_mb=config.media_max_mb,
            timeout_seconds=config.timeout_seconds,
            webhook_url=config.webhook_url,
            webhook_secret=config.webhook_secret,
            webhook_path=config.webhook_path,
            webhook_host=config.webhook_host,
            webhook_port=config.webhook_port,
            custom_commands=config.custom_commands,
            actions=config.actions,
            reaction_notifications=config.reaction_notifications,
            reaction_level=config.reaction_level,
            link_preview=config.link_preview,
            on_reply_sent=on_reply_sent,
            show_tool_details=show_tool_details,
        )

    # ---------------------------------------------------------------------
    # Config helpers
    # ---------------------------------------------------------------------

    def _get_account_cfg(self, account_id: str) -> TelegramAccountConfig:
        raw = self.accounts.get(account_id)
        if raw is None:
            return TelegramAccountConfig()
        if isinstance(raw, TelegramAccountConfig):
            return raw
        if isinstance(raw, dict):
            return TelegramAccountConfig.model_validate(raw)
        return TelegramAccountConfig()

    def _read_token_file(self, path: str) -> str:
        p = Path(path).expanduser()
        if not p.is_file():
            return ""
        try:
            return p.read_text(encoding="utf-8").strip()
        except Exception:
            logger.exception("telegram token_file read failed: %s", p)
            return ""

    def _resolve_bot_token(self, account_id: str, account_cfg: TelegramAccountConfig) -> str:
        token = (account_cfg.bot_token or "").strip()
        if token:
            return token
        if account_cfg.token_file:
            token = self._read_token_file(account_cfg.token_file)
            if token:
                return token
        if account_id == self.default_account:
            if self.bot_token.strip():
                return self.bot_token.strip()
            if self.token_file:
                token = self._read_token_file(self.token_file)
                if token:
                    return token
            return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
        return ""

    def _resolve_account(self, account_id: str) -> _ResolvedAccount:
        cfg = self._get_account_cfg(account_id)
        bot_prefix = cfg.bot_prefix if cfg.bot_prefix else self.bot_prefix
        token = self._resolve_bot_token(account_id, cfg)

        custom_commands: List[dict] = []
        for cmd in cfg.custom_commands or self.custom_commands:
            if hasattr(cmd, "model_dump"):
                custom_commands.append(cmd.model_dump(mode="json"))
            elif isinstance(cmd, dict):
                custom_commands.append(dict(cmd))

        if cfg.actions is not None:
            actions = cfg.actions.model_dump(mode="json")
        elif self.actions is not None:
            actions = self.actions.model_dump(mode="json")
        else:
            actions = {}

        return _ResolvedAccount(
            account_id=account_id,
            enabled=bool(cfg.enabled),
            bot_prefix=bot_prefix or "",
            bot_token=token,
            dm_policy=(cfg.dm_policy or self.dm_policy or "pairing").lower(),
            allow_from=list(cfg.allow_from if cfg.allow_from is not None else self.allow_from),
            group_allow_from=list(
                cfg.group_allow_from
                if cfg.group_allow_from is not None
                else self.group_allow_from
            ),
            group_policy=(cfg.group_policy or self.group_policy or "allowlist").lower(),
            require_mention=(
                bool(cfg.require_mention)
                if cfg.require_mention is not None
                else bool(self.require_mention)
            ),
            mention_patterns=list(
                cfg.mention_patterns
                if cfg.mention_patterns is not None
                else self.mention_patterns
            ),
            groups=dict(cfg.groups if cfg.groups is not None else self.groups),
            reply_to_mode=(cfg.reply_to_mode or self.reply_to_mode or "off").lower(),
            text_chunk_limit=int(cfg.text_chunk_limit or self.text_chunk_limit or 4000),
            chunk_mode=(cfg.chunk_mode or self.chunk_mode or "length").lower(),
            streaming=(cfg.streaming or self.streaming or "off").lower(),
            media_max_mb=int(cfg.media_max_mb or self.media_max_mb or 5),
            timeout_seconds=max(5, int(cfg.timeout_seconds or self.timeout_seconds or 20)),
            webhook_url=(cfg.webhook_url or self.webhook_url or "").strip(),
            webhook_secret=(cfg.webhook_secret or self.webhook_secret or "").strip(),
            webhook_path=(cfg.webhook_path or self.webhook_path or "/telegram-webhook").strip()
            or "/telegram-webhook",
            webhook_host=(cfg.webhook_host or self.webhook_host or "127.0.0.1").strip()
            or "127.0.0.1",
            webhook_port=int(cfg.webhook_port or self.webhook_port or 8787),
            custom_commands=custom_commands,
            actions=actions,
            reaction_notifications=(
                cfg.reaction_notifications or self.reaction_notifications or "off"
            ).lower(),
            reaction_level=(cfg.reaction_level or self.reaction_level or "ack").lower(),
            link_preview=self.link_preview if cfg.link_preview is None else bool(cfg.link_preview),
        )

    def _iter_account_ids(self) -> List[str]:
        ids: List[str] = [self.default_account]
        for key in sorted(self.accounts.keys()):
            if key not in ids:
                ids.append(key)
        return ids

    def _group_cfg_for_message(
        self,
        account: _ResolvedAccount,
        chat_id: str,
        thread_id: Optional[int],
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        groups = account.groups or {}
        specific = groups.get(chat_id)
        wildcard = groups.get("*")
        group_cfg: Optional[Dict[str, Any]] = None
        if hasattr(specific, "model_dump"):
            group_cfg = specific.model_dump(mode="json")
        elif isinstance(specific, dict):
            group_cfg = dict(specific)
        elif hasattr(wildcard, "model_dump"):
            group_cfg = wildcard.model_dump(mode="json")
        elif isinstance(wildcard, dict):
            group_cfg = dict(wildcard)

        topic_cfg: Optional[Dict[str, Any]] = None
        if group_cfg and thread_id is not None:
            topics = group_cfg.get("topics")
            if isinstance(topics, dict):
                t = topics.get(str(thread_id))
                if hasattr(t, "model_dump"):
                    topic_cfg = t.model_dump(mode="json")
                elif isinstance(t, dict):
                    topic_cfg = dict(t)
        return group_cfg, topic_cfg

    # ---------------------------------------------------------------------
    # BaseChannel contract
    # ---------------------------------------------------------------------

    def resolve_session_id(
        self,
        sender_id: str,
        channel_meta: Optional[Dict[str, Any]] = None,
    ) -> str:
        meta = channel_meta or {}
        account_id = str(meta.get("account_id") or self.default_account)
        chat_id = str(meta.get("chat_id") or sender_id)
        chat_type = str(meta.get("chat_type") or "private").lower()
        thread_id = meta.get("thread_id")
        if chat_type in {"private"}:
            return f"telegram:acct:{account_id}:dm:{chat_id}"
        sid = f"telegram:acct:{account_id}:grp:{chat_id}"
        if thread_id is not None:
            sid = f"{sid}:topic:{int(thread_id)}"
        return sid

    def get_debounce_key(self, payload: Any) -> str:
        if isinstance(payload, dict):
            sid = str(payload.get("session_id") or "").strip()
            if sid:
                return sid
            meta = payload.get("meta") or {}
            sender_id = str(payload.get("sender_id") or "")
            return self.resolve_session_id(sender_id, meta)
        return super().get_debounce_key(payload)

    def build_agent_request_from_native(self, native_payload: Any) -> Any:
        payload = native_payload if isinstance(native_payload, dict) else {}
        channel_id = payload.get("channel_id") or self.channel
        sender_id = str(payload.get("sender_id") or "")
        content_parts = payload.get("content_parts") or []
        meta = dict(payload.get("meta") or {})
        user_id = str(meta.get("user_id") or sender_id)
        session_id = payload.get("session_id") or self.resolve_session_id(user_id, meta)
        req = self.build_agent_request_from_user_content(
            channel_id=channel_id,
            sender_id=user_id,
            session_id=session_id,
            content_parts=content_parts,
            channel_meta=meta,
        )
        req.user_id = user_id
        req.channel_meta = meta
        return req

    def to_handle_from_target(self, *, user_id: str, session_id: str) -> str:
        return session_id or user_id

    def _route_from_handle(self, to_handle: str) -> Dict[str, Any]:
        raw = (to_handle or "").strip()
        if not raw:
            return {}
        if raw.startswith("telegram:acct:"):
            parts = raw.split(":")
            # telegram:acct:<acc>:dm:<chat>
            # telegram:acct:<acc>:grp:<chat>[:topic:<thread>]
            if len(parts) >= 6 and parts[0] == "telegram" and parts[1] == "acct":
                account_id = parts[2]
                mode = parts[3]
                chat_id = parts[4]
                route: Dict[str, Any] = {
                    "account_id": account_id,
                    "chat_id": chat_id,
                    "chat_type": "private" if mode == "dm" else "supergroup",
                    "thread_id": None,
                }
                if len(parts) >= 7 and parts[5] == "topic":
                    try:
                        route["thread_id"] = int(parts[6])
                    except (TypeError, ValueError):
                        route["thread_id"] = None
                return route
        # plain chat id falls back to default account
        return {
            "account_id": self.default_account,
            "chat_id": raw,
            "chat_type": "private",
            "thread_id": None,
        }

    async def start(self) -> None:
        if not self.enabled:
            return
        self._stop_event.clear()
        if self._http is None:
            timeout = aiohttp.ClientTimeout(total=60)
            self._http = aiohttp.ClientSession(timeout=timeout)
        for account_id in self._iter_account_ids():
            account = self._resolve_account(account_id)
            if not account.enabled:
                continue
            if not account.bot_token:
                logger.warning(
                    "telegram account %s has no bot token configured; skipping",
                    account_id,
                )
                continue
            await self._refresh_bot_profile(account)
            await self._setup_commands(account)
            if account.webhook_url:
                if not account.webhook_secret:
                    logger.warning(
                        "telegram account %s has webhook_url but no webhook_secret; skip webhook setup",
                        account_id,
                    )
                    continue
                await self._set_webhook(account)
                logger.info("telegram account=%s mode=webhook", account_id)
                continue
            await self._delete_webhook(account)
            task = asyncio.create_task(
                self._poll_loop(account_id),
                name=f"telegram_poll_{account_id}",
            )
            self._poll_tasks[account_id] = task
            logger.info("telegram account=%s mode=polling", account_id)

    async def stop(self) -> None:
        self._stop_event.set()
        for _, task in list(self._poll_tasks.items()):
            task.cancel()
        if self._poll_tasks:
            await asyncio.gather(*self._poll_tasks.values(), return_exceptions=True)
        self._poll_tasks.clear()
        if self._http:
            await self._http.close()
            self._http = None

    async def send(
        self,
        to_handle: str,
        text: str,
        meta: Optional[dict] = None,
    ) -> None:
        route = self._route_from_handle(to_handle)
        meta = dict(meta or {})
        if not route:
            route = {
                "account_id": str(meta.get("account_id") or self.default_account),
                "chat_id": str(meta.get("chat_id") or to_handle),
                "thread_id": meta.get("thread_id"),
                "chat_type": str(meta.get("chat_type") or "private"),
            }
        account_id = str(route.get("account_id") or self.default_account)
        account = self._resolve_account(account_id)
        if not account.bot_token:
            raise RuntimeError(f"telegram account {account_id} missing bot token")

        chat_id = str(route.get("chat_id") or "")
        thread_id = route.get("thread_id")
        reply_to = meta.get("reply_to_message_id")
        await self._send_text(
            account,
            chat_id=chat_id,
            text=text,
            thread_id=thread_id,
            reply_to_message_id=reply_to,
        )

    async def send_media(
        self,
        to_handle: str,
        part: OutgoingContentPart,
        meta: Optional[dict] = None,
    ) -> None:
        route = self._route_from_handle(to_handle)
        meta = dict(meta or {})
        if not route:
            route = {
                "account_id": str(meta.get("account_id") or self.default_account),
                "chat_id": str(meta.get("chat_id") or to_handle),
                "thread_id": meta.get("thread_id"),
                "chat_type": str(meta.get("chat_type") or "private"),
            }
        account = self._resolve_account(str(route.get("account_id") or self.default_account))
        chat_id = str(route.get("chat_id") or "")
        thread_id = route.get("thread_id")
        if not chat_id:
            return

        ptype = getattr(part, "type", None)
        if ptype == ContentType.IMAGE:
            url = getattr(part, "image_url", None) or ""
            await self._send_media_payload(
                account,
                method="sendPhoto",
                field="photo",
                chat_id=chat_id,
                media=url,
                thread_id=thread_id,
            )
        elif ptype == ContentType.VIDEO:
            url = getattr(part, "video_url", None) or ""
            await self._send_media_payload(
                account,
                method="sendVideo",
                field="video",
                chat_id=chat_id,
                media=url,
                thread_id=thread_id,
            )
        elif ptype == ContentType.AUDIO:
            url = getattr(part, "data", None) or ""
            await self._send_media_payload(
                account,
                method="sendAudio",
                field="audio",
                chat_id=chat_id,
                media=url,
                thread_id=thread_id,
            )
        elif ptype == ContentType.FILE:
            url = getattr(part, "file_url", None) or getattr(part, "file_id", None) or ""
            await self._send_media_payload(
                account,
                method="sendDocument",
                field="document",
                chat_id=chat_id,
                media=url,
                thread_id=thread_id,
            )

    def _resolve_route_with_meta(
        self,
        to_handle: str,
        meta: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        route = self._route_from_handle(to_handle)
        m = dict(meta or {})
        if not route:
            route = {
                "account_id": str(m.get("account_id") or self.default_account),
                "chat_id": str(m.get("chat_id") or to_handle),
                "thread_id": m.get("thread_id"),
                "chat_type": str(m.get("chat_type") or "private"),
            }
        return route

    def _chunk_text(self, text: str, *, limit: int, mode: str) -> List[str]:
        value = text or ""
        if not value:
            return [""]
        if limit <= 0 or len(value) <= limit:
            return [value]

        if (mode or "").lower() == "newline":
            chunks: List[str] = []
            current: List[str] = []
            current_len = 0
            for raw_line in value.splitlines(True):
                line = raw_line
                if len(line) > limit:
                    if current:
                        chunks.append("".join(current))
                        current = []
                        current_len = 0
                    start = 0
                    while start < len(line):
                        chunks.append(line[start : start + limit])
                        start += limit
                    continue
                if current_len + len(line) > limit and current:
                    chunks.append("".join(current))
                    current = [line]
                    current_len = len(line)
                else:
                    current.append(line)
                    current_len += len(line)
            if current:
                chunks.append("".join(current))
            return chunks or [value]

        return [value[i : i + limit] for i in range(0, len(value), limit)]

    def _reply_target_for_chunk(
        self,
        *,
        account: _ResolvedAccount,
        inbound_message_id: Optional[int],
        index: int,
    ) -> Optional[int]:
        if inbound_message_id is None:
            return None
        mode = (account.reply_to_mode or "off").lower()
        if mode == "all":
            return inbound_message_id
        if mode == "first" and index == 0:
            return inbound_message_id
        return None

    async def send_content_parts(
        self,
        to_handle: str,
        parts: List[OutgoingContentPart],
        meta: Optional[Dict[str, Any]] = None,
    ) -> None:
        route = self._resolve_route_with_meta(to_handle, meta)
        account = self._resolve_account(str(route.get("account_id") or self.default_account))
        chat_id = str(route.get("chat_id") or "")
        thread_id = route.get("thread_id")
        if not chat_id:
            return

        m = dict(meta or {})
        explicit_reply_to = m.get("reply_to_message_id")
        inbound_message_id = m.get("message_id")
        try:
            inbound_msg_int = int(inbound_message_id) if inbound_message_id is not None else None
        except (TypeError, ValueError):
            inbound_msg_int = None
        try:
            explicit_reply_int = int(explicit_reply_to) if explicit_reply_to is not None else None
        except (TypeError, ValueError):
            explicit_reply_int = None

        text_parts: List[str] = []
        media_parts: List[OutgoingContentPart] = []
        for part in parts:
            ptype = getattr(part, "type", None)
            if ptype == ContentType.TEXT and getattr(part, "text", None):
                text_parts.append(part.text or "")
            elif ptype == ContentType.REFUSAL and getattr(part, "refusal", None):
                text_parts.append(part.refusal or "")
            elif ptype in (
                ContentType.IMAGE,
                ContentType.VIDEO,
                ContentType.AUDIO,
                ContentType.FILE,
            ):
                media_parts.append(part)

        body = "\n".join(text_parts).strip()
        prefix = str(m.get("bot_prefix") or "")
        if prefix and body:
            body = f"{prefix}{body}"

        if body:
            chunks = self._chunk_text(
                body,
                limit=max(1, int(account.text_chunk_limit or 4000)),
                mode=account.chunk_mode or "length",
            )
            for idx, chunk in enumerate(chunks):
                reply_to = (
                    explicit_reply_int
                    if explicit_reply_int is not None
                    else self._reply_target_for_chunk(
                        account=account,
                        inbound_message_id=inbound_msg_int,
                        index=idx,
                    )
                )
                await self._send_text(
                    account,
                    chat_id=chat_id,
                    text=chunk,
                    thread_id=thread_id,
                    reply_to_message_id=reply_to,
                )

        for media in media_parts:
            await self.send_media(
                f"telegram:acct:{account.account_id}:{'dm' if route.get('chat_type') == 'private' else 'grp'}:{chat_id}"
                + (f":topic:{int(thread_id)}" if thread_id is not None else ""),
                media,
                {
                    "account_id": account.account_id,
                    "chat_id": chat_id,
                    "thread_id": thread_id,
                    "chat_type": route.get("chat_type") or "private",
                },
            )

    # ---------------------------------------------------------------------
    # Runtime: update ingest
    # ---------------------------------------------------------------------

    async def _poll_loop(self, account_id: str) -> None:
        while not self._stop_event.is_set():
            try:
                account = self._resolve_account(account_id)
                if not account.bot_token:
                    await asyncio.sleep(5)
                    continue
                offset = self._state_store.get_offset(account_id)
                payload = {
                    "timeout": 30,
                    "allowed_updates": json.dumps(_ALLOWED_UPDATES),
                }
                if offset is not None:
                    payload["offset"] = offset + 1
                data = await self._telegram_api(
                    account,
                    "getUpdates",
                    data=payload,
                    allow_non_ok=False,
                )
                updates = data.get("result", []) if isinstance(data, dict) else []
                if not isinstance(updates, list):
                    updates = []
                for update in updates:
                    if not isinstance(update, dict):
                        continue
                    update_id = update.get("update_id")
                    if isinstance(update_id, int):
                        self._state_store.set_offset(account_id, update_id)
                    await self.process_update(account_id=account_id, update=update)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("telegram polling failed: account=%s", account_id)
                await asyncio.sleep(2)

    async def handle_webhook(
        self,
        *,
        account_id: str,
        update: Dict[str, Any],
        secret_token: str,
    ) -> Tuple[bool, str]:
        account = self._resolve_account(account_id)
        if not account.webhook_url:
            return False, "webhook_not_enabled"
        if not account.webhook_secret:
            return False, "missing_webhook_secret"
        if secret_token.strip() != account.webhook_secret.strip():
            return False, "invalid_secret"
        update_id = update.get("update_id")
        if isinstance(update_id, int):
            self._state_store.set_offset(account_id, update_id)
        await self.process_update(account_id=account_id, update=update)
        return True, "ok"

    async def process_update(self, *, account_id: str, update: Dict[str, Any]) -> None:
        account = self._resolve_account(account_id)

        if "callback_query" in update:
            await self._handle_callback_query(account, update.get("callback_query") or {})
            return

        if "message_reaction" in update:
            await self._handle_reaction(account, update.get("message_reaction") or {})
            return

        message = update.get("message") or update.get("edited_message")
        if not isinstance(message, dict):
            return

        await self._handle_message(account, message)

    async def _handle_callback_query(self, account: _ResolvedAccount, cb: Dict[str, Any]) -> None:
        message = cb.get("message") or {}
        from_user = cb.get("from") or {}
        chat = message.get("chat") or {}
        data = cb.get("data")
        if data is None:
            return
        chat_id = str(chat.get("id") or "")
        if not chat_id:
            return
        chat_type = str(chat.get("type") or "private")
        thread_id = message.get("message_thread_id")
        sender_id = str(from_user.get("id") or "")

        allowed, reason = await self._check_access(
            account,
            sender_id=sender_id,
            chat_type=chat_type,
            chat_id=chat_id,
            thread_id=thread_id,
            text=str(data),
            entities=[],
        )
        if not allowed:
            logger.info(
                "telegram callback dropped: account=%s sender=%s reason=%s",
                account.account_id,
                sender_id,
                reason,
            )
            return

        text = f"callback_data: {data}"
        session_id = self.resolve_session_id(
            sender_id,
            {
                "account_id": account.account_id,
                "chat_id": chat_id,
                "chat_type": chat_type,
                "thread_id": thread_id,
            },
        )
        native = {
            "channel_id": self.channel,
            "sender_id": sender_id,
            "session_id": session_id,
            "content_parts": [TextContent(type=ContentType.TEXT, text=text)],
            "meta": {
                "account_id": account.account_id,
                "chat_id": chat_id,
                "chat_type": chat_type,
                "thread_id": thread_id,
                "user_id": sender_id,
                "message_id": message.get("message_id"),
            },
        }
        if self._enqueue:
            self._enqueue(native)

    async def _handle_reaction(self, account: _ResolvedAccount, reaction: Dict[str, Any]) -> None:
        if account.reaction_notifications == "off":
            return
        chat = reaction.get("chat") or {}
        chat_id = str(chat.get("id") or "")
        if not chat_id:
            return
        chat_type = str(chat.get("type") or "supergroup")
        user = reaction.get("user") or {}
        sender_id = str(user.get("id") or "")
        msg_id = reaction.get("message_id")
        new_reaction = reaction.get("new_reaction") or []
        if isinstance(new_reaction, list):
            emojis = [
                str(item.get("emoji"))
                for item in new_reaction
                if isinstance(item, dict) and item.get("type") == "emoji"
            ]
        else:
            emojis = []
        text = f"Telegram reaction added: {' '.join(emojis) if emojis else '(unknown)'} on msg {msg_id}"

        allowed, reason = await self._check_access(
            account,
            sender_id=sender_id,
            chat_type=chat_type,
            chat_id=chat_id,
            thread_id=None,
            text=text,
            entities=[],
        )
        if not allowed:
            logger.info(
                "telegram reaction dropped: account=%s sender=%s reason=%s",
                account.account_id,
                sender_id,
                reason,
            )
            return

        session_id = self.resolve_session_id(
            sender_id,
            {
                "account_id": account.account_id,
                "chat_id": chat_id,
                "chat_type": chat_type,
                "thread_id": None,
            },
        )
        native = {
            "channel_id": self.channel,
            "sender_id": sender_id,
            "session_id": session_id,
            "content_parts": [TextContent(type=ContentType.TEXT, text=text)],
            "meta": {
                "account_id": account.account_id,
                "chat_id": chat_id,
                "chat_type": chat_type,
                "thread_id": None,
                "user_id": sender_id,
                "message_id": msg_id,
            },
        }
        if self._enqueue:
            self._enqueue(native)

    async def _handle_message(self, account: _ResolvedAccount, message: Dict[str, Any]) -> None:
        chat = message.get("chat") or {}
        from_user = message.get("from") or {}
        chat_id = str(chat.get("id") or "")
        if not chat_id:
            return
        chat_type = str(chat.get("type") or "private")
        sender_id = str(from_user.get("id") or "")
        thread_id = message.get("message_thread_id")
        text = (message.get("text") or message.get("caption") or "").strip()
        entities = message.get("entities") or message.get("caption_entities") or []

        allowed, reason = await self._check_access(
            account,
            sender_id=sender_id,
            chat_type=chat_type,
            chat_id=chat_id,
            thread_id=thread_id,
            text=text,
            entities=entities,
        )
        if not allowed:
            logger.info(
                "telegram message dropped: account=%s sender=%s chat_id=%s reason=%s",
                account.account_id,
                sender_id,
                chat_id,
                reason,
            )
            if chat_type == "private" and reason == "pairing_required":
                code = self._pairing.issue_code(account_id=account.account_id, sender_id=sender_id)
                await self._send_text(
                    account,
                    chat_id=chat_id,
                    text=(
                        "Pairing required. Ask the owner to approve with: "
                        f"copaw pairing approve telegram {code} --account {account.account_id}"
                    ),
                )
            return

        content_parts = await self._extract_content_parts(account, message)
        if not content_parts:
            return
        session_id = self.resolve_session_id(
            sender_id,
            {
                "account_id": account.account_id,
                "chat_id": chat_id,
                "chat_type": chat_type,
                "thread_id": thread_id,
            },
        )
        meta = {
            "account_id": account.account_id,
            "chat_id": chat_id,
            "chat_type": chat_type,
            "thread_id": thread_id,
            "user_id": sender_id,
            "message_id": message.get("message_id"),
        }
        self._state_store.save_session_target(
            account_id=account.account_id,
            session_id=session_id,
            chat_id=chat_id,
            thread_id=thread_id if isinstance(thread_id, int) else None,
            message_id=message.get("message_id") if isinstance(message.get("message_id"), int) else None,
        )
        native = {
            "channel_id": self.channel,
            "sender_id": sender_id,
            "session_id": session_id,
            "content_parts": content_parts,
            "meta": meta,
        }
        if self._enqueue:
            self._enqueue(native)

    async def _check_access(
        self,
        account: _ResolvedAccount,
        *,
        sender_id: str,
        chat_type: str,
        chat_id: str,
        thread_id: Optional[int],
        text: str,
        entities: Sequence[dict],
    ) -> Tuple[bool, str]:
        is_private = chat_type == "private"
        paired_ids = self._pairing.approved_ids(account.account_id)

        if is_private:
            return check_dm_access(
                dm_policy=account.dm_policy,
                sender_id=sender_id,
                allow_from=account.allow_from,
                paired_ids=paired_ids,
            )

        group_cfg, topic_cfg = self._group_cfg_for_message(account, chat_id, thread_id)
        group_policy = account.group_policy
        group_allow_from = account.group_allow_from
        require_mention = account.require_mention
        mention_patterns = list(account.mention_patterns or [])

        if group_cfg is not None:
            if group_cfg.get("group_policy"):
                group_policy = str(group_cfg["group_policy"])
            if group_cfg.get("allow_from") is not None:
                group_allow_from = group_cfg["allow_from"]
            if group_cfg.get("require_mention") is not None:
                require_mention = bool(group_cfg.get("require_mention"))
            if group_cfg.get("mention_patterns") is not None:
                mention_patterns = [
                    str(x)
                    for x in (group_cfg.get("mention_patterns") or [])
                    if str(x or "").strip()
                ]

        if topic_cfg is not None:
            if topic_cfg.get("group_policy"):
                group_policy = str(topic_cfg["group_policy"])
            if topic_cfg.get("allow_from") is not None:
                group_allow_from = topic_cfg["allow_from"]
            if topic_cfg.get("require_mention") is not None:
                require_mention = bool(topic_cfg.get("require_mention"))
            if topic_cfg.get("mention_patterns") is not None:
                mention_patterns = [
                    str(x)
                    for x in (topic_cfg.get("mention_patterns") or [])
                    if str(x or "").strip()
                ]

        allowed, reason = check_group_access(
            group_policy=group_policy,
            sender_id=sender_id,
            group_allow_from=group_allow_from,
            allow_from=account.allow_from,
        )
        if not allowed:
            return allowed, reason

        if require_mention:
            mentioned = is_mentioned(
                text,
                entities,
                bot_username=self._account_usernames.get(account.account_id, ""),
                mention_patterns=mention_patterns,
            )
            if not mentioned:
                return False, "mention_required"

        return True, "ok"

    async def _extract_content_parts(self, account: _ResolvedAccount, message: Dict[str, Any]) -> List[Any]:
        parts: List[Any] = []
        text = (message.get("text") or message.get("caption") or "").strip()
        if text:
            parts.append(TextContent(type=ContentType.TEXT, text=text))

        if message.get("photo"):
            photos = message.get("photo") or []
            file_id = ""
            if isinstance(photos, list):
                last = photos[-1] if photos else None
                if isinstance(last, dict):
                    file_id = str(last.get("file_id") or "")
            if file_id:
                url = await self._resolve_file_url(account, file_id)
                if url:
                    parts.append(ImageContent(type=ContentType.IMAGE, image_url=url))

        if message.get("video"):
            video = message.get("video") or {}
            file_id = str(video.get("file_id") or "")
            if file_id:
                url = await self._resolve_file_url(account, file_id)
                if url:
                    parts.append(VideoContent(type=ContentType.VIDEO, video_url=url))

        if message.get("audio"):
            audio = message.get("audio") or {}
            file_id = str(audio.get("file_id") or "")
            if file_id:
                url = await self._resolve_file_url(account, file_id)
                if url:
                    parts.append(AudioContent(type=ContentType.AUDIO, data=url))

        for key in ("document", "voice"):
            data = message.get(key)
            if not isinstance(data, dict):
                continue
            file_id = str(data.get("file_id") or "")
            if not file_id:
                continue
            url = await self._resolve_file_url(account, file_id)
            if url:
                parts.append(FileContent(type=ContentType.FILE, file_url=url))

        return parts

    # ---------------------------------------------------------------------
    # Telegram API helpers
    # ---------------------------------------------------------------------

    async def _refresh_bot_profile(self, account: _ResolvedAccount) -> None:
        data = await self._telegram_api(account, "getMe", data={})
        result = data.get("result") if isinstance(data, dict) else None
        if isinstance(result, dict):
            username = str(result.get("username") or "").strip()
            if username:
                self._account_usernames[account.account_id] = username

    async def _setup_commands(self, account: _ResolvedAccount) -> None:
        commands = [
            {"command": "help", "description": "Show help"},
            {"command": "pair", "description": "Pair this DM with owner approval"},
        ]
        for item in account.custom_commands:
            command = str(item.get("command") or "").lstrip("/").strip().lower()
            desc = str(item.get("description") or "").strip()
            if not command or not desc:
                continue
            if not all(ch.islower() or ch.isdigit() or ch == "_" for ch in command):
                continue
            if len(command) > 32:
                continue
            if any(existing["command"] == command for existing in commands):
                continue
            commands.append({"command": command, "description": desc})
        await self._telegram_api(
            account,
            "setMyCommands",
            json_payload={"commands": commands},
        )

    async def _set_webhook(self, account: _ResolvedAccount) -> None:
        payload = {
            "url": account.webhook_url,
            "secret_token": account.webhook_secret,
            "allowed_updates": _ALLOWED_UPDATES,
        }
        await self._telegram_api(account, "setWebhook", json_payload=payload)

    async def _delete_webhook(self, account: _ResolvedAccount) -> None:
        await self._telegram_api(account, "deleteWebhook", data={"drop_pending_updates": False})

    async def _resolve_file_url(self, account: _ResolvedAccount, file_id: str) -> str:
        data = await self._telegram_api(account, "getFile", data={"file_id": file_id})
        result = data.get("result") if isinstance(data, dict) else None
        if not isinstance(result, dict):
            return ""
        file_path = str(result.get("file_path") or "")
        if not file_path:
            return ""
        return f"https://api.telegram.org/file/bot{account.bot_token}/{file_path}"

    async def _telegram_api(
        self,
        account: _ResolvedAccount,
        method: str,
        *,
        data: Optional[Dict[str, Any]] = None,
        json_payload: Optional[Dict[str, Any]] = None,
        allow_non_ok: bool = True,
    ) -> Dict[str, Any]:
        if not self._http:
            timeout = aiohttp.ClientTimeout(total=60)
            self._http = aiohttp.ClientSession(timeout=timeout)
        url = f"https://api.telegram.org/bot{account.bot_token}/{method}"
        for attempt in range(3):
            try:
                kwargs: Dict[str, Any] = {}
                if json_payload is not None:
                    kwargs["json"] = json_payload
                elif data is not None:
                    kwargs["data"] = data
                async with self._http.post(url, **kwargs) as resp:
                    body = await resp.json(content_type=None)
                    if resp.status >= 400:
                        if attempt < 2:
                            await asyncio.sleep(0.3 * (attempt + 1))
                            continue
                        raise RuntimeError(f"telegram {method} http={resp.status} body={body}")
                    if not allow_non_ok and not body.get("ok", False):
                        raise RuntimeError(f"telegram {method} failed body={body}")
                    return body if isinstance(body, dict) else {}
            except asyncio.CancelledError:
                raise
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(0.3 * (attempt + 1))
                    continue
                raise
        return {}

    async def _send_text(
        self,
        account: _ResolvedAccount,
        *,
        chat_id: str,
        text: str,
        thread_id: Optional[int] = None,
        reply_to_message_id: Optional[int] = None,
        reply_markup: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        safe_text = text or ""
        if account.bot_prefix and safe_text:
            safe_text = f"{account.bot_prefix}{safe_text}"
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            "text": html.escape(safe_text),
            "parse_mode": "HTML",
            "link_preview_options": json.dumps({"is_disabled": not account.link_preview}),
        }
        if thread_id is not None:
            payload["message_thread_id"] = int(thread_id)
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = int(reply_to_message_id)
        if reply_markup:
            payload["reply_markup"] = json.dumps(reply_markup)
        try:
            return await self._telegram_api(
                account,
                "sendMessage",
                data=payload,
                allow_non_ok=False,
            )
        except Exception:
            payload.pop("parse_mode", None)
            payload["text"] = safe_text
            return await self._telegram_api(
                account,
                "sendMessage",
                data=payload,
                allow_non_ok=False,
            )

    async def _send_media_payload(
        self,
        account: _ResolvedAccount,
        *,
        method: str,
        field: str,
        chat_id: str,
        media: str,
        thread_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not media:
            return {}
        local = file_url_to_local_path(media)
        if local:
            path = Path(local)
            if path.is_file():
                if not self._http:
                    timeout = aiohttp.ClientTimeout(total=60)
                    self._http = aiohttp.ClientSession(timeout=timeout)
                form = aiohttp.FormData()
                form.add_field("chat_id", chat_id)
                if thread_id is not None:
                    form.add_field("message_thread_id", str(int(thread_id)))
                form.add_field(
                    field,
                    path.read_bytes(),
                    filename=path.name,
                    content_type="application/octet-stream",
                )
                url = f"https://api.telegram.org/bot{account.bot_token}/{method}"
                async with self._http.post(url, data=form) as resp:
                    return await resp.json(content_type=None)
        payload: Dict[str, Any] = {
            "chat_id": chat_id,
            field: media,
        }
        if thread_id is not None:
            payload["message_thread_id"] = int(thread_id)
        return await self._telegram_api(account, method, data=payload, allow_non_ok=False)

    @staticmethod
    def _build_inline_reply_markup(
        inline_buttons: Optional[List[List[dict]]],
    ) -> Optional[Dict[str, Any]]:
        if not inline_buttons:
            return None
        keyboard: List[List[Dict[str, Any]]] = []
        for row in inline_buttons:
            if not isinstance(row, list):
                continue
            out_row: List[Dict[str, Any]] = []
            for button in row:
                if not isinstance(button, dict):
                    continue
                text = str(button.get("text") or button.get("label") or "").strip()
                if not text:
                    continue
                payload: Dict[str, Any] = {"text": text}
                callback_data = str(button.get("callback_data") or "").strip()
                url = str(button.get("url") or "").strip()
                if callback_data:
                    payload["callback_data"] = callback_data
                elif url:
                    payload["url"] = url
                else:
                    continue
                out_row.append(payload)
            if out_row:
                keyboard.append(out_row)
        if not keyboard:
            return None
        return {"inline_keyboard": keyboard}

    # ---------------------------------------------------------------------
    # Pairing and status methods exposed to API/CLI
    # ---------------------------------------------------------------------

    def list_pending_pairings(self, *, account_id: Optional[str] = None) -> List[dict]:
        return self._pairing.list_pending(account_id=account_id)

    async def approve_pairing(
        self,
        *,
        code: str,
        account_id: Optional[str],
    ) -> Optional[dict]:
        approved = self._pairing.approve(code=code, account_id=account_id)
        if not approved:
            return None
        aid = str(approved.get("account_id") or self.default_account)
        sender_id = str(approved.get("sender_id") or "")
        account = self._resolve_account(aid)
        if sender_id and account.bot_token:
            try:
                await self._send_text(
                    account,
                    chat_id=sender_id,
                    text="Pairing approved. You can now chat with CoPaw.",
                )
            except Exception:
                logger.exception("telegram pairing approval notify failed")
        return approved

    def reject_pairing(self, *, code: str, account_id: Optional[str]) -> Optional[dict]:
        return self._pairing.reject(code=code, account_id=account_id)

    def list_account_status(self) -> List[dict]:
        out: List[dict] = []
        for account_id in self._iter_account_ids():
            account = self._resolve_account(account_id)
            out.append(
                {
                    "account_id": account_id,
                    "enabled": account.enabled,
                    "configured": bool(account.bot_token),
                    "mode": "webhook" if account.webhook_url else "polling",
                    "webhook_url": account.webhook_url,
                    "require_mention": account.require_mention,
                    "dm_policy": account.dm_policy,
                    "group_policy": account.group_policy,
                    "streaming": account.streaming,
                }
            )
        return out

    async def send_action_message(
        self,
        *,
        account_id: str,
        chat_id: str,
        text: str,
        thread_id: Optional[int] = None,
        inline_buttons: Optional[List[List[dict]]] = None,
    ) -> Dict[str, Any]:
        account = self._resolve_account(account_id)
        if not account.actions.get("send_message", True):
            raise ValueError("telegram sendMessage action disabled")
        reply_markup = self._build_inline_reply_markup(inline_buttons)
        return await self._send_text(
            account,
            chat_id=chat_id,
            text=text,
            thread_id=thread_id,
            reply_markup=reply_markup,
        )

    async def edit_action_message(
        self,
        *,
        account_id: str,
        chat_id: str,
        message_id: int,
        text: str,
    ) -> Dict[str, Any]:
        account = self._resolve_account(account_id)
        if not account.actions.get("edit_message", True):
            raise ValueError("telegram editMessage action disabled")
        payload = {
            "chat_id": chat_id,
            "message_id": int(message_id),
            "text": html.escape(text),
            "parse_mode": "HTML",
        }
        try:
            return await self._telegram_api(account, "editMessageText", data=payload)
        except Exception:
            payload.pop("parse_mode", None)
            payload["text"] = text
            return await self._telegram_api(account, "editMessageText", data=payload)

    async def delete_action_message(
        self,
        *,
        account_id: str,
        chat_id: str,
        message_id: int,
    ) -> Dict[str, Any]:
        account = self._resolve_account(account_id)
        if not account.actions.get("delete_message", True):
            raise ValueError("telegram deleteMessage action disabled")
        return await self._telegram_api(
            account,
            "deleteMessage",
            data={"chat_id": chat_id, "message_id": int(message_id)},
        )

    async def react_action_message(
        self,
        *,
        account_id: str,
        chat_id: str,
        message_id: int,
        emoji: str,
    ) -> Dict[str, Any]:
        account = self._resolve_account(account_id)
        if not account.actions.get("reactions", True):
            raise ValueError("telegram reactions action disabled")
        payload = {
            "chat_id": chat_id,
            "message_id": int(message_id),
            "reaction": json.dumps([{"type": "emoji", "emoji": emoji}]),
            "is_big": False,
        }
        return await self._telegram_api(account, "setMessageReaction", data=payload)

    async def create_forum_topic_action(
        self,
        *,
        account_id: str,
        chat_id: str,
        name: str,
    ) -> Dict[str, Any]:
        account = self._resolve_account(account_id)
        if not account.actions.get("create_forum_topic", True):
            raise ValueError("telegram createForumTopic action disabled")
        return await self._telegram_api(
            account,
            "createForumTopic",
            data={"chat_id": chat_id, "name": name},
        )
