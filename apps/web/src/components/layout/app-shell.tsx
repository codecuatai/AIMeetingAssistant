/** Hiển thị thanh điều hướng, giao diện sáng tối và phiên người dùng. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Home, Plus, FileText, User, Sun, Moon, Search, LogOut, LogIn } from "lucide-react";
import type { MeetingFixture } from "../../features/meetings/model";
import { api, toMeetingFixture } from "../../features/meetings/api";
import { useAuth } from "../../features/auth/auth-context";

/** Hiển thị sidebar, điều hướng và thiết lập giao diện. */
export function AppShell({ children, meetings: suppliedMeetings }: { children: React.ReactNode; meetings?: MeetingFixture[] }) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [searchQuery, setSearchQuery] = useState("");
  const [loadedMeetings, setLoadedMeetings] = useState<MeetingFixture[]>(suppliedMeetings ?? []);

  useEffect(() => {
    if (suppliedMeetings) {
      setLoadedMeetings(suppliedMeetings);
      return;
    }
    let active = true;
    api.listMeetings().then((response) => {
      if (active) setLoadedMeetings(response.items.map((meeting) => toMeetingFixture(meeting)));
    }).catch(() => undefined);
    return () => { active = false; };
  }, [suppliedMeetings]);

  const meetings = suppliedMeetings ?? loadedMeetings;

  useEffect(() => {
    const savedTheme = localStorage.getItem("ai_meeting_theme") as "light" | "dark" | null;
    if (savedTheme) {
      setTheme(savedTheme);
      document.documentElement.setAttribute("data-theme", savedTheme);
    } else if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
      setTheme("dark");
      document.documentElement.setAttribute("data-theme", "dark");
    }
  }, []);

  /** Đổi giữa giao diện sáng và tối. */
  const toggleTheme = () => {
    const nextTheme = theme === "light" ? "dark" : "light";
    setTheme(nextTheme);
    document.documentElement.setAttribute("data-theme", nextTheme);
    localStorage.setItem("ai_meeting_theme", nextTheme);
  };

  /** Xác định mục điều hướng có khớp đường dẫn hiện tại hay không. */
  const isActive = (href: string) => {
    if (href === "/meetings") return pathname === "/" || pathname === "/meetings";
    return pathname === href;
  };

  const filteredMeetings = meetings.filter((meeting) =>
    meeting.title.toLowerCase().includes(searchQuery.toLowerCase().trim())
  );

  /** Định dạng ngày cuộc họp trong thanh điều hướng. */
  const formatMeetingDate = (value: string) => new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="sidebar-brand" href={"/meetings" as Route} aria-label="AI Meeting Assistant - Trang chủ">
          <span className="brand-mark" aria-hidden="true">M</span>
          <span>
            <strong>Trợ lý họp</strong>
            <small>Ghi chép & tóm tắt AI</small>
          </span>
        </Link>

        <nav className="sidebar-nav" aria-label="Điều hướng chính">
          <p className="sidebar-label">Không gian làm việc</p>
          <Link
            className={`nav-item ${isActive("/meetings") ? "active" : ""}`}
            href={"/meetings" as Route}
          >
            <span aria-hidden="true"><Home size={18} /></span>
            Tổng quan
          </Link>
          <Link
            className={`nav-item ${isActive("/meetings/new") ? "active" : ""}`}
            href={"/meetings/new" as Route}
          >
            <span aria-hidden="true"><Plus size={18} /></span>
            Tạo cuộc họp
          </Link>
        </nav>

        <div className="saved-meetings">
          <div className="saved-heading">
            <span>Cuộc họp đã lưu</span>
            <span className="saved-count">{meetings.length}</span>
          </div>

          {meetings.length > 3 && (
            <div className="saved-search-wrap">
              <div className="saved-search">
                <Search size={12} color="var(--muted)" />
                <input
                  type="text"
                  placeholder="Lọc cuộc họp..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>
          )}

          {filteredMeetings.map((meeting) => (
            <Link
              className={`saved-meeting ${pathname === `/meetings/${meeting.id}` ? "active" : ""}`}
              href={`/meetings/${meeting.id}` as Route}
              key={meeting.id}
            >
              <span className="saved-meeting-icon" aria-hidden="true">
                <FileText size={14} />
              </span>
              <span>
                <strong>{meeting.title}</strong>
                <small>{formatMeetingDate(meeting.anchorDatetime)}</small>
              </span>
            </Link>
          ))}
        </div>

        <div className="sidebar-footer">
          {user ? (
            <>
              <span className="avatar" aria-hidden="true" title={user.email}>
                {user.displayName ? user.displayName.slice(0, 2).toUpperCase() : <User size={14} />}
              </span>
              <span className="user-info-text">
                <strong>{user.displayName}</strong>
                <small>{user.organizationName || user.role}</small>
              </span>
              <div className="footer-actions">
                <button
                  type="button"
                  className="logout-btn"
                  onClick={logout}
                  aria-label="Đăng xuất"
                  title="Đăng xuất"
                >
                  <LogOut size={14} />
                </button>
                <button
                  type="button"
                  className="theme-toggle-btn"
                  onClick={toggleTheme}
                  aria-label={theme === "light" ? "Chuyển sang chế độ tối" : "Chuyển sang chế độ sáng"}
                  title={theme === "light" ? "Chế độ tối" : "Chế độ sáng"}
                >
                  {theme === "light" ? <Moon size={15} /> : <Sun size={15} />}
                </button>
              </div>
            </>
          ) : (
            <>
              <Link href={"/login" as Route} className="login-link-btn" title="Đăng nhập tài khoản">
                <LogIn size={14} />
                <span>Đăng nhập</span>
              </Link>
              <button
                type="button"
                className="theme-toggle-btn"
                onClick={toggleTheme}
                aria-label={theme === "light" ? "Chuyển sang chế độ tối" : "Chuyển sang chế độ sáng"}
                title={theme === "light" ? "Chế độ tối" : "Chế độ sáng"}
              >
                {theme === "light" ? <Moon size={15} /> : <Sun size={15} />}
              </button>
            </>
          )}
        </div>
      </aside>
      <main className="app-main">{children}</main>
    </div>
  );
}
