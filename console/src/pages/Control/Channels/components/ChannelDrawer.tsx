import { useEffect, useMemo, useState } from "react";
import {
  Drawer,
  Form,
  Input,
  InputNumber,
  Switch,
  Button,
  Select,
  message,
} from "@agentscope-ai/design";
import { LinkOutlined } from "@ant-design/icons";
import { useTranslation } from "react-i18next";
import type { FormInstance } from "antd";
import api from "../../../../api";
import type {
  SingleChannelConfig,
  TelegramConfig,
  TelegramPairingItem,
} from "../../../../api/types";
import type { ChannelKey } from "./constants";
import styles from "../index.module.less";

interface ChannelDrawerProps {
  open: boolean;
  activeKey: ChannelKey | null;
  activeLabel: string;
  form: FormInstance<SingleChannelConfig>;
  saving: boolean;
  initialValues: SingleChannelConfig | undefined;
  onClose: () => void;
  onSubmit: (values: SingleChannelConfig) => void;
}

const dingtalkDocUrl = "https://copaw.agentscope.io/docs/channels";

export function ChannelDrawer({
  open,
  activeKey,
  activeLabel,
  form,
  saving,
  initialValues,
  onClose,
  onSubmit,
}: ChannelDrawerProps) {
  const { t } = useTranslation();
  const [advancedJson, setAdvancedJson] = useState<string>("{}");
  const [pairings, setPairings] = useState<TelegramPairingItem[]>([]);
  const [pairingLoading, setPairingLoading] = useState(false);

  const defaultAccountId = useMemo(() => {
    if (activeKey !== "telegram") {
      return undefined;
    }
    const cfg = (initialValues || {}) as TelegramConfig;
    return (
      (form.getFieldValue("default_account") as string | undefined) ||
      cfg.default_account ||
      "default"
    );
  }, [activeKey, form, initialValues]);

  const refreshPairings = async (accountId?: string) => {
    if (activeKey !== "telegram") {
      return;
    }
    setPairingLoading(true);
    try {
      const resp = await api.listTelegramPairingPending(accountId);
      setPairings(resp.items || []);
    } catch (error) {
      console.error("❌ Failed to load telegram pairings:", error);
      message.error(t("channels.telegramPairingLoadFailed"));
    } finally {
      setPairingLoading(false);
    }
  };

  const approvePairing = async (code: string, accountId?: string) => {
    setPairingLoading(true);
    try {
      await api.approveTelegramPairing({ code, account_id: accountId });
      await refreshPairings(accountId);
      message.success(t("channels.telegramPairingApproved"));
    } catch (error) {
      console.error("❌ Failed to approve telegram pairing:", error);
      message.error(t("channels.telegramPairingApproveFailed"));
      setPairingLoading(false);
    }
  };

  const rejectPairing = async (code: string, accountId?: string) => {
    setPairingLoading(true);
    try {
      await api.rejectTelegramPairing({ code, account_id: accountId });
      await refreshPairings(accountId);
      message.success(t("channels.telegramPairingRejected"));
    } catch (error) {
      console.error("❌ Failed to reject telegram pairing:", error);
      message.error(t("channels.telegramPairingRejectFailed"));
      setPairingLoading(false);
    }
  };

  useEffect(() => {
    if (!open || activeKey !== "telegram") {
      return;
    }
    const cfg = (initialValues || {}) as TelegramConfig;
    const advanced = {
      accounts: cfg.accounts || {},
      groups: cfg.groups || {},
      retry: cfg.retry || {
        attempts: 3,
        min_delay_ms: 500,
        max_delay_ms: 10000,
        jitter: true,
      },
      custom_commands: cfg.custom_commands || [],
      actions: cfg.actions || {
        reactions: true,
        send_message: true,
        delete_message: true,
        edit_message: true,
        sticker: false,
        create_forum_topic: true,
      },
      mention_patterns: cfg.mention_patterns || [],
    };
    setAdvancedJson(JSON.stringify(advanced, null, 2));
    refreshPairings(cfg.default_account || "default");
  }, [activeKey, initialValues, open]);

  const renderExtraFields = (key: ChannelKey) => {
    switch (key) {
      case "imessage":
        return (
          <>
            <Form.Item
              name="db_path"
              label="DB Path"
              rules={[{ required: true, message: "Please input DB path" }]}
            >
              <Input placeholder="~/Library/Messages/chat.db" />
            </Form.Item>
            <Form.Item
              name="poll_sec"
              label="Poll Interval (sec)"
              rules={[
                { required: true, message: "Please input poll interval" },
              ]}
            >
              <InputNumber min={0.1} step={0.1} style={{ width: "100%" }} />
            </Form.Item>
          </>
        );
      case "discord":
        return (
          <>
            <Form.Item name="bot_token" label="Bot Token">
              <Input.Password placeholder="Discord bot token" />
            </Form.Item>
            <Form.Item name="http_proxy" label="HTTP Proxy">
              <Input placeholder="http://127.0.0.1:18118" />
            </Form.Item>
            <Form.Item name="http_proxy_auth" label="HTTP Proxy Auth">
              <Input placeholder="user:password" />
            </Form.Item>
          </>
        );
      case "dingtalk":
        return (
          <>
            <Form.Item name="client_id" label="Client ID">
              <Input />
            </Form.Item>
            <Form.Item name="client_secret" label="Client Secret">
              <Input.Password />
            </Form.Item>
          </>
        );
      case "feishu":
        return (
          <>
            <Form.Item
              name="app_id"
              label="App ID"
              rules={[{ required: true }]}
            >
              <Input placeholder="cli_xxx" />
            </Form.Item>
            <Form.Item
              name="app_secret"
              label="App Secret"
              rules={[{ required: true }]}
            >
              <Input.Password placeholder="App Secret" />
            </Form.Item>
            <Form.Item name="encrypt_key" label="Encrypt Key">
              <Input placeholder="Optional, for event encryption" />
            </Form.Item>
            <Form.Item name="verification_token" label="Verification Token">
              <Input placeholder="Optional" />
            </Form.Item>
            <Form.Item name="media_dir" label="Media Dir">
              <Input placeholder="~/.copaw/media" />
            </Form.Item>
          </>
        );
      case "qq":
        return (
          <>
            <Form.Item name="app_id" label="App ID">
              <Input />
            </Form.Item>
            <Form.Item name="client_secret" label="Client Secret">
              <Input.Password />
            </Form.Item>
          </>
        );
      case "telegram":
        return (
          <>
            <Form.Item name="bot_token" label="Bot Token (default account)">
              <Input.Password placeholder="123456:ABCDEF..." />
            </Form.Item>
            <Form.Item name="token_file" label="Token File">
              <Input placeholder="/path/to/token.txt" />
            </Form.Item>
            <Form.Item
              name="default_account"
              label="Default Account ID"
              rules={[{ required: true }]}
            >
              <Input placeholder="default" />
            </Form.Item>
            <Form.Item name="dm_policy" label="DM Policy" rules={[{ required: true }]}>
              <Select
                options={[
                  { value: "pairing", label: "pairing" },
                  { value: "allowlist", label: "allowlist" },
                  { value: "open", label: "open" },
                  { value: "disabled", label: "disabled" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="group_policy"
              label="Group Policy"
              rules={[{ required: true }]}
            >
              <Select
                options={[
                  { value: "allowlist", label: "allowlist" },
                  { value: "open", label: "open" },
                  { value: "disabled", label: "disabled" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="streaming"
              label="Streaming Mode"
              rules={[{ required: true }]}
            >
              <Select
                options={[
                  { value: "off", label: "off" },
                  { value: "partial", label: "partial" },
                  { value: "block", label: "block" },
                  { value: "progress", label: "progress" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="reply_to_mode"
              label="Reply To Mode"
              rules={[{ required: true }]}
            >
              <Select
                options={[
                  { value: "off", label: "off" },
                  { value: "first", label: "first" },
                  { value: "all", label: "all" },
                ]}
              />
            </Form.Item>
            <Form.Item
              name="require_mention"
              label="Require mention in groups"
              valuePropName="checked"
            >
              <Switch />
            </Form.Item>
            <Form.Item name="link_preview" label="Link preview" valuePropName="checked">
              <Switch />
            </Form.Item>
            <Form.Item name="text_chunk_limit" label="Text Chunk Limit">
              <InputNumber min={256} max={4096} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="media_max_mb" label="Media Max (MB)">
              <InputNumber min={1} max={50} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item name="webhook_url" label="Webhook URL">
              <Input placeholder="https://your.domain/api/telegram/webhook/default" />
            </Form.Item>
            <Form.Item name="webhook_secret" label="Webhook Secret">
              <Input.Password />
            </Form.Item>
            <Form.Item name="webhook_path" label="Webhook Path">
              <Input placeholder="/telegram-webhook" />
            </Form.Item>
            <Form.Item name="webhook_host" label="Webhook Host">
              <Input placeholder="127.0.0.1" />
            </Form.Item>
            <Form.Item name="webhook_port" label="Webhook Port">
              <InputNumber min={1} max={65535} style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item label="Advanced JSON (accounts/groups/actions/retry/commands)">
              <Input.TextArea
                rows={10}
                value={advancedJson}
                onChange={(e) => setAdvancedJson(e.target.value)}
                placeholder='{"accounts": {"default": {"bot_token": "..."}}}'
              />
            </Form.Item>
            <div className={styles.telegramPairingHeader}>
              <span>{t("channels.telegramPairingQueue")}</span>
              <Button
                size="small"
                onClick={() => refreshPairings(defaultAccountId)}
                loading={pairingLoading}
              >
                {t("channels.telegramPairingRefresh")}
              </Button>
            </div>
            <div className={styles.telegramPairingList}>
              {pairings.length === 0 ? (
                <div className={styles.telegramPairingEmpty}>
                  {t("channels.telegramPairingEmpty")}
                </div>
              ) : (
                pairings.map((item) => (
                  <div key={`${item.account_id}:${item.code}`} className={styles.telegramPairingRow}>
                    <div>
                      <div className={styles.telegramPairingCode}>{item.code}</div>
                      <div className={styles.telegramPairingMeta}>
                        account={item.account_id} sender={item.sender_id}
                      </div>
                    </div>
                    <div className={styles.telegramPairingActions}>
                      <Button
                        size="small"
                        type="primary"
                        loading={pairingLoading}
                        onClick={() => approvePairing(item.code, item.account_id)}
                      >
                        {t("channels.telegramApprove")}
                      </Button>
                      <Button
                        size="small"
                        danger
                        loading={pairingLoading}
                        onClick={() => rejectPairing(item.code, item.account_id)}
                      >
                        {t("channels.telegramReject")}
                      </Button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </>
        );
      default:
        return null;
    }
  };

  const handleFinish = (values: SingleChannelConfig) => {
    if (activeKey === "telegram") {
      try {
        const advanced = JSON.parse(advancedJson || "{}");
        onSubmit({ ...(advanced || {}), ...(values as any) });
      } catch (error) {
        console.error("❌ Invalid Telegram advanced JSON:", error);
        message.error(t("channels.telegramAdvancedJsonInvalid"));
      }
      return;
    }
    onSubmit(values);
  };

  return (
    <Drawer
      width={420}
      placement="right"
      title={
        <div className={styles.drawerTitle}>
          <span>
            {activeLabel
              ? `${activeLabel} ${t("channels.settings")}`
              : t("channels.channelSettings")}
          </span>
          {activeKey === "dingtalk" && (
            <Button
              type="text"
              size="small"
              icon={<LinkOutlined />}
              onClick={() => window.open(dingtalkDocUrl, "_blank")}
              className={styles.dingtalkDocBtn}
            >
              DingTalk Doc
            </Button>
          )}
        </div>
      }
      open={open}
      onClose={onClose}
      destroyOnClose
    >
      {activeKey && (
        <Form
          form={form}
          layout="vertical"
          initialValues={initialValues}
          onFinish={handleFinish}
        >
          <Form.Item name="enabled" label="Enabled" valuePropName="checked">
            <Switch />
          </Form.Item>

          <Form.Item name="bot_prefix" label="Bot Prefix">
            <Input placeholder="@bot" />
          </Form.Item>

          {renderExtraFields(activeKey)}

          <Form.Item>
            <div className={styles.formActions}>
              <Button onClick={onClose}>{t("common.cancel")}</Button>
              <Button type="primary" htmlType="submit" loading={saving}>
                {t("common.save")}
              </Button>
            </div>
          </Form.Item>
        </Form>
      )}
    </Drawer>
  );
}
