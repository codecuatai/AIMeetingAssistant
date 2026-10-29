/** Hiển thị tiến trình và tài sản âm thanh từng giai đoạn. */
import type { MeetingFixture } from "../../features/meetings/model";
import { api } from "../../features/meetings/api";
import { AudioPlayerBar } from "./audio-player-bar";
import { AlertTriangle, Check, Clock, FileAudio, Users, CheckCircle2, Loader2, Play, Volume2 } from "lucide-react";

const commonAudioSteps = [
  {
    number: "01",
    title: "Đã nhận tệp",
    description: "Tệp video hoặc audio gốc được kiểm tra và lưu lại để đối chiếu.",
    assetKind: "ORIGINAL_MEDIA",
  },
  {
    number: "02",
    title: "Giảm vọng & âm phòng",
    description: "Lọc dải âm gây ù vọng và nén động học để giọng nói rõ hơn.",
    assetKind: "ECHO_REDUCED_AUDIO",
  },
  {
    number: "03",
    title: "Khử nhiễu nền",
    description: "Giảm nhiễu nền liên tục bằng bộ lọc phổ của FFmpeg.",
    assetKind: "NOISE_REDUCED_AUDIO",
  },
  {
    number: "04",
    title: "Lọc khoảng lặng & VAD",
    description: "Tạo bản nghe tham khảo và mốc giọng nói; không dùng bản đã gate để làm mất các âm tiết nhỏ khi nhận dạng.",
    assetKind: "VOICE_ACTIVITY_AUDIO",
  },
  {
    number: "05",
    title: "Chuẩn hóa audio cuối",
    description: "Chuẩn hóa thành mono 16 kHz PCM trước khi chuyển giọng nói thành văn bản.",
    assetKind: "NORMALIZED_AUDIO",
  },
];

const videoExtractionStep = {
  number: "02",
  title: "Tách audio khỏi video",
  description: "Tách phần audio khỏi video và đưa về PCM mono để các bộ lọc xử lý ổn định.",
  assetKind: "DECODED_AUDIO",
};

