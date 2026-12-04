"""Bộ lưu trữ cuộc họp và người dùng; lưu dữ liệu trong bộ nhớ để chạy local và test."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import List

from modules.identity.models import UserRecord, VoiceProfileRecord
from modules.meetings.models import MeetingRecord


class InMemoryMeetingRepository:
    """Local adapter for the vertical slice; replace with PostgreSQL repositories in production."""

    def __init__(self) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        self._records: dict[str, MeetingRecord] = {}
        self._previews: dict[tuple[str, int], dict] = {}

    def transcript_preview(self, meeting_id, revision):
        return deepcopy(self._previews.get((meeting_id, revision), {}))

    def save_recording_preview(self, meeting_id, revision, preview):
        record = self.get(meeting_id)
        if record and record.status.value == "RECORDING" and record.pipeline_revision == revision:
            previous = self._previews.get((meeting_id, revision), {})
            if previous.get("protocolVersion") == 2 and (
                preview.get("protocolVersion") != 2 or preview.get("cursor", -1) < previous.get("cursor", -1)
            ):
                return False
            self._previews[(meeting_id, revision)] = deepcopy(preview)
            return True
        return False

    def add(self, record: MeetingRecord) -> MeetingRecord:
        """Thêm bản ghi vào repository để các bước sau truy xuất được tại bộ nhớ."""
        self._records[record.meeting_id] = record
        return record

    def get(self, meeting_id: str) -> MeetingRecord | None:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại bộ nhớ."""
        return self._records.get(meeting_id)

    def list(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        organization_id: str | None = None,
        actor_user_id: str | None = None,
        actor_role: str | None = None,
        actor_department_id: str | None = None,
        project_id: str | None = None,
        allowed_project_ids: set[str] | None = None,
    ) -> List[MeetingRecord]:
        """Liệt kê bản ghi theo bộ lọc tổ chức, dự án, phòng ban và giới hạn phân trang tại bộ nhớ."""
        records = sorted(
            self._records.values(),
            key=lambda row: (row.anchor_datetime.timestamp(), row.meeting_id),
            reverse=True,
        )
        if organization_id is not None:
            filtered: list[MeetingRecord] = []
            for row in records:
                if row.organization_id != organization_id:
                    continue
                if project_id is not None:
                    if row.project_id == project_id:
                        filtered.append(row)
                    continue
                if actor_role == "ADMIN":
                    filtered.append(row)
                elif row.project_id is not None:
                    if allowed_project_ids and row.project_id in allowed_project_ids:
                        filtered.append(row)
                elif row.visibility == "ORG_ALL" or row.created_by == actor_user_id:
                    filtered.append(row)
                elif (
                    row.visibility == "DEPARTMENT"
                    and actor_department_id is not None
                    and row.department_id == actor_department_id
                ):
                    filtered.append(row)
            records = filtered
        return records[offset : offset + limit]

    def update_meeting_metadata(
        self,
        meeting_id: str,
        *,
        title: str | None = None,
        project_id_provided: bool = False,
        project_id: str | None = None,
    ) -> MeetingRecord | None:
        record = self._records.get(meeting_id)
        if record is None:
            return None
        if title is not None:
            record.title = title
        if project_id_provided:
            record.project_id = project_id
        return record

    def save(self, record: MeetingRecord) -> MeetingRecord:
        """Ghi trạng thái mới của bản ghi vào repository tại bộ nhớ."""
        self._records[record.meeting_id] = record
        return record

    def delete(self, meeting_id: str) -> MeetingRecord | None:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository tại bộ nhớ."""
        for key in list(self._previews):
            if key[0] == meeting_id:
                del self._previews[key]
        return self._records.pop(meeting_id, None)

    def add_utterances(self, meeting_id: str, utterances: List[dict[str, object]]) -> None:
        """Lưu utterances trong kho dữ liệu của thành phần."""
        record = self._records.get(meeting_id)
        if record is not None:
            record.utterances = utterances

    def get_utterances(self, meeting_id: str) -> List[dict[str, object]]:
        """Trả về utterances từ in memory cuộc họp repository."""
        record = self._records.get(meeting_id)
        if not record:
            return []
        enriched: list[dict[str, object]] = []
        for row in record.utterances:
            label = str(row.get("speakerLabel") or "SPEAKER_00")
            speaker = record.speakers.get(label)
            if speaker:
                enriched.append(
                    {
                        **row,
                        "speakerDisplayName": speaker.get("displayName"),
                        "speakerUserId": speaker.get("userId"),
                        "identitySource": speaker.get("identitySource"),
                        "matchScore": speaker.get("matchScore"),
                    }
                )
            else:
                enriched.append(dict(row))
        return enriched

    def list_speakers(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê các nhãn speaker trong cuộc họp kèm thông tin ánh xạ nhân viên."""
        record = self._records.get(meeting_id)
        if not record:
            return []
        labels = sorted(
            {str(row.get("speakerLabel")) for row in record.utterances if row.get("speakerLabel")}
            | set(record.speakers.keys())
        )
        result: list[dict[str, object]] = []
        for label in labels:
            saved = record.speakers.get(label, {})
            result.append(
                {
                    "providerLabel": label,
                    "displayName": saved.get("displayName"),
                    "userId": saved.get("userId"),
                    "identitySource": saved.get("identitySource", "UNASSIGNED"),
                    "matchScore": saved.get("matchScore"),
                }
            )
        return result

    def assign_speaker(
        self,
        meeting_id: str,
        provider_label: str,
        *,
        user_id: str | None,
        display_name: str | None,
        identity_source: str = "MANUAL",
    ) -> dict[str, object]:
        """Gán nhãn speaker sang nhân viên/tên hiển thị trong bộ nhớ."""
        record = self._records[meeting_id]
        entry = {
            "providerLabel": provider_label,
            "displayName": display_name,
            "userId": user_id,
            "identitySource": identity_source,
            "matchScore": None,
        }
        record.speakers[provider_label] = entry
        return entry

    def merge_speakers(self, meeting_id: str, revision: int, source: str, target: str) -> int:
        record = self._records[meeting_id]
        labels = {row.get("speakerLabel") for row in record.utterances}
        if source not in labels or target not in labels:
            raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
        count = 0
        for row in record.utterances:
            if row.get("speakerLabel") == source:
                row["speakerLabel"] = target
                count += 1
        record.speaker_corrections = {
            key: target if value == source else value for key, value in record.speaker_corrections.items()
        }
        record.speaker_corrections[source] = target
        return count

    def correct_utterance_speaker(self, meeting_id: str, revision: int, source_id: str, speaker: str) -> None:
        record = self._records[meeting_id]
        labels = {row.get("speakerLabel") for row in record.utterances}
        if speaker not in labels and speaker != "SPEAKER_UNKNOWN":
            raise ValueError("Nhãn người nói không có trong bản ghi hiện tại.")
        for row in record.utterances:
            if row.get("sourceId") == source_id:
                row["speakerLabel"] = speaker
                return
        raise ValueError("Không tìm thấy câu thoại trong bản ghi hiện tại.")

    def add_asset(self, meeting_id: str, asset: dict[str, object]) -> dict[str, object]:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        record = self._records.get(meeting_id)
        if record is not None:
            record.assets.append(asset)
        return asset

    def get_asset(self, meeting_id: str, asset_id: str) -> dict[str, object] | None:
        """Trả về tài sản từ in memory cuộc họp repository."""
        record = self._records.get(meeting_id)
        if not record:
            return None
        return next((asset for asset in record.assets if asset.get("assetId") == asset_id), None)

    def assets(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        record = self._records.get(meeting_id)
        return list(record.assets) if record else []

    def stage_runs(self, meeting_id: str, revision: int) -> List[dict[str, object]]:
        """Liệt kê trạng thái các giai đoạn pipeline của cuộc họp."""
        return []

    def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> dict[str, object] | None:
        """Lưu tài sản sha256 trong kho dữ liệu của thành phần."""
        asset = self.get_asset(meeting_id, asset_id)
        if asset is not None:
            asset["sha256"] = sha256
        return asset


class InMemoryIdentityRepository:
    """Triển khai in memory danh tính repository và quản lý các thao tác liên quan."""

    def __init__(self) -> None:
        """Lưu cấu hình kết nối và chuẩn bị repository cho các thao tác dữ liệu."""
        from core.security import hash_password
        from modules.identity.models import OrganizationRecord, UserRecord

        self._users: dict[str, UserRecord] = {}
        self._orgs: dict[str, OrganizationRecord] = {}
        self._org_codes: dict[str, str] = {}
        self._voice_profiles: dict[tuple[str, str], VoiceProfileRecord] = {}
        self._org_voice_profiles: dict[tuple[str, str], object] = {}

        default_org = OrganizationRecord(
            id="01918a22-0000-7000-8000-000000000000",
            name="Local organization",
            slug="local",
            workspace_type="TEAM",
            company_code="TEAM-LOCAL1",
            require_member_approval=False,
            require_voice_enrollment=False,
        )
        self._orgs[default_org.id] = default_org
        self._org_codes[default_org.company_code] = default_org.id

        # Seed default development user
        seed_user = UserRecord(
            id="01918a22-0000-7000-8000-000000000001",
            email="duy.lead@local.dev",
            password_hash=hash_password("Password123@"),
            display_name="Duy Lead",
            organization_id=default_org.id,
            organization_name=default_org.name,
            role="ADMIN",
            workspace_type=default_org.workspace_type,
            company_code=default_org.company_code,
            membership_status="ACTIVE",
            voice_enrollment_required=False,
            voice_enrollment_completed=False,
        )
        self._users[seed_user.email.lower()] = seed_user

    def _next_company_code(self, workspace_type: str) -> str:
        from modules.identity.codes import generate_company_code

        for _ in range(10):
            code = generate_company_code(workspace_type)
            if code not in self._org_codes:
                return code
        raise RuntimeError("Could not generate unique company code")

    def _enrich_user(self, user: UserRecord) -> UserRecord:
        org = self._orgs.get(user.organization_id)
        if org is not None:
            user.organization_name = org.name
            user.workspace_type = org.workspace_type
            user.company_code = org.company_code
            user.voice_enrollment_required = org.require_voice_enrollment and user.role != "ADMIN"
            if user.department_id:
                dept = next((d for d in org.departments if d.id == user.department_id), None)
                user.department_name = dept.name if dept else None
            else:
                user.department_name = None
        user.voice_enrollment_completed = (user.id, user.organization_id) in self._voice_profiles
        return user

    def get_by_email(self, email: str):
        """Trả về by email từ in memory danh tính repository."""
        user = self._users.get(email.lower())
        return self._enrich_user(user) if user is not None else None

    def get_by_id(self, user_id: str):
        """Trả về by id từ in memory danh tính repository."""
        user = next((u for u in self._users.values() if u.id == user_id), None)
        return self._enrich_user(user) if user is not None else None

    def _org_members(self, org_id: str) -> list[UserRecord]:
        return [u for u in self._users.values() if u.organization_id == org_id]

    def get_organization_by_code(self, company_code: str):
        """Tra cứu tổ chức và danh sách phòng ban theo mã doanh nghiệp."""
        from modules.identity.codes import normalize_company_code

        org_id = self._org_codes.get(normalize_company_code(company_code))
        return self.get_organization_details(org_id) if org_id else None

    def get_organization_details(self, org_id: str):
        """Trả về thông tin chi tiết tổ chức kèm danh sách phòng ban và thống kê thành viên."""
        from dataclasses import replace

        org = self._orgs.get(org_id)
        if org is None:
            return None
        members = self._org_members(org_id)
        active_members = [m for m in members if m.membership_status == "ACTIVE"]
        pending_count = sum(1 for m in members if m.membership_status == "PENDING")
        departments = tuple(
            replace(
                dept,
                member_count=sum(1 for m in active_members if m.department_id == dept.id),
            )
            for dept in org.departments
        )
        return replace(
            org,
            departments=departments,
            member_count=len(active_members),
            pending_count=pending_count,
        )

    def update_organization(
        self,
        org_id: str,
        *,
        name: str | None = None,
        require_member_approval: bool | None = None,
        require_voice_enrollment: bool | None = None,
    ):
        """Cập nhật tên và chính sách phê duyệt/giọng nói của tổ chức."""
        org = self._orgs.get(org_id)
        if org is None:
            return None
        if name is not None:
            org.name = name
        if require_member_approval is not None:
            org.require_member_approval = require_member_approval
        if require_voice_enrollment is not None:
            org.require_voice_enrollment = require_voice_enrollment
        return self.get_organization_details(org_id)

    def rotate_company_code(self, org_id: str):
        """Tạo mã doanh nghiệp mới và thu hồi mã cũ."""
        org = self._orgs.get(org_id)
        if org is None:
            return None
        self._org_codes.pop(org.company_code, None)
        org.company_code = self._next_company_code(org.workspace_type)
        self._org_codes[org.company_code] = org.id
        return self.get_organization_details(org_id)

    def list_departments(self, org_id: str):
        """Liệt kê phòng ban trong tổ chức kèm số lượng nhân viên hoạt động."""
        org = self.get_organization_details(org_id)
        return list(org.departments) if org else []

    def create_department(self, org_id: str, name: str):
        """Thêm phòng ban mới vào tổ chức; raise ValueError nếu trùng tên."""
        from uuid import uuid4
        from modules.identity.codes import unique_department_slug
        from modules.identity.models import DepartmentRecord

        org = self._orgs.get(org_id)
        if org is None:
            return None
        if any(d.name.lower() == name.lower() for d in org.departments):
            raise ValueError("DEPARTMENT_ALREADY_EXISTS")
        used_slugs = {d.slug for d in org.departments}
        dept = DepartmentRecord(
            id=str(uuid4()),
            organization_id=org_id,
            name=name,
            slug=unique_department_slug(name, used_slugs),
            member_count=0,
        )
        org.departments = (*org.departments, dept)
        return dept

    def update_department(self, org_id: str, department_id: str, name: str):
        """Đổi tên phòng ban trong tổ chức."""
        from dataclasses import replace
        from modules.identity.codes import unique_department_slug

        org = self._orgs.get(org_id)
        if org is None:
            return None
        target = next((d for d in org.departments if d.id == department_id), None)
        if target is None:
            return None
        if any(d.id != department_id and d.name.lower() == name.lower() for d in org.departments):
            raise ValueError("DEPARTMENT_ALREADY_EXISTS")
        used_slugs = {d.slug for d in org.departments if d.id != department_id}
        updated = replace(target, name=name, slug=unique_department_slug(name, used_slugs))
        org.departments = tuple(updated if d.id == department_id else d for d in org.departments)
        return self.get_organization_details(org_id) and next(
            d for d in self.list_departments(org_id) if d.id == department_id
        )

    def delete_department(self, org_id: str, department_id: str, *, unassign_members: bool = False) -> bool:
        """Xóa phòng ban nếu không còn thành viên hoặc gỡ gán phòng ban nếu unassign_members=True."""
        org = self._orgs.get(org_id)
        if org is None or not any(d.id == department_id for d in org.departments):
            return False
        affected = [
            m for m in self._org_members(org_id)
            if m.department_id == department_id and m.membership_status != "REMOVED"
        ]
        if affected and not unassign_members:
            raise ValueError("DEPARTMENT_HAS_MEMBERS")
        for member in affected:
            member.department_id = None
            member.department_name = None
        org.departments = tuple(d for d in org.departments if d.id != department_id)
        return True

    def list_members(self, org_id: str, *, status: str | None = None, department_id: str | None = None):
        """Liệt kê nhân viên trong doanh nghiệp theo trạng thái và phòng ban."""
        members = [self._enrich_user(m) for m in self._org_members(org_id)]
        if status:
            members = [m for m in members if m.membership_status == status]
        if department_id:
            members = [m for m in members if m.department_id == department_id]
        return members

    def get_member(self, org_id: str, user_id: str):
        """Tìm thành viên thuộc đúng organization_id."""
        user = next((m for m in self._org_members(org_id) if m.id == user_id), None)
        return self._enrich_user(user) if user is not None else None

    def approve_member(self, org_id: str, user_id: str, *, actor_user_id: str):
        """Duyệt nhân viên từ PENDING sang ACTIVE."""
        member = self.get_member(org_id, user_id)
        if member is None:
            return None
        if member.membership_status == "REMOVED":
            raise ValueError("MEMBER_REMOVED")
        member.membership_status = "ACTIVE"
        return self._enrich_user(member)

    def update_member(
        self,
        org_id: str,
        user_id: str,
        *,
        department_id_provided: bool,
        department_id: str | None,
        role: str | None,
    ):
        """Cập nhật phòng ban hoặc vai trò thành viên trong cùng tổ chức."""
        org = self._orgs.get(org_id)
        member = self.get_member(org_id, user_id)
        if org is None or member is None:
            return None
        if member.membership_status == "REMOVED":
            raise ValueError("MEMBER_REMOVED")
        if role is not None and member.role == "ADMIN" and role != "ADMIN":
            active_admins = [
                m for m in self._org_members(org_id)
                if m.membership_status == "ACTIVE" and m.role == "ADMIN"
            ]
            if len(active_admins) <= 1:
                raise ValueError("LAST_ADMIN_CANNOT_BE_DEMOTED")
        if department_id_provided:
            if department_id is not None and not any(d.id == department_id for d in org.departments):
                raise ValueError("DEPARTMENT_NOT_FOUND")
            member.department_id = department_id
        if role is not None:
            member.role = role
        return self._enrich_user(member)

    def remove_member(self, org_id: str, user_id: str, *, actor_user_id: str):
        """Xóa mềm nhân viên khỏi doanh nghiệp và xóa dữ liệu voiceprint của họ."""
        member = self.get_member(org_id, user_id)
        if member is None:
            return None
        if member.role == "ADMIN" and member.membership_status == "ACTIVE":
            active_admins = [
                m for m in self._org_members(org_id)
                if m.membership_status == "ACTIVE" and m.role == "ADMIN"
            ]
            if len(active_admins) <= 1:
                raise ValueError("LAST_ADMIN_CANNOT_BE_REMOVED")
        member.membership_status = "REMOVED"
        self._voice_profiles.pop((member.id, org_id), None)
        return self._enrich_user(member)

    def get_voice_profile(self, user_id: str, organization_id: str) -> VoiceProfileRecord | None:
        """Đọc hồ sơ giọng nói của nhân viên trong tổ chức."""
        return self._voice_profiles.get((user_id, organization_id))

    def upsert_voice_profile(self, profile: VoiceProfileRecord) -> VoiceProfileRecord:
        """Lưu hoặc cập nhật vector giọng nói của nhân viên."""
        self._voice_profiles[(profile.user_id, profile.organization_id)] = profile
        return profile

    def delete_voice_profile(self, user_id: str, organization_id: str) -> str | None:
        """Xóa hồ sơ giọng nói và trả về object_key mẫu audio (nếu có)."""
        removed = self._voice_profiles.pop((user_id, organization_id), None)
        return removed.sample_object_key if removed else None

    def list_organization_voice_profiles(
        self,
        organization_id: str,
        *,
        embedding_model: str = "pyannote/wespeaker-voxceleb-resnet34-LM",
    ) -> list[dict[str, object]]:
        """Lấy toàn bộ voiceprint của nhân viên ACTIVE và Danh bạ giọng nói trong đúng tổ chức."""
        results: list[dict[str, object]] = []
        for member in sorted(self._org_members(organization_id), key=lambda m: m.display_name):
            if member.membership_status != "ACTIVE":
                continue
            profile = self._voice_profiles.get((member.id, organization_id))
            if profile is None or profile.embedding_model != embedding_model or not profile.embedding:
                continue
            results.append(
                {
                    "userId": member.id,
                    "profileId": f"user:{member.id}",
                    "displayName": member.display_name,
                    "departmentId": member.department_id,
                    "embedding": list(profile.embedding),
                }
            )
        dir_profiles = [
            p
            for (org_id, _pid), p in self._org_voice_profiles.items()
            if org_id == organization_id and p.embedding_model == embedding_model and p.embedding
        ]
        for p in sorted(dir_profiles, key=lambda item: item.display_name):
            results.append(
                {
                    "userId": p.linked_user_id,
                    "profileId": p.id,
                    "displayName": p.display_name,
                    "departmentId": p.department_id,
                    "embedding": list(p.embedding),
                }
            )
        return results

    def _enrich_org_voice_profile(self, profile):
        dept = self._departments.get(profile.department_id) if profile.department_id else None
        profile.department_name = dept.name if dept else None
        return profile

    def create_org_voice_profile(self, profile):
        self._org_voice_profiles[(profile.organization_id, profile.id)] = profile
        return self._enrich_org_voice_profile(profile)

    def list_org_voice_profiles(self, organization_id: str) -> list:
        items = [
            self._enrich_org_voice_profile(p)
            for (org_id, _pid), p in self._org_voice_profiles.items()
            if org_id == organization_id
        ]
        items.sort(key=lambda p: (p.updated_at, p.display_name), reverse=True)
        return items

    def get_org_voice_profile(self, organization_id: str, profile_id: str):
        found = self._org_voice_profiles.get((organization_id, profile_id))
        return self._enrich_org_voice_profile(found) if found is not None else None

    def update_org_voice_profile(
        self,
        organization_id: str,
        profile_id: str,
        *,
        display_name: str | None = None,
        department_id_provided: bool = False,
        department_id: str | None = None,
        note_provided: bool = False,
        note: str | None = None,
    ):
        found = self._org_voice_profiles.get((organization_id, profile_id))
        if found is None:
            return None
        if display_name is not None:
            found.display_name = display_name
        if department_id_provided:
            found.department_id = department_id
        if note_provided:
            found.note = note
        found.updated_at = datetime.now(UTC)
        return self._enrich_org_voice_profile(found)

    def delete_org_voice_profile(self, organization_id: str, profile_id: str) -> str | None:
        removed = self._org_voice_profiles.pop((organization_id, profile_id), None)
        if removed is None:
            return None
        return removed.sample_object_key or ""

    def list_organization_voice_profile_details(self, organization_id: str) -> list[dict[str, object]]:
        """Đọc metadata chất lượng mẫu giọng + vector nội bộ của toàn bộ nhân viên chưa bị xóa trong tổ chức."""
        results: list[dict[str, object]] = []
        for member in sorted(self._org_members(organization_id), key=lambda m: m.display_name):
            if member.membership_status not in {"PENDING", "ACTIVE"}:
                continue
            profile = self._voice_profiles.get((member.id, organization_id))
            if profile is None:
                continue
            results.append(
                {
                    "userId": member.id,
                    "displayName": member.display_name,
                    "sampleObjectKey": profile.sample_object_key,
                    "sampleDurationSeconds": profile.sample_duration_seconds,
                    "sampleRms": profile.sample_rms,
                    "updatedAt": profile.updated_at,
                    "embedding": list(profile.embedding),
                }
            )
        return results

    def record_audit_event(
        self,
        organization_id: str,
        actor_user_id: str,
        event_type: str,
        payload: dict[str, object],
    ) -> None:
        """Lưu sự kiện kiểm toán vào bộ nhớ phục vụ kiểm thử."""
        events = getattr(self, "_audit_events", None)
        if events is None:
            events = []
            self._audit_events = events
        events.append(
            {
                "organizationId": organization_id,
                "actorUserId": actor_user_id,
                "eventType": event_type,
                "payload": dict(payload),
            }
        )

    def create(
        self,
        email: str,
        password_hash: str,
        display_name: str,
        organization_name: str | None = None,
    ):
        """Tạo bản ghi mới theo flow đăng ký cơ bản (TEAM mặc định)."""
        org_name = organization_name or f"Nhóm của {display_name}"
        return self.create_organization_account(
            workspace_type="TEAM",
            organization_name=org_name,
            departments=[],
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            require_member_approval=False,
            require_voice_enrollment=False,
            role="ADMIN",
        )

    def create_organization_account(
        self,
        *,
        workspace_type: str,
        organization_name: str,
        departments: list[str],
        email: str,
        password_hash: str,
        display_name: str,
        require_member_approval: bool,
        require_voice_enrollment: bool,
        role: str,
    ):
        """Tạo mới doanh nghiệp/team, phòng ban khởi tạo và tài khoản quản trị."""
        from uuid import uuid4
        from modules.identity.codes import unique_department_slug
        from modules.identity.models import DepartmentRecord, OrganizationRecord, UserRecord

        org_id = str(uuid4())
        user_id = str(uuid4())
        company_code = self._next_company_code(workspace_type)
        used_slugs: set[str] = set()
        dept_records: list[DepartmentRecord] = []
        for raw_name in departments:
            dept_records.append(
                DepartmentRecord(
                    id=str(uuid4()),
                    organization_id=org_id,
                    name=raw_name,
                    slug=unique_department_slug(raw_name, used_slugs),
                )
            )

        org = OrganizationRecord(
            id=org_id,
            name=organization_name,
            slug=f"org-{uuid4().hex[:8]}",
            workspace_type=workspace_type,
            company_code=company_code,
            require_member_approval=require_member_approval,
            require_voice_enrollment=require_voice_enrollment,
            departments=tuple(dept_records),
        )
        self._orgs[org.id] = org
        self._org_codes[org.company_code] = org.id

        record = UserRecord(
            id=user_id,
            email=email.lower(),
            password_hash=password_hash,
            display_name=display_name,
            organization_id=org.id,
            organization_name=org.name,
            role=role,
            workspace_type=org.workspace_type,
            company_code=org.company_code,
            membership_status="ACTIVE",
            voice_enrollment_required=False,
            voice_enrollment_completed=False,
        )
        self._users[email.lower()] = record
        return record

    def create_member_account(
        self,
        *,
        organization_id: str,
        department_id: str | None,
        email: str,
        password_hash: str,
        display_name: str,
        membership_status: str,
        role: str = "MEMBER",
        must_change_password: bool = False,
        actor_user_id: str | None = None,
    ):
        """Tạo tài khoản nhân viên/thành viên tham gia tổ chức hiện có."""
        from uuid import uuid4
        from modules.identity.models import UserRecord

        org = self._orgs[organization_id]
        department = None
        if department_id is not None:
            department = next((d for d in org.departments if d.id == department_id), None)
            if department is None:
                raise ValueError("DEPARTMENT_NOT_FOUND")
        record = UserRecord(
            id=str(uuid4()),
            email=email.lower(),
            password_hash=password_hash,
            display_name=display_name,
            organization_id=org.id,
            organization_name=org.name,
            role=role,
            workspace_type=org.workspace_type,
            company_code=org.company_code,
            department_id=department.id if department else None,
            department_name=department.name if department else None,
            membership_status=membership_status,
            voice_enrollment_required=org.require_voice_enrollment and role != "ADMIN",
            voice_enrollment_completed=False,
            must_change_password=must_change_password,
        )
        self._users[email.lower()] = record
        if actor_user_id:
            self.record_audit_event(
                organization_id,
                actor_user_id,
                "MEMBER_CREATED",
                {
                    "createdUserId": record.id,
                    "email": record.email,
                    "role": role,
                    "departmentId": record.department_id,
                },
            )
        return record

    def update_user_password(
        self,
        user_id: str,
        *,
        password_hash: str,
        must_change_password: bool,
    ) -> bool:
        """Cập nhật mật khẩu và cờ bắt buộc đổi mật khẩu của người dùng."""
        user = next((u for u in self._users.values() if u.id == user_id), None)
        if user is None or user.membership_status == "REMOVED":
            return False
        user.password_hash = password_hash
        user.must_change_password = must_change_password
        return True

    def ensure_bootstrap_admin(
        self,
        *,
        org_name: str,
        email: str,
        password_hash: str,
        display_name: str,
    ):
        existing = self.get_by_email(email)
        if existing is not None:
            return existing
        return self.create_organization_account(
            workspace_type="ENTERPRISE",
            organization_name=org_name,
            departments=["Ban Công nghệ thông tin", "Ban Hành chính - Nhân sự"],
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            require_member_approval=False,
            require_voice_enrollment=True,
            role="ADMIN",
        )
