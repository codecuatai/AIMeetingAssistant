/** Trang Trò chuyện nội bộ theo Doanh nghiệp (# Chung) và Phòng ban (Phase 1). */
"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  Hash,
  Loader2,
  Lock,
  Megaphone,
  MessageSquare,
  Mic,
  Search,
  Send,
  Trash2,
  Unlock,
  Users,
  X,
} from "lucide-react";
import type {
  ChatChannel,
  ChatChannelMember,
  ChatMessage,
  ChatRealtimeEvent,
} from "@ai-meeting/contracts";
import { AppShell } from "../../components/layout/app-shell";
import { useAuth } from "../../features/auth/auth-context";
import { api } from "../../features/meetings/api";
import { connectChatSocket, type ChatSocketHandle } from "../../lib/chat-socket";
import styles from "./ChatPage.module.css";

function formatMsgTime(iso: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

function formatDayLabel(iso: string): string {
  return new Intl.DateTimeFormat("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    weekday: "short",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(new Date(iso));
}

function initials(name?: string | null): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
  }
  return name.slice(0, 2).toUpperCase();
}

function ChatWorkspaceInner() {
  const { user, logout } = useAuth();
  const searchParams = useSearchParams();
  const requestedChannelId = searchParams.get("channelId");
  const requestedDepartmentId = searchParams.get("departmentId");

  const [channels, setChannels] = useState<ChatChannel[]>([]);
  const [activeChannelId, setActiveChannelId] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [members, setMembers] = useState<ChatChannelMember[]>([]);
  const [showMembers, setShowMembers] = useState(false);

  const [loadingChannels, setLoadingChannels] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [sending, setSending] = useState(false);
  const [updatingChannel, setUpdatingChannel] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [draft, setDraft] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [wsState, setWsState] = useState<"connecting" | "connected" | "reconnecting" | "closed">(
    "connecting",
  );
  const [typingUsers, setTypingUsers] = useState<Record<string, { name: string; expiresAt: number }>>(
    {},
  );

  const activeChannelIdRef = useRef<string>("");
  const feedRef = useRef<HTMLDivElement | null>(null);
  const socketRef = useRef<ChatSocketHandle | null>(null);

  useEffect(() => {
    activeChannelIdRef.current = activeChannelId;
  }, [activeChannelId]);

  const isOrgAdmin = user?.role === "ADMIN";

  const loadChannels = useCallback(async () => {
    try {
      const list = await api.listChatChannels();
      setChannels(list);
      setActiveChannelId((prev) => {
        if (requestedChannelId && list.some((c) => c.id === requestedChannelId)) {
          return requestedChannelId;
        }
        if (requestedDepartmentId) {
          const deptMatch = list.find((c) => c.departmentId === requestedDepartmentId);
          if (deptMatch) return deptMatch.id;
        }
        if (prev && list.some((c) => c.id === prev)) return prev;
        // Ưu tiên chọn kênh phòng ban của chính nhân viên nếu có, sau đó tới # Chung
        const myDept = user?.departmentId
          ? list.find((c) => c.departmentId === user.departmentId)
          : undefined;
        return myDept?.id ?? list[0]?.id ?? "";
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tải danh sách kênh trò chuyện.");
    } finally {
      setLoadingChannels(false);
    }
  }, [requestedChannelId, requestedDepartmentId, user?.departmentId]);

  useEffect(() => {
    if (user) {
      void loadChannels();
    }
  }, [user, loadChannels]);

  const loadChannelData = useCallback(async (channelId: string, queryText?: string) => {
    if (!channelId) return;
    setLoadingMessages(true);
    setError(null);
    try {
      const [page, memberRows] = await Promise.all([
        api.listChatMessages(channelId, { limit: 50, q: queryText?.trim() || undefined }),
        api.listChatChannelMembers(channelId),
      ]);
      setMessages(page.items);
      setNextCursor(page.nextCursor ?? null);
      setHasMore(page.hasMore);
      setMembers(memberRows);
      if (!queryText?.trim()) {
        const lastId = page.items.at(-1)?.id;
        void api
          .markChatChannelRead(channelId, lastId)
          .then(() => {
            setChannels((prev) =>
              prev.map((c) => (c.id === channelId ? { ...c, unreadCount: 0 } : c)),
            );
          })
          .catch(() => undefined);
      }
      requestAnimationFrame(() => {
        if (feedRef.current) {
          feedRef.current.scrollTop = feedRef.current.scrollHeight;
        }
      });
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể tải lịch sử tin nhắn.");
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  useEffect(() => {
    if (activeChannelId) {
      setTypingUsers({});
      void loadChannelData(activeChannelId, searchOpen ? searchQuery : undefined);
    }
  }, [activeChannelId, searchOpen, searchQuery, loadChannelData]);

  // Dọn danh sách người đang gõ sau 3.5 giây
  useEffect(() => {
    const timer = setInterval(() => {
      const now = Date.now();
      setTypingUsers((prev) => {
        let changed = false;
        const next: typeof prev = {};
        for (const [uid, info] of Object.entries(prev)) {
          if (info.expiresAt > now) {
            next[uid] = info;
          } else {
            changed = true;
          }
        }
        return changed ? next : prev;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, []);

  // Kết nối WebSocket realtime cho toàn bộ kênh được phép truy cập
  useEffect(() => {
    if (!user) return;
    const handleEvent = (event: ChatRealtimeEvent) => {
      const currentActive = activeChannelIdRef.current;
      if (event.eventType === "message.created") {
        const incoming = event.payload.message as ChatMessage | undefined;
        const cid = String(event.payload.channelId ?? incoming?.channelId ?? "");
        if (!incoming || !cid) return;

        setChannels((prev) =>
          prev.map((ch) => {
            if (ch.id !== cid) return ch;
            const shouldIncrement =
              cid !== currentActive &&
              incoming.senderUserId !== user.id &&
              incoming.messageType !== "SYSTEM";
            return {
              ...ch,
              lastMessage: incoming,
              unreadCount: shouldIncrement ? ch.unreadCount + 1 : ch.unreadCount,
            };
          }),
        );

        if (cid === currentActive) {
          setMessages((prev) => {
            if (prev.some((m) => m.id === incoming.id)) return prev;
            return [...prev, incoming];
          });
          setTypingUsers((prev) => {
            if (!incoming.senderUserId || !prev[incoming.senderUserId]) return prev;
            const next = { ...prev };
            delete next[incoming.senderUserId];
            return next;
          });
          if (incoming.senderUserId !== user.id) {
            void api.markChatChannelRead(cid, incoming.id).catch(() => undefined);
          }
          requestAnimationFrame(() => {
            const el = feedRef.current;
            if (el) {
              const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 140;
              if (nearBottom || incoming.senderUserId === user.id) {
                el.scrollTop = el.scrollHeight;
              }
            }
          });
        }
      } else if (event.eventType === "message.deleted") {
        const cid = String(event.payload.channelId ?? "");
        const mid = String(event.payload.messageId ?? "");
        const updated = event.payload.message as ChatMessage | undefined;
        if (cid === currentActive && mid) {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === mid
                ? updated ?? { ...m, deleted: true, content: "Tin nhắn đã được thu hồi." }
                : m,
            ),
          );
        }
      } else if (event.eventType === "channel.updated" || event.eventType === "membership.updated") {
        void loadChannels();
      } else if (event.eventType === "typing.started") {
        const cid = String(event.payload.channelId ?? "");
        const uid = String(event.payload.userId ?? "");
        const name = String(event.payload.displayName ?? "");
        if (cid === currentActive && uid && uid !== user.id && name) {
          setTypingUsers((prev) => ({
            ...prev,
            [uid]: { name, expiresAt: Date.now() + 3500 },
          }));
        }
      }
    };

    const handle = connectChatSocket(api.chatWebSocketUrl(), {
      onEvent: handleEvent,
      onStateChange: setWsState,
      onRevoked: () => {
        setError("Quyền truy cập của bạn đã thay đổi hoặc bị thu hồi. Vui lòng đăng nhập lại.");
        logout();
      },
    });
    socketRef.current = handle;
    return () => {
      handle.close();
      socketRef.current = null;
    };
  }, [user, loadChannels, logout]);

  const activeChannel = useMemo(
    () => channels.find((c) => c.id === activeChannelId) ?? null,
    [channels, activeChannelId],
  );

  const generalChannels = useMemo(
    () => channels.filter((c) => c.channelType === "ORG_GENERAL"),
    [channels],
  );
  const myDepartmentChannels = useMemo(
    () =>
      channels.filter(
        (c) => c.channelType === "DEPARTMENT" && user?.departmentId && c.departmentId === user.departmentId,
      ),
    [channels, user?.departmentId],
  );
  const otherDepartmentChannels = useMemo(
    () =>
      channels.filter(
        (c) =>
          c.channelType === "DEPARTMENT" &&
          (!user?.departmentId || c.departmentId !== user.departmentId),
      ),
    [channels, user?.departmentId],
  );

  const handleLoadOlder = async () => {
    if (!activeChannelId || !nextCursor || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const page = await api.listChatMessages(activeChannelId, {
        before: nextCursor,
        limit: 50,
        q: searchOpen ? searchQuery.trim() || undefined : undefined,
      });
      setMessages((prev) => {
        const existingIds = new Set(prev.map((m) => m.id));
        const older = page.items.filter((m) => !existingIds.has(m.id));
        return [...older, ...prev];
      });
      setNextCursor(page.nextCursor ?? null);
      setHasMore(page.hasMore);
    } catch {
      // Bỏ qua lỗi tạm
    } finally {
      setLoadingOlder(false);
    }
  };

  const handleSend = async (event?: React.FormEvent) => {
    event?.preventDefault();
    if (!activeChannel || !activeChannel.canPost || !draft.trim() || sending) return;
    const textToSend = draft.trim();
    setSending(true);
    setError(null);
    setDraft("");
    try {
      const created = await api.sendChatMessage(activeChannel.id, textToSend);
      setMessages((prev) => (prev.some((m) => m.id === created.id) ? prev : [...prev, created]));
      setChannels((prev) =>
        prev.map((c) =>
          c.id === activeChannel.id ? { ...c, lastMessage: created, unreadCount: 0 } : c,
        ),
      );
      requestAnimationFrame(() => {
        if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight;
      });
    } catch (err: unknown) {
      setDraft(textToSend);
      setError(err instanceof Error ? err.message : "Không thể gửi tin nhắn.");
    } finally {
      setSending(false);
    }
  };

  const handleDeleteMessage = async (messageId: string) => {
    if (!activeChannel) return;
    try {
      const updated = await api.deleteChatMessage(activeChannel.id, messageId);
      setMessages((prev) => prev.map((m) => (m.id === messageId ? updated : m)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể thu hồi tin nhắn.");
    }
  };

  const handleToggleAnnouncement = async () => {
    if (!activeChannel || !isOrgAdmin || updatingChannel) return;
    setUpdatingChannel(true);
    setError(null);
    try {
      const updated = await api.updateChatChannel(activeChannel.id, {
        isAnnouncementOnly: !activeChannel.isAnnouncementOnly,
      });
      setChannels((prev) => prev.map((c) => (c.id === updated.id ? { ...c, ...updated } : c)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Không thể cập nhật quyền gửi tin của kênh.");
    } finally {
      setUpdatingChannel(false);
    }
  };

  const renderChannelItem = (channel: ChatChannel) => {
    const isActive = channel.id === activeChannelId;
    const isGeneral = channel.channelType === "ORG_GENERAL";
    return (
      <button
        key={channel.id}
        type="button"
        className={`${styles.channelBtn} ${isActive ? styles.active : ""}`}
        onClick={() => setActiveChannelId(channel.id)}
      >
        <span className={styles.channelIcon} aria-hidden="true">
          {isGeneral || channel.isAnnouncementOnly ? <Megaphone size={14} /> : <Hash size={14} />}
        </span>
        <span className={styles.channelMeta}>
          <span className={styles.channelTopRow}>
            <span className={styles.channelName}>{channel.name}</span>
            {channel.unreadCount > 0 && (
              <span className={styles.unreadBadge}>
                {channel.unreadCount > 99 ? "99+" : channel.unreadCount}
              </span>
            )}
          </span>
          <span className={styles.channelPreview}>
            {channel.lastMessage
              ? `${channel.lastMessage.senderDisplayName ? `${channel.lastMessage.senderDisplayName}: ` : ""}${channel.lastMessage.content}`
              : channel.isAnnouncementOnly
                ? "Kênh thông báo từ Quản trị viên"
                : `${channel.memberCount} thành viên`}
          </span>
        </span>
      </button>
    );
  };

  const activeTypingNames = Object.values(typingUsers).map((t) => t.name);

  return (
    <AppShell>
      <div className={`${styles.pageWrap} ${showMembers ? styles.withMembers : ""}`}>
        {/* Cột trái: Danh sách kênh */}
        <aside className={styles.channelPane} aria-label="Danh sách nhóm trò chuyện">
          <div className={styles.paneHeader}>
            <div className={styles.paneHeaderTitle}>
              <h1>Trò chuyện nội bộ</h1>
              <small>{user?.organizationName}</small>
            </div>
            <span
              className={`${styles.wsPill} ${wsState === "connected" ? styles.isOnline : ""}`}
              title={
                wsState === "connected"
                  ? "Kết nối realtime ổn định"
                  : "Đang kết nối lại máy chủ realtime"
              }
            >
              <span className={styles.wsDot} />
              {wsState === "connected" ? "Trực tuyến" : "Đang nối"}
            </span>
          </div>

          <div className={styles.channelScroll}>
            {loadingChannels ? (
              <div className={styles.emptyState}>
                <Loader2 size={18} className="animate-spin" />
                <span>Đang tải nhóm chat...</span>
              </div>
            ) : (
              <>
                {generalChannels.length > 0 && (
                  <div className={styles.groupSection}>
                    <div className={styles.groupLabel}>Toàn doanh nghiệp</div>
                    {generalChannels.map(renderChannelItem)}
                  </div>
                )}

                {myDepartmentChannels.length > 0 && (
                  <div className={styles.groupSection}>
                    <div className={styles.groupLabel}>Phòng ban của tôi</div>
                    {myDepartmentChannels.map(renderChannelItem)}
                  </div>
                )}

                {otherDepartmentChannels.length > 0 && (
                  <div className={styles.groupSection}>
                    <div className={styles.groupLabel}>
                      {isOrgAdmin ? "Các phòng ban khác (Điều phối)" : "Phòng ban"}
                    </div>
                    {otherDepartmentChannels.map(renderChannelItem)}
                  </div>
                )}
              </>
            )}
          </div>
        </aside>

        {/* Cột giữa: Khung hội thoại */}
        <section className={styles.chatMain} aria-label="Nội dung hội thoại">
          {/* Chọn kênh nhanh trên mobile */}
          <div className={styles.mobileChannelSelect}>
            <select
              className="input-control"
              value={activeChannelId}
              onChange={(e) => setActiveChannelId(e.target.value)}
              aria-label="Chọn nhóm trò chuyện"
            >
              {channels.map((ch) => (
                <option key={ch.id} value={ch.id}>
                  {ch.channelType === "ORG_GENERAL" ? "📢 " : "# "}
                  {ch.name} {ch.unreadCount > 0 ? `(${ch.unreadCount} mới)` : ""}
                </option>
              ))}
            </select>
          </div>

          {activeChannel ? (
            <>
              <header className={styles.chatHeader}>
                <div className={styles.chatHeaderInfo}>
                  <div className={styles.chatHeaderTitleRow}>
                    {activeChannel.channelType === "ORG_GENERAL" ||
                    activeChannel.isAnnouncementOnly ? (
                      <Megaphone size={16} color="var(--accent-primary)" />
                    ) : (
                      <Hash size={16} color="var(--accent-primary)" />
                    )}
                    <h2>{activeChannel.name}</h2>
                    {activeChannel.isAnnouncementOnly && (
                      <span className="status-badge is-neutral" style={{ fontSize: 11 }}>
                        <Lock size={11} /> Chỉ Quản lý gửi tin
                      </span>
                    )}
                  </div>
                  <p className={styles.chatHeaderSub}>
                    {activeChannel.description || `${activeChannel.memberCount} thành viên đang hoạt động`}
                  </p>
                </div>

                <div className={styles.chatHeaderActions}>
                  {isOrgAdmin && (
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => void handleToggleAnnouncement()}
                      disabled={updatingChannel}
                      title={
                        activeChannel.isAnnouncementOnly
                          ? "Mở cho tất cả thành viên gửi tin"
                          : "Bật chế độ chỉ Quản trị viên gửi tin"
                      }
                    >
                      {activeChannel.isAnnouncementOnly ? <Unlock size={14} /> : <Lock size={14} />}
                      <span>
                        {activeChannel.isAnnouncementOnly ? "Mở cho mọi người nhắn" : "Khóa: chỉ Quản lý nhắn"}
                      </span>
                    </button>
                  )}
                  <button
                    type="button"
                    className={`btn btn-ghost btn-sm ${searchOpen ? "is-active" : ""}`}
                    onClick={() => {
                      setSearchOpen((v) => !v);
                      if (searchOpen) setSearchQuery("");
                    }}
                    title="Tìm kiếm tin nhắn trong kênh"
                  >
                    <Search size={14} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setShowMembers((v) => !v)}
                    title="Danh sách thành viên kênh"
                  >
                    <Users size={14} />
                    <span>{members.length || activeChannel.memberCount}</span>
                  </button>
                </div>
              </header>

              {searchOpen && (
                <div className={styles.searchBar}>
                  <Search size={14} color="var(--ink-muted)" />
                  <input
                    type="search"
                    className="input-control"
                    style={{ flex: 1, minHeight: 34 }}
                    placeholder="Tìm từ khóa tin nhắn trong kênh này..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => {
                      setSearchOpen(false);
                      setSearchQuery("");
                    }}
                    aria-label="Đóng tìm kiếm"
                  >
                    <X size={14} />
                  </button>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  style={{
                    margin: "8px 20px 0",
                    padding: "8px 12px",
                    borderRadius: "var(--radius-sm)",
                    backgroundColor: "color-mix(in srgb, var(--status-err) 12%, transparent)",
                    color: "var(--status-err)",
                    fontSize: "var(--text-xs)",
                  }}
                >
                  {error}
                </div>
              )}

              <div className={styles.messageFeed} ref={feedRef}>
                {hasMore && (
                  <div className={styles.loadMoreWrap}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => void handleLoadOlder()}
                      disabled={loadingOlder}
                    >
                      {loadingOlder ? "Đang tải..." : "Tải tin nhắn cũ hơn"}
                    </button>
                  </div>
                )}

                {loadingMessages ? (
                  <div className={styles.emptyState}>
                    <Loader2 size={20} className="animate-spin" color="var(--accent-primary)" />
                    <span>Đang tải lịch sử trò chuyện...</span>
                  </div>
                ) : messages.length === 0 ? (
                  <div className={styles.emptyState}>
                    <MessageSquare size={28} />
                    <strong>Chưa có tin nhắn nào trong #{activeChannel.name}</strong>
                    <span>
                      {activeChannel.canPost
                        ? "Hãy gửi lời chào đầu tiên tới mọi người trong nhóm."
                        : "Các thông báo từ Quản trị viên doanh nghiệp sẽ xuất hiện tại đây."}
                    </span>
                  </div>
                ) : (
                  messages.map((msg, idx) => {
                    const prev = idx > 0 ? messages[idx - 1] : null;
                    const dayLabel = formatDayLabel(msg.createdAt);
                    const showDay = !prev || formatDayLabel(prev.createdAt) !== dayLabel;

                    if (msg.messageType === "SYSTEM") {
                      return (
                        <React.Fragment key={msg.id}>
                          {showDay && <div className={styles.dayDivider}>{dayLabel}</div>}
                          <div className={styles.systemRow}>
                            {msg.content} · {formatMsgTime(msg.createdAt)}
                          </div>
                        </React.Fragment>
                      );
                    }

                    const isMine = msg.senderUserId === user?.id;
                    const canDelete = !msg.deleted && (isMine || isOrgAdmin);

                    return (
                      <React.Fragment key={msg.id}>
                        {showDay && <div className={styles.dayDivider}>{dayLabel}</div>}
                        <div className={`${styles.msgRow} ${isMine ? styles.isMine : ""}`}>
                          <span className={styles.msgAvatar} aria-hidden="true">
                            {initials(msg.senderDisplayName)}
                          </span>
                          <div className={styles.msgBodyWrap}>
                            <div className={styles.msgMeta}>
                              <span className={styles.msgSender}>
                                {msg.senderDisplayName || "Thành viên"}
                              </span>
                              {msg.senderRole === "ADMIN" && (
                                <span className={styles.roleTag}>Admin</span>
                              )}
                              {msg.senderRole === "MANAGER" && (
                                <span className={styles.roleTag}>Quản lý</span>
                              )}
                              <span>{formatMsgTime(msg.createdAt)}</span>
                            </div>
                            <div className={styles.msgBubbleRow}>
                              <div
                                className={`${styles.msgBubble} ${msg.deleted ? styles.isDeleted : ""}`}
                              >
                                {msg.content}
                              </div>
                              {canDelete && (
                                <button
                                  type="button"
                                  className={styles.msgActionBtn}
                                  onClick={() => void handleDeleteMessage(msg.id)}
                                  title="Thu hồi tin nhắn"
                                  aria-label="Thu hồi tin nhắn"
                                >
                                  <Trash2 size={13} />
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      </React.Fragment>
                    );
                  })
                )}
              </div>

              <div className={styles.typingBar} aria-live="polite">
                {activeTypingNames.length > 0 &&
                  `${activeTypingNames.join(", ")} đang soạn tin nhắn...`}
              </div>

              <div className={styles.composerWrap}>
                {activeChannel.canPost ? (
                  <form className={styles.composerForm} onSubmit={(e) => void handleSend(e)}>
                    <textarea
                      className={styles.composerInput}
                      rows={1}
                      placeholder={`Nhắn vào #${activeChannel.name}... (Enter để gửi, Shift+Enter xuống dòng)`}
                      value={draft}
                      maxLength={4000}
                      disabled={sending}
                      onChange={(e) => {
                        setDraft(e.target.value);
                        if (e.target.value.trim()) {
                          socketRef.current?.sendTyping(activeChannel.id);
                        }
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void handleSend();
                        }
                      }}
                    />
                    <button
                      type="submit"
                      className="btn btn-primary"
                      style={{ minHeight: 42, paddingInline: 16 }}
                      disabled={sending || !draft.trim()}
                    >
                      {sending ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
                      <span>Gửi</span>
                    </button>
                  </form>
                ) : (
                  <div className={styles.readOnlyBanner} role="status">
                    <Lock size={14} />
                    <span>
                      Chỉ quản trị viên doanh nghiệp mới được gửi thông báo trong kênh{" "}
                      <strong>#{activeChannel.name}</strong>.
                    </span>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className={styles.emptyState}>
              <MessageSquare size={28} />
              <strong>Chọn một nhóm trò chuyện để bắt đầu</strong>
            </div>
          )}
        </section>

        {/* Cột phải: Thành viên kênh */}
        {showMembers && activeChannel && (
          <aside className={styles.memberPane} aria-label="Thành viên trong kênh">
            <div className={styles.paneHeader}>
              <div className={styles.paneHeaderTitle}>
                <h1 style={{ fontSize: "var(--text-sm)" }}>Thành viên ({members.length})</h1>
                <small>Nhân sự đang hoạt động trong kênh</small>
              </div>
            </div>
            <div className={styles.memberScroll}>
              {members.map((member) => (
                <div key={member.userId} className={styles.memberRow}>
                  <span className={styles.memberAvatarWrap}>
                    <span className={styles.msgAvatar} style={{ width: 30, height: 30, fontSize: 11 }}>
                      {initials(member.displayName)}
                    </span>
                    <span
                      className={`${styles.presenceDot} ${member.isOnline ? styles.isOnline : ""}`}
                      title={member.isOnline ? "Đang trực tuyến" : "Ngoại tuyến"}
                    />
                  </span>
                  <span className={styles.memberMeta}>
                    <strong>
                      {member.displayName}
                      {member.userId === user?.id ? " (Bạn)" : ""}
                    </strong>
                    <small>
                      {member.role === "ADMIN"
                        ? "Admin doanh nghiệp"
                        : member.role === "MANAGER"
                          ? "Quản lý"
                          : member.departmentName || "Nhân viên"}
                    </small>
                  </span>
                  {member.voiceEnrollmentCompleted && (
                    <span title="Đã đăng ký mẫu giọng nói">
                      <Mic size={13} color="var(--accent-primary)" />
                    </span>
                  )}
                </div>
              ))}
            </div>
          </aside>
        )}
      </div>
    </AppShell>
  );
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="auth-guard-screen">
          <div className="auth-guard-card" role="status">
            <Loader2 size={18} className="animate-spin" color="var(--accent-primary)" />
            <span>Đang mở phòng trò chuyện...</span>
          </div>
        </div>
      }
    >
      <ChatWorkspaceInner />
    </Suspense>
  );
}
