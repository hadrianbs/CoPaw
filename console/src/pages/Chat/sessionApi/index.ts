import {
  IAgentScopeRuntimeWebUISession,
  IAgentScopeRuntimeWebUISessionAPI,
  IAgentScopeRuntimeWebUIMessage,
} from "@agentscope-ai/chat";
import api, { type ChatSpec, type Message } from "../../../api";

interface CustomWindow extends Window {
  currentSessionId?: string;
  currentUserId?: string;
  currentChannel?: string;
}

declare const window: CustomWindow;

// ---------------------------------------------------------------------------
// Local helper types
// ---------------------------------------------------------------------------

/** A single item inside a message's content array. */
interface ContentItem {
  type: string;
  text?: string;
  [key: string]: unknown;
}

/** A backend message after role-normalisation (output of toOutputMessage). */
interface OutputMessage extends Omit<Message, "role"> {
  role: string;
  metadata: null;
  sequence_number?: number;
}

/**
 * Extended session carrying extra fields that the library type does not define
 * but our backend / window globals require.
 */
interface ExtendedSession extends IAgentScopeRuntimeWebUISession {
  sessionId: string;
  userId: string;
  channel: string;
  meta: Record<string, unknown>;
}

// ---------------------------------------------------------------------------
// Message conversion: backend flat messages → card-based UI format
// ---------------------------------------------------------------------------

