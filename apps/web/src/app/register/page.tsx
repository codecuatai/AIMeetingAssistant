/** Trang đăng ký tài khoản gọn nhẹ: chỉ cần Họ tên, Email, Mật khẩu (kèm tùy chọn nhập mã mời nếu có). */
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowLeft, Check, Eye, EyeOff, KeyRound, Loader2 } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";
import { BrandMark } from "../../components/ui/BrandMark";
import styles from "../auth.module.css";

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams.get("redirect") || "/projects";
  const { register, registerMember, error, clearError, isAuthenticated } = useAuth();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showInviteCode, setShowInviteCode] = useState(false);
  const [inviteCode, setInviteCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    const codeFromUrl = searchParams.get("code");
    if (codeFromUrl) {
      setShowInviteCode(true);
      setInviteCode(codeFromUrl);
    }
  }, [searchParams]);

  useEffect(() => {
    if (isAuthenticated) {
      router.replace(redirectTarget as Route);
    }
  }, [isAuthenticated, redirectTarget, router]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!displayName.trim() || !email.trim() || !password) return;
    setIsSubmitting(true);
    clearError();
    try {
      const trimmedCode = showInviteCode ? inviteCode.trim() : "";
      if (trimmedCode) {
        await registerMember({
          companyCode: trimmedCode,
          email: email.trim(),
          password,
          displayName: displayName.trim(),
        });
      } else {
        await register({
          displayName: displayName.trim(),
          email: email.trim(),
          password,
        });
      }
      router.push(redirectTarget as Route);
    } catch {
      // Lỗi đã được hiển thị qua auth context.
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className={styles.formPanel}>
      <Link href={"/" as Route} className={styles.mobileBrand}>
        <BrandMark size={26} />
        <span>Trợ lý họp</span>
      </Link>

      <div className={styles.formHeader}>
        <h1>Tạo tài khoản</h1>
        <p>Đăng ký nhanh để bắt đầu quản lý dự án, ghi âm và lập biên bản cuộc họp.</p>
      </div>

      {error && (
        <div className={styles.errorBanner} role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error}</span>
        </div>
      )}

      <form className={styles.form} onSubmit={handleSubmit}>
        <div className="field-group">
          <label className="field-label" htmlFor="register-name">
            Họ và tên
          </label>
          <input
            id="register-name"
            type="text"
            className="input-control"
            placeholder="Nguyễn Văn A"
            autoComplete="name"
            required
            value={displayName}
            onChange={(event) => {
              setDisplayName(event.target.value);
              clearError();
            }}
            disabled={isSubmitting}
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="register-email">
            Email làm việc
          </label>
          <input
            id="register-email"
            type="email"
            className="input-control"
            placeholder="ten@congty.vn"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
              clearError();
            }}
            disabled={isSubmitting}
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="register-password">
            Mật khẩu
          </label>
          <div className={styles.inputWrap}>
            <input
              id="register-password"
              type={showPassword ? "text" : "password"}
              className={`input-control ${styles.passwordInput}`}
              placeholder="Tối thiểu 6 ký tự"
              autoComplete="new-password"
              minLength={6}
              required
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);
                clearError();
              }}
              disabled={isSubmitting}
            />
            <button
              type="button"
              className={styles.eyeBtn}
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          {password.length > 0 && password.length < 6 && (
            <span className="field-hint" style={{ color: "var(--status-warn)" }}>
              Mật khẩu cần ít nhất 6 ký tự.
            </span>
          )}
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="register-confirm-password">
            Xác nhận mật khẩu
          </label>
          <input
            id="register-confirm-password"
            type={showPassword ? "text" : "password"}
            className="input-control"
            placeholder="Nhập lại mật khẩu"
            autoComplete="new-password"
            minLength={6}
            required
            value={confirmPassword}
            onChange={(event) => {
              setConfirmPassword(event.target.value);
              clearError();
            }}
            disabled={isSubmitting}
          />
          {confirmPassword.length > 0 && confirmPassword !== password && (
            <span className="field-hint" style={{ color: "var(--status-err)" }}>
              Mật khẩu nhập lại chưa khớp.
            </span>
          )}
        </div>

        {showInviteCode ? (
          <div className="field-group">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <label className="field-label" htmlFor="register-invite-code">
                Mã mời (tùy chọn)
              </label>
              <button
                type="button"
                onClick={() => {
                  setShowInviteCode(false);
                  setInviteCode("");
                }}
                style={{
                  background: "none",
                  border: "none",
                  padding: 0,
                  fontSize: "var(--text-xs)",
                  color: "var(--ink-muted)",
                  cursor: "pointer",
                }}
              >
                Bỏ qua
              </button>
            </div>
            <input
              id="register-invite-code"
              type="text"
              className="input-control"
              placeholder="Nhập mã mời nếu được quản trị viên gửi"
              value={inviteCode}
              onChange={(event) => {
                setInviteCode(event.target.value);
                clearError();
              }}
              disabled={isSubmitting}
            />
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setShowInviteCode(true)}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              background: "none",
              border: "none",
              padding: 0,
              fontSize: "var(--text-xs)",
              color: "var(--ink-muted)",
              cursor: "pointer",
              width: "fit-content",
            }}
          >
            <KeyRound size={13} />
            <span>Bạn có mã mời tham gia không gian làm việc có sẵn?</span>
          </button>
        )}

        <button
          type="submit"
          className="btn btn-primary btn-lg"
          disabled={
            isSubmitting ||
            !displayName.trim() ||
            !email.trim() ||
            password.length < 6 ||
            password !== confirmPassword
          }
        >
          {isSubmitting && <Loader2 size={16} className="animate-spin" />}
          <span>{isSubmitting ? "Đang tạo tài khoản..." : "Tạo tài khoản"}</span>
        </button>
      </form>

      <div className={styles.footerLinks}>
        <div>
          <span>Đã có tài khoản?</span>{" "}
          <Link href={"/login" as Route} className={styles.inlineLink}>
            Đăng nhập ngay
          </Link>
        </div>
        <Link href={"/" as Route} className={styles.backHome}>
          <ArrowLeft size={14} />
          <span>Về trang giới thiệu</span>
        </Link>
      </div>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <div className={styles.shell}>
      <aside className={styles.aside}>
        <Link href={"/" as Route} className={styles.brandRow}>
          <BrandMark size={28} />
          <span>Trợ lý họp</span>
        </Link>

        <div className={styles.asideBody}>
          <h2 className={styles.asideTitle}>Ghi âm, lập biên bản và theo dõi công việc theo từng dự án.</h2>
          <p className={styles.asideLead}>
            Tạo tài khoản trong vài giây, vào thẳng không gian làm việc mà không cần cấu hình rườm rà.
          </p>
          <ul className={styles.asidePoints}>
            <li>
              <Check size={16} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Gom cuộc họp, quyết định và việc cần làm theo từng dự án</span>
            </li>
            <li>
              <Check size={16} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Tự gán tên &amp; lưu giọng người nói mà không cần tạo tài khoản riêng</span>
            </li>
            <li>
              <Check size={16} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Hỏi đáp AI xuyên suốt cả dự án, bấm trích dẫn nghe lại đúng giây ghi âm</span>
            </li>
          </ul>
        </div>

        <div className={styles.asideFooter}>Trợ lý họp · Biên bản có kiểm chứng theo âm thanh gốc</div>
      </aside>

      <main className={styles.main}>
        <Suspense
          fallback={
            <div className="auth-guard-card" role="status">
              <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
              <span>Đang tải biểu mẫu đăng ký...</span>
            </div>
          }
        >
          <RegisterForm />
        </Suspense>
      </main>
    </div>
  );
}
