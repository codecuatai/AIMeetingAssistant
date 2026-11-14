/** Hiển thị thông báo trạng thái ngắn không chặn thao tác. */
"use client";

import { AlertCircle, CheckCircle2, X } from "lucide-react";
import styles from "./Toast.module.css";

interface ToastProps {
  message: string | null;
  tone?: "success" | "error";
  onDismiss?: () => void;
}

/** Thông báo phản hồi thao tác người dùng. */
export function Toast({ message, tone = "success", onDismiss }: ToastProps) {
  if (!message) return null;

  return (
    <div
      className={`${styles.toast} ${tone === "error" ? styles.isError : ""}`}
      role={tone === "error" ? "alert" : "status"}
      aria-live="polite"
    >
      <span className={styles.icon} aria-hidden="true">
        {tone === "error" ? (
          <AlertCircle size={16} />
        ) : (
          <CheckCircle2 size={16} color="var(--status-ok)" />
        )}
      </span>
      <span>{message}</span>
      {onDismiss && (
        <button type="button" className={styles.close} onClick={onDismiss} aria-label="Đóng thông báo">
          <X size={14} />
        </button>
      )}
    </div>
  );
}
