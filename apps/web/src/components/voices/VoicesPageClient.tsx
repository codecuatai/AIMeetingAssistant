/** Giao diện chính trang Thu âm mẫu và Quản lý danh bạ giọng nói nhân viên. */
"use client";

import { useState } from "react";
import { AudioLines } from "lucide-react";
import { VoiceDirectoryPanel } from "./VoiceDirectoryPanel";
import { VoiceEnrollmentRecorder } from "./VoiceEnrollmentRecorder";
import styles from "./Voices.module.css";

export function VoicesPageClient() {
  const [refreshSignal, setRefreshSignal] = useState(0);

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <div>
          <div className={styles.eyebrow}>
            <AudioLines size={14} />
            <span>Định danh người nói tự động</span>
          </div>
          <h1>Danh bạ giọng nói nhân viên</h1>
          <p>
            Nhân viên thu âm một đoạn giọng mẫu ngắn trước cuộc họp; quản lý nghe kiểm tra, gán tên thật và kích hoạt.
            Từ các cuộc họp tiếp theo, hệ thống sẽ tự động hiển thị tên nhân viên ở cả bản ghi trực tiếp và bản xử lý tệp.
          </p>
        </div>
      </header>

      <div className={styles.layout}>
        <VoiceEnrollmentRecorder onEnrolled={() => setRefreshSignal((prev) => prev + 1)} />
        <VoiceDirectoryPanel refreshSignal={refreshSignal} />
      </div>
    </main>
  );
}
