/** Trang tạo cuộc họp mới. */
import Link from "next/link";
import type { Route } from "next";
import { ArrowLeft } from "lucide-react";
import { AppShell } from "../../../components/layout/app-shell";
import { NewMeetingForm } from "../../../components/meetings/NewMeetingForm";
import styles from "../../../components/meetings/NewMeeting.module.css";

/** Khởi tạo cuộc họp mới từ tệp tải lên hoặc ghi âm trực tiếp. */
export default function NewMeetingPage() {
  return (
    <AppShell>
      <main className={styles.page}>
        <header className={styles.header}>
          <Link className={styles.backLink} href={"/meetings" as Route}>
            <ArrowLeft size={14} />
            <span>Quay lại danh sách cuộc họp</span>
          </Link>
          <h1 className={styles.title}>Tạo cuộc họp mới</h1>
          <p className={styles.subtitle}>
            Chọn nguồn âm thanh và đặt tên cuộc họp để bắt đầu bóc băng và lập biên bản.
          </p>
        </header>

        <NewMeetingForm />
      </main>
    </AppShell>
  );
}
