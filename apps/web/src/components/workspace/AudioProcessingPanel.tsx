/** Hiển thị tiến trình làm sạch âm thanh và các tệp trung gian để nghe đối chiếu. */
import type { MeetingFixture } from "../../features/meetings/model";
import { api } from "../../features/meetings/api";
import { AudioPlayerBar } from "./AudioPlayerBar";
import { AlertTriangle, Check, Clock, Loader2 } from "lucide-react";
import styles from "./Workspace.module.css";

const commonAudioSteps = [
  {
    number: "01",
    title: "Tiếp nhận tệp nguồn",
    description: "Kiểm tra định dạng và lưu bản gốc làm căn cứ đối chiếu.",
    assetKind: "ORIGINAL_MEDIA",
  },
  {
    number: "02",
    title: "Giảm tiếng vang phòng",
    description: "Lọc dải tần gây ù và cân bằng mức âm để giọng nói rõ ràng hơn.",
    assetKind: "ECHO_REDUCED_AUDIO",
  },
  {
    number: "03",
    title: "Khử nhiễu nền",
    description: "Giảm tạp âm cố định như tiếng quạt hoặc tiếng ồn môi trường.",
    assetKind: "NOISE_REDUCED_AUDIO",
  },
  {
    number: "04",
    title: "Đánh dấu vùng có giọng nói",
    description: "Nhận diện đoạn có tiếng nói mà không cắt mất các âm tiết nhỏ.",
    assetKind: "VOICE_ACTIVITY_AUDIO",
  },
  {
    number: "05",
    title: "Chuẩn hóa âm thanh cuối",
    description: "Đưa về định dạng chuẩn ổn định trước khi chuyển thành văn bản.",
    assetKind: "NORMALIZED_AUDIO",
  },
];

const videoExtractionStep = {
  number: "02",
  title: "Tách luồng tiếng từ video",
  description: "Trích xuất riêng phần âm thanh từ tệp video để xử lý sạch hơn.",
  assetKind: "DECODED_AUDIO",
};

