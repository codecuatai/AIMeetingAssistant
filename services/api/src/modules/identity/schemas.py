"""Quản lý tài khoản và xác thực; định nghĩa dữ liệu yêu cầu và phản hồi."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, model_validator


def to_camel(value: str) -> str:
    """Đổi tên trường snake_case thành camelCase cho hợp đồng JSON."""
    head, *tail = value.split("_")
    return head + "".join(part.capitalize() for part in tail)


class ApiModel(BaseModel):
    """Định nghĩa API mô hình cho thành phần này."""
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")


class UserRole(str, Enum):
    """Ba vai trò chuẩn trong doanh nghiệp: Admin doanh nghiệp, Quản lý và Nhân viên."""
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    MEMBER = "MEMBER"


class WorkspaceType(str, Enum):
    """Loại không gian làm việc: Doanh nghiệp có phòng ban hoặc Teamwork tự do."""
    ENTERPRISE = "ENTERPRISE"
    TEAM = "TEAM"


class MembershipStatus(str, Enum):
    """Trạng thái thành viên trong doanh nghiệp/team."""
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    REMOVED = "REMOVED"


class LoginRequest(ApiModel):
    """Biểu diễn đăng nhập yêu cầu và các trường dữ liệu liên quan."""
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(ApiModel):
    """Biểu diễn đăng ký yêu cầu và các trường dữ liệu liên quan."""
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    organization_name: str | None = Field(default=None, max_length=150)


class RegisterOrganizationRequest(ApiModel):
    """Đăng ký Doanh nghiệp hoặc Teamwork tự do mới kèm tài khoản quản trị nội bộ."""

    workspace_type: WorkspaceType = WorkspaceType.ENTERPRISE
    organization_name: str = Field(min_length=2, max_length=150)
    departments: list[str] = Field(default_factory=list, max_length=50)
    admin_email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    require_member_approval: bool | None = None
    require_voice_enrollment: bool | None = None

    @model_validator(mode="after")
    def validate_enterprise_departments(self) -> "RegisterOrganizationRequest":
        """Doanh nghiệp bắt buộc khai báo ít nhất 1 phòng ban hợp lệ."""
        cleaned = [item.strip() for item in self.departments if item and item.strip()]
        self.departments = list(dict.fromkeys(cleaned))
        if self.workspace_type == WorkspaceType.ENTERPRISE and not self.departments:
            raise ValueError("Doanh nghiệp phải có ít nhất 1 phòng ban khi đăng ký.")
        return self


class RegisterMemberRequest(ApiModel):
    """Nhân viên/thành viên tự tạo tài khoản và tham gia bằng mã doanh nghiệp."""

    company_code: str = Field(min_length=4, max_length=32)
    department_id: str | None = Field(default=None, max_length=64)
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=6, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)


class DepartmentResponse(ApiModel):
    """Thông tin phòng ban công khai phục vụ chọn khi tham gia hoặc quản trị."""

    id: str
    name: str
    slug: str


class OrganizationLookupResponse(ApiModel):
    """Kết quả tra cứu mã doanh nghiệp/team trước khi nhân viên đăng ký."""

    organization_id: str
    organization_name: str
    workspace_type: WorkspaceType
    company_code: str
    require_member_approval: bool
    require_voice_enrollment: bool
    departments: list[DepartmentResponse] = Field(default_factory=list)


class UserResponse(ApiModel):
    """Biểu diễn người dùng phản hồi và các trường dữ liệu liên quan."""
    id: str
    email: str
    display_name: str
    role: UserRole
    organization_id: str
    organization_name: str | None = None
    workspace_type: WorkspaceType = WorkspaceType.TEAM
    company_code: str | None = None
    department_id: str | None = None
    department_name: str | None = None
    membership_status: MembershipStatus = MembershipStatus.ACTIVE
    voice_enrollment_required: bool = False
    voice_enrollment_completed: bool = False
    must_change_password: bool = False


class AuthTokenResponse(ApiModel):
    """Biểu diễn xác thực token phản hồi và các trường dữ liệu liên quan."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserResponse


class DepartmentAdminResponse(ApiModel):
    """Thông tin phòng ban kèm số lượng nhân viên cho trang quản trị."""

    id: str
    name: str
    slug: str
    member_count: int = 0


class OrganizationDetailResponse(ApiModel):
    """Thông tin đầy đủ của doanh nghiệp/team dành cho quản trị viên nội bộ."""

    organization_id: str
    organization_name: str
    workspace_type: WorkspaceType
    company_code: str
    require_member_approval: bool
    require_voice_enrollment: bool
    member_count: int
    pending_count: int
    departments: list[DepartmentAdminResponse] = Field(default_factory=list)


class UpdateOrganizationRequest(ApiModel):
    """Cập nhật thông tin và chính sách duyệt/giọng nói của doanh nghiệp/team."""

    organization_name: str | None = Field(default=None, min_length=2, max_length=150)
    require_member_approval: bool | None = None
    require_voice_enrollment: bool | None = None


