import { request } from "../request";
import type { TelegramAccountStatus, TelegramPairingItem } from "../types";

export const telegramApi = {
  listTelegramPairingPending: (accountId?: string) => {
    const query = accountId
      ? `?account_id=${encodeURIComponent(accountId)}`
      : "";
    return request<{ items: TelegramPairingItem[]; account_id?: string }>(
      `/telegram/pairing/pending${query}`,
    );
  },

  approveTelegramPairing: (payload: { code: string; account_id?: string }) =>
    request<{ ok: boolean; item: TelegramPairingItem }>(
      "/telegram/pairing/approve",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),

  rejectTelegramPairing: (payload: { code: string; account_id?: string }) =>
    request<{ ok: boolean; item: TelegramPairingItem }>(
      "/telegram/pairing/reject",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    ),

  listTelegramAccountStatus: () =>
    request<{ items: TelegramAccountStatus[] }>("/telegram/accounts/status"),
};
