/** Đặt khung điều hướng và trạng thái xác thực cho các trang cuộc họp. */
"use client";

import React, { useEffect } from "react";
import type { Route } from "next";
import { useRouter, usePathname } from "next/navigation";
import { useAuth } from "../../features/auth/auth-context";
import { Sparkles } from "lucide-react";

/** Bao các trang cuộc họp bằng khung ứng dụng và kiểm tra phiên. */
export default function MeetingsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoading && !isAuthenticated) {
      const redirectUrl = pathname ? `/login?redirect=${encodeURIComponent(pathname)}` : "/login";
      router.replace(redirectUrl as Route);
    }
  }, [isLoading, isAuthenticated, router, pathname]);

  if (isLoading) {
    return (
      <div className="auth-guard-loading-screen">
        <div className="auth-guard-spinner-card">
          <div className="auth-logo-badge pulse">
            <Sparkles size={24} />
          </div>
          <p className="loading-text">Đang kiểm tra quyền truy cập không gian làm việc...</p>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  return <>{children}</>;
}
