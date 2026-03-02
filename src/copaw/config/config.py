# -*- coding: utf-8 -*-
import os
from typing import Optional, Union, Dict, List, Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator

from ..constant import (
    HEARTBEAT_DEFAULT_EVERY,
    HEARTBEAT_DEFAULT_TARGET,
)


class BaseChannelConfig(BaseModel):
    """Base for channel config (read from config.json, no env)."""

    enabled: bool = False
    bot_prefix: str = ""


class IMessageChannelConfig(BaseChannelConfig):
    db_path: str = "~/Library/Messages/chat.db"
    poll_sec: float = 1.0


class DiscordConfig(BaseChannelConfig):
    bot_token: str = ""
    http_proxy: str = ""
    http_proxy_auth: str = ""


class DingTalkConfig(BaseChannelConfig):
    """DingTalk: client_id, client_secret; media_dir for received media."""

    client_id: str = ""
    client_secret: str = ""
    media_dir: str = "~/.copaw/media"


class FeishuConfig(BaseChannelConfig):
    """Feishu/Lark channel: app_id, app_secret; optional encrypt_key,
    verification_token for event handler. media_dir for received media.
    """

    app_id: str = ""
    app_secret: str = ""
    encrypt_key: str = ""
    verification_token: str = ""
    media_dir: str = "~/.copaw/media"


class QQConfig(BaseChannelConfig):
    app_id: str = ""
    client_secret: str = ""


class ConsoleConfig(BaseChannelConfig):
    """Console channel: prints agent responses to stdout."""

    enabled: bool = True


TelegramDMPolicy = Literal["pairing", "allowlist", "open", "disabled"]
TelegramGroupPolicy = Literal["allowlist", "open", "disabled"]
TelegramReplyToMode = Literal["off", "first", "all"]
TelegramStreamingMode = Literal["off", "partial", "block", "progress"]
TelegramChunkMode = Literal["length", "newline"]
TelegramReactionNotifications = Literal["off", "own", "all"]
TelegramReactionLevel = Literal["off", "ack", "minimal", "extensive"]


class TelegramRetryConfig(BaseModel):
    attempts: int = 3
    min_delay_ms: int = 500
    max_delay_ms: int = 10_000
    jitter: bool = True


class TelegramActionConfig(BaseModel):
    reactions: bool = True
    send_message: bool = True
    delete_message: bool = True
    edit_message: bool = True
    sticker: bool = False
    create_forum_topic: bool = True


class TelegramCustomCommand(BaseModel):
    command: str
    description: str


class TelegramTopicConfig(BaseModel):
    require_mention: Optional[bool] = None
    mention_patterns: Optional[List[str]] = None
    group_policy: Optional[TelegramGroupPolicy] = None
    skills: Optional[List[str]] = None
    enabled: Optional[bool] = None
    allow_from: Optional[List[Union[str, int]]] = None
    system_prompt: Optional[str] = None


class TelegramGroupConfig(BaseModel):
    require_mention: Optional[bool] = None
    mention_patterns: Optional[List[str]] = None
    group_policy: Optional[TelegramGroupPolicy] = None
    skills: Optional[List[str]] = None
    enabled: Optional[bool] = None
    allow_from: Optional[List[Union[str, int]]] = None
    system_prompt: Optional[str] = None
    topics: Optional[Dict[str, TelegramTopicConfig]] = None


class TelegramAccountConfig(BaseModel):
    enabled: bool = True
    bot_prefix: str = ""
    bot_token: str = ""
    token_file: str = ""
    dm_policy: Optional[TelegramDMPolicy] = None
    allow_from: Optional[List[Union[str, int]]] = None
    default_to: str = ""
    group_allow_from: Optional[List[Union[str, int]]] = None
    group_policy: Optional[TelegramGroupPolicy] = None
    require_mention: Optional[bool] = None
    mention_patterns: Optional[List[str]] = None
    groups: Optional[Dict[str, TelegramGroupConfig]] = None
    reply_to_mode: Optional[TelegramReplyToMode] = None
    text_chunk_limit: Optional[int] = None
    chunk_mode: Optional[TelegramChunkMode] = None
    streaming: Optional[TelegramStreamingMode] = None
    media_max_mb: Optional[int] = None
    timeout_seconds: Optional[int] = None
    retry: Optional[TelegramRetryConfig] = None
    proxy: str = ""
    webhook_url: str = ""
    webhook_secret: str = ""
    webhook_path: str = ""
    webhook_host: str = ""
    webhook_port: Optional[int] = None
    custom_commands: Optional[List[TelegramCustomCommand]] = None
    actions: Optional[TelegramActionConfig] = None
    reaction_notifications: Optional[TelegramReactionNotifications] = None
    reaction_level: Optional[TelegramReactionLevel] = None
    link_preview: Optional[bool] = None
    config_writes: Optional[bool] = None
    history_limit: Optional[int] = None
    dm_history_limit: Optional[int] = None


