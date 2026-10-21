/** Duy trì WebSocket để nhận sự kiện cuộc họp. */
/** Định nghĩa dữ liệu realtime event truyền giữa các thành phần. */
export type RealtimeEvent = { type: string; eventId?: string; [key: string]: unknown };

/** Quản lý kết nối WebSocket và các callback sự kiện. */
export class MeetingStreamClient {
  private socket: WebSocket | null = null;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private retryCount = 0;
  private closedByCaller = false;
  private readonly seenEventIds = new Set<string>();
  private readonly pendingMessages: Array<string | ArrayBuffer> = [];

  /** Nhận callback và mở kết nối WebSocket ngay khi tạo client. */
  constructor(
    private readonly url: string,
    private readonly onEvent: (event: RealtimeEvent) => void,
    private readonly onError: (error: Event) => void,
    private readonly maxRetries = 5,
  ) {
    this.connect();
  }

  /** Mở WebSocket và thiết lập các handler kết nối. */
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

  /** Gửi thông điệp qua WebSocket khi kết nối sẵn sàng. */
  send(payload: string | ArrayBuffer): void {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      if (!this.closedByCaller) this.pendingMessages.push(payload);
      return;
    }
    this.socket.send(payload);
  }

  /** Đóng WebSocket và giải phóng callback liên quan. */
  close(): void {
    this.closedByCaller = true;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.socket?.close();
  }
}

/** Mở WebSocket của một cuộc họp và đăng ký callback. */
export function connectMeetingStream(
  url: string,
  onEvent: (event: RealtimeEvent) => void,
  onError: (error: Event) => void,
): MeetingStreamClient {
  return new MeetingStreamClient(url, onEvent, onError);
}