class CreateDepartmentRequest(ApiModel):
    """Tạo phòng ban mới trong doanh nghiệp."""

    name: str = Field(min_length=1, max_length=100)


class UpdateDepartmentRequest(ApiModel):
    """Đổi tên phòng ban trong doanh nghiệp."""

    name: str = Field(min_length=1, max_length=100)


class VoiceSampleQuality(str, Enum):
    """Phân loại nhanh chất lượng mẫu giọng nói đã lưu cho trang quản trị."""

    GOOD = "GOOD"
    LOW_VOLUME = "LOW_VOLUME"
    SHORT = "SHORT"
    MISSING = "MISSING"


class VoiceCollisionWarningResponse(ApiModel):
    """Cảnh báo cặp tài khoản cùng doanh nghiệp có đặc trưng giọng gần giống nhau."""

    user_id: str
    display_name: str
    similarity: float


class OrganizationMemberResponse(ApiModel):
    """Thông tin nhân viên/thành viên hiển thị cho quản trị viên doanh nghiệp."""

    user_id: str
    email: str
    display_name: str
    role: UserRole
    department_id: str | None = None
    department_name: str | None = None
    membership_status: MembershipStatus
    voice_enrollment_completed: bool = False
    voice_sample_available: bool = False
    voice_sample_duration_seconds: float | None = None
    voice_sample_rms: float | None = None
    voice_sample_quality: VoiceSampleQuality = VoiceSampleQuality.MISSING
    voice_sample_updated_at: datetime | None = None
    voice_collision_warnings: list[VoiceCollisionWarningResponse] = Field(default_factory=list)
    must_change_password: bool = False


class AdminCreateMemberRequest(ApiModel):
    """Admin doanh nghiệp tạo trực tiếp tài khoản nhân viên mới."""

    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(min_length=2, max_length=120)
    department_id: str | None = Field(default=None, max_length=64)
    role: UserRole = UserRole.MEMBER
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)
    must_change_password: bool = True


class AdminCreateMemberResponse(ApiModel):
    """Kết quả tạo tài khoản nhân viên kèm mật khẩu tạm (chỉ hiển thị 1 lần)."""

    member: OrganizationMemberResponse
    temporary_password: str


class AdminResetPasswordRequest(ApiModel):
    """Admin đặt lại mật khẩu tạm cho nhân viên."""

    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)
    must_change_password: bool = True


class AdminResetPasswordResponse(ApiModel):
    """Phản hồi cấp lại mật khẩu tạm (hiển thị 1 lần để bàn giao)."""

    user_id: str
    email: str
    temporary_password: str
    must_change_password: bool = True


class ChangePasswordRequest(ApiModel):
    """Yêu cầu tự đổi mật khẩu của người dùng đã đăng nhập."""

    current_password: str = Field(min_length=6, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordResponse(ApiModel):
    """Kết quả đổi mật khẩu thành công kèm hồ sơ người dùng đã cập nhật."""

    changed: bool = True
    must_change_password: bool = False
    user: UserResponse


class ResetMemberVoiceProfileRequest(ApiModel):
    """Yêu cầu xóa mẫu giọng cũ để nhân viên thu lại mẫu chuẩn hơn."""

    reason: str | None = Field(default=None, max_length=300)


class UpdateMemberRequest(ApiModel):
    """Cập nhật phòng ban hoặc vai trò của nhân viên trong doanh nghiệp."""

    department_id: str | None = None
    role: UserRole | None = None


class RemoveMemberResponse(ApiModel):
    """Kết quả vô hiệu hóa / xóa nhân viên khỏi doanh nghiệp."""

    user_id: str
    membership_status: MembershipStatus


class VoiceProfileResponse(ApiModel):
    """Trạng thái hồ sơ giọng nói của nhân viên (không bao giờ trả raw vector)."""

    enrolled: bool
    voice_enrollment_required: bool
    embedding_model: str | None = None
    sample_duration_seconds: float | None = None
    sample_rms: float | None = None
    updated_at: datetime | None = None


class OrgVoiceProfileResponse(ApiModel):
    """Một mục trong Danh bạ giọng nói nội bộ (không bắt buộc có tài khoản riêng)."""

    id: str
    display_name: str
    department_id: str | None = None
    department_name: str | None = None
    note: str | None = None
    linked_user_id: str | None = None
    sample_available: bool = False
    sample_duration_seconds: float | None = None
    sample_rms: float | None = None
    sample_quality: VoiceSampleQuality = VoiceSampleQuality.MISSING
    embedding_model: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UpdateOrgVoiceProfileRequest(ApiModel):
    """Cập nhật tên, phòng ban hoặc ghi chú cho hồ sơ trong Danh bạ giọng nói."""

    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    department_id: str | None = None
    note: str | None = Field(default=None, max_length=200)