/** Cho xem từng bước xử lý và các phiên bản audio. */
export function AudioProcessingPanel({ fixture, duration }: { fixture: MeetingFixture; duration: number }) {
  const minutes = Math.floor(duration / 60);
  const seconds = Math.floor(duration % 60).toString().padStart(2, "0");
  const speakerCount = new Set(
    fixture.transcript.map((row) => row.speakerLabel.split(" · ")[0])
  ).size;
  const assets = fixture.assets ?? [];
  const assetByKind = new Map(assets.map((asset) => [asset.kind, asset]));
  const isVideo = fixture.mediaKind === "VIDEO";
  const processingSteps = isVideo
    ? [commonAudioSteps[0], videoExtractionStep, ...commonAudioSteps.slice(1)]
    : commonAudioSteps;
  const hasOriginalAudio = assetByKind.has("ORIGINAL_MEDIA");
  const isLiveRecording = fixture.status === "RECORDING";
  const liveAsrRunning = fixture.transcriptPreview?.processingStatus === "RUNNING";
  const ready = assetByKind.has("NORMALIZED_AUDIO") || fixture.status === "TRANSCRIPT_READY" || fixture.status === "VERIFIED_READY" || fixture.status === "EXPORTED";
  const failed = fixture.pipelineStages?.some((stage) =>
    stage.status === "FAILED" && (stage.stage === "MEDIA_INGESTION" || stage.stage.startsWith("AUDIO_PREPROCESSING"))) ?? false;
  const missingOriginal = ready && !assetByKind.has("ORIGINAL_MEDIA");
  const waitingForAudio = !hasOriginalAudio && !failed && !missingOriginal && !isLiveRecording;
  const completedSteps = processingSteps.filter((step) => assetByKind.has(step.assetKind)).length;
  const activeStepIndex = hasOriginalAudio ? processingSteps.findIndex((step) => !assetByKind.has(step.assetKind)) : -1;
  const hasStageAudio = processingSteps.some((step) => step.assetKind !== "ORIGINAL_MEDIA" && assetByKind.get(step.assetKind)?.downloadUrl);
  const liveSteps = [
    {
      key: "capture",
      title: "Thu âm trực tiếp",
      description: "Đang thu microphone và âm thanh cuộc họp đã chọn vào luồng âm thanh liên tục.",
      status: "RUNNING",
      label: "Đang thu",
    },
    {
      key: "browser-dsp",
      title: "Tiền xử lý microphone",
      description: "Trình duyệt áp dụng khử vọng, khử nhiễu và cân mức cho microphone trong lúc thu.",
      status: "RUNNING",
      label: "Đang xử lý",
    },
    {
      key: "asr",
      title: "Nhận dạng lời nói (ASR)",
      description: "Các đoạn âm thanh được gửi tuần tự tới ASR; spinner chỉ chạy trong lúc provider đang nhận dạng.",
      status: liveAsrRunning ? "RUNNING" : "PENDING",
      label: liveAsrRunning ? "Đang xử lý" : "Chờ đoạn tiếp theo",
    },
  ];

  return (
    <section className="tab-view audio-processing-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Quy trình tự động</span>
          <h2>Quy trình xử lý âm thanh</h2>
          <p>{isLiveRecording
            ? "Theo dõi các bước thực sự chạy trên luồng ghi âm trực tiếp."
            : isVideo
            ? "Nghe lại kết quả từ video gốc sau từng bước tách và làm sạch audio trước khi chuyển thành văn bản."
            : "Nghe lại kết quả từ audio đầu vào sau từng bước làm sạch trước khi chuyển thành văn bản."}</p>
        </div>
        <span className="ready-label">
          <i /> {isLiveRecording ? "Đang xử lý trực tiếp" : waitingForAudio ? "Chưa bắt đầu" : `Đã hoàn tất ${completedSteps}/${processingSteps.length} bước`}
        </span>
      </div>

      {missingOriginal && (
        <div className="processing-banner is-error" role="alert">
          <span className="processing-banner-icon failed"><AlertTriangle size={14} /></span>
          <div>
            <strong>Thiếu tệp audio gốc</strong>
            <p>Cuộc họp đã hoàn tất nhưng kho lưu trữ không còn tệp audio gốc để phát hoặc đối chiếu.</p>
          </div>
        </div>
      )}

      <div className="processing-layout">
        <div className="processing-timeline">
          {isLiveRecording ? <>
            {liveSteps.map((step, index) => {
              const isActive = step.status === "RUNNING";
              return (
                <article className={`processing-step ${isActive ? "is-active" : "is-pending"} ${step.key === "capture" ? "live-audio-capture-step" : "live-audio-stage"}`} data-status={step.status} key={step.key}>
                  <div className="processing-step-marker">
                    <span>{isActive ? <Loader2 size={16} className="animate-spin" /> : <Clock size={14} />}</span>
                    {index < liveSteps.length - 1 && <i />}
                  </div>
                  <div className="processing-step-content">
                    <div className="processing-step-heading">
                      <h3>{step.title}</h3>
                      <span className={`processing-result ${isActive ? "is-active" : "is-pending"}`}>
                        {isActive && <Loader2 size={11} className="animate-spin" style={{ marginRight: "4px", verticalAlign: "-2px" }} />}
                        {step.label}
                      </span>
                    </div>
                    <p>{step.description}</p>
                  </div>
                </article>
              );
            })}
            <p className="processing-live-note">Audio trung gian của các bước FFmpeg (VAD, chuẩn hóa và bộ lọc toàn tệp) được tạo sau khi dừng ghi; luồng trực tiếp vẫn được gửi sang ASR.</p>
          </> : processingSteps.map((step, index) => {
            const asset = assetByKind.get(step.assetKind);
            const isComplete = Boolean(asset);
            const isActive = hasOriginalAudio && !isComplete && index === activeStepIndex && !failed && !missingOriginal && !ready;
            const isFailed = failed && !isComplete && index === activeStepIndex;
            return (
            <article className={`processing-step ${isComplete ? "is-complete" : isFailed ? "is-failed" : isActive ? "is-active" : ""}`} key={step.assetKind}>
              <div className="processing-step-marker">
                <span>
                  {isComplete ? (
                    <Check size={12} />
                  ) : (
                    step.number
                  )}
                </span>
                {index < processingSteps.length - 1 && <i />}
              </div>
              <div className="processing-step-content">
                <div className="processing-step-heading">
                  <h3>{step.title}</h3>
                  <span className={`processing-result ${isFailed ? "is-failed" : isActive ? "is-active" : !isComplete ? "is-pending" : ""}`}>
                    {isActive && <Loader2 size={11} className="animate-spin" style={{ marginRight: "4px", verticalAlign: "-2px" }} />}
                    {isComplete && <CheckCircle2 size={11} style={{ marginRight: "3px", display: "inline" }} />}
                    {isComplete ? "Đã xong" : missingOriginal ? "Không có dữ liệu" : isFailed ? "Gặp lỗi" : isActive ? "Đang xử lý" : "Chờ xử lý"}
                  </span>
                </div>
                <p>{step.description}</p>
                {asset?.downloadUrl && step.assetKind !== "PEAKS" && (
                  <div className="processing-audio-result">
                    <div className="processing-audio-label"><Volume2 size={14} /> Nghe audio sau bước này</div>
                    <AudioPlayerBar
                      playerId={`meeting-audio-${step.assetKind.toLowerCase()}`}
                      preload="none"
                      variant="compact"
                      initialDuration={duration}
                      audioUrl={asset.downloadUrl}
                      label={step.title}
                      onRetryAudio={async () => {
                        const refreshed = await api.listAssets(fixture.id);
                        return refreshed.find((item) => item.objectKey === asset.objectKey)?.downloadUrl ?? undefined;
                      }}
                    />
                  </div>
                )}
                {!asset && isActive && (
                  <span className="processing-audio-pending"><Loader2 size={12} className="animate-spin" /> Đang tạo bản audio trung gian...</span>
                )}
                {isFailed && <span className="processing-audio-pending is-failed" role="alert"><AlertTriangle size={12} /> Không tạo được audio ở bước này.</span>}
              </div>
            </article>
            );
          })}
        </div>

        <aside className="processing-summary">
          <span className="eyebrow">Thông tin tệp âm thanh</span>
          <h3>{fixture.title}</h3>
          <dl>
            <div>
              <dt style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <Clock size={12} /> Thời lượng
              </dt>
              <dd>
                {duration > 0 ? `${minutes}:${seconds}` : "Chưa xác định"}
              </dd>
            </div>
            <div>
              <dt style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <FileAudio size={12} /> Số đoạn thoại
              </dt>
              <dd>{fixture.transcript.length} đoạn</dd>
            </div>
            <div>
              <dt style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <Users size={12} /> Số người nói
              </dt>
              <dd>{speakerCount} người</dd>
            </div>
            <div>
              <dt style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <CheckCircle2 size={12} /> Trạng thái
              </dt>
              <dd style={{ color: failed ? "var(--danger)" : ready ? "var(--success)" : "var(--muted)" }}>
                {missingOriginal ? "Thiếu audio gốc" : failed ? "Gặp lỗi khi xử lý âm thanh" : isLiveRecording ? "Đang xử lý trực tiếp" : !hasOriginalAudio ? "Chờ audio đầu vào" : ready ? "Sẵn sàng sử dụng" : "Đang xử lý"}
              </dd>
            </div>
          </dl>
          <div className="processing-audio-note">
            <Play size={13} />
            {!hasOriginalAudio
              ? "Audio từng bước sẽ xuất hiện sau khi bạn ghi âm hoặc tải tệp lên."
              : hasStageAudio
                ? "Mỗi bước đã có một file audio riêng để so sánh."
                : "Audio từng bước sẽ xuất hiện khi worker xử lý xong."}
          </div>
        </aside>
      </div>
    </section>
  );
}
