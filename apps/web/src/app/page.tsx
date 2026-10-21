/** Hiển thị trang giới thiệu và lối vào ứng dụng. */
"use client";

import React from "react";
import Link from "next/link";
import {
  Sparkles,
  ArrowRight,
  Shield,
  Zap,
  CheckCircle2,
  Volume2,
  ChevronRight,
  LogIn,
  Layers,
  Search,
} from "lucide-react";
import { useAuth } from "../features/auth/auth-context";

/** Hiển thị nội dung giới thiệu sản phẩm. */
export default function LandingPage() {
  const { user, isAuthenticated, logout } = useAuth();

  return (
    <div className="landing-container">
      {/* ── Navigation Bar ── */}
      <header className="landing-nav">
        <div className="nav-wrapper">
          <Link href="/" className="landing-logo">
            <div className="logo-icon">
              <Sparkles size={22} />
            </div>
            <span className="logo-text">AI Meeting Assistant</span>
          </Link>

          <nav className="nav-links">
            <a href="#features">Tính năng cốt lõi</a>
            <a href="#workflow">Quy trình</a>
            <a href="#metrics">Hiệu quả</a>
            <a href="#security">Bảo mật</a>
          </nav>

          <div className="nav-actions">
            {isAuthenticated ? (
              <div className="nav-user-profile">
                <span className="nav-welcome">
                  Xin chào, <strong>{user?.displayName || "Bạn"}</strong>
                </span>
                <Link href="/meetings" className="btn-primary-small">
                  <span>Vào Workspace</span>
                  <ArrowRight size={15} />
                </Link>
                <button
                  type="button"
                  onClick={logout}
                  className="btn-ghost-small"
                  title="Đăng xuất"
                >
                  Thoát
                </button>
              </div>
            ) : (
              <div className="nav-guest-actions">
                <Link href="/login" className="btn-ghost">
                  <LogIn size={16} />
                  <span>Đăng nhập</span>
                </Link>
                <Link href="/register" className="btn-primary">
                  <span>Bắt đầu miễn phí</span>
                  <ArrowRight size={16} />
                </Link>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* ── Hero Section ── */}
      <section className="hero-section">
        <div className="hero-content">
          <div className="hero-badge">
            <Sparkles size={16} className="badge-sparkle" />
            <span>Trợ lý họp kỹ thuật tiếng Việt thế hệ mới</span>
          </div>

          <h1 className="hero-title">
            Họp thông minh hơn, ra quyết định nhanh hơn với{" "}
            <span className="gradient-text">AI Meeting Assistant</span>
          </h1>

          <p className="hero-description">
            Tự động ghi âm, bóc băng tiếng Việt đa người nói, trích xuất biên bản tóm tắt
            và danh sách công việc (Action Items) có <strong>đối chiếu bằng chứng xác thực</strong>.
            Không còn nỗi lo bỏ sót quyết định quan trọng trong cuộc họp.
          </p>

          <div className="hero-cta-group">
            {isAuthenticated ? (
              <Link href="/meetings" className="btn-hero-primary">
                <span>Vào không gian làm việc của bạn</span>
                <ArrowRight size={18} />
              </Link>
            ) : (
              <>
                <Link href="/login" className="btn-hero-primary">
                  <span>Đăng nhập để vào cuộc họp</span>
                  <ArrowRight size={18} />
                </Link>
                <Link href="/register" className="btn-hero-secondary">
                  <span>Tạo tài khoản mới</span>
                </Link>
              </>
            )}
          </div>

          <div className="hero-trust-notes">
            <span>✓ Bóc băng chuẩn tiếng Việt</span>
            <span>✓ Có trích dẫn chứng cứ (Anti-hallucination)</span>
            <span>✓ Bảo mật dữ liệu doanh nghiệp</span>
          </div>
        </div>

        {/* ── Interactive Hero Mockup Card ── */}
        <div className="hero-preview">
          <div className="preview-window">
            <div className="preview-window-header">
              <div className="window-dots">
                <span className="dot dot-red" />
                <span className="dot dot-yellow" />
                <span className="dot dot-green" />
              </div>
              <div className="preview-window-title">
                Sprint 14 Planning & Architecture Review • Live AI
              </div>
              <div className="window-status-pill">
                <span className="status-live-dot" />
                <span>Đang phân tích</span>
              </div>
            </div>

            <div className="preview-window-body">
              {/* Audio waveform mockup */}
              <div className="preview-audio-bar">
                <div className="audio-play-badge">
                  <Volume2 size={16} />
                  <span>00:18:42 / 00:45:00</span>
                </div>
                <div className="audio-bars-graphic">
                  <span style={{ height: "40%" }} />
                  <span style={{ height: "70%" }} />
                  <span style={{ height: "100%" }} />
                  <span style={{ height: "55%" }} />
                  <span style={{ height: "85%" }} />
                  <span style={{ height: "35%" }} />
                  <span style={{ height: "90%" }} />
                  <span style={{ height: "60%" }} />
                  <span style={{ height: "75%" }} />
                  <span style={{ height: "30%" }} />
                  <span style={{ height: "80%" }} />
                  <span style={{ height: "95%" }} />
                  <span style={{ height: "50%" }} />
                  <span style={{ height: "65%" }} />
                  <span style={{ height: "40%" }} />
                </div>
                <div className="audio-speaker-pill">Speaker: Duy Lead</div>
              </div>

              {/* Live Transcript Segment */}
              <div className="preview-transcript-box">
                <div className="transcript-speaker-line">
                  <div className="speaker-avatar">DL</div>
                  <div className="speaker-meta">
                    <strong>Duy Lead</strong>
                    <span className="timestamp">18:32</span>
                  </div>
                </div>
                <p className="transcript-text">
                  “Chúng ta cần chốt triển khai JWT Auth Guard và bảo vệ endpoint API
                  trước khi phát hành bản thử nghiệm vào thứ 6 tuần này.”
                </p>
              </div>

              {/* AI Grounded Insights Card */}
              <div className="preview-ai-card">
                <div className="ai-card-header">
                  <div className="ai-badge">
                    <Sparkles size={14} />
                    <span>Trích xuất quyết định & Hành động (AI Verified)</span>
                  </div>
                  <span className="evidence-badge">
                    <CheckCircle2 size={12} />
                    100% Có bằng chứng
                  </span>
                </div>

                <div className="ai-action-items">
                  <div className="action-item-row">
                    <span className="action-checkbox checked">✓</span>
                    <div className="action-content">
                      <span className="action-text">Hoàn thiện AuthGuard chặn các route nội bộ</span>
                      <span className="action-meta">Người phụ trách: @Duy Lead • Hạn chót: T6</span>
                    </div>
                  </div>
                  <div className="action-item-row">
                    <span className="action-checkbox checked">✓</span>
                    <div className="action-content">
                      <span className="action-text">Cập nhật tài liệu API và Docker Compose cho toàn team</span>
                      <span className="action-meta">Người phụ trách: @Linh PM • Đã xác nhận</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── Key Metrics Section ── */}
      <section id="metrics" className="metrics-section">
        <div className="metrics-grid">
          <div className="metric-card">
            <div className="metric-number">98.5%</div>
            <div className="metric-label">Độ chính xác nhận diện tiếng Việt</div>
            <p className="metric-desc">Tối ưu riêng cho thuật ngữ kỹ thuật, công nghệ và họp dự án.</p>
          </div>
          <div className="metric-card">
            <div className="metric-number">80%</div>
            <div className="metric-label">Tiết kiệm thời gian làm biên bản</div>
            <p className="metric-desc">Tự động tổng hợp đầu việc, người chịu trách nhiệm và deadline.</p>
          </div>
          <div className="metric-card">
            <div className="metric-number">100%</div>
            <div className="metric-label">Đối chiếu bằng chứng xác thực</div>
            <p className="metric-desc">Mọi trích xuất đều kèm mốc thời gian và trích dẫn giọng nói thực tế.</p>
          </div>
          <div className="metric-card">
            <div className="metric-number">0s</div>
            <div className="metric-label">Độ trễ truy cập không gian họp</div>
            <p className="metric-desc">Bảo vệ phiên làm việc với JWT và cơ chế bảo mật doanh nghiệp.</p>
          </div>
        </div>
      </section>

      {/* ── Core Features Section ── */}
      <section id="features" className="features-section">
        <div className="section-header">
          <div className="section-badge">TÍNH NĂNG VƯỢT TRỘI</div>
          <h2>Công nghệ AI phục vụ các đội ngũ kỹ thuật hiện đại</h2>
          <p>
            Giải quyết triệt để vấn đề họp nhiều nhưng quên việc, biên bản sơ sài và thiếu tính cam kết.
          </p>
        </div>

        <div className="features-grid">
          <div className="feature-card">
            <div className="feature-icon-box brand">
              <Volume2 size={24} />
            </div>
            <h3>Bóc băng đa người nói (ASR & Diarization)</h3>
            <p>
              Tự động phân biệt giọng từng thành viên trong phòng họp. Chuyển đổi âm thanh
              thành văn bản chính xác với dấu câu và phân đoạn ngữ nghĩa tự nhiên.
            </p>
          </div>

          <div className="feature-card">
            <div className="feature-icon-box warning">
              <CheckCircle2 size={24} />
            </div>
            <h3>Trích xuất Action Items & Quyết định</h3>
            <p>
              Tự động gom nhóm các việc cần làm, xác định rõ ai nhận việc, thời hạn hoàn thành
              và các quyết định đồng thuận được chốt trong cuộc họp.
            </p>
          </div>

          <div className="feature-card">
            <div className="feature-icon-box success">
              <Search size={24} />
            </div>
            <h3>Đối chiếu chứng cứ (Evidence Grounding)</h3>
            <p>
              Nói không với ảo giác AI. Mỗi bullet tóm tắt đều có thể bấm vào để nghe lại
              đúng đoạn ghi âm thực tế làm chứng cứ xác minh.
            </p>
          </div>

          <div className="feature-card">
            <div className="feature-icon-box info">
              <Shield size={24} />
            </div>
            <h3>Bảo mật & Quản lý phiên an toàn</h3>
            <p>
              Hệ thống xác thực JWT, phân quyền cấp tổ chức chặt chẽ. Chỉ thành viên được cấp quyền
              mới có thể xem và quản lý biên bản cuộc họp.
            </p>
          </div>

          <div className="feature-card">
            <div className="feature-icon-box purple">
              <Layers size={24} />
            </div>
            <h3>Xuất biên bản họp đa định dạng</h3>
            <p>
              Tải về biên bản dạng Markdown, PDF, JSON hoặc chia sẻ nhanh qua đường link nội bộ
              cho các bên liên quan sau mỗi buổi họp.
            </p>
          </div>

          <div className="feature-card">
            <div className="feature-icon-box indigo">
              <Zap size={24} />
            </div>
            <h3>Kiến trúc Microservices hiệu năng cao</h3>
            <p>
              Backend FastAPI phi tập trung kết hợp Celery Worker xử lý ngầm, đảm bảo ứng dụng
              luôn mượt mà dù đang xử lý file ghi âm dài nhiều giờ.
            </p>
          </div>
        </div>
      </section>

      {/* ── Workflow Section ── */}
      <section id="workflow" className="workflow-section">
        <div className="section-header">
          <div className="section-badge">QUY TRÌNH TINH GỌN</div>
          <h2>Chỉ 3 bước để có biên bản họp chuẩn xác</h2>
          <p>Đơn giản hóa quy trình ghi chép cuộc họp cho cả đội ngũ của bạn.</p>
        </div>

        <div className="workflow-steps">
          <div className="step-card">
            <div className="step-number">01</div>
            <h3>Ghi âm hoặc Tải lên</h3>
            <p>Bắt đầu thu âm trực tiếp trong buổi họp hoặc tải file âm thanh `.mp3`, `.wav` lên hệ thống.</p>
            <div className="step-arrow">
              <ChevronRight size={20} />
            </div>
          </div>

          <div className="step-card">
            <div className="step-number">02</div>
            <h3>AI Xử lý & Phân tích</h3>
            <p>Hệ thống tự động bóc băng, nhận diện người nói và tổng hợp biên bản họp có bằng chứng.</p>
            <div className="step-arrow">
              <ChevronRight size={20} />
            </div>
          </div>

          <div className="step-card">
            <div className="step-number">03</div>
            <h3>Xác nhận & Phân công</h3>
            <p>Xem lại các đầu việc, xác nhận cam kết và xuất bản biên bản gửi cho toàn bộ thành viên.</p>
          </div>
        </div>
      </section>

      {/* ── Security Section ── */}
      <section id="security" className="security-section">
        <div className="security-container">
          <div className="security-icon-circle">
            <Shield size={36} />
          </div>
          <h2>Bảo mật & Quyền riêng tư là ưu tiên hàng đầu</h2>
          <p>
            Dữ liệu ghi âm và biên bản nội bộ là tài sản nhạy cảm. Hệ thống của chúng tôi áp dụng
            chuẩn mã hóa mật khẩu PBKDF2-SHA256, xác thực chữ ký số JWT và kiểm soát phân quyền
            theo từng không gian làm việc (Tenant Isolation).
          </p>
          <div className="security-badges">
            <span className="sec-badge">
              <CheckCircle2 size={16} /> Token-based Authentication
            </span>
            <span className="sec-badge">
              <CheckCircle2 size={16} /> Role-based Tenant Access
            </span>
            <span className="sec-badge">
              <CheckCircle2 size={16} /> Isolated S3 Storage
            </span>
          </div>
        </div>
      </section>

      {/* ── Final Call to Action ── */}
      <section className="cta-banner-section">
        <div className="cta-card">
          <div className="cta-sparkle">
            <Sparkles size={32} />
          </div>
          <h2>Sẵn sàng chuyển đổi cách đội ngũ của bạn họp?</h2>
          <p>
            Đăng nhập ngay hôm nay để trải nghiệm không gian quản lý cuộc họp thông minh với AI.
          </p>
          <div className="cta-buttons">
            {isAuthenticated ? (
              <Link href="/meetings" className="btn-cta-primary">
                <span>Vào không gian làm việc ngay</span>
                <ArrowRight size={18} />
              </Link>
            ) : (
              <>
                <Link href="/login" className="btn-cta-primary">
                  <span>Đăng nhập vào hệ thống</span>
                  <ArrowRight size={18} />
                </Link>
                <Link href="/register" className="btn-cta-secondary">
                  <span>Đăng ký tài khoản mới</span>
                </Link>
              </>
            )}
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="landing-footer">
        <div className="footer-content">
          <div className="footer-brand">
            <div className="logo-group">
              <div className="logo-icon small">
                <Sparkles size={16} />
              </div>
              <strong>AI Meeting Assistant</strong>
            </div>
            <p>Trợ lý họp kỹ thuật tiếng Việt với kiểm toán bằng chứng xác thực.</p>
          </div>
          <div className="footer-links-group">
            <div className="footer-col">
              <h4>Điều hướng</h4>
              <Link href="/login">Đăng nhập</Link>
              <Link href="/register">Đăng ký</Link>
              <Link href="/meetings">Không gian làm việc</Link>
            </div>
            <div className="footer-col">
              <h4>Tính năng</h4>
              <a href="#features">Bóc băng ASR</a>
              <a href="#features">Trích xuất Action Items</a>
              <a href="#security">Bảo mật JWT</a>
            </div>
            <div className="footer-col">
              <h4>Dự án</h4>
              <span>Phiên bản 0.1.0-MVP</span>
              <span>FastAPI & Next.js 15</span>
              <span>PostgreSQL & Redis</span>
            </div>
          </div>
        </div>
        <div className="footer-bottom">
          <p>© 2026 AI Meeting Assistant Team. Bản quyền thuộc về đội ngũ phát triển dự án.</p>
        </div>
      </footer>
    </div>
  );
}
