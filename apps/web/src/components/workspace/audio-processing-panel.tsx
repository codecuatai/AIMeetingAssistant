import type { MeetingFixture } from "../../features/meetings/model";
import { Check, Clock, FileAudio, Users, CheckCircle2 } from "lucide-react";

const processingSteps = [
  {
    number: "01",
    title: "Đã nhận tệp",
    description: "Tệp video hoặc audio đã được kiểm tra tính toàn vẹn và lưu trữ an toàn.",
    result: "Đã nhận",
  },
  {
    number: "02",
    title: "Chuẩn hóa âm thanh",
    description: "Chuyển về audio mono 16 kHz và tạo dữ liệu âm thanh cuối cùng cho bước nhận dạng.",
    result: "Đã xong",
  },
];

export function AudioProcessingPanel({ fixture, duration }: { fixture: MeetingFixture; duration: number }) {
  const minutes = Math.floor(duration / 60);
  const seconds = Math.floor(duration % 60).toString().padStart(2, "0");
  const speakerCount = new Set(
    fixture.transcript.map((row) => row.speakerLabel.split(" · ")[0])
  ).size;
  const ready = fixture.status === "VERIFIED_READY" || fixture.status === "EXPORTED";
  const audioReady = [
    "PROCESSING_SPEECH",
    "ALIGNING_SPEAKERS",
    "EXTRACTING_LLM",
    "RAG_INDEXING",
    "VERIFIED_READY",
    "EXPORTED",
  ].includes(fixture.status);
  const completedSteps = ready || audioReady
    ? processingSteps.length
    : fixture.status === "UPLOADING" || fixture.status === "RECORDING"
      ? 1
      : 0;

  return (
    <section className="tab-view audio-processing-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Quy trình tự động</span>
          <h2>Quy trình xử lý âm thanh</h2>
          <p>Theo dõi các bước từ tệp ghi âm thô đến audio cuối cùng trước khi chuyển thành văn bản.</p>
        </div>
        <span className="ready-label">
          <i /> {ready ? "Đã hoàn tất 2/2 bước" : `Đang xử lý · ${fixture.status}`}
        </span>
      </div>

      <div className="processing-banner">
        <span className="processing-banner-icon">
          <Check size={14} />
        </span>
        <div>
          <strong>{ready ? "Âm thanh đã được chuẩn hóa hoàn tất" : "Worker đang chuẩn bị âm thanh"}</strong>
          <p>
            {ready
              ? "Audio cuối cùng đã sẵn sàng để chuyển sang bước nhận dạng giọng nói."
              : "Trang sẽ tự động cập nhật khi từng bước tiền xử lý hoàn thành."}
          </p>
        </div>
      </div>

      <div className="processing-layout">
        <div className="processing-timeline">
          {processingSteps.map((step, index) => (
            <article className="processing-step" key={step.number}>
              <div className="processing-step-marker">
                <span>
                  {index < completedSteps ? (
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
                  <span className="processing-result">
                    {index < completedSteps && <CheckCircle2 size={11} style={{ marginRight: "3px", display: "inline" }} />}
                    {index < completedSteps ? "Đã xong" : index === completedSteps && !ready ? "Đang xử lý" : "Chờ xử lý"}
                  </span>
                </div>
                <p>{step.description}</p>
              </div>
            </article>
          ))}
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
                {minutes}:{seconds}
              </dd>
            </div>
            <div>
              <dt style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                <FileAudio size={12} /> Số đoạn ghi âm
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
              <dd style={{ color: ready ? "var(--success)" : "var(--muted)" }}>
                {ready ? "Sẵn sàng sử dụng" : "Đang xử lý"}
              </dd>
            </div>
          </dl>
        </aside>
      </div>
    </section>
  );
}