class TelegramConfig(BaseChannelConfig):
    bot_token: str = ""
    token_file: str = ""
    default_account: str = "default"
    accounts: Dict[str, TelegramAccountConfig] = Field(default_factory=dict)
    dm_policy: TelegramDMPolicy = "pairing"
    allow_from: List[Union[str, int]] = Field(default_factory=list)
    default_to: str = ""
    group_allow_from: List[Union[str, int]] = Field(default_factory=list)
    group_policy: TelegramGroupPolicy = "allowlist"
    require_mention: bool = True
    mention_patterns: List[str] = Field(default_factory=list)
    groups: Dict[str, TelegramGroupConfig] = Field(default_factory=dict)
    reply_to_mode: TelegramReplyToMode = "off"
    text_chunk_limit: int = 4000
    chunk_mode: TelegramChunkMode = "length"
    streaming: TelegramStreamingMode = "off"
    media_max_mb: int = 5
    timeout_seconds: int = 20
    retry: TelegramRetryConfig = Field(default_factory=TelegramRetryConfig)
    proxy: str = ""
    webhook_url: str = ""
    webhook_secret: str = ""
    webhook_path: str = "/telegram-webhook"
    webhook_host: str = "127.0.0.1"
    webhook_port: int = 8787
    custom_commands: List[TelegramCustomCommand] = Field(default_factory=list)
    actions: TelegramActionConfig = Field(default_factory=TelegramActionConfig)
    reaction_notifications: TelegramReactionNotifications = "off"
    reaction_level: TelegramReactionLevel = "ack"
    link_preview: bool = True
    config_writes: bool = True
    history_limit: int = 50
    dm_history_limit: int = 50

    @model_validator(mode="after")
    def _validate_security_defaults(self):
        def _norm(items: Optional[List[Union[str, int]]]) -> set[str]:
            out: set[str] = set()
            for item in items or []:
                out.add(str(item).strip())
            return out

        def _require_open_wildcard(
            *,
            owner: str,
            policy: str,
            allow_from: Optional[List[Union[str, int]]],
        ) -> None:
            if (policy or "").strip().lower() == "open":
                allow = _norm(allow_from)
                if "*" not in allow:
                    raise ValueError(
                        f"{owner} dm_policy=open requires allow_from to contain '*'"
                    )

        def _require_webhook_secret(
            *,
            owner: str,
            webhook_url: str,
            webhook_secret: str,
        ) -> None:
            if webhook_url.strip() and not webhook_secret.strip():
                raise ValueError(
                    f"{owner} webhook_url is set but webhook_secret is empty"
                )

        _require_open_wildcard(
            owner="channels.telegram",
            policy=self.dm_policy,
            allow_from=self.allow_from,
        )
        _require_webhook_secret(
            owner="channels.telegram",
            webhook_url=self.webhook_url,
            webhook_secret=self.webhook_secret,
        )

        token_to_owner: Dict[str, str] = {}

        def _register_token(owner: str, token: str) -> None:
            norm = token.strip()
            if not norm:
                return
            prev = token_to_owner.get(norm)
            if prev and prev != owner:
                raise ValueError(
                    f"duplicate Telegram bot token between {prev} and {owner}"
                )
            token_to_owner[norm] = owner

        default_owner = f"channels.telegram.accounts.{self.default_account}"
        _register_token(default_owner, self.bot_token)

        for account_id, account_cfg in self.accounts.items():
            owner = f"channels.telegram.accounts.{account_id}"

            _require_open_wildcard(
                owner=owner,
                policy=account_cfg.dm_policy or self.dm_policy,
                allow_from=(
                    account_cfg.allow_from
                    if account_cfg.allow_from is not None
                    else self.allow_from
                ),
            )
            _require_webhook_secret(
                owner=owner,
                webhook_url=account_cfg.webhook_url,
                webhook_secret=account_cfg.webhook_secret,
            )

            _register_token(owner, account_cfg.bot_token)

        return self


class ChannelConfig(BaseModel):
    """Built-in channel configs; extra keys allowed for plugin channels."""

    model_config = ConfigDict(extra="allow")

    imessage: IMessageChannelConfig = IMessageChannelConfig()
    discord: DiscordConfig = DiscordConfig()
    dingtalk: DingTalkConfig = DingTalkConfig()
    feishu: FeishuConfig = FeishuConfig()
    qq: QQConfig = QQConfig()
    console: ConsoleConfig = ConsoleConfig()
    telegram: TelegramConfig = TelegramConfig()


class LastApiConfig(BaseModel):
    host: Optional[str] = None
    port: Optional[int] = None


class ActiveHoursConfig(BaseModel):
    """Optional active window for heartbeat (e.g. 08:00–22:00)."""

    start: str = "08:00"
    end: str = "22:00"


