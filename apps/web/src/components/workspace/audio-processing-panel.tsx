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
    title: "Làm sạch âm thanh",
    description: "Giảm tạp âm môi trường và chuẩn hóa âm lượng giọng nói.",
    result: "Đã xong",
  },
  {
    number: "03",
    title: "Chuyển giọng nói thành chữ",
    description: "Nhận dạng tiếng Việt chính xác và đồng bộ mốc thời gian từng từ.",
    result: "Đã xong",
  },
  {
    number: "04",
    title: "Nhận diện người nói (Diarization)",
    description: "Tự động phân biệt các giọng nói khác nhau trong phòng họp.",
    result: "Đã xong",
  },
  {
    number: "05",
    title: "Tạo nội dung & trích xuất AI",
    description: "Tự động tổng hợp tóm tắt, việc cần làm và các điều đã thống nhất.",
    result: "Đã xong",
  },
];

export function AudioProcessingPanel({ fixture }: { fixture: MeetingFixture }) {
  const duration = fixture.transcript.at(-1)?.endTime ?? 0;
  const minutes = Math.floor(duration / 60);
  const seconds = Math.floor(duration % 60).toString().padStart(2, "0");
  const speakerCount = new Set(
    fixture.transcript.map((row) => row.speakerLabel.split(" · ")[0])
  ).size;

  return (
    <section className="tab-view audio-processing-view">
      <div className="content-heading">
        <div>
          <span className="eyebrow">Quy trình tự động</span>
          <h2>Quy trình xử lý âm thanh</h2>
          <p>Theo dõi từng bước từ tệp ghi âm thô đến nội dung văn bản hoàn chỉnh.</p>
        </div>
        <span className="ready-label">
          <i /> Đã hoàn tất 5/5 bước
        </span>
      </div>

      <div className="processing-banner">
        <span className="processing-banner-icon">
          <Check size={14} />
        </span>
        <div>
          <strong>Cuộc họp đã được xử lý xong hoàn toàn</strong>
          <p>
            Mô hình AI đã trích xuất đầy đủ biên bản. Bạn có thể mở các tab Bản ghi,
            Tóm tắt và Việc cần làm ở trên để xem chi tiết.
          </p>
        </div>
      </div>

      <div className="processing-layout">
        <div className="processing-timeline">
          {processingSteps.map((step, index) => (
            <article className="processing-step" key={step.number}>
              <div className="processing-step-marker">
                <span>
                  {index === processingSteps.length - 1 ? (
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
                    <CheckCircle2 size={11} style={{ marginRight: "3px", display: "inline" }} />
                    {step.result}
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
              <dd style={{ color: "var(--success)" }}>Sẵn sàng sử dụng</dd>
            </div>
          </dl>
        </aside>
      </div>
    </section>
  );
}
