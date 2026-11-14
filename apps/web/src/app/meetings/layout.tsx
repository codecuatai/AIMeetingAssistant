/** Bảo vệ các trang cuộc họp và hiển thị trạng thái kiểm tra phiên đăng nhập. */
"use client";

import React, { useEffect } from "react";
import type { Route } from "next";
import { useRouter, usePathname } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useAuth } from "../../features/auth/auth-context";

/** Bao các trang cuộc họp và chuyển về đăng nhập nếu chưa có phiên hợp lệ. */
export default function MeetingsLayout({ children }: { children: React.ReactNode }) {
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
      <div className="auth-guard-screen">
        <div className="auth-guard-card" role="status">
          <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
          <span>Đang kiểm tra phiên làm việc...</span>
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return null;
  }

  return <>{children}</>;
}
