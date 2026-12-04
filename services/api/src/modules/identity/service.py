"""Quản lý tài khoản và xác thực; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

from datetime import UTC, datetime
import inspect
import math
import secrets
from typing import Any
from fastapi import HTTPException, status

from core.config import settings
from core.security import create_access_token, hash_password, verify_password
from modules.identity.models import (
    DepartmentRecord,
    OrganizationRecord,
    OrgVoiceProfileRecord,
    UserRecord,
    VoiceProfileRecord,
)
from modules.identity.schemas import (
    AdminCreateMemberRequest,
    AdminCreateMemberResponse,
    AdminResetPasswordRequest,
    AdminResetPasswordResponse,
    AuthTokenResponse,
    ChangePasswordRequest,
    ChangePasswordResponse,
    CreateDepartmentRequest,
    DepartmentAdminResponse,
    DepartmentResponse,
    LoginRequest,
    MembershipStatus,
    OrganizationDetailResponse,
    OrganizationLookupResponse,
    OrganizationMemberResponse,
    OrgVoiceProfileResponse,
    RegisterMemberRequest,
    RegisterOrganizationRequest,
    RegisterRequest,
    RemoveMemberResponse,
    UpdateDepartmentRequest,
    UpdateMemberRequest,
    UpdateOrganizationRequest,
    UpdateOrgVoiceProfileRequest,
    UserResponse,
    UserRole,
    VoiceCollisionWarningResponse,
    VoiceProfileResponse,
    VoiceSampleQuality,
    WorkspaceType,
)

_TEMP_PASS_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_TEMP_PASS_LOWER = "abcdefghjkmnpqrstuvwxyz"
_TEMP_PASS_DIGITS = "23456789"
_TEMP_PASS_SYMBOLS = "@#%!"
_TEMP_PASS_ALL = _TEMP_PASS_UPPER + _TEMP_PASS_LOWER + _TEMP_PASS_DIGITS + _TEMP_PASS_SYMBOLS


def _generate_temporary_password(length: int = 12) -> str:
    """Sinh mật khẩu tạm ngẫu nhiên đủ mạnh, dễ đọc để Admin cấp cho nhân viên."""
    length = max(10, length)
    chars = [
        secrets.choice(_TEMP_PASS_UPPER),
        secrets.choice(_TEMP_PASS_LOWER),
        secrets.choice(_TEMP_PASS_DIGITS),
        secrets.choice(_TEMP_PASS_SYMBOLS),
        *(secrets.choice(_TEMP_PASS_ALL) for _ in range(length - 4)),
    ]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _classify_voice_quality(
    duration_seconds: float | None,
    rms: float | None,
) -> VoiceSampleQuality:
    if duration_seconds is None or rms is None:
        return VoiceSampleQuality.MISSING
    if rms < 0.015:
        return VoiceSampleQuality.LOW_VOLUME
    if duration_seconds < 8.0:
        return VoiceSampleQuality.SHORT
    return VoiceSampleQuality.GOOD


def _unit_vec(raw: Any) -> list[float] | None:
    if not isinstance(raw, list) or not raw:
        return None
    vals = [float(x) for x in raw]
    norm = math.sqrt(sum(v * v for v in vals))
    if not math.isfinite(norm) or norm <= 0.0:
        return None
    return [v / norm for v in vals]


def _compute_voice_collisions(
    details: list[dict[str, object]],
    *,
    threshold: float,
) -> dict[str, list[VoiceCollisionWarningResponse]]:
    """Tìm cặp nhân viên cùng doanh nghiệp có độ tương đồng voiceprint cao bất thường."""
    normalized: list[tuple[str, str, list[float]]] = []
    for item in details:
        unit = _unit_vec(item.get("embedding"))
        if unit is None:
            continue
        normalized.append((str(item["userId"]), str(item["displayName"]), unit))

    warnings: dict[str, list[VoiceCollisionWarningResponse]] = {}
    for i in range(len(normalized)):
        uid_a, name_a, vec_a = normalized[i]
        for j in range(i + 1, len(normalized)):
            uid_b, name_b, vec_b = normalized[j]
            if len(vec_a) != len(vec_b):
                continue
            sim = sum(a * b for a, b in zip(vec_a, vec_b))
            if sim >= threshold:
                rounded = round(float(sim), 2)
                warnings.setdefault(uid_a, []).append(
                    VoiceCollisionWarningResponse(
                        user_id=uid_b,
                        display_name=name_b,
                        similarity=rounded,
                    )
                )
                warnings.setdefault(uid_b, []).append(
                    VoiceCollisionWarningResponse(
                        user_id=uid_a,
                        display_name=name_a,
                        similarity=rounded,
                    )
                )
    for rows in warnings.values():
        rows.sort(key=lambda w: w.similarity, reverse=True)
    return warnings


async def _resolve(val: Any) -> Any:
    """Chờ coroutine nếu repository dùng async, hoặc trả giá trị trực tiếp với repository đồng bộ."""
    if inspect.isawaitable(val):
        return await val
    return val


class IdentityApplicationService:
    """Triển khai danh tính application service và quản lý các thao tác liên quan."""

    def __init__(self, repository: Any) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.repository = repository

    @staticmethod
    def _to_user_response(user: UserRecord) -> UserResponse:
        is_org_admin = user.role == UserRole.ADMIN.value
        return UserResponse(
            id=str(user.id),
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            organization_id=str(user.organization_id),
            organization_name=user.organization_name,
            workspace_type=WorkspaceType(user.workspace_type),
            company_code=user.company_code if is_org_admin else None,
            department_id=user.department_id,
            department_name=user.department_name,
            membership_status=MembershipStatus(user.membership_status),
            voice_enrollment_required=user.voice_enrollment_required,
            voice_enrollment_completed=user.voice_enrollment_completed,
            must_change_password=user.must_change_password,
        )

    def _build_token_response(self, user: UserRecord) -> AuthTokenResponse:
        claims = {
            "sub": str(user.id),
            "email": user.email,
            "org_id": str(user.organization_id),
            "role": user.role,
        }
        token = create_access_token(claims)
        return AuthTokenResponse(
            access_token=token,
            token_type="Bearer",
            expires_in=86400,
            user=self._to_user_response(user),
        )

    async def _ensure_email_available(self, email: str) -> None:
        existing = await _resolve(self.repository.get_by_email(email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "EMAIL_ALREADY_EXISTS", "message": "Email này đã được sử dụng."},
            )

    async def register(self, request: RegisterRequest) -> AuthTokenResponse:
        """Kiểm tra và tạo tài khoản người dùng mới (luồng TEAM tương thích ngược)."""
        await self._ensure_email_available(str(request.email))
        hashed = hash_password(request.password)
        user = await _resolve(
            self.repository.create(
                email=str(request.email).lower(),
                password_hash=hashed,
                display_name=request.display_name,
                organization_name=request.organization_name,
            )
        )
        return self._build_token_response(user)

    async def register_organization(self, request: RegisterOrganizationRequest) -> AuthTokenResponse:
        """Đăng ký Doanh nghiệp hoặc Teamwork tự do mới, cấp mã tổ chức và tài khoản quản trị."""
        await self._ensure_email_available(str(request.admin_email))
        is_enterprise = request.workspace_type == WorkspaceType.ENTERPRISE
        approval = request.require_member_approval if request.require_member_approval is not None else is_enterprise
        voice_required = request.require_voice_enrollment if request.require_voice_enrollment is not None else is_enterprise
        admin_role = UserRole.ADMIN.value
        hashed = hash_password(request.password)

        user = await _resolve(
            self.repository.create_organization_account(
                workspace_type=request.workspace_type.value,
                organization_name=request.organization_name.strip(),
                departments=request.departments if is_enterprise else [],
                email=str(request.admin_email).lower(),
                password_hash=hashed,
                display_name=request.display_name.strip(),
                require_member_approval=approval,
                require_voice_enrollment=voice_required,
                role=admin_role,
            )
        )
        return self._build_token_response(user)

    async def lookup_organization(self, company_code: str) -> OrganizationLookupResponse:
        """Tra cứu thông tin cơ bản của doanh nghiệp/team và phòng ban theo mã mời."""
        org: OrganizationRecord | None = await _resolve(
            self.repository.get_organization_by_code(company_code)
        )
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Mã doanh nghiệp hoặc team không tồn tại."},
            )
        return OrganizationLookupResponse(
            organization_id=org.id,
            organization_name=org.name,
            workspace_type=WorkspaceType(org.workspace_type),
            company_code=org.company_code,
            require_member_approval=org.require_member_approval,
            require_voice_enrollment=org.require_voice_enrollment,
            departments=[
                DepartmentResponse(id=dept.id, name=dept.name, slug=dept.slug)
                for dept in org.departments
            ],
        )

    async def register_member(self, request: RegisterMemberRequest) -> AuthTokenResponse:
        """Nhân viên/thành viên tự đăng ký tài khoản bằng mã doanh nghiệp và phòng ban."""
        org: OrganizationRecord | None = await _resolve(
            self.repository.get_organization_by_code(request.company_code)
        )
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Mã doanh nghiệp hoặc team không tồn tại."},
            )

        selected_department_id: str | None = request.department_id
        if org.workspace_type == WorkspaceType.ENTERPRISE.value:
            if not selected_department_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_REQUIRED", "message": "Vui lòng chọn phòng ban khi tham gia doanh nghiệp."},
                )
            if not any(dept.id == selected_department_id for dept in org.departments):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc doanh nghiệp này."},
                )
        elif selected_department_id and not any(dept.id == selected_department_id for dept in org.departments):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc tổ chức này."},
            )

        await self._ensure_email_available(str(request.email))
        hashed = hash_password(request.password)
        membership_status = (
            MembershipStatus.PENDING.value
            if org.require_member_approval
            else MembershipStatus.ACTIVE.value
        )
        user = await _resolve(
            self.repository.create_member_account(
                organization_id=org.id,
                department_id=selected_department_id,
                email=str(request.email).lower(),
                password_hash=hashed,
                display_name=request.display_name.strip(),
                membership_status=membership_status,
                role=UserRole.MEMBER.value,
            )
        )
        return self._build_token_response(user)

    async def login(self, request: LoginRequest) -> AuthTokenResponse:
        """Xác thực tài khoản và trả token cho phiên đăng nhập."""
        user = await _resolve(self.repository.get_by_email(str(request.email)))
        if user is None or not user.password_hash or not verify_password(request.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"code": "INVALID_CREDENTIALS", "message": "Email hoặc mật khẩu không chính xác."},
            )
        if user.membership_status == MembershipStatus.REMOVED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ACCOUNT_REMOVED", "message": "Tài khoản đã bị quản trị viên doanh nghiệp vô hiệu hóa."},
            )
        return self._build_token_response(user)

    async def get_user_profile(self, user_id: str) -> UserResponse:
        """Trả về người dùng hồ sơ từ danh tính application service."""
        user = await _resolve(self.repository.get_by_id(user_id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "Không tìm thấy người dùng."},
            )
        if user.membership_status == MembershipStatus.REMOVED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "ACCOUNT_REMOVED", "message": "Tài khoản đã bị quản trị viên doanh nghiệp vô hiệu hóa."},
            )
        return self._to_user_response(user)

    async def create_member_by_admin(
        self,
        organization_id: str,
        request: AdminCreateMemberRequest,
        *,
        actor_user_id: str,
    ) -> AdminCreateMemberResponse:
        """Admin doanh nghiệp chủ động tạo tài khoản cho nhân viên và nhận mật khẩu tạm 1 lần."""
        await self._ensure_email_available(str(request.email))
        temp_password = (
            request.temporary_password.strip()
            if request.temporary_password and request.temporary_password.strip()
            else _generate_temporary_password()
        )
        hashed = hash_password(temp_password)
        try:
            user: UserRecord = await _resolve(
                self.repository.create_member_account(
                    organization_id=organization_id,
                    department_id=request.department_id or None,
                    email=str(request.email).lower(),
                    password_hash=hashed,
                    display_name=request.display_name.strip(),
                    membership_status=MembershipStatus.ACTIVE.value,
                    role=request.role.value,
                    must_change_password=request.must_change_password,
                    actor_user_id=actor_user_id,
                )
            )
        except ValueError as exc:
            if str(exc) == "DEPARTMENT_NOT_FOUND":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc doanh nghiệp này."},
                ) from None
            raise
        return AdminCreateMemberResponse(
            member=self._to_member_response(user),
            temporary_password=temp_password,
        )

    async def reset_member_password(
        self,
        organization_id: str,
        user_id: str,
        request: AdminResetPasswordRequest | None = None,
    ) -> AdminResetPasswordResponse:
        """Admin đặt lại mật khẩu tạm cho nhân viên cùng doanh nghiệp."""
        target: UserRecord | None = await self.get_member_in_organization(organization_id, user_id)
        if target is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        if target.membership_status == MembershipStatus.REMOVED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "MEMBER_REMOVED", "message": "Không thể đặt lại mật khẩu cho nhân viên đã bị xóa."},
            )
        temp_password = (
            request.temporary_password.strip()
            if request and request.temporary_password and request.temporary_password.strip()
            else _generate_temporary_password()
        )
        must_change = request.must_change_password if request is not None else True
        await _resolve(
            self.repository.update_user_password(
                target.id,
                password_hash=hash_password(temp_password),
                must_change_password=must_change,
            )
        )
        return AdminResetPasswordResponse(
            user_id=target.id,
            email=target.email,
            temporary_password=temp_password,
            must_change_password=must_change,
        )

    async def change_password(
        self,
        current_user: UserResponse,
        request: ChangePasswordRequest,
    ) -> ChangePasswordResponse:
        """Nhân viên tự đổi mật khẩu của chính mình và gỡ cờ bắt buộc đổi mật khẩu."""
        user: UserRecord | None = await _resolve(self.repository.get_by_id(current_user.id))
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "Không tìm thấy người dùng."},
            )
        if not user.password_hash or not verify_password(request.current_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "INVALID_CURRENT_PASSWORD", "message": "Mật khẩu hiện tại không chính xác."},
            )
        if request.new_password == request.current_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "PASSWORD_SAME_AS_CURRENT", "message": "Mật khẩu mới không được trùng với mật khẩu hiện tại."},
            )
        ok = await _resolve(
            self.repository.update_user_password(
                user.id,
                password_hash=hash_password(request.new_password),
                must_change_password=False,
            )
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "Không tìm thấy người dùng."},
            )
        updated: UserRecord | None = await _resolve(self.repository.get_by_id(user.id))
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "USER_NOT_FOUND", "message": "Không tìm thấy người dùng."},
            )
        return ChangePasswordResponse(changed=True, user=self._to_user_response(updated))

    async def ensure_bootstrap_admin(
        self,
        *,
        organization_name: str,
        email: str,
        password: str,
        display_name: str,
    ) -> UserRecord | None:
        """Khởi tạo tài khoản Admin doanh nghiệp đầu tiên từ biến môi trường nếu DB chưa có."""
        bootstrap_fn = getattr(self.repository, "ensure_bootstrap_admin", None)
        if bootstrap_fn is None:
            return None
        return await _resolve(
            bootstrap_fn(
                org_name=organization_name.strip() or "AI Meeting Enterprise",
                email=email.strip().lower(),
                password_hash=hash_password(password),
                display_name=display_name.strip() or "Quản trị viên",
            )
        )

    @staticmethod
    def _to_org_detail_response(org: OrganizationRecord) -> OrganizationDetailResponse:
        return OrganizationDetailResponse(
            organization_id=org.id,
            organization_name=org.name,
            workspace_type=WorkspaceType(org.workspace_type),
            company_code=org.company_code,
            require_member_approval=org.require_member_approval,
            require_voice_enrollment=org.require_voice_enrollment,
            member_count=org.member_count,
            pending_count=org.pending_count,
            departments=[
                DepartmentAdminResponse(
                    id=dept.id,
                    name=dept.name,
                    slug=dept.slug,
                    member_count=dept.member_count,
                )
                for dept in org.departments
            ],
        )

    @staticmethod
    def _to_member_response(
        user: UserRecord,
        *,
        voice_detail: dict[str, object] | None = None,
        collision_warnings: list[VoiceCollisionWarningResponse] | None = None,
    ) -> OrganizationMemberResponse:
        duration = (
            float(voice_detail["sampleDurationSeconds"])
            if voice_detail and voice_detail.get("sampleDurationSeconds") is not None
            else None
        )
        rms = (
            float(voice_detail["sampleRms"])
            if voice_detail and voice_detail.get("sampleRms") is not None
            else None
        )
        updated_at = voice_detail.get("updatedAt") if voice_detail else None
        sample_key = voice_detail.get("sampleObjectKey") if voice_detail else None
        return OrganizationMemberResponse(
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=UserRole(user.role),
            department_id=user.department_id,
            department_name=user.department_name,
            membership_status=MembershipStatus(user.membership_status),
            must_change_password=user.must_change_password,
            voice_enrollment_completed=user.voice_enrollment_completed,
            voice_sample_available=bool(sample_key),
            voice_sample_duration_seconds=duration,
            voice_sample_rms=rms,
            voice_sample_quality=_classify_voice_quality(duration, rms),
            voice_sample_updated_at=updated_at if isinstance(updated_at, datetime) else None,
            voice_collision_warnings=list(collision_warnings or ()),
        )

    async def get_organization_detail(self, organization_id: str) -> OrganizationDetailResponse:
        """Lấy thông tin chi tiết doanh nghiệp/team cho quản trị viên nội bộ."""
        org = await _resolve(self.repository.get_organization_details(organization_id))
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Không tìm thấy tổ chức."},
            )
        return self._to_org_detail_response(org)

    async def update_organization(
        self,
        organization_id: str,
        request: UpdateOrganizationRequest,
    ) -> OrganizationDetailResponse:
        """Cập nhật tên và chính sách phê duyệt/giọng nói của doanh nghiệp."""
        name = request.organization_name.strip() if request.organization_name is not None else None
        org = await _resolve(
            self.repository.update_organization(
                organization_id,
                name=name,
                require_member_approval=request.require_member_approval,
                require_voice_enrollment=request.require_voice_enrollment,
            )
        )
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Không tìm thấy tổ chức."},
            )
        return self._to_org_detail_response(org)

    async def rotate_company_code(self, organization_id: str) -> OrganizationDetailResponse:
        """Tạo lại mã doanh nghiệp mới và thu hồi mã cũ."""
        org = await _resolve(self.repository.rotate_company_code(organization_id))
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Không tìm thấy tổ chức."},
            )
        return self._to_org_detail_response(org)

    async def list_departments(self, organization_id: str) -> list[DepartmentAdminResponse]:
        """Liệt kê các phòng ban trong doanh nghiệp."""
        depts: list[DepartmentRecord] = await _resolve(self.repository.list_departments(organization_id))
        return [
            DepartmentAdminResponse(
                id=dept.id,
                name=dept.name,
                slug=dept.slug,
                member_count=dept.member_count,
            )
            for dept in depts
        ]

    async def create_department(
        self,
        organization_id: str,
        request: CreateDepartmentRequest,
    ) -> DepartmentAdminResponse:
        """Tạo phòng ban mới trong doanh nghiệp."""
        try:
            dept: DepartmentRecord | None = await _resolve(
                self.repository.create_department(organization_id, request.name.strip())
            )
        except ValueError as exc:
            if str(exc) == "DEPARTMENT_ALREADY_EXISTS":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "DEPARTMENT_ALREADY_EXISTS", "message": "Tên phòng ban này đã tồn tại."},
                ) from None
            raise
        if dept is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "ORGANIZATION_NOT_FOUND", "message": "Không tìm thấy tổ chức."},
            )
        return DepartmentAdminResponse(
            id=dept.id,
            name=dept.name,
            slug=dept.slug,
            member_count=dept.member_count,
        )

    async def update_department(
        self,
        organization_id: str,
        department_id: str,
        request: UpdateDepartmentRequest,
    ) -> DepartmentAdminResponse:
        """Đổi tên phòng ban trong doanh nghiệp."""
        try:
            dept: DepartmentRecord | None = await _resolve(
                self.repository.update_department(organization_id, department_id, request.name.strip())
            )
        except ValueError as exc:
            if str(exc) == "DEPARTMENT_ALREADY_EXISTS":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "DEPARTMENT_ALREADY_EXISTS", "message": "Tên phòng ban này đã tồn tại."},
                ) from None
            raise
        if dept is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Không tìm thấy phòng ban trong doanh nghiệp."},
            )
        return DepartmentAdminResponse(
            id=dept.id,
            name=dept.name,
            slug=dept.slug,
            member_count=dept.member_count,
        )

    async def delete_department(
        self,
        organization_id: str,
        department_id: str,
        *,
        unassign_members: bool = False,
    ) -> None:
        """Xóa phòng ban trong doanh nghiệp."""
        try:
            deleted = await _resolve(
                self.repository.delete_department(
                    organization_id, department_id, unassign_members=unassign_members
                )
            )
        except ValueError as exc:
            if str(exc) == "DEPARTMENT_HAS_MEMBERS":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "DEPARTMENT_HAS_MEMBERS",
                        "message": "Phòng ban vẫn còn nhân viên; hãy chuyển phòng ban hoặc bật unassignMembers.",
                    },
                ) from None
            raise
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Không tìm thấy phòng ban trong doanh nghiệp."},
            )

    async def list_members(
        self,
        organization_id: str,
        *,
        member_status: MembershipStatus | None = None,
        department_id: str | None = None,
    ) -> list[OrganizationMemberResponse]:
        """Liệt kê danh sách nhân viên trong doanh nghiệp kèm chỉ số chất lượng mẫu giọng & cảnh báo trùng."""
        members: list[UserRecord] = await _resolve(
            self.repository.list_members(
                organization_id,
                status=member_status.value if member_status else None,
                department_id=department_id,
            )
        )
        details: list[dict[str, object]] = await _resolve(
            self.repository.list_organization_voice_profile_details(organization_id)
        )
        detail_by_user = {str(item["userId"]): item for item in details}
        collisions = _compute_voice_collisions(
            details,
            threshold=getattr(settings, "voice_collision_warning_threshold", 0.72),
        )
        return [
            self._to_member_response(
                member,
                voice_detail=detail_by_user.get(str(member.id)),
                collision_warnings=collisions.get(str(member.id)),
            )
            for member in members
        ]

    async def approve_member(
        self,
        organization_id: str,
        user_id: str,
        *,
        actor_user_id: str,
    ) -> OrganizationMemberResponse:
        """Duyệt tài khoản nhân viên từ PENDING sang ACTIVE."""
        try:
            member = await _resolve(
                self.repository.approve_member(organization_id, user_id, actor_user_id=actor_user_id)
            )
        except ValueError as exc:
            if str(exc) == "MEMBER_REMOVED":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "MEMBER_REMOVED", "message": "Nhân viên này đã bị xóa khỏi doanh nghiệp."},
                ) from None
            raise
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        return self._to_member_response(member)

    async def update_member(
        self,
        organization_id: str,
        user_id: str,
        request: UpdateMemberRequest,
    ) -> OrganizationMemberResponse:
        """Cập nhật phòng ban hoặc vai trò của nhân viên trong doanh nghiệp."""
        department_id_provided = "department_id" in request.model_fields_set
        try:
            member = await _resolve(
                self.repository.update_member(
                    organization_id,
                    user_id,
                    department_id_provided=department_id_provided,
                    department_id=request.department_id,
                    role=request.role.value if request.role is not None else None,
                )
            )
        except ValueError as exc:
            code = str(exc)
            if code == "MEMBER_REMOVED":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "MEMBER_REMOVED", "message": "Không thể sửa nhân viên đã bị xóa."},
                ) from None
            if code == "LAST_ADMIN_CANNOT_BE_DEMOTED":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "LAST_ADMIN_CANNOT_BE_DEMOTED", "message": "Phải giữ ít nhất 1 quản trị viên đang hoạt động."},
                ) from None
            if code == "DEPARTMENT_NOT_FOUND":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc doanh nghiệp này."},
                ) from None
            raise
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        return self._to_member_response(member)

    async def remove_member(
        self,
        organization_id: str,
        user_id: str,
        *,
        actor_user_id: str,
    ) -> RemoveMemberResponse:
        """Xóa nhân viên khỏi doanh nghiệp (soft-delete membership + xóa dữ liệu giọng nói)."""
        try:
            member = await _resolve(
                self.repository.remove_member(organization_id, user_id, actor_user_id=actor_user_id)
            )
        except ValueError as exc:
            if str(exc) == "LAST_ADMIN_CANNOT_BE_REMOVED":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={"code": "LAST_ADMIN_CANNOT_BE_REMOVED", "message": "Không thể xóa quản trị viên cuối cùng của doanh nghiệp."},
                ) from None
            raise
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        return RemoveMemberResponse(
            user_id=member.id,
            membership_status=MembershipStatus(member.membership_status),
        )

    async def get_member_in_organization(self, organization_id: str, user_id: str) -> UserRecord | None:
        """Kiểm tra thành viên có thuộc đúng doanh nghiệp hay không."""
        return await _resolve(self.repository.get_member(organization_id, user_id))

    async def get_voice_profile(self, user: UserResponse) -> VoiceProfileResponse:
        """Trả trạng thái hồ sơ giọng nói của nhân viên đang đăng nhập."""
        profile: VoiceProfileRecord | None = await _resolve(
            self.repository.get_voice_profile(user.id, user.organization_id)
        )
        if profile is None:
            return VoiceProfileResponse(
                enrolled=False,
                voice_enrollment_required=user.voice_enrollment_required,
            )
        return VoiceProfileResponse(
            enrolled=True,
            voice_enrollment_required=user.voice_enrollment_required,
            embedding_model=profile.embedding_model,
            sample_duration_seconds=profile.sample_duration_seconds,
            sample_rms=profile.sample_rms,
            updated_at=profile.updated_at,
        )

    async def save_voice_profile(
        self,
        user: UserResponse,
        *,
        sample_object_key: str | None,
        embedding: list[float],
        embedding_model: str,
        duration_seconds: float,
        rms: float,
    ) -> VoiceProfileResponse:
        """Lưu hoặc cập nhật vector giọng nói (voiceprint) của nhân viên."""
        record = VoiceProfileRecord(
            user_id=user.id,
            organization_id=user.organization_id,
            sample_object_key=sample_object_key,
            embedding=embedding,
            embedding_model=embedding_model,
            sample_duration_seconds=duration_seconds,
            sample_rms=rms,
            updated_at=datetime.now(UTC),
        )
        saved: VoiceProfileRecord = await _resolve(self.repository.upsert_voice_profile(record))
        return VoiceProfileResponse(
            enrolled=True,
            voice_enrollment_required=user.voice_enrollment_required,
            embedding_model=saved.embedding_model,
            sample_duration_seconds=saved.sample_duration_seconds,
            sample_rms=saved.sample_rms,
            updated_at=saved.updated_at,
        )

    async def delete_voice_profile(self, user: UserResponse) -> str | None:
        """Xóa hồ sơ giọng nói của nhân viên và trả về object_key cần dọn trên S3 (nếu có)."""
        return await _resolve(self.repository.delete_voice_profile(user.id, user.organization_id))

    async def list_organization_voice_profiles(
        self,
        organization_id: str,
        *,
        embedding_model: str = "pyannote/wespeaker-voxceleb-resnet34-LM",
    ) -> list[dict[str, object]]:
        """Lấy danh sách voiceprint nhân viên ACTIVE thuộc doanh nghiệp (không phụ thuộc người tạo họp)."""
        return await _resolve(
            self.repository.list_organization_voice_profiles(
                organization_id,
                embedding_model=embedding_model,
            )
        )

    async def get_member_voice_sample_key(
        self,
        organization_id: str,
        user_id: str,
        *,
        actor_user_id: str,
    ) -> str:
        """Kiểm tra quyền & trả về object_key file WAV mẫu giọng của nhân viên cùng doanh nghiệp, kèm audit."""
        member = await _resolve(self.repository.get_member(organization_id, user_id))
        if member is None or member.membership_status == "REMOVED":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        profile: VoiceProfileRecord | None = await _resolve(
            self.repository.get_voice_profile(user_id, organization_id)
        )
        if profile is None or not profile.sample_object_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "VOICE_SAMPLE_NOT_FOUND",
                    "message": "Nhân viên này chưa có file âm thanh mẫu giọng nói.",
                },
            )
        await _resolve(
            self.repository.record_audit_event(
                organization_id,
                actor_user_id,
                "VOICE_SAMPLE_ACCESSED",
                {"targetUserId": user_id},
            )
        )
        return profile.sample_object_key

    async def reset_member_voice_profile(
        self,
        organization_id: str,
        user_id: str,
        *,
        actor_user_id: str,
        reason: str | None = None,
    ) -> tuple[OrganizationMemberResponse, str | None]:
        """Admin xóa mẫu giọng hiện tại của nhân viên để yêu cầu thu lại, kèm ghi audit_events."""
        member = await _resolve(self.repository.get_member(organization_id, user_id))
        if member is None or member.membership_status == "REMOVED":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Không tìm thấy nhân viên trong doanh nghiệp."},
            )
        existing: VoiceProfileRecord | None = await _resolve(
            self.repository.get_voice_profile(user_id, organization_id)
        )
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "VOICE_PROFILE_NOT_FOUND",
                    "message": "Nhân viên này hiện chưa có hồ sơ giọng nói để đặt lại.",
                },
            )
        object_key: str | None = await _resolve(
            self.repository.delete_voice_profile(user_id, organization_id)
        )
        cleaned_reason = reason.strip() if reason and reason.strip() else None
        await _resolve(
            self.repository.record_audit_event(
                organization_id,
                actor_user_id,
                "VOICE_PROFILE_RESET",
                {"targetUserId": user_id, "reason": cleaned_reason},
            )
        )
        refreshed = await _resolve(self.repository.get_member(organization_id, user_id))
        assert refreshed is not None
        return self._to_member_response(refreshed), object_key

    @staticmethod
    def _to_org_voice_profile_response(record: OrgVoiceProfileRecord) -> OrgVoiceProfileResponse:
        return OrgVoiceProfileResponse(
            id=record.id,
            display_name=record.display_name,
            department_id=record.department_id,
            department_name=record.department_name,
            note=record.note,
            linked_user_id=record.linked_user_id,
            sample_available=bool(record.sample_object_key),
            sample_duration_seconds=record.sample_duration_seconds,
            sample_rms=record.sample_rms,
            sample_quality=_classify_voice_quality(record.sample_duration_seconds, record.sample_rms),
            embedding_model=record.embedding_model,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    async def list_org_voice_profiles(self, organization_id: str) -> list[OrgVoiceProfileResponse]:
        """Liệt kê toàn bộ hồ sơ trong Danh bạ giọng nói của tổ chức."""
        records: list[OrgVoiceProfileRecord] = await _resolve(
            self.repository.list_org_voice_profiles(organization_id)
        )
        return [self._to_org_voice_profile_response(r) for r in records]

    async def get_org_voice_profile_record(
        self,
        organization_id: str,
        profile_id: str,
    ) -> OrgVoiceProfileRecord | None:
        """Đọc bản ghi hồ sơ giọng nói theo id trong phạm vi tổ chức."""
        return await _resolve(self.repository.get_org_voice_profile(organization_id, profile_id))

    async def create_org_voice_profile(
        self,
        organization_id: str,
        *,
        profile_id: str,
        display_name: str,
        department_id: str | None,
        note: str | None,
        created_by: str,
        sample_object_key: str | None,
        embedding: list[float],
        embedding_model: str,
        duration_seconds: float,
        rms: float,
        linked_user_id: str | None = None,
    ) -> OrgVoiceProfileResponse:
        """Lưu hồ sơ giọng nói mới vào Danh bạ giọng nói (không bắt buộc có tài khoản riêng)."""
        cleaned_name = display_name.strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "DISPLAY_NAME_REQUIRED", "message": "Vui lòng nhập tên người nói."},
            )
        if department_id:
            depts = await _resolve(self.repository.list_departments(organization_id))
            if not any(d.id == department_id for d in depts):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc tổ chức này."},
                )
        now = datetime.now(UTC)
        record = OrgVoiceProfileRecord(
            id=profile_id,
            organization_id=organization_id,
            display_name=cleaned_name,
            department_id=department_id or None,
            department_name=None,
            note=note.strip() if note and note.strip() else None,
            linked_user_id=linked_user_id,
            created_by=created_by,
            sample_object_key=sample_object_key,
            embedding=embedding,
            embedding_model=embedding_model,
            sample_duration_seconds=duration_seconds,
            sample_rms=rms,
            created_at=now,
            updated_at=now,
        )
        saved: OrgVoiceProfileRecord = await _resolve(self.repository.create_org_voice_profile(record))
        return self._to_org_voice_profile_response(saved)

    async def update_org_voice_profile(
        self,
        organization_id: str,
        profile_id: str,
        request: UpdateOrgVoiceProfileRequest,
        *,
        actor: UserResponse,
    ) -> OrgVoiceProfileResponse:
        """Đổi tên, phòng ban hoặc ghi chú của hồ sơ giọng nói trong Danh bạ."""
        existing = await _resolve(self.repository.get_org_voice_profile(organization_id, profile_id))
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VOICE_PROFILE_NOT_FOUND", "message": "Không tìm thấy hồ sơ giọng nói."},
            )
        if actor.role != UserRole.ADMIN and existing.created_by != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "VOICE_PROFILE_FORBIDDEN", "message": "Chỉ người tạo hoặc quản trị viên mới được sửa hồ sơ này."},
            )
        dept_provided = "department_id" in request.model_fields_set
        if dept_provided and request.department_id:
            depts = await _resolve(self.repository.list_departments(organization_id))
            if not any(d.id == request.department_id for d in depts):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": "DEPARTMENT_NOT_FOUND", "message": "Phòng ban không thuộc tổ chức này."},
                )
        updated = await _resolve(
            self.repository.update_org_voice_profile(
                organization_id,
                profile_id,
                display_name=request.display_name.strip() if request.display_name is not None else None,
                department_id_provided=dept_provided,
                department_id=request.department_id or None,
                note_provided="note" in request.model_fields_set,
                note=request.note.strip() if request.note and request.note.strip() else None,
            )
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VOICE_PROFILE_NOT_FOUND", "message": "Không tìm thấy hồ sơ giọng nói."},
            )
        return self._to_org_voice_profile_response(updated)

    async def get_org_voice_sample_key(self, organization_id: str, profile_id: str) -> str:
        """Lấy object_key file mẫu WAV của một hồ sơ trong Danh bạ giọng nói."""
        record = await _resolve(self.repository.get_org_voice_profile(organization_id, profile_id))
        if record is None or not record.sample_object_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VOICE_SAMPLE_NOT_FOUND", "message": "Không tìm thấy file âm thanh mẫu."},
            )
        return record.sample_object_key

    async def delete_org_voice_profile(
        self,
        organization_id: str,
        profile_id: str,
        *,
        actor: UserResponse,
    ) -> str | None:
        """Xóa hồ sơ giọng nói khỏi Danh bạ và trả về object_key cần xóa khỏi S3."""
        existing = await _resolve(self.repository.get_org_voice_profile(organization_id, profile_id))
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "VOICE_PROFILE_NOT_FOUND", "message": "Không tìm thấy hồ sơ giọng nói."},
            )
        if actor.role != UserRole.ADMIN and existing.created_by != actor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "VOICE_PROFILE_FORBIDDEN", "message": "Chỉ người tạo hoặc quản trị viên mới được xóa hồ sơ này."},
            )
        removed = await _resolve(self.repository.delete_org_voice_profile(organization_id, profile_id))
        return removed or None
