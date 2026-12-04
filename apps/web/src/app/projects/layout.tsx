/** Bảo vệ các trang Dự án: yêu cầu đăng nhập, tài khoản ACTIVE và hoàn tất mẫu giọng nói (nếu bắt buộc). */
"use client";

import React, { useEffect } from "react";
import type { Route } from "next";
import { usePathname, useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

export default function ProjectsLayout({ children }: { children: React.ReactNode }) {
  const { user, isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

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

  if (!isAuthenticated || !user || isPendingApproval || needsPasswordChange || needsVoiceEnrollment) {
    return null;
  }

  return <>{children}</>;
}
