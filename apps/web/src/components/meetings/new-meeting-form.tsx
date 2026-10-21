/** Thu thập metadata và media khi tạo cuộc họp. */
"use client";

import { useRouter } from "next/navigation";
import type { Route } from "next";
import { useState, type DragEvent, type FormEvent } from "react";
import {
  Upload,
  Mic,
  Check,
  FileAudio,
  X,
  AlertTriangle,
  Shield,
  ArrowRight,
  Loader2,
} from "lucide-react";
import { api } from "../../features/meetings/api";

/** Định nghĩa dữ liệu meeting source truyền giữa các thành phần. */
type MeetingSource = "upload" | "record";

const MAX_FILE_SIZE = 200 * 1024 * 1024;

/** Đổi kích thước byte sang chuỗi hiển thị. */
function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Chuyển thời gian địa phương ở Việt Nam sang chuỗi ISO. */
function toVietnamIso(value: string): string {
  const withSeconds = value.length === 16 ? `${value}:00` : value;
  return new Date(`${withSeconds}+07:00`).toISOString();
}

/** Tạo giá trị thời gian mặc định cho cuộc họp mới. */
function defaultVietnamDateTime(): string {
  const now = new Date();
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(now).reduce<Record<string, string>>((result, part) => {
    result[part.type] = part.value;
    return result;
  }, {});
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

/** Tạo cuộc họp và tải media đã chọn lên backend. */
export function NewMeetingForm() {
  const router = useRouter();
  const [title, setTitle] = useState("Sprint 14 Review & Auth Hotfix");
  const [mode, setMode] = useState<MeetingSource>("upload");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [anchorDatetime, setAnchorDatetime] = useState(defaultVietnamDateTime);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  /** Kiểm tra tệp được chọn trước khi dùng làm media cuộc họp. */
  function acceptFile(file: File | undefined) {
    if (!file) return;
    if (!file.type.startsWith("audio/") && !file.type.startsWith("video/")) {
      setError("Vui lòng chọn một tệp video hoặc audio hợp lệ.");
      return;
    }
    if (file.size > MAX_FILE_SIZE) {
      setError("Tệp quá lớn. Vui lòng chọn tệp nhỏ hơn 200 MB.");
      return;
    }
    setError("");
    setSelectedFile(file);
  }

  /** Nhận tệp kéo thả và áp dụng kiểm tra đầu vào. */
  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragActive(false);
    acceptFile(event.dataTransfer.files[0]);
  }

  /** Tạo cuộc họp rồi chuyển đến trang ghi âm trực tiếp. */
  async function openRealtimeMeeting() {
    if (isSubmitting) return;
    if (!title.trim()) {
      setError("Vui lòng nhập tên cuộc họp.");
      return;
    }
    setMode("record");
    setIsSubmitting(true);
    setError("");
    try {
      const meeting = await api.createMeeting({
        title: title.trim(),
        anchorDatetime: toVietnamIso(anchorDatetime),
        operationalMode: "REALTIME_STREAMING",
      });
      router.push(`/meetings/${meeting.meetingId}` as Route);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể mở cuộc họp trực tiếp");
      setIsSubmitting(false);
    }
  }

  /** Tạo cuộc họp và gửi tệp media nếu đã chọn. */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) {
      setError("Vui lòng nhập tên cuộc họp.");
      return;
    }
    if (mode === "upload" && !selectedFile) {
      setError("Hãy chọn video hoặc audio của cuộc họp trước khi tiếp tục.");
      return;
    }
    if (mode === "record") {
      await openRealtimeMeeting();
      return;
    }

    setIsSubmitting(true);
    setError("");
    try {
      const meeting = await api.createMeeting({
        title: title.trim(),
        anchorDatetime: toVietnamIso(anchorDatetime),
        operationalMode: "HYBRID_AUDIT",
      });
      const file = selectedFile;
      if (!file) throw new Error("Hãy chọn tệp audio hoặc video trước khi tiếp tục.");
      await api.uploadAsset(meeting.meetingId, file);
      await api.dispatchPipeline(meeting.meetingId);
      router.push(`/meetings/${meeting.meetingId}` as Route);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Không thể tạo cuộc họp");
      setIsSubmitting(false);
    }
  }

  return (
    <form className="new-meeting-page" onSubmit={submit}>
      <div className="creation-grid">
        <section className="upload-card">
          <div className="creation-heading">
            <span className="step-number">BƯỚC 1</span>
            <h2>Chọn nội dung cuộc họp</h2>
            <p>Tải video hoặc audio lên để tạo bản ghi và tóm tắt sau cuộc họp.</p>
          </div>

          <div
            className="source-switch"
            role="radiogroup"
            aria-label="Cách đưa nội dung vào cuộc họp"
          >
            <button
              type="button"
              role="radio"
              aria-checked={mode === "upload"}
              className={`source-option ${mode === "upload" ? "selected" : ""}`}
              onClick={() => {
                setMode("upload");
                setError("");
              }}
            >
              <span className="source-option-icon">
                <Upload size={16} />
              </span>
              <span>
                <strong>Tải video hoặc audio</strong>
                <small>Phù hợp khi cuộc họp đã kết thúc</small>
              </span>
              <span className="source-check">
                {mode === "upload" && <Check size={16} />}
              </span>
            </button>

            <button
              type="button"
              role="radio"
              aria-checked={mode === "record"}
              className={`source-option ${mode === "record" ? "selected" : ""}`}
              onClick={() => {
                setMode("record");
                setError("");
              }}
            >
              <span className="source-option-icon">
                <Mic size={16} />
              </span>
              <span>
                <strong>Ghi âm trực tiếp</strong>
                <small>Ghi lại ngay khi cuộc họp bắt đầu</small>
              </span>
              <span className="source-check">
                {mode === "record" && <Check size={16} />}
              </span>
            </button>
          </div>

          {mode === "upload" ? (
            <>
              <label
                className={`upload-dropzone ${dragActive ? "drag-active" : ""}`}
                onDragOver={(event) => {
                  event.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={handleDrop}
              >
                <input
                  type="file"
                  accept="audio/*,video/*"
                  onChange={(event) => acceptFile(event.target.files?.[0])}
                />
                <span className="upload-cloud">
                  <Upload size={24} />
                </span>
                <strong>Kéo video hoặc audio vào đây</strong>
                <span>
                  hoặc <u>chọn tệp từ máy tính</u>
                </span>
                <small>Hỗ trợ MP4, MP3, WAV, M4A, WebM, OGG · Tối đa 200 MB</small>
              </label>

              {selectedFile && (
                <div className="selected-file">
                  <span className="file-icon">
                    <FileAudio size={16} />
                  </span>
                  <div>
                    <strong>{selectedFile.name}</strong>
                    <small>{formatFileSize(selectedFile.size)} · Sẵn sàng xử lý</small>
                  </div>
                  <button
                    type="button"
                    aria-label="Bỏ tệp đã chọn"
                    onClick={() => setSelectedFile(null)}
                  >
                    <X size={18} />
                  </button>
                </div>
              )}
            </>
          ) : (
            <div className="record-card">
              <span className="record-icon">
                <Mic size={18} />
              </span>
              <div>
                <strong>Sẵn sàng ghi âm trực tiếp</strong>
                <p>Nhấn “Bắt đầu ghi âm” để mở cuộc họp. Bạn có thể thu microphone và âm thanh từ tab/cửa sổ cuộc họp. Sau khi dừng, bản ghi âm sẽ được lưu trước rồi mới chuyển sang các bước xử lý.</p>
                <div className="record-guidance">
                  <span><Check size={13} /> Cho phép microphone khi trình duyệt hỏi</span>
                  <span><Check size={13} /> Chọn tab/cửa sổ và bật chia sẻ âm thanh</span>
                </div>
              </div>
            </div>
          )}

          {error && (
            <p className="form-error" role="alert">
              <AlertTriangle size={14} /> {error}
            </p>
          )}
        </section>

        <aside className="meeting-details-card">
          <div className="creation-heading">
            <span className="step-number">BƯỚC 2</span>
            <h2>Thông tin cuộc họp</h2>
            <p>Giúp bạn tìm lại cuộc họp dễ dàng sau này.</p>
          </div>

          <label className="field-label" htmlFor="meeting-title">
            Tên cuộc họp
            <input
              id="meeting-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              required
              placeholder="Ví dụ: Sprint 14 Planning & Demo"
            />
          </label>

          <label className="field-label" htmlFor="meeting-date">
            Thời gian bắt đầu (giờ Việt Nam)
            <input
              id="meeting-date"
              type="datetime-local"
              value={anchorDatetime}
              onChange={(event) => setAnchorDatetime(event.target.value)}
            />
          </label>

          <div className="privacy-note">
            <span>
              <Shield size={16} />
            </span>
            <div>
              <strong>Riêng tư và an toàn</strong>
              <p>Tệp âm thanh của bạn được mã hóa an toàn và chỉ xử lý nội bộ.</p>
            </div>
          </div>

          <div className="form-actions">
            <button
              type="button"
              className="button button-ghost"
              onClick={() => router.push("/meetings" as Route)}
            >
              Hủy
            </button>
            <button
              className="button button-primary"
              type="submit"
              disabled={isSubmitting}
            >
              {isSubmitting ? (
                <>
                  <Loader2 size={14} className="animate-spin" /> Đang chuẩn bị...
                </>
              ) : (
                <>
                  {mode === "record" ? "Bắt đầu ghi âm" : "Tiếp tục"} <ArrowRight size={14} />
                </>
              )}
            </button>
          </div>
        </aside>
      </div>
    </form>
  );
}
