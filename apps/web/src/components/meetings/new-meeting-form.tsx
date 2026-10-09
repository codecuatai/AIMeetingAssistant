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

type MeetingSource = "upload" | "record";

const MAX_FILE_SIZE = 200 * 1024 * 1024;

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function NewMeetingForm() {
  const router = useRouter();
  const [title, setTitle] = useState("Sprint 14 Review & Auth Hotfix");
  const [mode, setMode] = useState<MeetingSource>("upload");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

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

  function handleDrop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault();
    setDragActive(false);
    acceptFile(event.dataTransfer.files[0]);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim()) {
      setError("Vui lòng nhập tên cuộc họp.");
      return;
    }
    if (mode === "upload" && !selectedFile) {
      setError("Hãy chọn video hoặc audio của cuộc họp trước khi tiếp tục.");
      return;
    }

    setIsSubmitting(true);
    // Smooth transition simulation to workspace
    setTimeout(() => {
      router.push("/meetings/mtg_sprint14_auth_hotfix" as Route);
    }, 400);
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
                <small>Hỗ trợ MP4, MOV, AVI, MP3, WAV, M4A · Tối đa 200 MB</small>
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
                <p>
                  Ở bước tiếp theo, bạn có thể cho phép trình duyệt truy cập microphone
                  và bắt đầu ghi âm cuộc họp theo thời gian thực.
                </p>
              </div>
              <span className="record-note">Chưa bắt đầu</span>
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

          <div className="form-grid">
            <label className="field-label" htmlFor="meeting-date">
              Thời gian bắt đầu
              <input
                id="meeting-date"
                type="datetime-local"
                defaultValue="2026-10-06T14:00"
              />
            </label>
            <label className="field-label" htmlFor="meeting-timezone">
              Múi giờ
              <select id="meeting-timezone" defaultValue="Asia/Bangkok">
                <option value="Asia/Bangkok">Asia/Bangkok (GMT+7)</option>
                <option value="Asia/Ho_Chi_Minh">Asia/Ho_Chi_Minh (GMT+7)</option>
                <option value="UTC">UTC (GMT+0)</option>
              </select>
            </label>
          </div>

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
                  Tiếp tục <ArrowRight size={14} />
                </>
              )}
            </button>
          </div>
        </aside>
      </div>
    </form>
  );
}
