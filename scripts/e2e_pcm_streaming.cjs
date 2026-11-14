/* Real browser + real configured streaming API. Uses only disposable meetings.
 * NODE_PATH must expose Playwright. Pass a spoken PCM WAV as argv[2].
 * Normal runs intercept pipeline dispatch to avoid unrelated batch/LLM costs.
 */
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const root = path.resolve(__dirname, "..");
const folder = path.resolve(
  process.env.E2E_REPORT_DIR ||
    path.join(root, "artifacts/e2e/pcm-streaming-2026-10-30"),
);
const wav = fs.readFileSync(
  path.resolve(process.argv[2] || path.join(folder, "vietnamese-clip.wav")),
);
const base = "http://localhost:8000/api/v1";
const run = process.env.E2E_RUN_NAME || "live";
let browser;
let mid;
const report = {
  status: "running",
  realStreamingProvider: true,
  syntheticBrowserAudioInput: true,
  pipelineDispatchIntercepted: process.env.E2E_FULL_PIPELINE !== "1",
  errors: [],
};

async function api(method, route, body) {
  const response = await fetch(base + route, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  assert(response.ok, `${method} ${route}: ${response.status}`);
  return response.status === 204 ? undefined : response.json();
}

async function main() {
  fs.mkdirSync(folder, { recursive: true });
  assert(
    (await api("GET", "/system/ai-capabilities")).realtime.available,
    "Streaming API unavailable",
  );
  const login = await api("POST", "/auth/login", {
    email: "duy.lead@local.dev",
    password: "Password123@",
  });
  mid = (
    await api("POST", "/meetings", {
      title: "E2E PCM streaming",
      anchorDatetime: new Date().toISOString(),
      operationalMode: "REALTIME_STREAMING",
    })
  ).meetingId;
  browser = await chromium.launch({
    channel: "chrome",
    headless: true,
    args: ["--autoplay-policy=no-user-gesture-required"],
  });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1050 },
  });
  await context.addInitScript((login) => {
    localStorage.setItem("ai_meeting_auth_token", login.accessToken);
    localStorage.setItem("ai_meeting_auth_user", JSON.stringify(login.user));
    localStorage.setItem("ai_meeting_theme", "light");
    window.__streamEvidence = {
      events: [],
      renders: [],
      frames: 0,
      sourceStart: null,
    };
    const evidence = window.__streamEvidence;
    // Use a timed Web Audio source with a known origin instead of guessing when
    // Chrome's fake microphone started playing. Capture/resampling remain real.
    const nativeStart = MediaRecorder.prototype.start;
    MediaRecorder.prototype.start = function (...args) {
      if (window.__e2eSource && evidence.sourceStart === null) {
        evidence.sourceStart = performance.now();
        window.__e2eSource.start();
      }
      return nativeStart.apply(this, args);
    };
    navigator.mediaDevices.getUserMedia = async () => {
      const context = new AudioContext();
      await context.resume();
      const audio = await (await fetch("/__e2e_audio.wav")).arrayBuffer();
      const source = context.createBufferSource();
      source.buffer = await context.decodeAudioData(audio);
      const destination = context.createMediaStreamDestination();
      source.connect(destination);
      window.__e2eSource = source;
      return destination.stream;
    };
    const NativeSocket = WebSocket;
    window.WebSocket = class extends NativeSocket {
      constructor(...args) {
        super(...args);
        if (!String(args[0]).includes("/recording/stream")) return;
        window.__recordingSocket = this;
        this.addEventListener("message", ({ data }) => {
          const event = JSON.parse(data);
          if (event.eventType === "audio.ack") return;
          evidence.events.push({ at: performance.now(), ...event });
          requestAnimationFrame(() => {
            const text =
              document.querySelector(".transcript-list")?.textContent ||
              "";
            evidence.renders.push({
              at: performance.now(),
              cursor: event.cursor,
              text,
            });
          });
        });
      }
      send(data) {
        if (data instanceof ArrayBuffer) evidence.frames++;
        return super.send(data);
      }
    };
  }, login);
  const page = await context.newPage();
  page.on("pageerror", (error) => report.errors.push(error.message));
  await page.route("**/__e2e_audio.wav", (route) =>
    route.fulfill({ contentType: "audio/wav", body: wav }),
  );
  if (report.pipelineDispatchIntercepted) {
    await page.route(`**/meetings/${mid}/pipeline`, (route) =>
      route.fulfill({
        status: 202,
        contentType: "application/json",
        body: JSON.stringify({
          meetingId: mid,
          revision: 1,
          status: "QUEUED",
          taskId: "e2e-intercepted",
        }),
      }),
    );
  }
  await page.goto(`http://localhost:3000/meetings/${mid}`);
  await page.getByRole("button", { name: /Chỉ microphone/ }).click();
  await page
    .getByRole("button", { name: "Bắt đầu ghi âm", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Dừng ghi âm", exact: true })
    .waitFor();
  await page.evaluate(() => { window.location.hash = "transcript"; });
  await page.locator(".transcript-list").waitFor();
  await page.waitForFunction(
    () =>
      window.__streamEvidence.events.some(
        (e) => e.eventType === "transcript.partial",
      ),
    { timeout: 20_000 },
  );
  const first = await page.evaluate(() =>
    window.__streamEvidence.events.find(
      (e) => e.eventType === "transcript.partial",
    ),
  );
  report.firstPartialText = first.payload.segment.text;
  report.visibleBeforeStop = (
    await page.locator(".transcript-list").innerText()
  ).includes(report.firstPartialText);
  assert(report.visibleBeforeStop, "Partial must render before stop");
  if (process.env.E2E_RECOVER === "1") {
    await page.waitForFunction(
      () => performance.now() - window.__streamEvidence.sourceStart > 5500,
    );
    await page.evaluate(() => { window.location.hash = "recording"; });
    await page.reload();
    const recover = page.getByRole("button", {
      name: "Lưu và xử lý bản thu khôi phục",
      exact: true,
    });
    await recover.waitFor({ timeout: 15_000 });
    await recover.click();
    await page
      .getByRole("button", { name: "Đã lưu bản ghi", exact: true })
      .waitFor({ timeout: 20_000 });
    const original = (await api("GET", `/meetings/${mid}/assets`)).find(
      (a) => a.kind === "ORIGINAL_MEDIA",
    );
    assert(
      original && original.byteSize > 1000,
      "Original chunks must survive refresh",
    );
    const audio = await fetch(original.downloadUrl);
    assert(audio.ok);
    fs.writeFileSync(
      path.join(folder, "recovered-original.webm"),
      Buffer.from(await audio.arrayBuffer()),
    );
    report.recoveryAfterRefresh = true;
    report.recoveredBytes = original.byteSize;
    assert.deepEqual(report.errors, []);
    await page.screenshot({
      path: path.join(folder, `${run}-after-recovery.png`),
      fullPage: true,
    });
    report.status = "passed";
    return;
  }
  if (process.env.E2E_RECONNECT === "1") {
    await page.evaluate(() => window.__recordingSocket.close());
    await page.waitForFunction(
      () =>
        window.__streamEvidence.events.filter(
          (e) => e.eventType === "session.ready",
        ).length >= 2,
    );
  }
  // Keep real audio running while checking that the transcript tab also updates.
  await page.evaluate(() => {
    window.location.hash = "transcript";
  });
  await page.locator(".transcript-list").waitFor();
  await page.waitForFunction(
    () =>
      document.querySelectorAll(".transcript-list .transcript-segment").length >
      0,
  );
  const start = await page.evaluate(() => window.__streamEvidence.sourceStart);
  await page.waitForFunction(
    (start) => performance.now() - start >= 20_500,
    start,
    { timeout: 30_000 },
  );
  await page.screenshot({
    path: path.join(folder, `${run}-during-stream.png`),
    fullPage: true,
  });
  await page.evaluate(() => {
    window.location.hash = "recording";
  });
  await page.getByRole("button", { name: "Dừng ghi âm", exact: true }).click();
  await page
    .getByRole("button", { name: "Đã lưu bản ghi", exact: true })
    .waitFor({ timeout: 30_000 });
  const evidence = await page.evaluate(() => window.__streamEvidence);
  const partials = evidence.events.filter(
    (e) => e.eventType === "transcript.partial",
  );
  const finals = evidence.events.filter(
    (e) => e.eventType === "transcript.segment.final",
  );
  const ended = evidence.events.find(
    (e) => e.eventType === "session.finalized",
  );
  report.partialUpdates = partials.length;
  report.finalSegments = finals.length;
  report.firstPartialEventMsFromAudioStart = first.at - evidence.sourceStart;
  const firstRender = evidence.renders.find(
    (r) =>
      r.cursor === first.cursor && r.text.includes(first.payload.segment.text),
  );
  report.firstTextMsFromAudioStart =
    (firstRender?.at ?? first.at) - evidence.sourceStart;
  report.reconnected =
    evidence.events.filter((e) => e.eventType === "session.ready").length > 1;
  report.rotations = evidence.events.filter(
    (e) => e.eventType === "session.rotated",
  ).length;
  if (process.env.E2E_EXPECT_ROTATION === "1")
    assert(report.rotations > 0, "Expected provider rotation");
  report.coverageComplete = ended?.payload.coverageComplete ?? false;
  report.frames = evidence.frames;
  report.snapshot = await api("GET", `/meetings/${mid}/transcript/preview`);
  assert(
    partials.length > 3,
    "Expected incremental words, not one file result",
  );
  assert(finals.length > 0, "Expected authoritative final transcript");
  assert(report.coverageComplete, "Tail did not finalize");
  assert.equal(
    new Set(report.snapshot.segments.map((s) => s.sourceId)).size,
    report.snapshot.segments.length,
  );
  assert(
    (await api("GET", `/meetings/${mid}/assets`)).some(
      (asset) => asset.kind === "ORIGINAL_MEDIA",
    ),
  );
  assert.deepEqual(report.errors, []);
  const renderDelays = partials
    .map((event) => {
      const render = evidence.renders.find(
        (r) =>
          r.cursor === event.cursor &&
          r.text.includes(event.payload.segment.text),
      );
      return render ? render.at - event.at : null;
    })
    .filter((value) => value !== null)
    .sort((a, b) => a - b);
  report.eventToDomP95Ms =
    renderDelays[Math.floor((renderDelays.length - 1) * 0.95)];
  report.evidence = evidence;
  report.status = "passed";
  await page.screenshot({
    path: path.join(folder, `${run}-after-stop.png`),
    fullPage: true,
  });
}

main()
  .catch((error) => {
    report.status = "failed";
    report.failure = error.message;
    process.exitCode = 1;
  })
  .finally(async () => {
    if (browser) await browser.close();
    if (mid) await api("DELETE", `/meetings/${mid}`).catch(() => {});
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(
      path.join(folder, `${run}-results.json`),
      JSON.stringify(report, null, 2),
    );
    const { evidence, snapshot, ...summary } = report;
    console.log(JSON.stringify(summary, null, 2));
  });
