/** Hiển thị trang tạo cuộc họp mới. */
import Link from "next/link";
import type { Route } from "next";
import { ArrowLeft } from "lucide-react";
import { AppShell } from "../../../components/layout/app-shell";
import { NewMeetingForm } from "../../../components/meetings/new-meeting-form";

/** Hiển thị biểu mẫu tạo cuộc họp. */
export default function NewMeetingPage() {
  return <AppShell><div className="new-meeting-shell"><header className="new-meeting-header"><div><Link className="back-link" href={"/meetings" as Route}><ArrowLeft size={16} /> Quay lại danh sách</Link><h1>Tạo cuộc họp</h1><p className="page-description">Bắt đầu một cuộc họp mới và để trợ lý giúp bạn ghi nhớ những điều quan trọng.</p></div><span className="header-help">Bạn có thể thay đổi thông tin sau</span></header><NewMeetingForm /></div></AppShell>;
}
