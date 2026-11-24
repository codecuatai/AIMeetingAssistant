/** Trang đăng ký 2 luồng: Tạo Doanh nghiệp/Team mới hoặc Tham gia bằng Mã doanh nghiệp. */
"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import type { Route } from "next";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowLeft,
  Building2,
  Check,
  Copy,
  Eye,
  EyeOff,
  Loader2,
  Plus,
  Search,
  Users,
  X,
} from "lucide-react";
import type { OrganizationLookupResponse, WorkspaceType } from "@ai-meeting/contracts";
import { useAuth } from "../../features/auth/auth-context";
import { api } from "../../features/meetings/api";
import { BrandMark } from "../../components/ui/BrandMark";
import styles from "../auth.module.css";

type RegisterTab = "create_org" | "join_member";

const DEFAULT_DEPARTMENTS = ["Ban Nhân sự", "Ban Công nghệ thông tin", "Ban Sale"];

function RegisterForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = searchParams.get("redirect") || "/meetings";
  const { registerOrganization, registerMember, error, clearError, isAuthenticated, user } = useAuth();

  const [activeTab, setActiveTab] = useState<RegisterTab>("create_org");

  // Luồng 1: Tạo Doanh nghiệp / Team mới
  const [workspaceType, setWorkspaceType] = useState<WorkspaceType>("ENTERPRISE");
  const [organizationName, setOrganizationName] = useState("");
  const [departments, setDepartments] = useState<string[]>(DEFAULT_DEPARTMENTS);
  const [newDepartment, setNewDepartment] = useState("");
  const [adminDisplayName, setAdminDisplayName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminPassword, setAdminPassword] = useState("");

  // Luồng 2: Nhân viên tham gia bằng mã doanh nghiệp
  const [companyCodeInput, setCompanyCodeInput] = useState("");
  const [lookupResult, setLookupResult] = useState<OrganizationLookupResponse | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [lookingUp, setLookingUp] = useState(false);
  const [selectedDepartmentId, setSelectedDepartmentId] = useState("");
  const [memberDisplayName, setMemberDisplayName] = useState("");
  const [memberEmail, setMemberEmail] = useState("");
  const [memberPassword, setMemberPassword] = useState("");

  // Trạng thái chung
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [createdCompanyCode, setCreatedCompanyCode] = useState<string | null>(null);
  const [createdOrgName, setCreatedOrgName] = useState<string | null>(null);
  const [copiedCode, setCopiedCode] = useState(false);

  useEffect(() => {
    if (isAuthenticated && !createdCompanyCode) {
      if (user?.voiceEnrollmentRequired && !user.voiceEnrollmentCompleted) {
        router.replace("/onboarding/voice" as Route);
      } else {
        router.replace(redirectTarget as Route);
      }
    }
  }, [isAuthenticated, createdCompanyCode, user, redirectTarget, router]);

  const handleAddDepartment = () => {
    const trimmed = newDepartment.trim();
    if (!trimmed) return;
    if (!departments.some((d) => d.toLowerCase() === trimmed.toLowerCase())) {
      setDepartments((prev) => [...prev, trimmed]);
    }
    setNewDepartment("");
  };

  const handleRemoveDepartment = (target: string) => {
    setDepartments((prev) => prev.filter((item) => item !== target));
  };

  const handleLookupCode = async () => {
    const trimmed = companyCodeInput.trim();
    if (trimmed.length < 4) {
      setLookupError("Vui lòng nhập mã doanh nghiệp hoặc mã mời team hợp lệ.");
      return;
    }
    setLookingUp(true);
    setLookupError(null);
    clearError();
    try {
      const info = await api.lookupOrganization(trimmed);
      setLookupResult(info);
      setSelectedDepartmentId(info.departments[0]?.id ?? "");
    } catch (err: unknown) {
      setLookupResult(null);
      setSelectedDepartmentId("");
      setLookupError(err instanceof Error ? err.message : "Không tìm thấy mã doanh nghiệp.");
    } finally {
      setLookingUp(false);
    }
  };

  const handleCreateOrganization = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!organizationName.trim() || !adminDisplayName.trim() || !adminEmail.trim() || !adminPassword) {
      return;
    }
    if (workspaceType === "ENTERPRISE" && departments.length === 0) {
      return;
    }
    setIsSubmitting(true);
    try {
      const created = await registerOrganization({
        workspaceType,
        organizationName: organizationName.trim(),
        departments: workspaceType === "ENTERPRISE" ? departments : [],
        adminEmail: adminEmail.trim(),
        password: adminPassword,
        displayName: adminDisplayName.trim(),
      });
      setCreatedCompanyCode(created.companyCode ?? null);
      setCreatedOrgName(created.organizationName ?? organizationName.trim());
    } catch {
      // Lỗi đã được hiển thị qua auth context.
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleJoinMember = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!lookupResult || !memberDisplayName.trim() || !memberEmail.trim() || !memberPassword) {
      return;
    }
    if (lookupResult.workspaceType === "ENTERPRISE" && !selectedDepartmentId) {
      setLookupError("Vui lòng chọn phòng ban của bạn.");
      return;
    }
    setIsSubmitting(true);
    try {
      const joined = await registerMember({
        companyCode: lookupResult.companyCode,
        departmentId: lookupResult.workspaceType === "ENTERPRISE" ? selectedDepartmentId : null,
        email: memberEmail.trim(),
        password: memberPassword,
        displayName: memberDisplayName.trim(),
      });
      if (joined.voiceEnrollmentRequired) {
        router.push("/onboarding/voice" as Route);
      } else {
        router.push(redirectTarget as Route);
      }
    } catch {
      // Lỗi đã được hiển thị qua auth context.
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCopyCode = async () => {
    if (!createdCompanyCode) return;
    await navigator.clipboard.writeText(createdCompanyCode).catch(() => undefined);
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 2000);
  };

  if (createdCompanyCode) {
    return (
      <div className={styles.formPanel}>
        <div className={styles.formHeader}>
          <h1>Đăng ký tổ chức thành công</h1>
          <p>
            Không gian <strong>{createdOrgName}</strong> đã sẵn sàng cùng tài khoản quản trị nội bộ
            của bạn.
          </p>
        </div>

        <div className={styles.codeCard}>
          <div>
            <span className="field-label">Mã doanh nghiệp / Mã mời thành viên</span>
            <p className="field-hint" style={{ margin: "4px 0 0" }}>
              Gửi mã này cho nhân viên hoặc thành viên để họ tự tạo tài khoản và chọn phòng ban.
            </p>
          </div>
          <div className={styles.codeValueRow}>
            <span className={styles.codeValue}>{createdCompanyCode}</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={handleCopyCode}>
              {copiedCode ? <Check size={14} color="var(--status-ok)" /> : <Copy size={14} />}
              <span>{copiedCode ? "Đã sao chép" : "Sao chép"}</span>
            </button>
          </div>
        </div>

        <div style={{ display: "grid", gap: "var(--space-2)" }}>
          <button
            type="button"
            className="btn btn-primary btn-lg"
            onClick={() => router.push("/org/admin" as Route)}
          >
            Mở trang Quản trị doanh nghiệp
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => router.push("/meetings" as Route)}
          >
            Vào không gian cuộc họp
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.formPanel}>
      <Link href="/" className={styles.mobileBrand}>
        <BrandMark size={26} />
        <span>Trợ lý họp</span>
      </Link>

      <div className={styles.formHeader}>
        <h1>Đăng ký tài khoản</h1>
        <p>Chọn tạo doanh nghiệp / team mới hoặc nhập mã doanh nghiệp để tham gia phòng ban.</p>
      </div>

      <div className={styles.tabSwitch} role="tablist" aria-label="Loại đăng ký">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "create_org"}
          className={`${styles.tabBtn} ${activeTab === "create_org" ? styles.tabActive : ""}`}
          onClick={() => {
            clearError();
            setLookupError(null);
            setActiveTab("create_org");
          }}
        >
          Tạo Doanh nghiệp / Team
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "join_member"}
          className={`${styles.tabBtn} ${activeTab === "join_member" ? styles.tabActive : ""}`}
          onClick={() => {
            clearError();
            setLookupError(null);
            setActiveTab("join_member");
          }}
        >
          Tham gia bằng Mã
        </button>
      </div>

      {(error || lookupError) && (
        <div className={styles.errorBanner} role="alert">
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{error || lookupError}</span>
        </div>
      )}

      {activeTab === "create_org" ? (
        <form onSubmit={handleCreateOrganization} className={styles.form} noValidate>
          <div className="field-group">
            <span className="field-label">Mô hình quản lý</span>
            <div className={styles.modeRow}>
              <button
                type="button"
                className={`${styles.modeCard} ${workspaceType === "ENTERPRISE" ? styles.modeSelected : ""}`}
                onClick={() => setWorkspaceType("ENTERPRISE")}
              >
                <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Building2 size={14} /> Doanh nghiệp
                </strong>
                <small>Chia phòng ban, duyệt nhân viên & bắt buộc thu mẫu giọng nói.</small>
              </button>
              <button
                type="button"
                className={`${styles.modeCard} ${workspaceType === "TEAM" ? styles.modeSelected : ""}`}
                onClick={() => setWorkspaceType("TEAM")}
              >
                <strong style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                  <Users size={14} /> Teamwork tự do
                </strong>
                <small>Mời nhóm nhanh bằng mã, không bắt buộc phòng ban & giọng nói.</small>
              </button>
            </div>
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="org-name">
              {workspaceType === "ENTERPRISE" ? "Tên doanh nghiệp" : "Tên nhóm làm việc"}
            </label>
            <input
              id="org-name"
              type="text"
              required
              className="input-control"
              placeholder={workspaceType === "ENTERPRISE" ? "Công ty Cổ phần Công nghệ ABC" : "Nhóm Dự án Sản phẩm"}
              value={organizationName}
              onChange={(event) => {
                clearError();
                setOrganizationName(event.target.value);
              }}
              disabled={isSubmitting}
            />
          </div>

          {workspaceType === "ENTERPRISE" && (
            <div className="field-group">
              <label className="field-label" htmlFor="dept-input">
                Danh sách phòng ban ban đầu
              </label>
              <div className={styles.chipList}>
                {departments.map((dept) => (
                  <span key={dept} className={styles.chip}>
                    <span>{dept}</span>
                    <button
                      type="button"
                      className={styles.chipRemove}
                      onClick={() => handleRemoveDepartment(dept)}
                      aria-label={`Bỏ ${dept}`}
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))}
              </div>
              <div className={styles.inlineRow}>
                <input
                  id="dept-input"
                  type="text"
                  className="input-control"
                  placeholder="Thêm phòng ban (vd: Ban Marketing)"
                  value={newDepartment}
                  onChange={(event) => setNewDepartment(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      handleAddDepartment();
                    }
                  }}
                  disabled={isSubmitting}
                />
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={handleAddDepartment}
                  disabled={!newDepartment.trim() || isSubmitting}
                >
                  <Plus size={14} /> Thêm
                </button>
              </div>
            </div>
          )}

          <div className="field-group">
            <label className="field-label" htmlFor="admin-name">
              Họ tên Quản trị viên {workspaceType === "ENTERPRISE" ? "doanh nghiệp" : "nhóm"}
            </label>
            <input
              id="admin-name"
              type="text"
              required
              className="input-control"
              placeholder="Nguyễn Minh Anh"
              value={adminDisplayName}
              onChange={(event) => {
                clearError();
                setAdminDisplayName(event.target.value);
              }}
              disabled={isSubmitting}
            />
          </div>

          <div className="field-group">
            <label className="field-label" htmlFor="admin-email">
              Email quản trị
            </label>
            <input
              id="admin-email"
              type="email"
              autoComplete="email"
              required
              className="input-control"
              placeholder="admin@congty.vn"
              value={adminEmail}
              onChange={(event) => {
                clearError();
                setAdminEmail(event.target.value);
              }}
              disabled={isSubmitting}
            />
          </div>

          <div className="field-group">
            <div className={styles.labelRow}>
              <label className="field-label" htmlFor="admin-password">
                Mật khẩu
              </label>
              <span className="field-hint">Tối thiểu 6 ký tự</span>
            </div>
            <div className={styles.inputWrap}>
              <input
                id="admin-password"
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                required
                minLength={6}
                className={`input-control ${styles.passwordInput}`}
                placeholder="Nhập mật khẩu an toàn"
                value={adminPassword}
                onChange={(event) => {
                  clearError();
                  setAdminPassword(event.target.value);
                }}
                disabled={isSubmitting}
              />
              <button
                type="button"
                className={styles.eyeBtn}
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-lg"
            disabled={
              isSubmitting ||
              !organizationName.trim() ||
              !adminDisplayName.trim() ||
              !adminEmail.trim() ||
              !adminPassword ||
              (workspaceType === "ENTERPRISE" && departments.length === 0)
            }
          >
            {isSubmitting && <Loader2 size={16} className="animate-spin" />}
            <span>
              {isSubmitting
                ? "Đang khởi tạo..."
                : workspaceType === "ENTERPRISE"
                  ? "Đăng ký doanh nghiệp & nhận mã"
                  : "Tạo nhóm Teamwork"}
            </span>
          </button>
        </form>
      ) : (
        <form onSubmit={handleJoinMember} className={styles.form} noValidate>
          <div className="field-group">
            <label className="field-label" htmlFor="company-code">
              Mã doanh nghiệp / Mã mời team
            </label>
            <div className={styles.inlineRow}>
              <input
                id="company-code"
                type="text"
                className="input-control"
                placeholder="Ví dụ: ENT-7K9P2M"
                value={companyCodeInput}
                onChange={(event) => {
                  setCompanyCodeInput(event.target.value.toUpperCase());
                  setLookupError(null);
                  clearError();
                }}
                disabled={isSubmitting}
              />
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={handleLookupCode}
                disabled={lookingUp || companyCodeInput.trim().length < 4}
              >
                {lookingUp ? <Loader2 size={14} className="animate-spin" /> : <Search size={14} />}
                <span>Kiểm tra</span>
              </button>
            </div>
          </div>

          {lookupResult && (
            <>
              <div className={styles.lookupCard}>
                <strong>{lookupResult.organizationName}</strong>
                <small>
                  Loại: {lookupResult.workspaceType === "ENTERPRISE" ? "Doanh nghiệp" : "Teamwork tự do"} ·{" "}
                  {lookupResult.requireMemberApproval
                    ? "Cần Admin duyệt sau khi đăng ký"
                    : "Vào thẳng không gian làm việc"}
                  {lookupResult.requireVoiceEnrollment ? " · Bắt buộc cung cấp mẫu giọng nói" : ""}
                </small>
              </div>

              {lookupResult.workspaceType === "ENTERPRISE" && (
                <div className="field-group">
                  <label className="field-label" htmlFor="member-dept">
                    Phòng ban của bạn
                  </label>
                  <select
                    id="member-dept"
                    className="input-control"
                    value={selectedDepartmentId}
                    onChange={(event) => setSelectedDepartmentId(event.target.value)}
                    disabled={isSubmitting}
                    required
                  >
                    <option value="">-- Chọn phòng ban --</option>
                    {lookupResult.departments.map((dept) => (
                      <option key={dept.id} value={dept.id}>
                        {dept.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="field-group">
                <label className="field-label" htmlFor="member-name">
                  Họ và tên nhân viên
                </label>
                <input
                  id="member-name"
                  type="text"
                  required
                  className="input-control"
                  placeholder="Trần Văn Nam"
                  value={memberDisplayName}
                  onChange={(event) => {
                    clearError();
                    setMemberDisplayName(event.target.value);
                  }}
                  disabled={isSubmitting}
                />
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="member-email">
                  Email làm việc
                </label>
                <input
                  id="member-email"
                  type="email"
                  autoComplete="email"
                  required
                  className="input-control"
                  placeholder="nam@congty.vn"
                  value={memberEmail}
                  onChange={(event) => {
                    clearError();
                    setMemberEmail(event.target.value);
                  }}
                  disabled={isSubmitting}
                />
              </div>

              <div className="field-group">
                <div className={styles.labelRow}>
                  <label className="field-label" htmlFor="member-password">
                    Mật khẩu
                  </label>
                  <span className="field-hint">Tối thiểu 6 ký tự</span>
                </div>
                <div className={styles.inputWrap}>
                  <input
                    id="member-password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required
                    minLength={6}
                    className={`input-control ${styles.passwordInput}`}
                    placeholder="Nhập mật khẩu"
                    value={memberPassword}
                    onChange={(event) => {
                      clearError();
                      setMemberPassword(event.target.value);
                    }}
                    disabled={isSubmitting}
                  />
                  <button
                    type="button"
                    className={styles.eyeBtn}
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                className="btn btn-primary btn-lg"
                disabled={
                  isSubmitting ||
                  !memberDisplayName.trim() ||
                  !memberEmail.trim() ||
                  !memberPassword ||
                  (lookupResult.workspaceType === "ENTERPRISE" && !selectedDepartmentId)
                }
              >
                {isSubmitting && <Loader2 size={16} className="animate-spin" />}
                <span>
                  {isSubmitting
                    ? "Đang tạo tài khoản..."
                    : lookupResult.requireVoiceEnrollment
                      ? "Tiếp tục bước cung cấp giọng nói"
                      : "Hoàn tất tham gia"}
                </span>
              </button>
            </>
          )}
        </form>
      )}

      <div className={styles.footerLinks}>
        <span>
          Đã có tài khoản?{" "}
          <Link
            href={
              (searchParams.get("redirect")
                ? `/login?redirect=${encodeURIComponent(redirectTarget)}`
                : "/login") as Route
            }
            className={styles.inlineLink}
          >
            Đăng nhập ngay
          </Link>
        </span>
        <Link href="/" className={styles.backHome}>
          <ArrowLeft size={13} />
          <span>Về trang giới thiệu</span>
        </Link>
      </div>
    </div>
  );
}

/** Bao khung chia cột cho trang đăng ký. */
export default function RegisterPage() {
  return (
    <div className={styles.shell}>
      <aside className={styles.aside}>
        <Link href="/" className={styles.brandRow}>
          <BrandMark size={28} />
          <span>Trợ lý họp</span>
        </Link>

        <div className={styles.asideBody}>
          <h2 className={styles.asideTitle}>
            Quản lý cuộc họp theo Doanh nghiệp, Phòng ban hoặc Teamwork linh hoạt.
          </h2>
          <p className={styles.asideLead}>
            Doanh nghiệp nhận mã mời và tài khoản quản trị nội bộ; nhân viên tham gia đúng phòng
            ban và đăng ký giọng nói để tự động nhận diện người phát biểu.
          </p>
          <ul className={styles.asidePoints}>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Phân tách quyền Admin doanh nghiệp nội bộ, duyệt và quản lý nhân sự.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Đăng ký mẫu giọng nói một lần qua WeSpeaker để nhận diện xuyên các cuộc họp.</span>
            </li>
            <li>
              <Check size={15} color="var(--accent-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
              <span>Phân phạm vi cuộc họp Toàn doanh nghiệp, theo Phòng ban hoặc Riêng tư.</span>
            </li>
          </ul>
        </div>

        <span className={styles.asideFooter}>Không gian làm việc nội bộ · Bảo mật theo tổ chức</span>
      </aside>

      <main className={styles.main}>
        <Suspense
          fallback={
            <div className={styles.formPanel}>
              <p>Đang chuẩn bị biểu mẫu đăng ký...</p>
            </div>
          }
        >
          <RegisterForm />
        </Suspense>
      </main>
    </div>
  );
}
