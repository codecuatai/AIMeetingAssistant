"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, Eye, EyeOff, Sparkles, ArrowRight, ShieldCheck, AlertCircle } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

export default function LoginPage() {
  const router = useRouter();
  const { login, error, clearError } = useAuth();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email || !password) return;
    setIsSubmitting(true);
    try {
      await login({ email, password });
      router.push("/meetings");
    } catch {
      // Error handled in auth context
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
    <div className="auth-page-container">
      <div className="auth-card">
        <div className="auth-header">
          <div className="auth-logo-badge">
            <Sparkles size={24} />
          </div>
          <h1>AI Meeting Assistant</h1>
          <p>Đăng nhập vào không gian làm việc để quản lý và kiểm toán các cuộc họp.</p>
        </div>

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
            <Link href="/register" className="auth-link">
              Tạo tài khoản mới
            </Link>
          </p>
          <div className="auth-divider">
            <span>hoặc</span>
          </div>
          <Link href="/meetings" className="guest-mode-link">
            Tiếp tục xem ở chế độ khách (Demo)
          </Link>
        </div>
      </div>
    </div>
  );
}
