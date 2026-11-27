/** Quản lý kết nối WebSocket realtime cho Trò chuyện nội bộ với tự động kết nối lại và heartbeat. */

import type { ChatRealtimeEvent } from "@ai-meeting/contracts";
import { getAuthToken } from "./api-client";

export interface ChatSocketHandle {
  sendTyping: (channelId: string) => void;
  close: () => void;
}

export function connectChatSocket(
  wsUrl: string,
  callbacks: {
    onEvent: (event: ChatRealtimeEvent) => void;
    onStateChange?: (state: "connecting" | "connected" | "reconnecting" | "closed") => void;
    onRevoked?: () => void;
  },
): ChatSocketHandle {
  let socket: WebSocket | null = null;
  let closedByClient = false;
  let revoked = false;
  let reconnectAttempts = 0;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let pingTimer: ReturnType<typeof setInterval> | null = null;
  let lastTypingSentAt = 0;

  const clearTimers = () => {
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (pingTimer) {
      clearInterval(pingTimer);
      pingTimer = null;
    }
  };

  const scheduleReconnect = () => {
    if (closedByClient || revoked) return;
    callbacks.onStateChange?.("reconnecting");
    const delay = Math.min(10000, 1000 * Math.pow(1.6, reconnectAttempts));
    reconnectAttempts += 1;
    reconnectTimer = setTimeout(open, delay);
  };

  const open = () => {
    if (closedByClient || revoked) return;
    const token = getAuthToken();
    if (!token) {
      callbacks.onStateChange?.("closed");
      return;
    }
    callbacks.onStateChange?.(reconnectAttempts === 0 ? "connecting" : "reconnecting");
    try {
      socket = new WebSocket(wsUrl);
    } catch {
      scheduleReconnect();
      return;
    }

    socket.onopen = () => {
      reconnectAttempts = 0;
      socket?.send(JSON.stringify({ type: "auth", token }));
      pingTimer = setInterval(() => {
        if (socket && socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);
    };

    socket.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as ChatRealtimeEvent;
        if (parsed.eventType === "chat.ready") {
          callbacks.onStateChange?.("connected");
        } else if (parsed.eventType === "membership.revoked") {
          revoked = true;
          clearTimers();
          callbacks.onRevoked?.();
        }
        callbacks.onEvent(parsed);
      } catch {
        // Bỏ qua frame không hợp lệ
      }
    };

    socket.onclose = (event) => {
      clearTimers();
      if (event.code === 4403 || event.code === 4401) {
        revoked = true;
        callbacks.onStateChange?.("closed");
        callbacks.onRevoked?.();
        return;
      }
      if (!closedByClient) {
        scheduleReconnect();
      } else {
        callbacks.onStateChange?.("closed");
      }
    };

    socket.onerror = () => {
      // onclose sẽ xử lý reconnect
    };
  };

  open();

  return {
    sendTyping: (channelId: string) => {
      const now = Date.now();
      if (now - lastTypingSentAt < 2500) return;
      if (socket && socket.readyState === WebSocket.OPEN) {
        lastTypingSentAt = now;
        socket.send(JSON.stringify({ type: "typing", channelId }));
      }
    },
    close: () => {
      closedByClient = true;
      clearTimers();
      if (socket && socket.readyState <= WebSocket.OPEN) {
        socket.close(1000);
      }
      socket = null;
    },
  };
}
