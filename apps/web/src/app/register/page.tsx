/** Trang đăng ký tài khoản mới cho không gian quản lý cuộc họp. */
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import { AlertCircle, ArrowLeft, Check, Eye, EyeOff, Loader2 } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";
import { BrandMark } from "../../components/ui/BrandMark";
import styles from "../auth.module.css";

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams.get("redirect") || "/meetings";
  const { register, error, clearError, isAuthenticated } = useAuth();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (isAuthenticated) {
      router.replace(redirectTarget as Route);
    }
  }, [isAuthenticated, redirectTarget, router]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!displayName.trim() || !email.trim() || !password) return;
    setIsSubmitting(true);
    try {
      await register({
        displayName: displayName.trim(),
        email: email.trim(),
        password,
        organizationName: organizationName.trim() || undefined,
      });
      router.push(redirectTarget as Route);
    } catch {
      // Lỗi được lưu trong auth context.
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className={styles.formPanel}>
      <Link href="/" className={styles.mobileBrand}>
        <BrandMark size={26} />
        <span>Trợ lý họp</span>
      </Link>

      <div className={styles.formHeader}>
        <h1>Tạo tài khoản mới</h1>
        <p>Thiết lập không gian làm việc riêng để lưu trữ và đối chiếu các cuộc họp.</p>
      </div>

      {error && (
        <div className={styles.errorBanner} role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className={styles.form} noValidate>
        <div className="field-group">
          <label className="field-label" htmlFor="reg-name">
            Họ và tên
          </label>
          <input
            id="reg-name"
            type="text"
            autoComplete="name"
            required
            className="input-control"
            placeholder="Nguyễn Minh Anh"
            value={displayName}
            onChange={(event) => {
              clearError();
              setDisplayName(event.target.value);
            }}
            disabled={isSubmitting}
          />
        </div>

        <div className="field-group">
          <label className="field-label" htmlFor="reg-email">
            Email công việc
          </label>
          <input
            id="reg-email"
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
          <label className="field-label" htmlFor="reg-org">
            Nhóm hoặc tổ chức (tùy chọn)
          </label>
          <input
            id="reg-org"
            type="text"
            autoComplete="organization"
            className="input-control"
            placeholder="Nhóm sản phẩm"
            value={organizationName}
            onChange={(event) => setOrganizationName(event.target.value)}
            disabled={isSubmitting}
          />
        </div>

        <div className="field-group">
          <div className={styles.labelRow}>
            <label className="field-label" htmlFor="reg-password">
              Mật khẩu
            </label>
            <span className="field-hint">Tối thiểu 8 ký tự</span>
          </div>
          <div className={styles.inputWrap}>
            <input
              id="reg-password"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              required
              minLength={8}
              className={`input-control ${styles.passwordInput}`}
              placeholder="Nhập mật khẩu an toàn"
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
        </div>

        <button
          type="submit"
          className="btn btn-primary btn-lg"
          disabled={isSubmitting || !displayName.trim() || !email.trim() || !password}
        >
          {isSubmitting && <Loader2 size={16} className="animate-spin" />}
          <span>{isSubmitting ? "Đang tạo tài khoản..." : "Tạo tài khoản"}</span>
        </button>
      </form>

      <div className={styles.footerLinks}>
        <span>
          Đã có tài khoản?{" "}
          <Link
            href={
              (searchParams.get("redirect")
                ? `/login?redirect=${encodeURIComponent(redirectTarget)}`
                : "/login") as Route
            }
            className={styles.inlineLink}
          >
            Đăng nhập ngay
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

/** Bao khung chia cột cho trang đăng ký. */
export default function RegisterPage() {
  return (
    <div className={styles.shell}>
      <aside className={styles.aside}>
        <Link href="/" className={styles.brandRow}>
          <BrandMark size={28} />
          <span>Trợ lý họp</span>
        </Link>

        <div className={styles.asideBody}>
          <h2 className={styles.asideTitle}>
            Tổ chức lại toàn bộ thông tin sau mỗi cuộc họp.
          </h2>
          <p className={styles.asideLead}>
            Tạo tài khoản để bắt đầu ghi âm, bóc băng và kiểm chứng các quyết định quan trọng của
            đội ngũ.
          </p>
          <ul className={styles.asidePoints}>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Tạo phòng ghi âm trực tiếp hoặc tải tệp họp lên trong vài giây.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Tìm kiếm theo từ khóa, lọc theo người nói và gộp nhãn linh hoạt.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Theo dõi việc cần làm và xuất biên bản Markdown sạch sẽ.</span>
            </li>
          </ul>
        </div>

        <span className={styles.asideFooter}>Không gian làm việc nội bộ · Phiên xác thực bảo mật</span>
      </aside>

      <main className={styles.main}>
        <Suspense
          fallback={
            <div className={styles.formPanel}>
              <p>Đang chuẩn bị biểu mẫu đăng ký...</p>
            </div>
          }
        >
          <RegisterForm />
        </Suspense>
      </main>
    </div>
  );
}
