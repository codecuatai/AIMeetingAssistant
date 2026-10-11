"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, User, Building, Eye, EyeOff, Sparkles, ArrowRight, AlertCircle } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

export default function RegisterPage() {
  const router = useRouter();
  const { register, error, clearError } = useAuth();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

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
      router.push("/meetings");
    } catch {
      // Error handled in auth context
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="auth-page-container">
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
                placeholder="Ví dụ: Nguyễn Văn An"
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
            <label htmlFor="organizationName">Tên tổ chức hoặc nhóm (Tùy chọn)</label>
            <div className="input-wrapper">
              <Building size={16} className="input-icon" />
              <input
                id="organizationName"
                type="text"
                placeholder="Ví dụ: Backend Squad / AI Lab"
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                disabled={isSubmitting}
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="password">Mật khẩu (tối thiểu 6 ký tự)</label>
            <div className="input-wrapper">
              <Lock size={16} className="input-icon" />
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                required
                minLength={6}
                placeholder="Tối thiểu 6 ký tự"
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
            disabled={isSubmitting || !displayName || !email || password.length < 6}
          >
            {isSubmitting ? (
              <span className="btn-spinner" />
            ) : (
              <>
                <span>Tạo tài khoản & Đăng nhập</span>
                <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>

        <div className="auth-footer-links">
          <p>
            Đã có tài khoản?{" "}
            <Link href="/login" className="auth-link">
              Đăng nhập ngay
            </Link>
          </p>
          <div className="auth-divider">
            <span>hoặc</span>
          </div>
          <Link href="/meetings" className="guest-mode-link">
            Quay lại danh sách cuộc họp
          </Link>
        </div>
      </div>
    </div>
  );
}
