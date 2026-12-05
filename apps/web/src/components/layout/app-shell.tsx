/** Khung điều hướng chính, thanh bên desktop, thanh trên mobile và chuyển đổi giao diện sáng/tối. */
"use client";

import Link from "next/link";
import type { Route } from "next";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Briefcase,
  Building2,
  FolderKanban,
  KeyRound,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Moon,
  Plus,
  Search,
  Sun,
  User,
  X,
} from "lucide-react";
import type { ProjectSummary } from "@ai-meeting/contracts";
import type { MeetingFixture } from "../../features/meetings/model";
import { api, toMeetingFixture } from "../../features/meetings/api";
import { useAuth } from "../../features/auth/auth-context";
import { BrandMark } from "../ui/BrandMark";
import styles from "./AppShell.module.css";

/** Định dạng ngày giờ gọn theo múi giờ Việt Nam. */
function formatShortDate(value: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

/** Bao khung điều hướng đáp ứng cho mọi màn hình sau khi đăng nhập. */
export function AppShell({
  children,
  meetings: suppliedMeetings,
}: {
  children: React.ReactNode;
  meetings?: MeetingFixture[];
}) {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [searchQuery, setSearchQuery] = useState("");
  const [loadedMeetings, setLoadedMeetings] = useState<MeetingFixture[]>(suppliedMeetings ?? []);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [chatUnreadCount, setChatUnreadCount] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (!user || user.membershipStatus !== "ACTIVE") {
      setChatUnreadCount(0);
      return;
    }
    if (user.voiceEnrollmentRequired && !user.voiceEnrollmentCompleted) {
      setChatUnreadCount(0);
      return;
    }
    let active = true;
    const refreshUnread = () => {
      api
        .listChatChannels()
        .then((channels) => {
          if (active) {
            setChatUnreadCount(channels.reduce((sum, ch) => sum + (ch.unreadCount || 0), 0));
          }
        })
        .catch(() => undefined);
    };
    refreshUnread();
    const timer = setInterval(refreshUnread, 30000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user, pathname]);

  useEffect(() => {
    if (suppliedMeetings) {
      setLoadedMeetings(suppliedMeetings);
      return;
    }
    let active = true;
    api
      .listMeetings()
      .then((response) => {
        if (active) {
          setLoadedMeetings(response.items.map((meeting) => toMeetingFixture(meeting)));
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [suppliedMeetings]);

  useEffect(() => {
    if (!user || user.membershipStatus !== "ACTIVE") return;
    let active = true;
    api
      .listProjects()
      .then((rows) => {
        if (active) setProjects(Array.isArray(rows) ? rows : []);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [user]);

  useEffect(() => {
    const current = document.documentElement.getAttribute("data-theme");
    if (current === "dark" || current === "light") {
      setTheme(current);
      return;
    }
    const saved = localStorage.getItem("ai_meeting_theme");
    if (saved === "dark" || saved === "light") {
      setTheme(saved);
      document.documentElement.setAttribute("data-theme", saved);
    } else if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
      setTheme("dark");
      document.documentElement.setAttribute("data-theme", "dark");
    }
  }, []);

  useEffect(() => {
    setDrawerOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [drawerOpen]);

  const toggleTheme = () => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("ai_meeting_theme", next);
  };

  const activeProjectMatch = pathname.match(/^\/projects\/([^/]+)/);
  const activeProjectId = activeProjectMatch ? activeProjectMatch[1] : null;
  const projectLabelById = new Map(
    projects.map((p) => [p.id, p.code || p.name]),
  );

  const meetings = suppliedMeetings ?? loadedMeetings;
  const scopedMeetings = activeProjectId
    ? meetings.filter((meeting) => meeting.projectId === activeProjectId)
    : meetings;
  const filteredMeetings = scopedMeetings.filter((meeting) =>
    meeting.title.toLowerCase().includes(searchQuery.toLowerCase().trim()),
  );

  const isOverviewActive = pathname === "/meetings";
  const canManageMeetings = user?.role === "ADMIN" || user?.role === "MANAGER";

  const renderRailContent = (isMobileDrawer: boolean) => (
    <>
      <div className={styles.railHeader}>
        <Link className={styles.brandLink} href={"/projects" as Route}>
          <BrandMark size={30} />
          <span className={styles.brandText}>
            <strong>Trợ lý họp</strong>
            <small>Ghi chú & biên bản họp</small>
          </span>
        </Link>
        {isMobileDrawer ? (
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => setDrawerOpen(false)}
            aria-label="Đóng thanh điều hướng"
          >
            <X size={18} />
          </button>
        ) : (
          <button
            type="button"
            className={styles.iconBtn}
            onClick={toggleTheme}
            aria-label={theme === "light" ? "Chuyển sang giao diện tối" : "Chuyển sang giao diện sáng"}
            title={theme === "light" ? "Giao diện tối" : "Giao diện sáng"}
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
          </button>
        )}
      </div>

      {canManageMeetings && (
        <Link className={styles.primaryAction} href={"/meetings/new" as Route}>
          <Plus size={16} />
          <span>Cuộc họp mới</span>
        </Link>
      )}

      <nav className={styles.navList} aria-label="Điều hướng chính">
        {user && user.membershipStatus === "ACTIVE" && (
          <Link
            className={`${styles.navItem} ${pathname.startsWith("/projects") ? styles.active : ""}`}
            href={"/projects" as Route}
          >
            <Briefcase size={16} />
            <span>Dự án</span>
          </Link>
        )}
        <Link
          className={`${styles.navItem} ${isOverviewActive ? styles.active : ""}`}
          href={"/meetings" as Route}
        >
          <FolderKanban size={16} />
          <span>Tất cả cuộc họp</span>
        </Link>
        {user && user.membershipStatus === "ACTIVE" && (
          <Link
            className={`${styles.navItem} ${pathname === "/chat" ? styles.active : ""}`}
            href={"/chat" as Route}
          >
            <MessageSquare size={16} />
            <span style={{ flex: 1 }}>Chat nội bộ</span>
            {chatUnreadCount > 0 && (
              <span className={styles.navBadge}>
                {chatUnreadCount > 99 ? "99+" : chatUnreadCount}
              </span>
            )}
          </Link>
        )}
        {user && (
          <Link
            className={`${styles.navItem} ${pathname === "/onboarding/voice" ? styles.active : ""}`}
            href={"/onboarding/voice" as Route}
          >
            <Mic size={16} />
            <span>{canManageMeetings ? "Danh bạ giọng nói" : "Giọng nói của tôi"}</span>
          </Link>
        )}
        {user && user.role === "ADMIN" && (
          <Link
            className={`${styles.navItem} ${pathname === "/org/admin" ? styles.active : ""}`}
            href={"/org/admin" as Route}
          >
            <Building2 size={16} />
            <span>Quản trị doanh nghiệp</span>
          </Link>
        )}
        {user && (
          <Link
            className={`${styles.navItem} ${pathname === "/account/password" ? styles.active : ""}`}
            href={"/account/password" as Route}
          >
            <KeyRound size={16} />
            <span>Đổi mật khẩu</span>
          </Link>
        )}
      </nav>

      <div className={styles.meetingsSection}>
        <div className={styles.meetingsHeading}>
          <span>{activeProjectId ? "Cuộc họp dự án này" : "Cuộc họp gần đây"}</span>
          <span className={styles.meetingsCount}>{scopedMeetings.length}</span>
        </div>

        {scopedMeetings.length > 3 && pathname !== "/meetings" && (
          <div className={styles.filterWrap}>
            <Search size={13} className={styles.filterIcon} aria-hidden="true" />
            <input
              type="search"
              className={styles.filterInput}
              placeholder="Tìm nhanh cuộc họp..."
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              aria-label="Lọc danh sách cuộc họp gần đây"
            />
          </div>
        )}

        <div className={styles.meetingsList}>
          {filteredMeetings.map((meeting) => {
            const projTag = meeting.projectId ? projectLabelById.get(meeting.projectId) : null;
            return (
              <Link
                key={meeting.id}
                href={`/meetings/${meeting.id}` as Route}
                className={`${styles.meetingRow} ${pathname === `/meetings/${meeting.id}` ? styles.active : ""}`}
              >
                <span className={styles.meetingRowTitle}>{meeting.title}</span>
                <span className={styles.meetingRowDate}>
                  {!activeProjectId && projTag ? `[${projTag}] · ` : ""}
                  {formatShortDate(meeting.anchorDatetime)}
                </span>
              </Link>
            );
          })}
        </div>
      </div>

      <div className={styles.railFooter}>
        {user ? (
          <>
            <span className={styles.avatar} aria-hidden="true">
              {user.displayName ? user.displayName.slice(0, 2).toUpperCase() : <User size={14} />}
            </span>
            <span className={styles.userMeta}>
              <strong>{user.displayName}</strong>
              <small>{user.organizationName || user.email}</small>
            </span>
            <button
              type="button"
              className={styles.iconBtn}
              onClick={logout}
              aria-label="Đăng xuất"
              title="Đăng xuất"
            >
              <LogOut size={15} />
            </button>
          </>
        ) : (
          <Link href={"/login" as Route} className={styles.loginLink}>
            <LogIn size={15} />
            <span>Đăng nhập</span>
          </Link>
        )}
      </div>
    </>
  );

  return (
    <div className={styles.shell}>
      <aside className={styles.rail} aria-label="Thanh điều hướng bên">
        {renderRailContent(false)}
      </aside>

      <header className={styles.mobileBar}>
        <div className={styles.mobileLeft}>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={() => setDrawerOpen(true)}
            aria-label="Mở menu điều hướng"
            aria-expanded={drawerOpen}
          >
            <Menu size={18} />
          </button>
          <Link href={"/projects" as Route} className={styles.mobileLeft}>
            <BrandMark size={24} />
            <span className={styles.mobileTitle}>Trợ lý họp</span>
          </Link>
        </div>

        <div className={styles.mobileActions}>
          <button
            type="button"
            className={styles.iconBtn}
            onClick={toggleTheme}
            aria-label={theme === "light" ? "Chuyển sang giao diện tối" : "Chuyển sang giao diện sáng"}
          >
            {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
          </button>
          {canManageMeetings && pathname !== "/meetings/new" && (
            <Link className="btn btn-primary btn-sm" href={"/meetings/new" as Route}>
              <Plus size={14} />
              <span>Tạo mới</span>
            </Link>
          )}
        </div>
      </header>

      {drawerOpen && (
        <div
          className={styles.drawerBackdrop}
          role="dialog"
          aria-modal="true"
          aria-label="Điều hướng"
          onClick={(event) => {
            if (event.target === event.currentTarget) setDrawerOpen(false);
          }}
        >
          <aside className={styles.drawerPanel}>{renderRailContent(true)}</aside>
        </div>
      )}

      <div className={styles.mainWrap}>{children}</div>
    </div>
  );
}
