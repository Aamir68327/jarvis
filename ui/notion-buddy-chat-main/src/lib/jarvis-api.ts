/**
 * JARVIS Client API & WebSocket Helper Module
 */

export interface ChatResponse {
  response: string;
  conversation_id: string;
  model?: string;
  tools_used?: string[];
  error?: string;
}

export type ChatModel = "qwen" | "ollama";

export interface VoiceStatus {
  wake_word_active: boolean;
  listening: boolean;
  speaking: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

const getApiBaseUrl = (): string => {
  if (typeof window !== "undefined" && window.location.origin && !window.location.origin.includes(":5173") && !window.location.origin.includes(":3000")) {
    return window.location.origin;
  }
  return "http://localhost:8000";
};

const getWsBaseUrl = (): string => {
  const apiBase = getApiBaseUrl();
  return apiBase.replace(/^http/, "ws") + "/ws";
};

export async function sendChatMessage(
  content: string,
  conversationId?: string,
  model: ChatModel = "qwen",
): Promise<ChatResponse> {
  const url = `${getApiBaseUrl()}/api/v1/chat`;
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, conversation_id: conversationId, model }),
    });

    if (!res.ok) {
      throw new Error(`HTTP error ${res.status}`);
    }

    return await res.json();
  } catch (err: any) {
    console.error("Failed to send message to JARVIS:", err);
    return {
      response: "Sorry, I had trouble reaching JARVIS core services.",
      conversation_id: conversationId || "",
      error: err.message || String(err),
    };
  }
}

export async function fetchVoiceModels(): Promise<string[]> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/voice/models`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.downloaded || [];
  } catch {
    return [];
  }
}

export async function fetchVoiceStatus(): Promise<VoiceStatus> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/voice/status`);
    if (!res.ok) throw new Error("Status failed");
    return await res.json();
  } catch {
    return { wake_word_active: false, listening: false, speaking: false };
  }
}

export async function triggerTTS(text: string): Promise<void> {
  try {
    await fetch(`${getApiBaseUrl()}/api/v1/voice/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, mode: "neutral" }),
    });
  } catch (err) {
    console.error("TTS trigger error:", err);
  }
}

export async function fetchConversations(): Promise<ConversationSummary[]> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/chat/conversations?limit=100`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.conversations || [];
  } catch {
    return [];
  }
}

export async function fetchConversationMessages(conversationId: string): Promise<Array<{ id: number; role: "user" | "assistant"; text: string }>> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/chat/conversations/${conversationId}`);
    if (!res.ok) return [];
    const data = await res.json();
    if (data.messages && Array.isArray(data.messages)) {
      return data.messages.map((m: any, idx: number) => ({
        id: m.id ? (typeof m.id === "number" ? m.id : Date.now() + idx) : Date.now() + idx,
        role: m.role === "assistant" ? "assistant" : "user",
        text: m.content || "",
      }));
    }
    return [];
  } catch (err) {
    console.error("Failed to fetch conversation messages:", err);
    return [];
  }
}

export async function deleteConversation(conversationId: string): Promise<boolean> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/chat/conversations/${conversationId}`, {
      method: "DELETE",
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to delete conversation:", err);
    return false;
  }
}

export async function fetchUserPreferences(): Promise<Record<string, any>> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/system/preferences`);
    if (!res.ok) return {};
    return await res.json();
  } catch {
    return {};
  }
}

export async function saveUserPreferences(prefs: Record<string, any>): Promise<void> {
  try {
    await fetch(`${getApiBaseUrl()}/api/v1/system/preferences`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(prefs),
    });
  } catch (err) {
    console.error("Failed to save preferences:", err);
  }
}

export async function clearAllSystemData(): Promise<boolean> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/system/clear-data`, {
      method: "POST",
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to clear system data:", err);
    return false;
  }
}

export interface MemorySearchResult {
  content: string;
  category?: string;
  score?: number;
  conversation_id?: string;
  created_at?: string;
  role?: string;
}

export async function searchMemory(query: string, limit = 20): Promise<MemorySearchResult[]> {
  if (!query.trim()) return [];
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/memory/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, limit }),
    });
    if (!res.ok) return [];
    const data = await res.json();
    return data.results || [];
  } catch (err) {
    console.error("Failed to search memory:", err);
    return [];
  }
}

export interface ProjectItem {
  id: string;
  name: string;
  description?: string | null;
  deadline?: string | null;
  progress: number;
  status: string;
  files?: string[];
  milestones?: Record<string, any>;
  created_at?: string | null;
}

export async function fetchProjects(): Promise<ProjectItem[]> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/projects`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.projects || [];
  } catch (err) {
    console.error("Failed to fetch projects:", err);
    return [];
  }
}

export async function createProject(project: { name: string; description?: string; deadline?: string }): Promise<ProjectItem | null> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/projects`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(project),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.error("Failed to create project:", err);
    return null;
  }
}

export async function updateProject(id: string, updates: Partial<ProjectItem>): Promise<ProjectItem | null> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/projects/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
    if (!res.ok) return null;
    return await res.json();
  } catch (err) {
    console.error("Failed to update project:", err);
    return null;
  }
}

export async function deleteProject(id: string): Promise<boolean> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/projects/${id}`, {
      method: "DELETE",
    });
    return res.ok;
  } catch (err) {
    console.error("Failed to delete project:", err);
    return false;
  }
}

export interface TerminalLogEntry {
  id: string;
  timestamp: string;
  command: string;
  output: string;
  returncode: number;
  type?: string;
}

export async function fetchTerminalLogs(): Promise<TerminalLogEntry[]> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/terminal/logs`);
    if (!res.ok) return [];
    const data = await res.json();
    return data.logs || [];
  } catch {
    return [];
  }
}

export async function executeTerminalCommand(command: string): Promise<{ command: string; output: string }> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/terminal/execute`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command }),
    });
    if (!res.ok) throw new Error("Execution failed");
    return await res.json();
  } catch (err: any) {
    return { command, output: `Error executing command: ${err.message || String(err)}` };
  }
}

export async function clearTerminalLogsApi(): Promise<boolean> {
  try {
    const res = await fetch(`${getApiBaseUrl()}/api/v1/terminal/logs`, {
      method: "DELETE",
    });
    return res.ok;
  } catch {
    return false;
  }
}

export class JarvisWebSocketClient {
  private ws: WebSocket | null = null;
  private listeners: Array<(data: any) => void> = [];
  private reconnectTimer: any = null;

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    try {
      this.ws = new WebSocket(getWsBaseUrl());

      this.ws.onopen = () => {
        console.log("[JARVIS WS] Connected");
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          this.listeners.forEach((listener) => listener(data));
        } catch (e) {
          console.error("[JARVIS WS] Parse error", e);
        }
      };

      this.ws.onclose = () => {
        console.log("[JARVIS WS] Closed. Reconnecting in 3s...");
        this.scheduleReconnect();
      };

      this.ws.onerror = (err) => {
        console.error("[JARVIS WS] Error:", err);
        this.ws?.close();
      };
    } catch (err) {
      console.error("[JARVIS WS] Connection exception:", err);
      this.scheduleReconnect();
    }
  }

  private scheduleReconnect() {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => this.connect(), 3000);
  }

  subscribe(listener: (data: any) => void) {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  send(data: any) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    }
  }

  disconnect() {
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }
}

export const jarvisWs = new JarvisWebSocketClient();
