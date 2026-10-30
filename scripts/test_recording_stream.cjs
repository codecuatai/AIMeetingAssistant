/* Offline protocol/UI reducer and AudioWorklet checks. No provider requests. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");
const root = path.resolve(__dirname, "..");
const ts = require(
  require.resolve("typescript", { paths: [path.join(root, "apps/web")] }),
);

function loadTs(file, globals = {}, imports = {}) {
  const module = { exports: {} };
  const source = ts.transpileModule(
    fs.readFileSync(path.join(root, file), "utf8"),
    {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    },
  ).outputText;
  vm.runInNewContext(source, {
    module,
    exports: module.exports,
    require: (name) => imports[name],
    ...globals,
  });
  return module.exports;
}

const reducer = loadTs("apps/web/src/lib/live-transcript.ts");
const event = (type, cursor, text, final = false) => ({
  eventType: type,
  sessionId: "session",
  pipelineRevision: 1,
  cursor,
  payload: {
    segment: {
      sourceId: "s1",
      text,
      startTime: 0,
      endTime: 1,
      isFinal: final,
      segmentRevision: cursor,
    },
  },
});

test("partial replaces itself; final stays stable; stale polls cannot erase new words", () => {
  let state = reducer.applyLiveTranscriptEvent(
    undefined,
    event("transcript.partial", 1, "Xin"),
    1,
  );
  state = reducer.applyLiveTranscriptEvent(
    state,
    event("transcript.partial", 2, "Xin chào"),
    1,
  );
  assert.equal(state.segments.length, 1);
  assert.equal(state.segments[0].text, "Xin chào");
  assert.equal(
    reducer.newestRecordingPreview({ cursor: 1, revision: 1 }, state, 1),
    state,
  );
  assert.equal(
    reducer.applyLiveTranscriptEvent(
      state,
      event("transcript.partial", 1, "old"),
      1,
    ),
    state,
  );
  state = reducer.applyLiveTranscriptEvent(
    state,
    event("transcript.segment.final", 3, "Xin chào.", true),
    1,
  );
  assert.equal(
    reducer.applyLiveTranscriptEvent(
      state,
      event("transcript.partial", 4, "wrong"),
      1,
    ),
    state,
  );
  assert.equal(
    reducer.applyLiveTranscriptEvent(
      state,
      event("transcript.partial", 5, "wrong"),
      2,
    ),
    state,
  );
  assert.equal(state.segments.length, 1);
});

function worklet(rate, frequency = 1000) {
  let Processor;
  const messages = [];
  vm.runInNewContext(
    fs.readFileSync(
      path.join(root, "apps/web/public/audio/pcm-recorder.worklet.js"),
      "utf8",
    ),
    {
      sampleRate: rate,
      AudioWorkletProcessor: class {
        constructor() {
          this.port = { postMessage: (m) => messages.push(m) };
        }
      },
      registerProcessor: (_, processor) => {
        Processor = processor;
      },
    },
  );
  const processor = new Processor();
  for (let i = 0; i < rate; i += 128) {
    const block = Float32Array.from(
      { length: Math.min(128, rate - i) },
      (_, j) => 0.25 * Math.sin((2 * Math.PI * frequency * (i + j)) / rate),
    );
    processor.process([[block]]);
  }
  processor.port.onmessage({ data: { type: "flush" } });
  const samples = messages
    .filter((m) => m.type === "pcm")
    .flatMap((m) => Array.from(new Int16Array(m.pcm)));
  return { samples, messages };
}

test("worklet preserves exact duration at 44.1/48 kHz and flushes its tail", () => {
  for (const rate of [44100, 48000]) {
    const { samples, messages } = worklet(rate);
    assert.equal(samples.length, 16000);
    assert.equal(messages.at(-1).type, "flushed");
    const rms = Math.sqrt(
      samples.slice(100, -100).reduce((sum, value) => sum + value * value, 0) /
        (samples.length - 200),
    );
    assert(
      rms > 5000 && rms < 6500,
      `speech-band amplitude at ${rate}: ${rms}`,
    );
  }
});

test("worklet attenuates frequencies above the output Nyquist limit", () => {
  const rms = (frequency) => {
    const { samples } = worklet(48000, frequency);
    return Math.sqrt(
      samples.slice(100, -100).reduce((sum, v) => sum + v * v, 0) /
        (samples.length - 200),
    );
  };
  assert(rms(12000) < rms(1000) / 10);
});

function browserHarness() {
  const sockets = [];
  const nodes = [];
  const timers = [];
  const statuses = [];
  const previews = [];
  class Socket {
    static OPEN = 1;
    constructor() {
      this.readyState = 0;
      this.bufferedAmount = 0;
      this.sent = [];
      sockets.push(this);
    }
    send(value) {
      this.sent.push(value);
    }
    close() {
      this.readyState = 3;
    }
    open() {
      this.readyState = 1;
      this.onopen();
    }
    message(event) {
      this.onmessage({ data: JSON.stringify(event) });
    }
  }
  const graphNode = () => ({
    connect(target) {
      return target;
    },
    disconnect() {},
  });
  class Worklet {
    constructor() {
      Object.assign(this, graphNode());
      this.port = {
        close() {},
        postMessage: () => this.port.onmessage({ data: { type: "flushed" } }),
      };
      nodes.push(this);
    }
  }
  const api = loadTs(
    "apps/web/src/lib/recording-stream.ts",
    {
      AudioContext: class {
        audioWorklet = { addModule: async () => {} };
        destination = graphNode();
        resume() {
          return Promise.resolve();
        }
        close() {
          return Promise.resolve();
        }
        createMediaStreamSource() {
          return graphNode();
        }
        createGain() {
          return { ...graphNode(), gain: { value: 0 } };
        }
      },
      AudioWorkletNode: Worklet,
      WebSocket: Socket,
      crypto: { randomUUID: () => "session" },
      URL,
      window: { location: { href: "http://localhost:3000" } },
      process: { env: {} },
      setTimeout: (callback, ms) => {
        const timer = { callback, ms };
        timers.push(timer);
        return timer;
      },
      clearTimeout: (timer) => {
        if (timer) timer.cleared = true;
      },
    },
    { "./live-transcript": reducer },
  );
  const sendReady = (socket, sequence = 0) =>
    socket.message({
      eventType: "session.ready",
      sessionId: "session",
      pipelineRevision: 1,
      cursor: 0,
      payload: { sessionId: "session", sequence, segments: [], cursor: 0 },
    });
  return {
    sockets,
    nodes,
    timers,
    statuses,
    previews,
    sendReady,
    start: () =>
      api.startRecordingStream(
        {},
        "meeting",
        1,
        (s) => statuses.push(s),
        (p) => previews.push(p),
      ),
  };
}

test("capture sends without waiting for recognition; reconnect replays only unreceived frames", async () => {
  const h = browserHarness();
  const controller = await h.start();
  const pcm = () =>
    h.nodes[0].port.onmessage({
      data: { type: "pcm", pcm: new ArrayBuffer(3200) },
    });
  h.sockets[0].open();
  h.sendReady(h.sockets[0]);
  pcm();
  pcm();
  assert.equal(
    h.sockets[0].sent.filter((v) => typeof v !== "string").length,
    2,
  );
  h.sockets[0].onclose();
  h.timers.find((t) => t.ms === 300).callback();
  h.sockets[1].open();
  h.sendReady(h.sockets[1], 1);
  const replayed = h.sockets[1].sent.filter((v) => typeof v !== "string");
  assert.equal(replayed.length, 1);
  assert.equal(new DataView(replayed[0]).getUint32(0, true), 2);
  const stopped = controller.stop();
  assert.equal(JSON.parse(h.sockets[1].sent.at(-1)).type, "session.stop");
  h.sockets[1].message({
    eventType: "session.finalized",
    sessionId: "session",
    pipelineRevision: 1,
    cursor: 3,
    payload: {
      sessionId: "session",
      cursor: 3,
      segments: [],
      coverageComplete: true,
    },
  });
  await stopped;
});

test("client bounds unacked audio to five seconds and reports fallback", async () => {
  const h = browserHarness();
  const controller = await h.start();
  for (let i = 0; i < 51; i++)
    h.nodes[0].port.onmessage({
      data: { type: "pcm", pcm: new ArrayBuffer(3200) },
    });
  assert.equal(h.sockets[0].readyState, 3);
  assert(h.statuses.some((s) => s.includes("5 giây")));
  await controller.stop();
});

test("a lost final response can be recovered from the ready snapshot", async () => {
  const h = browserHarness();
  const controller = await h.start();
  h.sockets[0].open();
  h.sendReady(h.sockets[0]);
  const stopped = controller.stop();
  h.sockets[0].onclose();
  h.timers.find((t) => t.ms === 300).callback();
  const resumed = h.sockets[1];
  resumed.open();
  resumed.message({
    eventType: "session.ready",
    sessionId: "session",
    pipelineRevision: 1,
    cursor: 3,
    payload: {
      sessionId: "session",
      cursor: 3,
      segments: [],
      isFinal: true,
      coverageComplete: true,
    },
  });
  await stopped;
  assert.equal(resumed.readyState, 3);
  assert.equal(resumed.sent.length, 1); // Handshake only; no duplicate stop/audio.
});