function generateId(): string {
  return `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
}

/**
 * Extract plain text from a message's content array.
 */
function extractTextFromContent(content: unknown): string {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return String(content || "");
  return (content as ContentItem[])
    .filter((c) => c.type === "text")
    .map((c) => c.text || "")
    .filter(Boolean)
    .join("\n");
}

/**
 * Convert a backend message to a response output message.
 * - Maps system + plugin_call_output → role "tool"
 * - Strips metadata (not used in card rendering)
 */
function toOutputMessage(msg: Message): OutputMessage {
  let role = msg.role;
  if (msg.type === "plugin_call_output" && role === "system") {
    role = "tool";
  }
  return {
    ...msg,
    role,
    metadata: null,
  };
}

/**
 * Build a user card (AgentScopeRuntimeRequestCard) from a user message.
 */
function buildUserCard(msg: Message): IAgentScopeRuntimeWebUIMessage {
  const text = extractTextFromContent(msg.content);
  return {
    id: (msg.id as string) || generateId(),
    role: "user",
    cards: [
      {
        code: "AgentScopeRuntimeRequestCard",
        data: {
          input: [
            {
              role: "user",
              type: "message",
              content: [{ type: "text", text, status: "created" }],
            },
          ],
        },
      },
    ],
  };
}

/**
 * Build an assistant response card (AgentScopeRuntimeResponseCard)
 * wrapping a group of consecutive non-user output messages.
 */
function buildResponseCard(
  outputMessages: OutputMessage[],
): IAgentScopeRuntimeWebUIMessage {
  const now = Math.floor(Date.now() / 1000);
  const maxSeq = outputMessages.reduce(
    (max: number, m: OutputMessage) => Math.max(max, m.sequence_number || 0),
    0,
  );
  return {
    id: generateId(),
    role: "assistant",
    cards: [
      {
        code: "AgentScopeRuntimeResponseCard",
        data: {
          id: `response_${generateId()}`,
          output: outputMessages,
          object: "response",
          status: "completed",
          created_at: now,
          sequence_number: maxSeq + 1,
          error: null,
          completed_at: now,
          usage: null,
        },
      },
    ],
    msgStatus: "finished",
  };
}

/**
 * Convert flat backend messages into the card-based format expected by
 * the @agentscope-ai/chat component.
 *
 * - User messages → AgentScopeRuntimeRequestCard
 * - Consecutive non-user messages (assistant / system / tool) → grouped
 *   into a single AgentScopeRuntimeResponseCard with all messages in
 *   the `output` array, supporting plugin_call & plugin_call_output.
 */
function convertMessages(
  messages: Message[],
): IAgentScopeRuntimeWebUIMessage[] {
  const result: IAgentScopeRuntimeWebUIMessage[] = [];
  let i = 0;

  while (i < messages.length) {
    const msg = messages[i];

    if (msg.role === "user") {
      result.push(buildUserCard(msg));
      i++;
    } else {
      // Group consecutive non-user messages into one response card
      const outputMsgs: OutputMessage[] = [];
      while (i < messages.length && messages[i].role !== "user") {
        outputMsgs.push(toOutputMessage(messages[i]));
        i++;
      }
      if (outputMsgs.length > 0) {
        result.push(buildResponseCard(outputMsgs));
      }
    }
  }

  return result;
}

function chatSpecToSession(chat: ChatSpec): ExtendedSession {
  return {
    id: chat.id,
    name: (chat as ChatSpec & { name?: string }).name || "New Chat",
    sessionId: chat.session_id,
    userId: chat.user_id,
    channel: chat.channel,
    messages: [],
    meta: chat.meta || {},
  } as ExtendedSession;
}

class SessionApi implements IAgentScopeRuntimeWebUISessionAPI {
  private lsKey: string;
  private sessionList: IAgentScopeRuntimeWebUISession[];
  private fetchPromise: Promise<IAgentScopeRuntimeWebUISession[]> | null = null;
  private lastFetchTime: number = 0;
  private cacheTimeout: number = 5000;

  private sessionCache: Map<
    string,
    { session: IAgentScopeRuntimeWebUISession; timestamp: number }
  > = new Map();
  private sessionFetchPromises: Map<
    string,
    Promise<IAgentScopeRuntimeWebUISession>
  > = new Map();
  private sessionCacheTimeout: number = 5000;

  constructor() {
    this.lsKey = "agent-scope-runtime-webui-sessions";
    this.sessionList = [];
  }

  private readSessionListFromStorage(): IAgentScopeRuntimeWebUISession[] {
    try {
      const raw = JSON.parse(localStorage.getItem(this.lsKey) || "[]");
      if (!Array.isArray(raw)) {
        return [];
      }
      return raw.map((session) => ({
        ...session,
        messages: Array.isArray(session?.messages) ? session.messages : [],
      }));
    } catch {
      return [];
    }
  }

  private persistSessionList(): void {
    // Store only session metadata; runtime messages stay in memory/cache.
    const sessionsForStorage = this.sessionList.map((session) => {
      const metaOnly = { ...session };
      delete (metaOnly as Partial<IAgentScopeRuntimeWebUISession>).messages;
      return metaOnly;
    });
    localStorage.setItem(this.lsKey, JSON.stringify(sessionsForStorage));
  }

  private createEmptySession(sessionId: string): ExtendedSession {
    window.currentSessionId = sessionId;
    window.currentUserId = "default";
    window.currentChannel = "console";

    return {
      id: sessionId,
      name: "New Chat",
      sessionId: sessionId,
      userId: "default",
      channel: "console",
      messages: [],
      meta: {},
    } as ExtendedSession;
  }

  private updateWindowVariables(session: ExtendedSession): void {
    window.currentSessionId = session.sessionId || "";
    window.currentUserId = session.userId || "default";
    window.currentChannel = session.channel || "console";
  }

  private getLocalSession(sessionId: string): IAgentScopeRuntimeWebUISession {
    const localSession = this.sessionList.find((s) => s.id === sessionId);
    if (localSession) {
      this.updateWindowVariables(localSession as ExtendedSession);
      return localSession;
    }
    return this.createEmptySession(sessionId);
  }

  async getSessionList() {
    if (this.fetchPromise) {
      return this.fetchPromise;
    }

    const now = Date.now();
    if (
      this.sessionList.length > 0 &&
      now - this.lastFetchTime < this.cacheTimeout
    ) {
      return [...this.sessionList];
    }

    this.fetchPromise = this.fetchSessionListFromBackend();

    try {
      const result = await this.fetchPromise;
      return result;
    } finally {
      this.fetchPromise = null;
    }
  }

  private async fetchSessionListFromBackend(): Promise<
    IAgentScopeRuntimeWebUISession[]
  > {
    try {
      const chats = await api.listChats();
      const validChats = chats.filter(
        (chat) => chat.id && chat.id !== "undefined" && chat.id !== "null",
      );
      this.sessionList = validChats.map(chatSpecToSession).reverse();
      this.persistSessionList();
      this.lastFetchTime = Date.now();
      return [...this.sessionList];
    } catch {
      this.sessionList = this.readSessionListFromStorage();
      return [...this.sessionList];
    }
  }

  async getSession(sessionId: string) {
    try {
      if (!sessionId || sessionId === "undefined" || sessionId === "null") {
        return this.createEmptySession(`temp-${Date.now()}`);
      }

      const isLocalTimestampId = /^\d+$/.test(sessionId);

      if (isLocalTimestampId) {
        return this.getLocalSession(sessionId);
      }

      const cached = this.sessionCache.get(sessionId);
      const now = Date.now();

      if (cached && now - cached.timestamp < this.sessionCacheTimeout) {
        this.updateWindowVariables(cached.session as ExtendedSession);
        return cached.session;
      }

      const existingPromise = this.sessionFetchPromises.get(sessionId);
      if (existingPromise) {
        return existingPromise;
      }

      const fetchPromise = this.fetchSessionFromBackend(sessionId);
      this.sessionFetchPromises.set(sessionId, fetchPromise);

      try {
        const result = await fetchPromise;
        return result;
      } finally {
        this.sessionFetchPromises.delete(sessionId);
      }
    } catch {
      const fallbackSession = this.sessionList.find(
        (session) => session.id === sessionId,
      );
      if (fallbackSession) {
        return fallbackSession;
      }
      return this.createEmptySession(sessionId);
    }
  }

  private async fetchSessionFromBackend(
    sessionId: string,
  ): Promise<IAgentScopeRuntimeWebUISession> {
    const chatHistory = await api.getChat(sessionId);

    const chatSpec = this.sessionList.find((s) => s.id === sessionId) as
      | ExtendedSession
      | undefined;

    const session = {
      id: sessionId,
      name: chatSpec?.name || sessionId,
      sessionId: chatSpec?.sessionId || sessionId,
      userId: chatSpec?.userId || "default",
      channel: chatSpec?.channel || "console",
      messages: convertMessages(chatHistory.messages || []),
      meta: chatSpec?.meta || {},
    } as ExtendedSession;

    this.updateWindowVariables(session);

    this.sessionCache.set(sessionId, {
      session,
      timestamp: Date.now(),
    });

    return session;
  }

  async updateSession(session: Partial<IAgentScopeRuntimeWebUISession>) {
    const index = this.sessionList.findIndex((item) => item.id === session.id);
    if (index > -1) {
      const mergedSession = {
        ...this.sessionList[index],
        ...session,
      };
      this.sessionList[index] = mergedSession;
      this.persistSessionList();

      if (mergedSession.id) {
        this.sessionCache.set(mergedSession.id, {
          session: mergedSession,
          timestamp: Date.now(),
        });
      }
    }

    return [...this.sessionList];
  }

  async createSession(session: Partial<IAgentScopeRuntimeWebUISession>) {
    session.id = Date.now().toString();

    const extendedSession = {
      ...session,
      messages: Array.isArray(session.messages) ? session.messages : [],
      sessionId: session.id,
      userId: "default",
      channel: "console",
    } as ExtendedSession;

    this.updateWindowVariables(extendedSession);

    this.sessionList.unshift(extendedSession as IAgentScopeRuntimeWebUISession);
    this.persistSessionList();
    this.sessionCache.set(extendedSession.id, {
      session: extendedSession,
      timestamp: Date.now(),
    });
    this.lastFetchTime = Date.now();
    return [...this.sessionList];
  }

  async removeSession(session: Partial<IAgentScopeRuntimeWebUISession>) {
    try {
      if (!session.id) {
        return [...this.sessionList];
      }

      const sessionId = session.id;

      await api.deleteChat(sessionId);

      this.sessionList = this.sessionList.filter(
        (item) => item.id !== sessionId,
      );

      this.persistSessionList();
      this.sessionCache.delete(sessionId);
      this.lastFetchTime = Date.now();
      return [...this.sessionList];
    } catch {
      if (session.id) {
        this.sessionList = this.sessionList.filter(
          (item) => item.id !== session.id,
        );
        this.persistSessionList();
        this.sessionCache.delete(session.id);
        this.lastFetchTime = Date.now();
      }
      return [...this.sessionList];
    }
  }
}

export default new SessionApi();
