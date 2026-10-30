/* Run with Playwright on NODE_PATH and a spoken WAV as argv[2]. Uses disposable meetings only. */
const { chromium } = require('playwright');
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const reportDir = path.resolve(process.env.E2E_REPORT_DIR || path.join(root, 'artifacts/e2e'));
const artifactPrefix = process.env.E2E_ARTIFACT_PREFIX || '';
const artifactPath = name => path.join(reportDir, `${artifactPrefix}${name}`);
const audioPath = path.resolve(process.argv[2] || path.join(reportDir, 'live-preview-fixture.wav'));
const base = 'http://localhost:8000/api/v1';
const meetings = [];
const children = [];
const report = { status: 'running', batchModel: 'real Faster-Whisper', recordingModel: 'configured API/auto/local', finalRecordingDispatchIntercepted: true };
let browser;
async function api(method, route, body, headers = {}) {
  const response = await fetch(base + route, { method, headers: { ...headers, ...(body && !Buffer.isBuffer(body) ? { 'Content-Type': 'application/json' } : {}) }, body: body ? Buffer.isBuffer(body) ? body : JSON.stringify(body) : undefined });
  assert(response.ok, `${method} ${route}: ${response.status}`);
  return response.status === 204 ? null : response.json();
}
async function create(mode) {
  const meeting = await api('POST', '/meetings', { title: 'E2E live transcript and audio', anchorDatetime: new Date().toISOString(), operationalMode: mode });
  meetings.push(meeting.meetingId);
  return meeting.meetingId;
}
function worker(code) {
  const child = spawn('docker', ['compose', 'exec', '-T', 'worker', 'python', '-u', '-'], { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] });
  children.push(child);
  let output = '';
  child.stdout.on('data', data => { output = (output + data).slice(-5000); });
  child.stderr.on('data', data => { output = (output + data).slice(-5000); });
  const done = new Promise((resolve, reject) => child.on('exit', code => code === 0 ? resolve(output) : reject(new Error(`Worker test exited ${code}: ${output.slice(-1000)}`))));
  done.catch(() => {});
  child.stdin.end(code);
  return done;
}
async function until(check, seconds = 180) {
  const deadline = Date.now() + seconds * 1000;
  while (Date.now() < deadline) {
    const value = await check();
    if (value) return value;
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  throw new Error('Timed out waiting for live ASR evidence');
}
(async () => {
  fs.mkdirSync(reportDir, { recursive: true });
  const session = await api('POST', '/auth/login', { email: 'duy.lead@local.dev', password: 'Password123@' });
  browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${audioPath}`] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 1050 }, permissions: ['microphone'] });
  await context.addInitScript(session => {
    localStorage.setItem('ai_meeting_auth_token', session.accessToken);
    localStorage.setItem('ai_meeting_auth_user', JSON.stringify(session.user));
    localStorage.setItem('ai_meeting_theme', 'light');
  }, session);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  if (process.env.E2E_ONLY_REALTIME !== '1') {
  const mid = await create('HYBRID_AUDIT');
  await api('POST', `/meetings/${mid}/assets`, fs.readFileSync(audioPath), { 'Content-Type': 'audio/wav', 'X-Filename': 'e2e-live.wav' });
  let expiredAudioSimulated = false;
  await page.route('**/*', async route => {
    if (!expiredAudioSimulated && route.request().resourceType() === 'media') {
      expiredAudioSimulated = true;
      return route.fulfill({ status: 403, body: 'simulated expired audio URL' });
    }
    if (expiredAudioSimulated && route.request().url().includes(`/meetings/${mid}/assets`)) {
      await new Promise(resolve => setTimeout(resolve, 1200));
    }
    return route.continue();
  });
  await page.goto(`http://localhost:3000/meetings/${mid}#transcript`);
  const finished = worker(`
import json
from dataclasses import replace
from core.config import settings
from pipelines.runner import PipelineRunner
local = settings.local_fallback
config = replace(settings, **local.as_settings()) if local else settings
config = replace(config, ai_mode='local', local_fallback=None, diarization_provider='energy', asr_language='en')
runner = PipelineRunner(settings=config)
runner.initialize()
media = runner.run_media('${mid}', 1)
result = runner.run_speech('${mid}', 1, normalized=media['normalized'])
runner.meetings.update_status('${mid}', 'TRANSCRIPT_READY', 1)
print(json.dumps({'count':result['transcript']['count']}))
`);
  const initial = await until(async () => {
    const preview = await api('GET', `/meetings/${mid}/transcript/preview`);
    return preview.text && !preview.isFinal ? preview : null;
  });
  report.batchPartialObservedBeforeCompletion = true;
  report.firstPartialCharacters = initial.text.length;
  assert.equal(await page.locator('.transcript-preview').count(), 0, 'Batch transcript tab must not render a temporary preview panel');
  assert.equal(await page.getByText('Bản ghi tạm', { exact: true }).count(), 0, 'Temporary transcript label must not render');
  report.batchDraftTranscriptHidden = true;
  await page.screenshot({ path: artifactPath('batch-transcript-without-draft.png'), fullPage: true });
  await until(async () => {
    const preview = await api('GET', `/meetings/${mid}/transcript/preview`);
    return preview.text && preview.text.length > initial.text.length;
  });
  await finished;
  const final = await api('GET', `/meetings/${mid}/transcript`);
  assert(final.utterances.length > 0);
  report.finalUtteranceCount = final.utterances.length;
  await page.getByRole('button', { name: 'Phát Audio gốc', exact: true }).click();
  try {
    await page.waitForFunction(() => { const a = document.querySelector('#original-meeting-audio'); return a && !a.paused && a.currentTime > 0.3; });
  } catch (error) {
    const audioState = await page.evaluate(() => {
      const audio = document.querySelector('#original-meeting-audio');
      return { src: audio?.src, paused: audio?.paused, currentTime: audio?.currentTime, status: document.querySelector('.audio-status')?.textContent };
    });
    throw new Error(`${error.message}; audio=${JSON.stringify(audioState)}; expiredAudioSimulated=${expiredAudioSimulated}`);
  }
  assert(expiredAudioSimulated, 'E2E should simulate and recover an expired audio URL');
  await page.evaluate(() => { window.__originalAudio = document.querySelector('#original-meeting-audio'); });
  await page.getByRole('button', { name: '1x', exact: true }).click();
  await page.getByRole('tab', { name: /Xử lý âm thanh:/ }).click();
  const stagePlayers = page.locator('.processing-audio-result audio[data-meeting-audio]');
  assert(await stagePlayers.count() >= 2, 'Each processed audio step should have its own player');
  await page.screenshot({ path: artifactPath('audio-players-per-step.png'), fullPage: true });
  const firstStagePlayer = stagePlayers.nth(0);
  const secondStagePlayer = stagePlayers.nth(1);
  await firstStagePlayer.evaluate(audio => audio.play());
  await page.waitForFunction(() => document.querySelector('#original-meeting-audio').paused && !document.querySelectorAll('.processing-audio-result audio')[0].paused);
  await secondStagePlayer.evaluate(audio => audio.play());
  await page.waitForFunction(() => document.querySelectorAll('.processing-audio-result audio')[0].paused && !document.querySelectorAll('.processing-audio-result audio')[1].paused);
  report.separateStagePlayersPauseEachOther = true;
  const stageTimeBeforeTabChange = await secondStagePlayer.evaluate(audio => audio.currentTime);
  await page.getByRole('tab', { name: /AI tóm tắt:/ }).click();
  await page.waitForFunction((beforeTime) => {
    const audio = document.querySelectorAll('.processing-audio-result audio')[1];
    return audio && !audio.paused && audio.currentTime > beforeTime;
  }, stageTimeBeforeTabChange);
  await page.getByRole('tab', { name: /Xử lý âm thanh:/ }).click();
  report.stagePlaybackSurvivesTabSwitch = true;
  await page.getByRole('button', { name: 'Phát Audio gốc', exact: true }).click();
  await page.waitForFunction(() => !document.querySelector('#original-meeting-audio').paused && document.querySelectorAll('.processing-audio-result audio')[1].paused);
  const beforeTabs = await page.evaluate(() => window.__originalAudio.currentTime);
  for (const name of ['AI tóm tắt:', 'Việc cần làm:', 'Quyết định:', 'Hỏi đáp:', 'Xử lý âm thanh:', 'ASR / Bản ghi:']) {
    await page.getByRole('tab', { name: new RegExp(name) }).click();
    await page.locator('footer.audio-player[aria-label="Điều khiển Audio gốc"]').waitFor({ state: 'visible' });
    assert(await page.evaluate(() => window.__originalAudio === document.querySelector('#original-meeting-audio') && !window.__originalAudio.paused));
  }
  const after = await page.evaluate(() => ({ time: window.__originalAudio.currentTime, rate: window.__originalAudio.playbackRate }));
  assert(after.time > beforeTabs && after.rate === 1.25);
  report.playerSurvivesAllWorkspaceTabs = true;
  report.expiredAudioUrlRefreshesAutomatically = true;
  report.playbackRatePreserved = after.rate;
  await page.screenshot({ path: artifactPath('persistent-audio-player.png'), fullPage: true });
  await page.getByRole('button', { name: 'Tạm dừng Audio gốc', exact: true }).click();
  console.log(JSON.stringify({ stage: 'batch-and-playback-passed' }));
  }

  const rec = await create('REALTIME_STREAMING');
  // Stop/upload is exercised, but avoid dispatching an unrelated full summary job before cleanup.
  await page.route(`**/api/v1/meetings/${rec}/pipeline`, route => route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ meetingId: rec, status: 'QUEUED', revision: 1, taskId: 'e2e-intercepted' }) }));
  await page.goto(`http://localhost:3000/meetings/${rec}#recording`);
  await page.getByRole('button', { name: /Chỉ microphone/ }).click();
  const recordingStartedAt = Date.now();
  await page.getByRole('button', { name: 'Bắt đầu ghi âm', exact: true }).click();
  await page.getByRole('button', { name: /Dừng ghi âm/ }).waitFor({ state: 'visible', timeout: 15000 });
  await page.waitForTimeout(1500);
  const recordingMeeting = await api('GET', `/meetings/${rec}`);
  const tabStates = await page.locator('.meeting-tab').evaluateAll(elements => elements.map(element => ({ label: element.getAttribute('aria-label'), progress: element.querySelector('.meeting-tab-progress')?.className, spins: element.querySelectorAll('.animate-spin').length })));
  if (!tabStates.some(tab => tab.label === 'Ghi âm: Đang xử lý' && tab.spins > 0)) {
    report.recordingMeetingStatusAtSpinnerCheck = recordingMeeting.status;
    report.tabStatesAtSpinnerCheck = tabStates;
    await page.screenshot({ path: artifactPath('recording-spinner-failure.png'), fullPage: true });
  }
  await page.waitForFunction(() => {
    const spinner = document.querySelector('.meeting-tab[aria-label="Ghi âm: Đang xử lý"] .animate-spin');
    return spinner && getComputedStyle(spinner).animationName === 'spin' && getComputedStyle(spinner).animationPlayState === 'running';
  }, null, { timeout: 10000 });
  report.recordingTabSpinnerDuringRealtime = true;
  await page.getByRole('tab', { name: /Xử lý âm thanh:/ }).click();
  const audioSpinner = page.locator('.live-audio-capture-step .animate-spin').first();
  await audioSpinner.waitFor({ state: 'visible', timeout: 5000 });
  assert.equal(await audioSpinner.evaluate(element => getComputedStyle(element).animationName), 'spin', 'Live audio spinner animation should be active');
  assert.equal(await page.locator('.processing-step').count(), 3, 'Live audio mode should show only its three applicable live stages');
  assert.equal(await page.getByRole('heading', { name: 'Đã nhận tệp', exact: true }).count(), 0, 'Live audio mode must omit the file-ingestion stage');
  assert.equal(await page.getByRole('heading', { name: 'Giảm vọng & âm phòng', exact: true }).count(), 0, 'Live audio mode must not show batch artifacts as pending live stages');
  report.liveAudioCaptureSpinner = true;
  report.liveModeStagesAdapted = true;
  await page.screenshot({ path: artifactPath('audio-live-processing.png'), fullPage: true });
  await page.getByRole('tab', { name: /ASR \/ Bản ghi:/ }).click();
  await page.locator('strong').filter({ hasText: 'Đang ghi âm · tiền xử lý capture liên tục, ASR nhận dạng theo đoạn' }).waitFor({ state: 'visible' });
  await until(async () => (await api('GET', `/meetings/${rec}/transcript/preview`)).processingStatus === 'RUNNING', 30);
  await page.waitForFunction(() => {
    const spinner = document.querySelector('.meeting-tab[aria-label="ASR / Bản ghi: Đang xử lý"] .animate-spin');
    return spinner && getComputedStyle(spinner).animationName === 'spin' && getComputedStyle(spinner).animationPlayState === 'running';
  }, null, { timeout: 10000 });
  report.asrTabSpinnerWhileProviderRuns = true;
  const recordingPreview = await until(async () => {
    const preview = await api('GET', `/meetings/${rec}/transcript/preview`);
    return preview.text && preview.source === 'recording' ? preview : null;
  });
  assert(recordingPreview.status === 'RECORDING' && recordingPreview.isFinal === false);
  report.recordingPreviewBeforeStop = true;
  report.recordingContinuesAcrossTabs = true;
  report.recordingPreviewCharacters = recordingPreview.text.length;
  const previewObservedAt = Date.now();
  const coveredAudioMs = Math.max(0, Number(recordingPreview.endSeconds || 0) * 1000);
  const wallElapsedMs = previewObservedAt - recordingStartedAt;
  report.realtimeLatency = {
    observedAfterMs: wallElapsedMs,
    coveredAudioMs,
    estimatedLagMs: Math.max(0, wallElapsedMs - coveredAudioMs),
    estimatedLagSeconds: Math.round(Math.max(0, wallElapsedMs - coveredAudioMs) / 10) / 100,
    windowSeconds: 8,
  };
  const realtimePreviewText = String(recordingPreview.text || '').toLowerCase();
  assert(!realtimePreviewText.includes('subscribe cho kênh') && !realtimePreviewText.includes('đăng ký kênh để ủng hộ'), 'Realtime preview must reject common video-promo hallucinations');
  report.realtimeHallucinationGuard = true;
  const firstLiveText = recordingPreview.segments?.find(segment => segment.text.trim())?.text.trim() || recordingPreview.text.trim();
  await page.locator('.transcript-list').getByRole('button', { name: firstLiveText, exact: true }).waitFor({ state: 'visible', timeout: 10000 });
  report.realtimeTranscriptVisibleBeforeStop = true;
  assert.equal(await page.locator('.transcript-preview').count(), 0, 'Realtime ASR tab must hide temporary transcript text');
  assert.equal(await page.getByText('Bản ghi tạm', { exact: true }).count(), 0, 'Realtime view must not render temporary transcript label');
  report.temporaryTranscriptHidden = true;
  await page.screenshot({ path: artifactPath('recording-without-draft.png'), fullPage: true });
  await page.getByRole('button', { name: 'Về điều khiển ghi âm', exact: true }).click();
  await page.getByRole('button', { name: /Dừng ghi âm/ }).click();
  await until(async () => (await api('GET', `/meetings/${rec}/assets`)).some(asset => asset.kind === 'ORIGINAL_MEDIA'), 30);
  report.fullRecordingUploaded = true;
  assert.deepEqual(errors, []);
  report.status = 'passed';
})().catch(error => { report.status = 'failed'; report.error = error.message; process.exitCode = 1; }).finally(async () => {
  if (browser) await browser.close();
  for (const child of children) if (child.exitCode === null) child.kill();
  for (const mid of meetings) {
    try { await api('DELETE', `/meetings/${mid}`); } catch {}
    const cleanup = `import json\nfrom core.config import settings\nfrom infrastructure.storage import build_object_store\ns=build_object_store(settings)\nkeys=[r['Key'] for p in s.client.get_paginator('list_objects_v2').paginate(Bucket=s.bucket,Prefix='meetings/${mid}/') for r in p.get('Contents',[])]\nfor k in keys:s.client.delete_object(Bucket=s.bucket,Key=k)\nprint(json.dumps({'deleted':len(keys)}))\n`;
    spawnSync('docker', ['compose', 'exec', '-T', 'worker', 'python', '-'], { cwd: root, input: cleanup, encoding: 'utf8' });
  }
  fs.writeFileSync(artifactPath('live-transcript-and-audio.json'), JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report));
});
