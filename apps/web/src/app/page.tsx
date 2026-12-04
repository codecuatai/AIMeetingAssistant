/** Trang giới thiệu sản phẩm tập trung vào khả năng kiểm chứng nội dung họp bằng âm thanh gốc. */
"use client";

import { useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import {
  AudioLines,
  Check,
  FileCheck2,
  Lock,
  Menu,
  MessageSquareText,
  Mic,
  Play,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../features/auth/auth-context";
import { BrandMark } from "../components/ui/BrandMark";
import styles from "./landing.module.css";

interface DemoEvidence {
  id: string;
  kind: string;
  summary: string;
  speaker: string;
  timestamp: string;
  progressPercent: number;
  quote: string;
}

const evidenceSamples: DemoEvidence[] = [
  {
    id: "decision",
    kind: "Quyết định đã chốt",
    summary: "Chuyển luồng xác thực sang phiên token ngắn hạn và kiểm tra lại trước kỳ phát hành thứ Sáu.",
    speaker: "Lan · Trưởng nhóm Backend",
    timestamp: "04:18",
    progressPercent: 28,
    quote:
      "Mình chốt dùng token ngắn hạn cho luồng đăng nhập mới, đội kiểm thử sẽ rà lại toàn bộ trước 16 giờ thứ Sáu.",
  },
  {
    id: "action",
    kind: "Việc cần làm · Minh phụ trách",
    summary: "Bổ sung kịch bản kiểm thử hết hạn phiên và đối chiếu lại log với nhóm hạ tầng.",
    speaker: "Minh · Kỹ sư QA",
    timestamp: "09:42",
    progressPercent: 64,
    quote:
      "Phần kịch bản hết hạn phiên để tôi viết bổ sung trong ngày mai rồi gửi lại kết quả cho bên hạ tầng.",
  },
  {
    id: "open",
    kind: "Vấn đề chưa thống nhất",
    summary: "Chưa chốt thời gian lưu trữ file ghi âm mặc định cho nhóm khách hàng doanh nghiệp.",
    speaker: "Huy · Quản lý sản phẩm",
    timestamp: "13:05",
    progressPercent: 86,
    quote:
      "Chính sách giữ file ghi âm 30 hay 90 ngày thì đợi xin thêm ý kiến pháp chế rồi mình chốt ở buổi sau.",
  },
];

/** Trang chủ sản phẩm. */
export default function LandingPage() {
  const { user, isAuthenticated } = useAuth();
  const [selectedId, setSelectedId] = useState<string>(evidenceSamples[0].id);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const selectedEvidence =
    evidenceSamples.find((item) => item.id === selectedId) ?? evidenceSamples[0];

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div className={styles.headerInner}>
          <Link href="/" className={styles.brand}>
            <BrandMark size={28} />
            <span>Trợ lý họp</span>
          </Link>

          <nav className={styles.navLinks} aria-label="Điều hướng giới thiệu">
            <a href="#evidence">Đối chiếu bằng chứng</a>
            <a href="#workflow">Quy trình xử lý</a>
            <a href="#security">Bảo mật</a>
          </nav>

          <div className={styles.navActions}>
            {isAuthenticated ? (
              <Link href={"/projects" as Route} className="btn btn-primary btn-sm">
                Mở không gian làm việc ({user?.displayName})
              </Link>
            ) : (
              <>
                <Link href={"/login" as Route} className="btn btn-ghost btn-sm">
                  Đăng nhập
                </Link>
                <Link href={"/register" as Route} className="btn btn-primary btn-sm">
                  Tạo tài khoản
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            className={styles.menuBtn}
            onClick={() => setMobileMenuOpen((open) => !open)}
            aria-label={mobileMenuOpen ? "Đóng menu" : "Mở menu"}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>

        {mobileMenuOpen && (
          <div className={styles.mobileMenu}>
            <a href="#evidence" onClick={() => setMobileMenuOpen(false)}>
              Đối chiếu bằng chứng
            </a>
            <a href="#workflow" onClick={() => setMobileMenuOpen(false)}>
              Quy trình xử lý
            </a>
            <a href="#security" onClick={() => setMobileMenuOpen(false)}>
              Bảo mật
            </a>
            <div className={styles.mobileMenuActions}>
              {isAuthenticated ? (
                <Link
                  href={"/projects" as Route}
                  className="btn btn-primary btn-sm"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  Vào Workspace
                </Link>
              ) : (
                <>
                  <Link
                    href={"/login" as Route}
                    className="btn btn-secondary btn-sm"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    Đăng nhập
                  </Link>
                  <Link
                    href={"/register" as Route}
                    className="btn btn-primary btn-sm"
                    onClick={() => setMobileMenuOpen(false)}
                  >
                    Tạo tài khoản
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      <main>
        <section className={styles.hero}>
          <div className={styles.heroCopy}>
            <h1 className={styles.heroTitle}>
              Mỗi kết luận sau cuộc họp đều kiểm chứng được bằng giọng nói gốc.
            </h1>
            <p className={styles.heroLead}>
              Ghi âm trực tiếp hoặc tải tệp họp lên. Hệ thống tự động bóc băng tiếng Việt theo
              từng người nói, tổng hợp quyết định và việc cần làm, kèm đường dẫn nghe lại đúng câu
              đã phát biểu.
            </p>
            <div className={styles.heroCtas}>
              <Link
                href={(isAuthenticated ? "/projects" : "/login") as Route}
                className="btn btn-primary btn-lg"
              >
                {isAuthenticated ? "Vào danh sách cuộc họp" : "Đăng nhập để bắt đầu"}
              </Link>
              <a href="#evidence" className="btn btn-secondary btn-lg">
                Xem cách đối chiếu
              </a>
            </div>
            <div className={styles.heroNotes}>
              <span className={styles.heroNoteItem}>
                <Check size={14} color="var(--accent-primary)" /> Tiếng Việt phân tách người nói
              </span>
              <span className={styles.heroNoteItem}>
                <Check size={14} color="var(--accent-primary)" /> Trích dẫn gắn mốc thời gian
              </span>
              <span className={styles.heroNoteItem}>
                <Check size={14} color="var(--accent-primary)" /> Xuất biên bản Markdown
              </span>
            </div>
          </div>

          <div className={styles.showcase} aria-label="Minh họa đối chiếu từ tóm tắt tới đoạn âm thanh">
            <div className={styles.showcaseTop}>
              <span className={styles.showcaseTitle}>
                Kiểm chứng biên bản · Chọn một mục để xem câu nói gốc
              </span>
              <span className={styles.showcaseHint}>Mẫu tương tác</span>
            </div>

            <div className={styles.showcaseBody}>
              <div className={styles.insightList} role="tablist" aria-label="Các mục mẫu trong biên bản">
                {evidenceSamples.map((sample) => {
                  const active = sample.id === selectedEvidence.id;
                  return (
                    <button
                      key={sample.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      className={`${styles.insightItem} ${active ? styles.active : ""}`}
                      onClick={() => setSelectedId(sample.id)}
                    >
                      <span className={styles.insightMeta}>
                        <span>{sample.kind}</span>
                        <span className="mono-num">{sample.timestamp}</span>
                      </span>
                      <span className={styles.insightText}>{sample.summary}</span>
                    </button>
                  );
                })}
              </div>

              <div className={styles.quoteBox}>
                <div className={styles.quoteRow}>
                  <span className={styles.quoteTime}>
                    <Play size={11} style={{ marginRight: 3, verticalAlign: "-1px" }} />
                    {selectedEvidence.timestamp}
                  </span>
                  <div>
                    <span className={styles.quoteSpeaker}>{selectedEvidence.speaker}</span>
                    <p className={styles.quoteVerbal}>“{selectedEvidence.quote}”</p>
                  </div>
                </div>

                <div className={styles.timelineTrack} aria-hidden="true">
                  <div className={styles.timelineBar}>
                    <div
                      className={styles.timelineFill}
                      style={{ width: `${selectedEvidence.progressPercent}%` }}
                    />
                  </div>
                  <div className={styles.timelineMeta}>
                    <span>00:00</span>
                    <span>Đang trỏ tại {selectedEvidence.timestamp}</span>
                    <span>15:10</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className={styles.section} id="evidence">
          <div className={styles.sectionHeader}>
            <h2>Thiết kế cho công việc rà soát sau cuộc họp</h2>
            <p>
              Không dừng lại ở một đoạn văn bản tóm tắt chung chung, toàn bộ không gian làm việc
              xoay quanh việc kiểm tra tính xác thực trước khi chia sẻ cho cả nhóm.
            </p>
          </div>

          <div className={styles.ledgerList}>
            <article className={styles.ledgerRow}>
              <div className={styles.ledgerLabel}>
                <Mic size={16} />
                <span>Thu âm & tệp nguồn</span>
              </div>
              <h3 className={styles.ledgerTitle}>
                Ghi trực tiếp từ trình duyệt hoặc tải tệp video, audio sẵn có
              </h3>
              <p className={styles.ledgerDesc}>
                Hỗ trợ thu đồng thời microphone và âm thanh từ cửa sổ họp trực tuyến, lưu bản khôi
                phục tạm trong trình duyệt nếu mất kết nối và giữ nguyên tệp gốc để đối chiếu.
              </p>
            </article>

            <article className={styles.ledgerRow}>
              <div className={styles.ledgerLabel}>
                <Users size={16} />
                <span>Bản ghi theo người nói</span>
              </div>
              <h3 className={styles.ledgerTitle}>
                Gom lượt nói liền mạch, lọc nhanh và gộp nhãn thủ công
              </h3>
              <p className={styles.ledgerDesc}>
                Mỗi lượt nói gắn mốc thời gian cụ thể. Nếu hệ thống tách nhầm một người thành hai
                nhãn, bạn có thể nghe đối chiếu và gộp lại chỉ với một thao tác.
              </p>
            </article>

            <article className={styles.ledgerRow}>
              <div className={styles.ledgerLabel}>
                <MessageSquareText size={16} />
                <span>Hỏi đáp bám sát ngữ cảnh</span>
              </div>
              <h3 className={styles.ledgerTitle}>
                Đặt câu hỏi tự nhiên và mở thẳng đoạn trích dẫn trong băng
              </h3>
              <p className={styles.ledgerDesc}>
                Mỗi câu trả lời trong mục Hỏi đáp hay mỗi đầu việc trong Kế hoạch hành động đều đi
                kèm nút nghe lại đúng đoạn đã được nhắc tới.
              </p>
            </article>
          </div>
        </section>

        <section className={styles.section} id="workflow">
          <div className={styles.sectionHeader}>
            <h2>Quy trình xử lý khép kín trong ba bước</h2>
            <p>Dữ liệu đầu ra luôn chờ con người xác nhận trước khi chốt thành biên bản chính thức.</p>
          </div>

          <div className={styles.workflowGrid}>
            <div className={styles.workflowStep}>
              <span className={styles.workflowOrder}>01 · Đưa âm thanh vào</span>
              <h3>Ghi âm hoặc tải tệp lên</h3>
              <p>
                Tải file âm thanh, video sau cuộc họp (tối đa 200 MB) hoặc mở phiên ghi âm trực
                tiếp ngay khi cuộc họp bắt đầu.
              </p>
            </div>

            <div className={`${styles.workflowStep} ${styles.isHighlighted}`}>
              <span className={styles.workflowOrder}>02 · Chuyển văn bản & phân tích</span>
              <h3>Làm sạch tiếng, tách người nói và trích xuất</h3>
              <p>
                Tự động khử nhiễu nền, bóc băng tiếng Việt và phân loại quyết định đã chốt, vấn đề
                còn bỏ ngỏ cùng danh sách việc cần làm.
              </p>
            </div>

            <div className={styles.workflowStep}>
              <span className={styles.workflowOrder}>03 · Rà soát & bàn giao</span>
              <h3>Nghe đối chiếu và duyệt biên bản</h3>
              <p>
                Chỉ định người phụ trách cho các việc còn thiếu, kiểm tra các đoạn dẫn chứng rồi tải
                biên bản Markdown về lưu trữ.
              </p>
            </div>
          </div>
        </section>

        <section className={styles.section} id="security">
          <div className={styles.trustGrid}>
            <div className={styles.trustItem}>
              <Lock size={18} className={styles.trustIcon} />
              <div>
                <strong>Xác thực tài khoản & phiên làm việc</strong>
                <p>Mọi cuộc họp và biên bản chỉ truy cập được sau khi đăng nhập tài khoản hợp lệ.</p>
              </div>
            </div>

            <div className={styles.trustItem}>
              <AudioLines size={18} className={styles.trustIcon} />
              <div>
                <strong>Giữ lại âm thanh gốc theo từng bước</strong>
                <p>Từ bản thu gốc tới bản đã lọc nhiễu đều được lưu tách biệt để kiểm tra khi cần.</p>
              </div>
            </div>

            <div className={styles.trustItem}>
              <ShieldCheck size={18} className={styles.trustIcon} />
              <div>
                <strong>Kiểm duyệt trước khi chốt</strong>
                <p>Phân biệt rõ nội dung AI gợi ý và biên bản đã được người chủ trì xác nhận.</p>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <span>Trợ lý họp · Không gian ghi chép và kiểm chứng biên bản cuộc họp</span>
          <span>
            <FileCheck2 size={13} style={{ verticalAlign: "-2px", marginRight: 5 }} />
            Hỗ trợ tiếng Việt · Đối chiếu âm thanh gốc
          </span>
        </div>
      </footer>
    </div>
  );
}
