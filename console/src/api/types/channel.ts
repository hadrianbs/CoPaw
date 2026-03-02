export interface BaseChannelConfig {
  enabled: boolean;
  bot_prefix: string;
}

export interface IMessageChannelConfig extends BaseChannelConfig {
  db_path: string;
  poll_sec: number;
}

export interface DiscordConfig extends BaseChannelConfig {
  bot_token: string;
  http_proxy: string;
  http_proxy_auth: string;
}

export interface DingTalkConfig extends BaseChannelConfig {
  client_id: string;
  client_secret: string;
}

export interface FeishuConfig extends BaseChannelConfig {
  app_id: string;
  app_secret: string;
  encrypt_key: string;
  verification_token: string;
  media_dir: string;
}

export interface QQConfig extends BaseChannelConfig {
  app_id: string;
  client_secret: string;
}

export type ConsoleConfig = BaseChannelConfig;

export type TelegramDMPolicy = "pairing" | "allowlist" | "open" | "disabled";
export type TelegramGroupPolicy = "allowlist" | "open" | "disabled";
export type TelegramReplyToMode = "off" | "first" | "all";
export type TelegramStreamingMode = "off" | "partial" | "block" | "progress";
export type TelegramChunkMode = "length" | "newline";
export type TelegramReactionNotifications = "off" | "own" | "all";
export type TelegramReactionLevel = "off" | "ack" | "minimal" | "extensive";

export interface TelegramRetryConfig {
  attempts: number;
  min_delay_ms: number;
  max_delay_ms: number;
  jitter: boolean;
}

export interface TelegramActionConfig {
  reactions: boolean;
  send_message: boolean;
  delete_message: boolean;
  edit_message: boolean;
  sticker: boolean;
  create_forum_topic: boolean;
}

export interface TelegramCustomCommand {
  command: string;
  description: string;
}

export interface TelegramTopicConfig {
  require_mention?: boolean;
  mention_patterns?: string[];
  group_policy?: TelegramGroupPolicy;
  skills?: string[];
  enabled?: boolean;
  allow_from?: Array<string | number>;
  system_prompt?: string;
}

export interface TelegramGroupConfig {
  require_mention?: boolean;
  mention_patterns?: string[];
  group_policy?: TelegramGroupPolicy;
  skills?: string[];
  enabled?: boolean;
  allow_from?: Array<string | number>;
  system_prompt?: string;
  topics?: Record<string, TelegramTopicConfig>;
}

export interface TelegramAccountConfig {
  enabled: boolean;
  bot_prefix: string;
  bot_token: string;
  token_file: string;
  dm_policy?: TelegramDMPolicy;
  allow_from?: Array<string | number>;
  default_to: string;
  group_allow_from?: Array<string | number>;
  group_policy?: TelegramGroupPolicy;
  require_mention?: boolean;
  mention_patterns?: string[];
  groups?: Record<string, TelegramGroupConfig>;
  reply_to_mode?: TelegramReplyToMode;
  text_chunk_limit?: number;
  chunk_mode?: TelegramChunkMode;
  streaming?: TelegramStreamingMode;
  media_max_mb?: number;
  timeout_seconds?: number;
  retry?: TelegramRetryConfig;
  proxy: string;
  webhook_url: string;
  webhook_secret: string;
  webhook_path: string;
  webhook_host: string;
  webhook_port?: number;
  custom_commands?: TelegramCustomCommand[];
  actions?: TelegramActionConfig;
  reaction_notifications?: TelegramReactionNotifications;
  reaction_level?: TelegramReactionLevel;
  link_preview?: boolean;
  config_writes?: boolean;
  history_limit?: number;
  dm_history_limit?: number;
}

export interface TelegramConfig extends BaseChannelConfig {
  bot_token: string;
  token_file: string;
  default_account: string;
  accounts: Record<string, TelegramAccountConfig>;
  dm_policy: TelegramDMPolicy;
  allow_from: Array<string | number>;
  default_to: string;
  group_allow_from: Array<string | number>;
  group_policy: TelegramGroupPolicy;
  require_mention: boolean;
  mention_patterns: string[];
  groups: Record<string, TelegramGroupConfig>;
  reply_to_mode: TelegramReplyToMode;
  text_chunk_limit: number;
  chunk_mode: TelegramChunkMode;
  streaming: TelegramStreamingMode;
  media_max_mb: number;
  timeout_seconds: number;
  retry: TelegramRetryConfig;
  proxy: string;
  webhook_url: string;
  webhook_secret: string;
  webhook_path: string;
  webhook_host: string;
  webhook_port: number;
  custom_commands: TelegramCustomCommand[];
  actions: TelegramActionConfig;
  reaction_notifications: TelegramReactionNotifications;
  reaction_level: TelegramReactionLevel;
  link_preview: boolean;
  config_writes: boolean;
  history_limit: number;
  dm_history_limit: number;
}

export interface TelegramPairingItem {
  code: string;
  account_id: string;
  sender_id: string;
  username: string;
  created_at: string;
  expires_at: string;
}

export interface TelegramAccountStatus {
  account_id: string;
  enabled: boolean;
  configured: boolean;
  mode: "polling" | "webhook";
  webhook_url: string;
  require_mention: boolean;
  dm_policy: TelegramDMPolicy;
  group_policy: TelegramGroupPolicy;
  streaming: TelegramStreamingMode;
}

export interface ChannelConfig {
  imessage: IMessageChannelConfig;
  discord: DiscordConfig;
  dingtalk: DingTalkConfig;
  feishu: FeishuConfig;
  qq: QQConfig;
  console: ConsoleConfig;
  telegram: TelegramConfig;
}

export type SingleChannelConfig =
  | IMessageChannelConfig
  | DiscordConfig
  | DingTalkConfig
  | FeishuConfig
  | QQConfig
  | ConsoleConfig
  | TelegramConfig;