/** Trình bày từng bước xử lý âm thanh và phát thử kết quả từng giai đoạn. */
export function AudioProcessingPanel({
  fixture,
  duration,
}: {
  fixture: MeetingFixture;
  duration: number;
}) {
  const minutes = Math.floor(duration / 60);
  const seconds = Math.floor(duration % 60)
    .toString()
    .padStart(2, "0");
  const speakerCount = new Set(
    fixture.transcript
      .map((row) => row.speakerLabel.split(" · ")[0])
      .filter((label) => label !== "SPEAKER_UNKNOWN"),
  ).size;
  const assets = fixture.assets ?? [];
  const assetByKind = new Map(assets.map((asset) => [asset.kind, asset]));
  const isVideo = fixture.mediaKind === "VIDEO";
  const processingSteps = isVideo
    ? [commonAudioSteps[0], videoExtractionStep, ...commonAudioSteps.slice(1)]
    : commonAudioSteps;

  const hasOriginalAudio = assetByKind.has("ORIGINAL_MEDIA");
  const isLiveRecording = fixture.status === "RECORDING";
  const liveSpeechRunning = fixture.transcriptPreview?.processingStatus === "RUNNING";
  const ready =
    assetByKind.has("NORMALIZED_AUDIO") ||
    fixture.status === "TRANSCRIPT_READY" ||
    fixture.status === "VERIFIED_READY" ||
    fixture.status === "EXPORTED";
  const failed =
    fixture.pipelineStages?.some(
      (stage) =>
        stage.status === "FAILED" &&
        (stage.stage === "MEDIA_INGESTION" || stage.stage.startsWith("AUDIO_PREPROCESSING")),
    ) ?? false;
  const missingOriginal = ready && !assetByKind.has("ORIGINAL_MEDIA");
  const waitingForAudio = !hasOriginalAudio && !failed && !missingOriginal && !isLiveRecording;
  const completedSteps = processingSteps.filter((step) => assetByKind.has(step.assetKind)).length;
  const activeStepIndex = hasOriginalAudio
    ? processingSteps.findIndex((step) => !assetByKind.has(step.assetKind))
    : -1;

  const liveSteps = [
    {
      key: "capture",
      title: "Thu âm trực tiếp",
      description: "Đang nhận luồng âm thanh liên tục từ thiết bị đã chọn.",
      running: true,
      label: "Đang thu",
    },
    {
      key: "browser-dsp",
      title: "Lọc nhiễu trực tiếp trên trình duyệt",
      description: "Khử tiếng vọng và cân chỉnh âm lượng microphone trong lúc thu.",
      running: true,
      label: "Đang xử lý",
    },
    {
      key: "speech",
      title: "Chuyển lời nói thành văn bản",
      description: "Từng đoạn âm thanh được gửi lên máy chủ để hiển thị câu thoại theo thời gian thực.",
      running: liveSpeechRunning,
      label: liveSpeechRunning ? "Đang nhận dạng" : "Chờ đoạn tiếp theo",
    },
  ];

  return (
    <section aria-label="Tiến trình xử lý âm thanh">
      <div className={styles.paneHeader}>
        <div>
          <h2>Xử lý & làm sạch âm thanh</h2>
          <p>
            {isLiveRecording
              ? "Theo dõi các bước đang chạy song song trong phiên ghi âm trực tiếp."
              : "So sánh chất lượng âm thanh qua từng bước xử lý trước khi hệ thống chuyển thành bản ghi."}
          </p>
        </div>
        <span className="status-badge is-neutral mono-num">
          {isLiveRecording
            ? "Đang xử lý trực tiếp"
            : waitingForAudio
              ? "Chưa bắt đầu"
              : `${completedSteps}/${processingSteps.length} bước`}
        </span>
      </div>

      {missingOriginal && (
        <div className={`${styles.stageHint} ${styles.isFailed}`} role="alert" style={{ marginBottom: 16 }}>
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <AlertTriangle size={14} />
            Cuộc họp đã hoàn tất nhưng tệp âm thanh gốc không còn trong kho lưu trữ.
          </span>
        </div>
      )}

      <div className={styles.processingGrid}>
        <div className={styles.timeline}>
          {isLiveRecording ? (
            <>
              {liveSteps.map((step) => (
                <article
                  key={step.key}
                  className={`${styles.stepCard} ${step.running ? styles.active : ""}`}
                >
                  <div className={styles.stepMarker}>
                    {step.running ? <Loader2 size={13} className="animate-spin" /> : <Clock size={13} />}
                  </div>
                  <div>
                    <div className={styles.stepHead}>
                      <h3>{step.title}</h3>
                      <span className={`status-badge ${step.running ? "is-accent" : "is-neutral"}`}>
                        {step.label}
                      </span>
                    </div>
                    <p className={styles.stepDesc} style={{ marginBottom: 0 }}>
                      {step.description}
                    </p>
                  </div>
                </article>
              ))}
              <p style={{ margin: 0, fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
                Các tệp âm thanh trung gian đầy đủ sẽ được tạo tự động ngay sau khi bạn bấm Dừng & lưu.
              </p>
            </>
          ) : (
            processingSteps.map((step, index) => {
              const asset = assetByKind.get(step.assetKind);
              const isComplete = Boolean(asset);
              const isActive =
                hasOriginalAudio &&
                !isComplete &&
                index === activeStepIndex &&
                !failed &&
                !missingOriginal &&
                !ready;
              const isFailed = failed && !isComplete && index === activeStepIndex;

              return (
                <article
                  key={step.assetKind}
                  className={`${styles.stepCard} ${isComplete ? styles.complete : isFailed ? styles.failed : isActive ? styles.active : ""}`}
                >
                  <div className={styles.stepMarker}>
                    {isComplete ? (
                      <Check size={13} />
                    ) : isActive ? (
                      <Loader2 size={13} className="animate-spin" />
                    ) : (
                      <span>{index + 1}</span>
                    )}
                  </div>
                  <div>
                    <div className={styles.stepHead}>
                      <h3>{step.title}</h3>
                      <span
                        className={`status-badge ${
                          isComplete
                            ? "is-ok"
                            : isFailed
                              ? "is-err"
                              : isActive
                                ? "is-accent"
                                : "is-neutral"
                        }`}
                      >
                        {isComplete
                          ? "Đã xong"
                          : missingOriginal
                            ? "Không có dữ liệu"
                            : isFailed
                              ? "Gặp lỗi"
                              : isActive
                                ? "Đang xử lý"
                                : "Đang chờ"}
                      </span>
                    </div>

                    <p className={styles.stepDesc}>{step.description}</p>

                    {asset?.downloadUrl && step.assetKind !== "PEAKS" && (
                      <AudioPlayerBar
                        playerId={`meeting-audio-${step.assetKind.toLowerCase()}`}
                        preload="none"
                        variant="compact"
                        initialDuration={duration}
                        audioUrl={asset.downloadUrl}
                        label={step.title}
                        onRetryAudio={async () => {
                          const refreshed = await api.listAssets(fixture.id);
                          return (
                            refreshed.find((item) => item.objectKey === asset.objectKey)
                              ?.downloadUrl ?? undefined
                          );
                        }}
                      />
                    )}

                    {!asset && isActive && (
                      <span style={{ fontSize: "var(--text-xs)", color: "var(--accent-primary)" }}>
                        Đang tạo tệp âm thanh ở bước này...
                      </span>
                    )}
                    {isFailed && (
                      <span role="alert" style={{ fontSize: "var(--text-xs)", color: "var(--status-err)" }}>
                        Không tạo được tệp âm thanh ở bước này.
                      </span>
                    )}
                  </div>
                </article>
              );
            })
          )}
        </div>

        <aside className={styles.summaryAside} aria-label="Thông số âm thanh">
          <h3>Thông số tệp hiện tại</h3>
          <dl className={styles.summaryList}>
            <div>
              <dt>Thời lượng</dt>
              <dd className="mono-num">
                {duration > 0 ? `${minutes}:${seconds}` : "Chưa xác định"}
              </dd>
            </div>
            <div>
              <dt>Số đoạn thoại</dt>
              <dd className="mono-num">{fixture.transcript.length}</dd>
            </div>
            <div>
              <dt>Số người nói</dt>
              <dd className="mono-num">{speakerCount}</dd>
            </div>
            <div>
              <dt>Tình trạng</dt>
              <dd
                style={{
                  color: failed
                    ? "var(--status-err)"
                    : ready
                      ? "var(--status-ok)"
                      : "var(--ink-secondary)",
                }}
              >
                {missingOriginal
                  ? "Thiếu bản gốc"
                  : failed
                    ? "Có lỗi xử lý"
                    : isLiveRecording
                      ? "Đang thu trực tiếp"
                      : !hasOriginalAudio
                        ? "Chờ tệp nguồn"
                        : ready
                          ? "Đã sẵn sàng"
                          : "Đang xử lý"}
              </dd>
            </div>
          </dl>
        </aside>
      </div>
    </section>
  );
}
