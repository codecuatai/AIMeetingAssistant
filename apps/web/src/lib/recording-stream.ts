import type { ApiTranscriptPreview } from "./api-client";
import type { RecordingStart } from "@ai-meeting/contracts";
import {
  applyLiveTranscriptEvent,
  type LiveTranscriptEvent,
} from "./live-transcript";

export interface RecordingStream {
  stop(): Promise<void>;
  cancel(): void;
}

export interface ChannelTelemetrySources {
  micStream: MediaStream;
  remoteStream?: MediaStream;
}

/** Audio capture and provider responses run independently. Retain only unacked frames. */
export async function startRecordingStream(
  stream: MediaStream,
  meetingId: string,
  revision: number,
  onStatus: (message: string) => void,
  onPreview: (preview: ApiTranscriptPreview) => void,
  channelSources?: ChannelTelemetrySources,
): Promise<RecordingStream> {
  const context = new AudioContext();
  let node: AudioWorkletNode;
  try {
    await context.audioWorklet.addModule("/audio/pcm-recorder.worklet.js");
    node = new AudioWorkletNode(context, "pcm-recorder");
    await context.resume();
  } catch (error) {
    await context.close();
    throw error;
  }
  const source = context.createMediaStreamSource(stream);
  const mute = context.createGain();
  mute.gain.value = 0;
  source.connect(node).connect(mute).connect(context.destination);

  // Khi họp online có 2 luồng tách biệt (micro + tab), đo RMS riêng từng kênh trước khi trộn.
  let micTapSource: MediaStreamAudioSourceNode | undefined;
  let remoteTapSource: MediaStreamAudioSourceNode | undefined;
  let micAnalyser: AnalyserNode | undefined;
  let remoteAnalyser: AnalyserNode | undefined;
  let channelTimer: ReturnType<typeof setInterval> | undefined;
  let lastTelemetrySample = 0;
  if (channelSources?.remoteStream) {
    try {
      micTapSource = context.createMediaStreamSource(channelSources.micStream);
      remoteTapSource = context.createMediaStreamSource(
        new MediaStream(channelSources.remoteStream.getAudioTracks()),
      );
      micAnalyser = context.createAnalyser();
      remoteAnalyser = context.createAnalyser();
      micAnalyser.fftSize = 256;
      remoteAnalyser.fftSize = 256;
      micTapSource.connect(micAnalyser);
      remoteTapSource.connect(remoteAnalyser);
    } catch {
      micTapSource = undefined;
      remoteTapSource = undefined;
      micAnalyser = undefined;
      remoteAnalyser = undefined;
    }
  }
  const sessionId = crypto.randomUUID();
  const url = new URL(
    process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api",
    window.location.href,
  );
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${url.pathname.replace(/\/$/, "")}/v1/meetings/${meetingId}/recording/stream`;
  const storedToken =
    typeof window !== "undefined" ? window.localStorage.getItem("ai_meeting_auth_token") : null;
  if (storedToken) {
    url.searchParams.set("token", storedToken);
  }
  let socket: WebSocket | undefined;
  let ready = false;
  let closed = false;
  let failed = false;
  let stopping = false;
  let flushed = false;
  let sequence = 0;
  let sampleCount = 0;
  let sentSequence = 0;
  let attempts = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let stopTimer: ReturnType<typeof setTimeout> | undefined;
  let stopPromise: Promise<void> | undefined;
  let resolveStop: (() => void) | undefined;
  let preview: ApiTranscriptPreview | undefined;
  const frames = new Map<number, ArrayBuffer>();

  function release() {
    if (closed) return;
    closed = true;
    clearTimeout(retryTimer);
    clearTimeout(stopTimer);
    clearTimeout(connectTimer);
    if (channelTimer) clearInterval(channelTimer);
    frames.clear();
    socket?.close();
    node.port.close();
    source.disconnect();
    micTapSource?.disconnect();
    remoteTapSource?.disconnect();
    micAnalyser?.disconnect();
    remoteAnalyser?.disconnect();
    node.disconnect();
    mute.disconnect();
    void context.close();
    resolveStop?.();
  }

  function fail(message: string) {
    failed = true;
    onStatus(message);
    release();
  }

  function flushFrames() {
    if (!ready || !socket || socket.readyState !== WebSocket.OPEN) return;
    if (socket.bufferedAmount > 160_000) {
      fail(
        "Mạng không theo kịp bản thu. Âm thanh đầy đủ vẫn được giữ để xử lý sau khi dừng.",
      );
      return;
    }
    for (const [id, frame] of frames) {
      if (id > sentSequence) {
        socket.send(frame);
        sentSequence = id;
      }
    }
    if (stopping && flushed) {
      socket.send(
        JSON.stringify({
          type: "session.stop",
          lastSequence: sequence,
          lastSample: sampleCount,
        }),
      );
    }
  }

  function connect() {
    if (closed) return;
    const current = new WebSocket(url.href);
    socket = current;
    current.onopen = () =>
      current.send(
        JSON.stringify({
          type: "session.start",
          protocolVersion: 2,
          sessionId,
          revision,
          encoding: "pcm_s16le",
          sampleRate: 16000,
          channels: 1,
        } satisfies RecordingStart),
      );
    current.onmessage = ({ data }) => {
      if (closed || current !== socket) return;
      try {
        const event = JSON.parse(data) as LiveTranscriptEvent;
        if (
          event.eventType === "session.error" ||
          event.eventType === "session.replaced"
        ) {
          fail(
            String(
              event.payload?.message ??
                "Phiên trực tiếp gián đoạn. Bản thu sẽ được xử lý sau khi dừng.",
            ),
          );
          return;
        }
        if (
          event.sessionId !== sessionId ||
          event.pipelineRevision !== revision
        )
          return;
        if (event.eventType === "session.ready") {
          ready = true;
          attempts = 0;
          clearTimeout(connectTimer);
          sentSequence = Number(event.payload.sequence ?? 0);
          for (const id of frames.keys())
            if (id <= sentSequence) frames.delete(id);
          onStatus("");
        }
        if (event.eventType === "audio.ack") {
          const ack = Number(event.payload.sequence);
          for (const id of frames.keys()) if (id <= ack) frames.delete(id);
        }
        const next = applyLiveTranscriptEvent(preview, event, revision);
        if (next && next !== preview) {
          preview = next;
          onPreview(next);
        }
        if (
          event.eventType === "session.finalized" ||
          (event.eventType === "session.ready" && event.payload.isFinal)
        ) {
          if (!event.payload.coverageComplete)
            onStatus(
              "Bản ghi trực tiếp còn thiếu. Đang hoàn thiện từ bản thu đầy đủ.",
            );
          release();
          return;
        }
        if (event.eventType === "session.ready") flushFrames();
      } catch {
        fail(
          "Không đọc được dữ liệu bản ghi trực tiếp. Bản thu đầy đủ vẫn được giữ.",
        );
      }
    };
    current.onerror = () => {
      /* onclose owns retries, avoiding duplicate connections. */
    };
    current.onclose = () => {
      if (closed || current !== socket) return;
      ready = false;
      if (++attempts > 3) {
        fail("Không kết nối lại được ASR. Bản thu sẽ được xử lý sau khi dừng.");
        return;
      }
      onStatus(
        "Đang nối lại bản ghi trực tiếp; âm thanh vẫn tiếp tục được thu.",
      );
      retryTimer = setTimeout(
        connect,
        Math.min(2000, 300 * 2 ** (attempts - 1)),
      );
    };
  }

  node.port.onmessage = ({
    data,
  }: MessageEvent<{ type: string; pcm?: ArrayBuffer }>) => {
    if (closed) return;
    if (data.type === "flushed") {
      flushed = true;
      flushFrames();
      return;
    }
    if (data.type !== "pcm" || !data.pcm) return;
    const samples = data.pcm.byteLength / 2;
    const frame = new ArrayBuffer(12 + data.pcm.byteLength);
    const header = new DataView(frame);
    header.setUint32(0, ++sequence, true);
    header.setUint32(4, sampleCount, true);
    header.setUint32(8, samples, true);
    sampleCount += samples;
    new Uint8Array(frame, 12).set(new Uint8Array(data.pcm));
    frames.set(sequence, frame);
    let pendingBytes = 0;
    for (const value of frames.values()) pendingBytes += value.byteLength;
    if (pendingBytes > 161_000) {
      fail(
        "Nhận dạng bị chậm quá 5 giây. Bản thu đầy đủ sẽ được xử lý khi dừng.",
      );
      return;
    }
    flushFrames();
  };
  const connectTimer = setTimeout(
    () =>
      fail("ASR chưa sẵn sàng. Bản thu vẫn được giữ để xử lý sau khi dừng."),
    15_000,
  );
  if (micAnalyser && remoteAnalyser) {
    const micBuf = new Float32Array(micAnalyser.fftSize);
    const remoteBuf = new Float32Array(remoteAnalyser.fftSize);
    const rmsOf = (analyser: AnalyserNode, buf: Float32Array<ArrayBuffer>): number => {
      analyser.getFloatTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) {
        const sample = buf[i] ?? 0;
        sum += sample * sample;
      }
      return Math.sqrt(sum / Math.max(1, buf.length));
    };
    channelTimer = setInterval(() => {
      if (closed || !ready || !socket || socket.readyState !== WebSocket.OPEN) return;
      if (sampleCount <= lastTelemetrySample) return;
      const startSample = lastTelemetrySample;
      const endSample = sampleCount;
      lastTelemetrySample = endSample;
      socket.send(
        JSON.stringify({
          type: "channel.activity",
          startSample,
          endSample,
          micRms: Number(rmsOf(micAnalyser, micBuf).toFixed(5)),
          remoteRms: Number(rmsOf(remoteAnalyser, remoteBuf).toFixed(5)),
        }),
      );
    }, 250);
  }
  connect();
  return {
    stop() {
      if (closed || failed) return Promise.resolve();
      if (stopPromise) return stopPromise;
      stopping = true;
      stopPromise = new Promise<void>((resolve) => {
        resolveStop = resolve;
      });
      stopTimer = setTimeout(
        () =>
          fail(
            "Chưa chốt được bản ghi trực tiếp. Đang hoàn thiện từ bản thu đầy đủ.",
          ),
        8000,
      );
      node.port.postMessage({ type: "flush" });
      return stopPromise;
    },
    cancel: release,
  };
}
