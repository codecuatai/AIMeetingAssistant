/** Trang đăng nhập vào không gian quản lý và đối chiếu cuộc họp. */
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowLeft, Check, Eye, EyeOff, Loader2, ShieldCheck } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";
import { BrandMark } from "../../components/ui/BrandMark";
import styles from "../auth.module.css";

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams.get("redirect") || "/projects";
  const { login, error, clearError, isAuthenticated } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showForgotHelp, setShowForgotHelp] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      router.replace(redirectTarget as Route);
    }
  }, [isAuthenticated, redirectTarget, router]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !password) return;
    setIsSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      router.push(redirectTarget as Route);
    } catch {
      // Lỗi được lưu trong auth context để hiển thị trên giao diện.
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleFillDemo = () => {
    clearError();
    setEmail("duy.lead@local.dev");
    setPassword("Password123@");
  };

  return (
    <div className={styles.formPanel}>
      <Link href="/" className={styles.mobileBrand}>
        <BrandMark size={26} />
        <span>Trợ lý họp</span>
      </Link>

      <div className={styles.formHeader}>
        <h1>Đăng nhập</h1>
        <p>Tiếp tục rà soát bản ghi, quyết định và việc cần làm từ các cuộc họp của bạn.</p>
      </div>

      {searchParams.get("redirect") && (
        <div className={styles.noticeBanner} role="status">
          Vui lòng đăng nhập để truy cập trang làm việc được yêu cầu.
        </div>
      )}

      {error && (
        <div className={styles.errorBanner} role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        <div className="field-group">
          <label className="field-label" htmlFor="login-email">
            Email làm việc
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            className="input-control"
            placeholder="ten@congty.vn"
            value={email}
            onChange={(event) => {
              clearError();
              setEmail(event.target.value);
            }}
            disabled={isSubmitting}
          />
        </div>

        <div className="field-group">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <label className="field-label" htmlFor="login-password">
              Mật khẩu
            </label>
            <button
              type="button"
              onClick={() => setShowForgotHelp((v) => !v)}
              style={{
                background: "none",
                border: "none",
                padding: 0,
                fontSize: "var(--text-xs)",
                color: "var(--accent-primary)",
                cursor: "pointer",
              }}
            >
              Quên mật khẩu?
            </button>
          </div>
          <div className={styles.inputWrap}>
            <input
              id="login-password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              className={`input-control ${styles.passwordInput}`}
              placeholder="Nhập mật khẩu"
              value={password}
              onChange={(event) => {
                clearError();
                setPassword(event.target.value);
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
          {showForgotHelp && (
            <div className={styles.noticeBanner} role="status" style={{ marginTop: 6 }}>
              Vui lòng liên hệ Quản trị viên tổ chức (Chủ doanh nghiệp / Quản lý) để được cấp lại
              mật khẩu đăng nhập nội bộ.
            </div>
          )}
        </div>

        <button
          type="submit"
          className="btn btn-primary btn-lg"
          disabled={isSubmitting || !email.trim() || !password}
        >
          {isSubmitting && <Loader2 size={16} className="animate-spin" />}
          <span>{isSubmitting ? "Đang đăng nhập..." : "Đăng nhập"}</span>
        </button>
      </form>

      <div className={styles.divider}>hoặc thử nhanh</div>

      <button
        type="button"
        onClick={handleFillDemo}
        className={`btn btn-secondary ${styles.demoBtn}`}
        title="Điền sẵn thông tin tài khoản thử nghiệm"
      >
        <ShieldCheck size={16} color="var(--accent-primary)" />
        <span>Điền tài khoản trải nghiệm (Duy Lead)</span>
      </button>

      <div className={styles.footerLinks}>
        <span>
          Chưa có tài khoản?{" "}
          <Link
            href={
              (searchParams.get("redirect")
                ? `/register?redirect=${encodeURIComponent(redirectTarget)}`
                : "/register") as Route
            }
            className={styles.inlineLink}
          >
            Tạo tài khoản mới
          </Link>
        </span>
        <Link href="/" className={styles.backHome}>
          <ArrowLeft size={13} />
          <span>Về trang giới thiệu</span>
        </Link>
      </div>
    </div>
  );
}

/** Bao khung chia cột cho trang đăng nhập. */
export default function LoginPage() {
  return (
    <div className={styles.shell}>
      <aside className={styles.aside}>
        <Link href="/" className={styles.brandRow}>
          <BrandMark size={28} />
          <span>Trợ lý họp</span>
        </Link>

        <div className={styles.asideBody}>
          <h2 className={styles.asideTitle}>
            Mọi biên bản đều gắn chặt với đoạn ghi âm gốc.
          </h2>
          <p className={styles.asideLead}>
            Đăng nhập để mở lại danh sách cuộc họp, nghe đối chiếu từng quyết định và theo dõi
            tiến độ công việc đã giao.
          </p>
          <ul className={styles.asidePoints}>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Bản ghi tiếng Việt phân tách theo từng người phát biểu.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Phát lại chính xác câu nói làm căn cứ cho mỗi kết luận.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Ghi âm trực tiếp hoặc tải tệp lên tới 200 MB.</span>
            </li>
          </ul>
        </div>

        <span className={styles.asideFooter}>Không gian làm việc nội bộ · Phiên xác thực bảo mật</span>
      </aside>

      <main className={styles.main}>
        <Suspense
          fallback={
            <div className={styles.formPanel}>
              <p>Đang chuẩn bị biểu mẫu đăng nhập...</p>
            </div>
          }
        >
          <LoginForm />
        </Suspense>
      </main>
    </div>
  );
}
