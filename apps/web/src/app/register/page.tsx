/** Hiển thị biểu mẫu tạo tài khoản và xử lý lỗi đăng ký. */
"use client";

import React, { Suspense, useState, useEffect } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import { Lock, Mail, User, Building, Eye, EyeOff, Sparkles, ArrowRight, AlertCircle, Home } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

/** Thu thập thông tin và gửi yêu cầu đăng ký tài khoản. */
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

  /** Kiểm tra biểu mẫu và gửi dữ liệu tới dịch vụ tương ứng. */
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!displayName || !email || !password) return;
    setIsSubmitting(true);
    try {
      await register({
        displayName,
        email,
        password,
        organizationName: organizationName.trim() || undefined,
      });
      router.push(redirectTarget as Route);
    } catch {
      // Error handled in auth context
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="auth-card">
      <div className="auth-header">
        <div className="auth-logo-badge">
          <Sparkles size={24} />
        </div>
        <h1>Tạo tài khoản mới</h1>
        <p>Bắt đầu sử dụng trợ lý họp kỹ thuật tiếng Việt với kiểm toán bằng chứng.</p>
      </div>

      {error && (
        <div className="auth-error-banner" role="alert">
          <AlertCircle size={18} className="error-icon" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="auth-form">
        <div className="form-group">
          <label htmlFor="displayName">Họ và tên</label>
          <div className="input-wrapper">
            <User size={16} className="input-icon" />
            <input
              id="displayName"
              type="text"
              required
              placeholder="Nguyễn Văn A"
              value={displayName}
              onChange={(e) => {
                clearError();
                setDisplayName(e.target.value);
              }}
              disabled={isSubmitting}
            />
          </div>
        </div>

        <div className="form-group">
          <label htmlFor="email">Email công việc</label>
          <div className="input-wrapper">
            <Mail size={16} className="input-icon" />
            <input
              id="email"
              type="email"
              required
              placeholder="name@company.com"
              value={email}
              onChange={(e) => {
                clearError();
                setEmail(e.target.value);
              }}
              disabled={isSubmitting}
            />
          </div>
        </div>

        <div className="form-group">
          <label htmlFor="organizationName">Tên tổ chức / Nhóm (Tùy chọn)</label>
          <div className="input-wrapper">
            <Building size={16} className="input-icon" />
            <input
              id="organizationName"
              type="text"
              placeholder="Nhóm Kỹ thuật Backend"
              value={organizationName}
              onChange={(e) => setOrganizationName(e.target.value)}
              disabled={isSubmitting}
            />
          </div>
        </div>

        <div className="form-group">
          <div className="password-label-row">
            <label htmlFor="password">Mật khẩu</label>
            <span className="password-hint">Tối thiểu 8 ký tự</span>
          </div>
          <div className="input-wrapper">
            <Lock size={16} className="input-icon" />
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              required
              placeholder="Nhập mật khẩu an toàn"
              value={password}
              onChange={(e) => {
                clearError();
                setPassword(e.target.value);
              }}
              disabled={isSubmitting}
            />
            <button
              type="button"
              className="toggle-password-btn"
              onClick={() => setShowPassword(!showPassword)}
              tabIndex={-1}
              aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
        </div>

        <button
          type="submit"
          className="auth-submit-btn"
          disabled={isSubmitting || !displayName || !email || !password}
        >
          {isSubmitting ? (
            <span className="btn-spinner" />
          ) : (
            <>
              <span>Đăng ký tài khoản</span>
              <ArrowRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="auth-footer-links">
        <p>
          Đã có tài khoản?{" "}
          <Link href={searchParams.get("redirect") ? `/login?redirect=${encodeURIComponent(redirectTarget)}` : "/login"} className="auth-link">
            Đăng nhập ngay
          </Link>
        </p>
        <div className="auth-divider">
          <span>hoặc</span>
        </div>
        <Link href="/" className="guest-mode-link">
          <Home size={14} style={{ display: "inline", marginRight: "6px" }} />
          Quay lại Trang chủ giới thiệu
        </Link>
      </div>
    </div>
  );
}

/** Bọc biểu mẫu đăng ký trong trang Next.js. */
export default function RegisterPage() {
  return (
    <div className="auth-page-container">
      <Suspense fallback={<div className="auth-card"><div className="auth-header"><h1>Đang tải...</h1></div></div>}>
        <RegisterForm />
      </Suspense>
    </div>
  );
}
