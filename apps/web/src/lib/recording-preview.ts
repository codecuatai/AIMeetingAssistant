import { connectMeetingStream } from "./websocket-client";

/**
 * Realtime ASR window. Eight seconds gives the decoder enough speech context
 * to avoid completing short/noisy audio with common video-promo phrases.
 * The full recording remains uninterrupted in the primary recorder.
 */
export const RECORDING_PREVIEW_INTERVAL_MS = 8_000;

/** Independent, decodable context windows; the main recorder keeps an uninterrupted full file. */
export function startRecordingPreview(stream: MediaStream, meetingId: string, onStatus: (message: string) => void) {
  const url = new URL(process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${url.pathname.replace(/\/$/, "")}/v1/meetings/${meetingId}/stream`;
  const queue: Array<{ audio: ArrayBuffer; offset: number; duration: number; sequence: number }> = [];
  let active = true;
  let cancelled = false;
  let busy = false;
  let sequence = 0;
  let recorder: MediaRecorder | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let watchdog: ReturnType<typeof setTimeout> | undefined;
  let closingChunk = false;
  let stopPromise: Promise<void> | undefined;
  let resolveStop: (() => void) | undefined;

  function maybeFinishStop() {
    if (active || !resolveStop || busy || queue.length > 0 || closingChunk || (recorder && recorder.state !== "inactive")) return;
    const resolve = resolveStop;
    resolveStop = undefined;
    socket.close();
    resolve();
  }

  const origin = performance.now();
  const socket = connectMeetingStream(url.href, (event) => {
    if (event.type === "audio.ack") {
      busy = false;
      clearTimeout(watchdog);
      flush();
      maybeFinishStop();
    }
    if (event.eventType === "realtime.error") {
      const payload = event.payload as { message?: string } | undefined;
      onStatus(payload?.message ?? "Chưa cập nhật được bản ghi trực tiếp; bản thu đầy đủ vẫn được lưu.");
    }
    if (event.eventType === "transcript.preview") onStatus("");
  }, () => onStatus("Kết nối bản ghi trực tiếp đang gián đoạn; bản thu đầy đủ vẫn được giữ."));

  function flush() {
    if (busy || cancelled) return;
    const item = queue.shift();
    if (!item) {
      if (!active && !closingChunk) socket.close();
      return;
    }
    busy = true;
    socket.send(JSON.stringify({ type: "audio.segment", sequence: item.sequence, offsetSeconds: item.offset, durationSeconds: item.duration }));
    socket.send(item.audio);
    watchdog = setTimeout(() => {
      busy = false;
      onStatus("Nhận dạng đang chậm. Bản thu đầy đủ vẫn được giữ để hoàn tất xử lý sau khi dừng.");
      flush();
    }, 150_000);
  }

  function nextChunk() {
    if (!active || cancelled) return;
    const chunks: Blob[] = [];
    const offset = (performance.now() - origin) / 1000;
    const current = new MediaRecorder(stream);
    recorder = current;
    current.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
    current.onerror = () => onStatus("Không tạo được đoạn audio cho bản ghi trực tiếp; bản thu đầy đủ vẫn được giữ.");
    current.onstop = () => {
      closingChunk = true;
      const duration = (performance.now() - origin) / 1000 - offset;
      if (active) nextChunk();
      void (async () => {
        try {
          const blob = new Blob(chunks, { type: current.mimeType });
          if (!cancelled && blob.size && duration >= 0.5 && duration <= 60) {
            if (queue.length < 6) queue.push({ audio: await blob.arrayBuffer(), offset, duration, sequence: ++sequence });
            else onStatus("Nhận dạng đang chậm; bản ghi đầy đủ vẫn được giữ để xử lý sau khi dừng.");
          }
        } finally {
          closingChunk = false;
          flush();
          maybeFinishStop();
        }
      })();
    };
    current.start();
    timer = setTimeout(() => { if (current.state !== "inactive") current.stop(); }, RECORDING_PREVIEW_INTERVAL_MS);
  }

  nextChunk();
  return {
    stop() {
      active = false;
      clearTimeout(timer);
      stopPromise ??= new Promise<void>((resolve) => { resolveStop = resolve; });
      if (recorder && recorder.state !== "inactive") recorder.stop();
      else flush();
      maybeFinishStop();
      return stopPromise;
    },
    cancel() {
      cancelled = true;
      active = false;
      clearTimeout(timer);
      clearTimeout(watchdog);
      queue.length = 0;
      socket.close();
      if (recorder && recorder.state !== "inactive") recorder.stop();
    },
  };
}
