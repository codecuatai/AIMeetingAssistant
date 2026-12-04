/** Bảo vệ các trang cuộc họp: yêu cầu đăng nhập, đã duyệt ACTIVE và hoàn tất mẫu giọng nói (nếu bắt buộc). */
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, usePathname } from "next/navigation";
import { Clock, Loader2, LogOut, Mic, RefreshCw } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

/** Bao các trang cuộc họp và chuyển hướng theo trạng thái phiên, duyệt thành viên và voice enrollment. */
export default function MeetingsLayout({ children }: { children: React.ReactNode }) {
  const { user, isAuthenticated, isLoading, refreshUser, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [refreshing, setRefreshing] = useState(false);

  const needsPasswordChange = Boolean(user?.mustChangePassword);
  const needsVoiceEnrollment = Boolean(
    user && user.voiceEnrollmentRequired && !user.voiceEnrollmentCompleted,
  );
  const isPendingApproval = user?.membershipStatus === "PENDING";

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      const redirectUrl = pathname ? `/login?redirect=${encodeURIComponent(pathname)}` : "/login";
      router.replace(redirectUrl as Route);
      return;
    }
    if (!isLoading && isAuthenticated && needsPasswordChange) {
      router.replace("/account/password" as Route);
      return;
    }
    if (!isLoading && isAuthenticated && !isPendingApproval && needsVoiceEnrollment) {
      router.replace("/onboarding/voice" as Route);
    }
  }, [isLoading, isAuthenticated, isPendingApproval, needsPasswordChange, needsVoiceEnrollment, router, pathname]);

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

  if (isPendingApproval) {
    return (
      <div className="auth-guard-screen">
        <div
          className="auth-guard-card"
          role="status"
          style={{ flexDirection: "column", alignItems: "flex-start", maxWidth: 480, gap: 14 }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Clock size={20} color="var(--accent-primary)" />
            <strong>Tài khoản đang chờ Quản trị viên duyệt</strong>
          </div>
          <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
            Bạn đã đăng ký tham gia <strong>{user.organizationName}</strong>
            {user.departmentName ? ` · ${user.departmentName}` : ""}. Quản trị viên doanh nghiệp sẽ
            phê duyệt tài khoản của bạn trước khi truy cập các cuộc họp nội bộ.
          </p>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
            {needsVoiceEnrollment && (
              <Link href={"/onboarding/voice" as Route} className="btn btn-primary btn-sm">
                <Mic size={14} />
                <span>Hoàn tất mẫu giọng nói</span>
              </Link>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={refreshing}
              onClick={async () => {
                setRefreshing(true);
                try {
                  await refreshUser();
                } finally {
                  setRefreshing(false);
                }
              }}
            >
              <RefreshCw size={14} className={refreshing ? "animate-spin" : ""} />
              <span>Kiểm tra lại</span>
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              <LogOut size={14} />
              <span>Đăng xuất</span>
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (needsPasswordChange || needsVoiceEnrollment) {
    return null;
  }

  return <>{children}</>;
}
