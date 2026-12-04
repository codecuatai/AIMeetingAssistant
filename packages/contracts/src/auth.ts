/** Định nghĩa hợp đồng auth, tổ chức và voice enrollment dùng chung giữa frontend và backend. */
/** Định nghĩa dữ liệu user role truyền giữa các thành phần (3 vai trò doanh nghiệp). */
export type UserRole = "ADMIN" | "MANAGER" | "MEMBER";

/** Loại không gian làm việc: Doanh nghiệp có phòng ban hoặc Teamwork tự do. */
export type WorkspaceType = "ENTERPRISE" | "TEAM";

/** Trạng thái thành viên trong tổ chức. */
export type MembershipStatus = "PENDING" | "ACTIVE" | "REMOVED";

/** Phạm vi hiển thị cuộc họp trong doanh nghiệp/team. */
export type MeetingVisibility = "ORG_ALL" | "DEPARTMENT" | "PRIVATE";

/** Định nghĩa dữ liệu user truyền giữa các thành phần. */
export interface User {
  id: string;
  email: string;
  displayName: string;
  role: UserRole;
  organizationId: string;
  organizationName?: string;
  workspaceType?: WorkspaceType;
  companyCode?: string | null;
  departmentId?: string | null;
  departmentName?: string | null;
  membershipStatus?: MembershipStatus;
  voiceEnrollmentRequired?: boolean;
  voiceEnrollmentCompleted?: boolean;
  mustChangePassword?: boolean;
}

/** Định nghĩa dữ liệu auth token response truyền giữa các thành phần. */
export interface AuthTokenResponse {
  accessToken: string;
  tokenType: "Bearer";
  expiresIn: number;
  user: User;
}

/** Định nghĩa dữ liệu login request truyền giữa các thành phần. */
export interface LoginRequest {
  email: string;
  password: string;
}

/** Định nghĩa dữ liệu register request truyền giữa các thành phần. */
export interface RegisterRequest {
  email: string;
  password: string;
  displayName: string;
  organizationName?: string;
}

/** Đăng ký Doanh nghiệp hoặc Teamwork tự do mới kèm tài khoản quản trị nội bộ. */
export interface RegisterOrganizationRequest {
  workspaceType: WorkspaceType;
  organizationName: string;
  departments?: string[];
  adminEmail: string;
  password: string;
  displayName: string;
  requireMemberApproval?: boolean;
  requireVoiceEnrollment?: boolean;
}

/** Nhân viên/thành viên tự đăng ký bằng mã doanh nghiệp và phòng ban. */
export interface RegisterMemberRequest {
  companyCode: string;
  departmentId?: string | null;
  email: string;
  password: string;
  displayName: string;
}

/** Thông tin phòng ban cơ bản. */
export interface DepartmentSummary {
  id: string;
  name: string;
  slug: string;
}

/** Thông tin phòng ban kèm số lượng nhân viên cho trang quản trị. */
export interface DepartmentAdmin extends DepartmentSummary {
  memberCount: number;
}

/** Kết quả tra cứu mã doanh nghiệp/team trước khi nhân viên đăng ký. */
export interface OrganizationLookupResponse {
  organizationId: string;
  organizationName: string;
  workspaceType: WorkspaceType;
  companyCode: string;
  requireMemberApproval: boolean;
  requireVoiceEnrollment: boolean;
  departments: DepartmentSummary[];
}

/** Thông tin chi tiết doanh nghiệp/team cho quản trị viên nội bộ. */
export interface OrganizationDetail {
  organizationId: string;
  organizationName: string;
  workspaceType: WorkspaceType;
  companyCode: string;
  requireMemberApproval: boolean;
  requireVoiceEnrollment: boolean;
  memberCount: number;
  pendingCount: number;
  departments: DepartmentAdmin[];
}

/** Phân loại nhanh chất lượng mẫu giọng nói đã lưu cho trang quản trị. */
export type VoiceSampleQuality = "GOOD" | "LOW_VOLUME" | "SHORT" | "MISSING";

/** Cảnh báo cặp tài khoản cùng doanh nghiệp có đặc trưng giọng gần giống nhau. */
export interface VoiceCollisionWarning {
  userId: string;
  displayName: string;
  similarity: number;
}

/** Yêu cầu Admin doanh nghiệp tạo tài khoản nhân viên mới. */
export interface AdminCreateMemberRequest {
  displayName: string;
  email: string;
  departmentId?: string | null;
  role?: UserRole;
  temporaryPassword?: string | null;
  mustChangePassword?: boolean;
}

/** Kết quả Admin tạo tài khoản nhân viên mới (trả mật khẩu tạm 1 lần duy nhất). */
export interface AdminCreateMemberResponse {
  member: OrganizationMember;
  temporaryPassword: string;
}

/** Yêu cầu Admin đặt lại mật khẩu tạm cho nhân viên. */
export interface AdminResetPasswordRequest {
  temporaryPassword?: string | null;
  mustChangePassword?: boolean;
}

/** Kết quả Admin đặt lại mật khẩu tạm (trả 1 lần duy nhất). */
export interface AdminResetPasswordResponse {
  userId: string;
  email: string;
  temporaryPassword: string;
  mustChangePassword: boolean;
}

/** Yêu cầu nhân viên tự đổi mật khẩu của chính mình. */
export interface ChangePasswordRequest {
  currentPassword: string;
  newPassword: string;
}

/** Kết quả đổi mật khẩu thành công. */
export interface ChangePasswordResponse {
  changed: boolean;
  user: User;
}

/** Thông tin thành viên hiển thị trong trang quản trị doanh nghiệp. */
export interface OrganizationMember {
  userId: string;
  email: string;
  displayName: string;
  role: UserRole;
  departmentId?: string | null;
  departmentName?: string | null;
  membershipStatus: MembershipStatus;
  mustChangePassword?: boolean;
  voiceEnrollmentCompleted: boolean;
  voiceSampleAvailable?: boolean;
  voiceSampleDurationSeconds?: number | null;
  voiceSampleRms?: number | null;
  voiceSampleQuality?: VoiceSampleQuality;
  voiceSampleUpdatedAt?: string | null;
  voiceCollisionWarnings?: VoiceCollisionWarning[];
}

/** Trạng thái hồ sơ giọng nói của nhân viên. */
export interface VoiceProfileResponse {
  enrolled: boolean;
  voiceEnrollmentRequired: boolean;
  embeddingModel?: string | null;
  sampleDurationSeconds?: number | null;
  sampleRms?: number | null;
  updatedAt?: string | null;
}

/** Một hồ sơ người nói trong Danh bạ giọng nói nội bộ (không cần tài khoản riêng). */
export interface OrgVoiceProfile {
  id: string;
  displayName: string;
  departmentId?: string | null;
  departmentName?: string | null;
  note?: string | null;
  linkedUserId?: string | null;
  sampleAvailable: boolean;
  sampleDurationSeconds?: number | null;
  sampleRms?: number | null;
  sampleQuality: VoiceSampleQuality;
  embeddingModel?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
}

/** Ánh xạ nhãn người nói sang nhân viên thật trong cuộc họp. */
export interface SpeakerIdentity {
  providerLabel: string;
  displayName?: string | null;
  userId?: string | null;
  identitySource: string;
  matchScore?: number | null;
}
