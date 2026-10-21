/** Hiển thị biểu mẫu đăng nhập và xử lý chuyển trang sau xác thực. */
"use client";

import React, { Suspense, useState, useEffect } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import { Lock, Mail, Eye, EyeOff, Sparkles, ArrowRight, ShieldCheck, AlertCircle, Home } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

/** Thu thập tài khoản và đăng nhập qua auth context. */
function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams.get("redirect") || "/meetings";

  const { login, error, clearError, isAuthenticated } = useAuth();

  const [email, setEmail] = useState("");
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
    if (!email || !password) return;
    setIsSubmitting(true);
    try {
      await login({ email, password });
      router.push(redirectTarget as Route);
    } catch {
      // Error handled in auth context
    } finally {
      setIsSubmitting(false);
    }
  };

  /** Điền thông tin mẫu để thử giao diện đăng nhập. */
  const handleFillDemo = () => {
    clearError();
    setEmail("duy.lead@local.dev");
    setPassword("Password123@");
  };

  return (
    <div className="auth-card">
      <div className="auth-header">
        <div className="auth-logo-badge">
          <Sparkles size={24} />
        </div>
        <h1>AI Meeting Assistant</h1>
        <p>Đăng nhập vào không gian làm việc để quản lý và kiểm toán các cuộc họp.</p>
      </div>

      {searchParams.get("redirect") && (
        <div className="auth-notice-banner">
          <span>Vui lòng đăng nhập để tiếp tục truy cập không gian làm việc.</span>
        </div>
      )}

      {error && (
        <div className="auth-error-banner" role="alert">
          <AlertCircle size={18} className="error-icon" />
          <span>{error}</span>
        </div>
      )}

      <button
        type="button"
        onClick={handleFillDemo}
        className="demo-account-btn"
        title="Tự động điền tài khoản mẫu"
      >
        <ShieldCheck size={16} />
        <span>Điền nhanh tài khoản Demo (Duy Lead)</span>
      </button>

      <form onSubmit={handleSubmit} className="auth-form">
        <div className="form-group">
          <label htmlFor="email">Email làm việc</label>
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
          <div className="password-label-row">
            <label htmlFor="password">Mật khẩu</label>
          </div>
          <div className="input-wrapper">
            <Lock size={16} className="input-icon" />
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              required
              placeholder="Nhập mật khẩu của bạn"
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
          disabled={isSubmitting || !email || !password}
        >
          {isSubmitting ? (
            <span className="btn-spinner" />
          ) : (
            <>
              <span>Đăng nhập</span>
              <ArrowRight size={16} />
            </>
          )}
        </button>
      </form>

      <div className="auth-footer-links">
        <p>
          Chưa có tài khoản?{" "}
          <Link href={searchParams.get("redirect") ? `/register?redirect=${encodeURIComponent(redirectTarget)}` : "/register"} className="auth-link">
            Tạo tài khoản mới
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

/** Bọc biểu mẫu đăng nhập trong trang Next.js. */
export default function LoginPage() {
  return (
    <div className="auth-page-container">
      <Suspense fallback={<div className="auth-card"><div className="auth-header"><h1>Đang tải...</h1></div></div>}>
        <LoginForm />
      </Suspense>
    </div>
  );
}
