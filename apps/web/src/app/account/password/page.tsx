/** Trang đổi mật khẩu cho nhân viên (hỗ trợ cả đổi chủ động và bắt buộc lần đăng nhập đầu). */
"use client";

import React, { useEffect, useState } from "react";
import type { Route } from "next";
import { useRouter } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  LogOut,
  ShieldAlert,
} from "lucide-react";
import { AppShell } from "../../../components/layout/app-shell";
import { useAuth } from "../../../features/auth/auth-context";

export default function ChangePasswordPage() {
  const router = useRouter();
  const { user, isAuthenticated, isLoading, changePassword, logout } = useAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCurrent, setShowCurrent] = useState(false);
  const [showNew, setShowNew] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      router.replace("/login?redirect=/account/password" as Route);
    }
  }, [isLoading, isAuthenticated, router]);

  if (isLoading) {
    return (
      <div className="auth-guard-screen">
        <div className="auth-guard-card" role="status">
          <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
          <span>Đang kiểm tra phiên làm việc...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return null;
  }

  const isForced = Boolean(user.mustChangePassword);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    setSuccessNotice(null);

    if (!currentPassword || !newPassword || !confirmPassword) {
      setError("Vui lòng điền đầy đủ các trường mật khẩu.");
      return;
    }
    if (newPassword.length < 8) {
      setError("Mật khẩu mới phải có ít nhất 8 ký tự.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Mật khẩu xác nhận không khớp với mật khẩu mới.");
      return;
    }
    if (newPassword === currentPassword) {
      setError("Mật khẩu mới không được trùng với mật khẩu hiện tại.");
      return;
    }

    setSubmitting(true);
    try {
      const updatedUser = await changePassword({
        currentPassword,
        newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      if (isForced) {
        if (updatedUser.voiceEnrollmentRequired && !updatedUser.voiceEnrollmentCompleted) {
          router.replace("/onboarding/voice" as Route);
        } else {
          router.replace("/projects" as Route);
        }
        return;
      }
      setSuccessNotice("Đã đổi mật khẩu thành công. Bạn có thể tiếp tục sử dụng hệ thống.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể đổi mật khẩu. Vui lòng thử lại.");
    } finally {
      setSubmitting(false);
    }
  };

  const formCard = (
    <div
      style={{
        width: "100%",
        maxWidth: 500,
        margin: isForced ? "0 auto" : "24px auto",
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--hairline)",
        borderRadius: "var(--radius-md)",
        padding: "var(--space-6)",
        display: "grid",
        gap: "var(--space-4)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <KeyRound size={20} color="var(--accent-primary)" />
        <div>
          <h1
            style={{
              margin: 0,
              fontFamily: "var(--font-serif)",
              fontSize: "var(--text-xl)",
              color: "var(--ink-primary)",
            }}
          >
            {isForced ? "Đổi mật khẩu lần đầu" : "Đổi mật khẩu tài khoản"}
          </h1>
          <p style={{ margin: "2px 0 0", fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
            {user.displayName} · {user.email}
          </p>
        </div>
      </div>

      {isForced && (
        <div
          role="status"
          style={{
            display: "flex",
            gap: 10,
            padding: "10px 12px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid color-mix(in srgb, var(--accent-primary) 35%, transparent)",
            backgroundColor: "var(--accent-soft)",
            fontSize: "var(--text-xs)",
            color: "var(--ink-primary)",
          }}
        >
          <ShieldAlert size={16} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 1 }} />
          <span>
            Tài khoản của bạn đang dùng mật khẩu tạm do <strong>Admin doanh nghiệp</strong> cấp.
            Vui lòng đặt mật khẩu mới để kích hoạt đầy đủ quyền truy cập.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          style={{
            display: "flex",
            gap: 8,
            padding: "10px 12px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid var(--accent-signal-border)",
            backgroundColor: "var(--accent-signal-soft)",
            color: "var(--status-err)",
            fontSize: "var(--text-xs)",
          }}
        >
          <AlertCircle size={15} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error}</span>
        </div>
      )}

      {successNotice && (
        <div
          role="status"
          style={{
            display: "flex",
            gap: 8,
            padding: "10px 12px",
            borderRadius: "var(--radius-sm)",
            border: "1px solid color-mix(in srgb, var(--status-ok) 35%, transparent)",
            backgroundColor: "color-mix(in srgb, var(--status-ok) 10%, transparent)",
            color: "var(--status-ok)",
            fontSize: "var(--text-xs)",
          }}
        >
          <CheckCircle2 size={15} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{successNotice}</span>
        </div>
      )}

      <form onSubmit={(e) => void handleSubmit(e)} style={{ display: "grid", gap: 14 }} noValidate>
        <div className="field-group">
          <label className="field-label" htmlFor="current-password">
            {isForced ? "Mật khẩu tạm hiện tại" : "Mật khẩu hiện tại"}
          </label>
          <div style={{ position: "relative" }}>
            <input
              id="current-password"
              type={showCurrent ? "text" : "password"}
              autoComplete="current-password"
              required
              className="input-control"
              style={{ paddingRight: 38 }}
              placeholder="Nhập mật khẩu hiện tại"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              disabled={submitting}
            />
            <button
              type="button"
              onClick={() => setShowCurrent((prev) => !prev)}
              aria-label={showCurrent ? "Ẩn mật khẩu hiện tại" : "Hiện mật khẩu hiện tại"}
              style={{
                position: "absolute",
                right: 10,
                top: "50%",
                transform: "translateY(-50%)",
                background: "none",
                border: "none",
                color: "var(--ink-muted)",
                cursor: "pointer",
                padding: 4,
              }}
            >
              {showCurrent ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="new-password">
            Mật khẩu mới (tối thiểu 8 ký tự)
          </label>
          <div style={{ position: "relative" }}>
            <input
              id="new-password"
              type={showNew ? "text" : "password"}
              autoComplete="new-password"
              required
              minLength={8}
              className="input-control"
              style={{ paddingRight: 38 }}
              placeholder="Nhập mật khẩu mới"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              disabled={submitting}
            />
            <button
              type="button"
              onClick={() => setShowNew((prev) => !prev)}
              aria-label={showNew ? "Ẩn mật khẩu mới" : "Hiện mật khẩu mới"}
              style={{
                position: "absolute",
                right: 10,
                top: "50%",
                transform: "translateY(-50%)",
                background: "none",
                border: "none",
                color: "var(--ink-muted)",
                cursor: "pointer",
                padding: 4,
              }}
            >
              {showNew ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="confirm-password">
            Nhập lại mật khẩu mới
          </label>
          <input
            id="confirm-password"
            type={showNew ? "text" : "password"}
            autoComplete="new-password"
            required
            minLength={8}
            className="input-control"
            placeholder="Xác nhận mật khẩu mới"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            disabled={submitting}
          />
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: 10, marginTop: 4 }}>
          {isForced ? (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => {
                logout();
                router.replace("/login" as Route);
              }}
              disabled={submitting}
            >
              <LogOut size={14} />
              <span>Đăng xuất</span>
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => router.back()}
              disabled={submitting}
            >
              Quay lại
            </button>
          )}
          <button
            type="submit"
            className="btn btn-primary btn-sm"
            disabled={submitting || !currentPassword || !newPassword || !confirmPassword}
          >
            {submitting && <Loader2 size={14} className="animate-spin" />}
            <span>{submitting ? "Đang cập nhật..." : "Lưu mật khẩu mới"}</span>
          </button>
        </div>
      </form>
    </div>
  );

  if (isForced) {
    return (
      <div className="auth-guard-screen" style={{ padding: 20 }}>
        {formCard}
      </div>
    );
  }

  return (
    <AppShell>
      <div style={{ padding: "var(--space-8)" }}>{formCard}</div>
    </AppShell>
  );
}