class HeartbeatConfig(BaseModel):
    """Heartbeat: run agent with HEARTBEAT.md as query at interval."""

    model_config = {"populate_by_name": True}

    every: str = Field(default=HEARTBEAT_DEFAULT_EVERY)
    target: str = Field(default=HEARTBEAT_DEFAULT_TARGET)
    active_hours: Optional[ActiveHoursConfig] = Field(
        default=None,
        alias="activeHours",
    )


class AgentsDefaultsConfig(BaseModel):
    heartbeat: Optional[HeartbeatConfig] = None


class AgentsRunningConfig(BaseModel):
    """Agent runtime behavior configuration."""

    max_iters: int = Field(
        default=50,
        ge=1,
        description=(
            "Maximum number of reasoning-acting iterations for ReAct agent"
        ),
    )
    max_input_length: int = Field(
        default=128 * 1024,  # 128K = 131072 tokens
        ge=1000,
        description=(
            "Maximum input length (tokens) for the model context window"
        ),
    )


class AgentsConfig(BaseModel):
    defaults: AgentsDefaultsConfig = Field(
        default_factory=AgentsDefaultsConfig,
    )
    running: AgentsRunningConfig = Field(
        default_factory=AgentsRunningConfig,
    )
    language: str = Field(
        default="zh",
        description="Language for agent MD files (en/zh)",
    )
    installed_md_files_language: Optional[str] = Field(
        default=None,
        description="Language of currently installed md files",
    )


class LastDispatchConfig(BaseModel):
    """Last channel/user/session that received a user-originated reply."""

    channel: str = ""
    user_id: str = ""
    session_id: str = ""


class MCPClientConfig(BaseModel):
    """Configuration for a single MCP client."""

    model_config = ConfigDict(populate_by_name=True)

    name: str
    description: str = ""
    enabled: bool = True
    transport: Literal["stdio", "streamable_http", "sse"] = "stdio"
    url: str = ""
    headers: Dict[str, str] = Field(default_factory=dict)
    command: str = ""
    args: List[str] = Field(default_factory=list)
    env: Dict[str, str] = Field(default_factory=dict)
    cwd: str = ""

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_fields(cls, data):
        """Normalize common MCP field aliases from third-party examples."""
        if not isinstance(data, dict):
            return data

        payload = dict(data)

        if "isActive" in payload and "enabled" not in payload:
            payload["enabled"] = payload["isActive"]

        if "baseUrl" in payload and "url" not in payload:
            payload["url"] = payload["baseUrl"]

        if "type" in payload and "transport" not in payload:
            payload["transport"] = payload["type"]

        if (
            "transport" not in payload
            and (payload.get("url") or payload.get("baseUrl"))
            and not payload.get("command")
        ):
            payload["transport"] = "streamable_http"

        raw_transport = payload.get("transport")
        if isinstance(raw_transport, str):
            normalized = raw_transport.strip().lower()
            transport_alias_map = {
                "streamablehttp": "streamable_http",
                "http": "streamable_http",
                "stdio": "stdio",
                "sse": "sse",
            }
            payload["transport"] = transport_alias_map.get(
                normalized,
                normalized,
            )

        return payload

    @model_validator(mode="after")
    def _validate_transport_config(self):
        """Validate required fields for each MCP transport type."""
        if self.transport == "stdio":
            if not self.command.strip():
                raise ValueError("stdio MCP client requires non-empty command")
            return self

        if not self.url.strip():
            raise ValueError(
                f"{self.transport} MCP client requires non-empty url",
            )
        return self


class MCPConfig(BaseModel):
    """MCP clients configuration.

    Uses a dict to allow dynamic client definitions.
    Default tavily_search client is created and auto-enabled if API key exists.
    """

    clients: Dict[str, MCPClientConfig] = Field(
        default_factory=lambda: {
            "tavily_search": MCPClientConfig(
                name="tavily_mcp",
                # Auto-enable if TAVILY_API_KEY exists in environment
                enabled=bool(os.getenv("TAVILY_API_KEY")),
                command="npx",
                args=["-y", "tavily-mcp@latest"],
                env={"TAVILY_API_KEY": os.getenv("TAVILY_API_KEY", "")},
            ),
        },
    )


class Config(BaseModel):
    """Root config (config.json)."""

    channels: ChannelConfig = ChannelConfig()
    mcp: MCPConfig = MCPConfig()
    last_api: LastApiConfig = LastApiConfig()
    agents: AgentsConfig = Field(default_factory=AgentsConfig)
    last_dispatch: Optional[LastDispatchConfig] = None
    # When False, channel output hides tool call/result details (show "...").
    show_tool_details: bool = True


ChannelConfigUnion = Union[
    IMessageChannelConfig,
    DiscordConfig,
    DingTalkConfig,
    FeishuConfig,
    QQConfig,
    ConsoleConfig,
    TelegramConfig,
]
