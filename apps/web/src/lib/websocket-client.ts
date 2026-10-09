export type RealtimeEvent = { type: string; eventId?: string; [key: string]: unknown };

export class MeetingStreamClient {
  private socket: WebSocket | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private retryCount = 0;
  private closedByCaller = false;
  private readonly seenEventIds = new Set<string>();
  private readonly pendingMessages: Array<string | ArrayBuffer> = [];

  constructor(
    private readonly url: string,
    private readonly onEvent: (event: RealtimeEvent) => void,
    private readonly onError: (error: Event) => void,
    private readonly maxRetries = 5,
  ) {
    this.connect();
  }

  private connect(): void {
    if (this.closedByCaller) return;
    const socket = new WebSocket(this.url);
    this.socket = socket;
    socket.onopen = () => {
      this.retryCount = 0;
      while (this.pendingMessages.length > 0) {
        const payload = this.pendingMessages.shift();
        if (payload !== undefined) socket.send(payload);
      }
    };
    socket.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data) as RealtimeEvent;
        if (event.eventId && this.seenEventIds.has(event.eventId)) return;
        if (event.eventId) this.seenEventIds.add(event.eventId);
        this.onEvent(event);
      } catch {
        this.onError(new Event("message-parse-error"));
      }
    };
    socket.onerror = this.onError;
    socket.onclose = () => {
      if (this.closedByCaller || this.retryCount >= this.maxRetries) return;
      const delay = Math.min(10_000, 500 * 2 ** this.retryCount);
      this.retryCount += 1;
      this.retryTimer = setTimeout(() => this.connect(), delay);
    };
  }

  send(payload: string | ArrayBuffer): void {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      if (!this.closedByCaller) this.pendingMessages.push(payload);
      return;
    }
    this.socket.send(payload);
  }

  close(): void {
    this.closedByCaller = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.socket?.close();
  }
}

export function connectMeetingStream(
  url: string,
  onEvent: (event: RealtimeEvent) => void,
  onError: (error: Event) => void,
): MeetingStreamClient {
  return new MeetingStreamClient(url, onEvent, onError);
}
