"""Nghiệp vụ và hợp đồng cuộc họp; triển khai nghiệp vụ qua các giao diện phụ thuộc."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, List
from uuid import uuid4

from domain.models import ActionItem, DecisionItem, UtteranceEvidence
from modules.identity.schemas import UserResponse, UserRole
from modules.intelligence.evidence import validate_summary_with
from modules.intelligence.heuristic import enrich_request_with_local_proposals
from modules.meetings.lifecycle import MeetingStatus, transition
from modules.meetings.models import MeetingRecord
from modules.meetings.ports import MeetingRepository
from modules.meetings.schemas import (
    CandidateActionItem,
    CandidateDecision,
    CreateMeetingRequest,
    MeetingVisibility,
    ProcessMeetingRequest,
)


class MeetingNotFound(KeyError):
    """Báo lỗi cuộc họp not found để tầng gọi xử lý rõ ràng."""
    pass


class MeetingAccessDenied(PermissionError):
    """Báo lỗi người dùng không có quyền truy cập cuộc họp theo phòng ban/phạm vi."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class MeetingApplicationService:
    """Triển khai cuộc họp application service và quản lý các thao tác liên quan."""
    def __init__(self, repository: MeetingRepository) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.repository = repository

    async def create(
        self,
        request: CreateMeetingRequest,
        *,
        actor: UserResponse | None = None,
        valid_department_ids: set[str] | None = None,
    ) -> MeetingRecord:
        """Tạo bản ghi mới sau khi kiểm tra dữ liệu đầu vào và phạm vi phòng ban."""
        org_id = actor.organization_id if actor else "01918a22-0000-7000-8000-000000000000"
        created_by = actor.id if actor else "01918a22-0000-7000-8000-000000000001"
        department_id = request.department_id
        if department_id is not None and valid_department_ids is not None and department_id not in valid_department_ids:
            raise ValueError("DEPARTMENT_NOT_FOUND")
        if request.visibility == MeetingVisibility.DEPARTMENT:
            if department_id is None and actor is not None:
                department_id = actor.department_id
            if department_id is None:
                raise ValueError("DEPARTMENT_REQUIRED")
        return await self._call(
            self.repository.add,
            MeetingRecord(
                meeting_id=str(uuid4()),
                title=request.title,
                anchor_datetime=request.anchor_datetime,
                operational_mode=request.operational_mode,
                organization_id=org_id,
                created_by=created_by,
                project_id=request.project_id,
                department_id=department_id,
                visibility=request.visibility.value,
            )
        )

    async def get(self, meeting_id: str) -> MeetingRecord:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy."""
        record = await self._call(self.repository.get, meeting_id)
        if record is None:
            raise MeetingNotFound(meeting_id)
        return record

    @staticmethod
    def authorize_access(
        record: MeetingRecord,
        actor: UserResponse,
        *,
        allowed_project_ids: set[str] | None = None,
    ) -> MeetingRecord:
        """Kiểm tra quyền truy cập cuộc họp theo doanh nghiệp, dự án, phòng ban và phạm vi."""
        if record.organization_id != actor.organization_id:
            raise MeetingNotFound(record.meeting_id)
        if actor.role in {UserRole.OWNER, UserRole.ADMIN}:
            return record
        if record.project_id is not None:
            if (allowed_project_ids and record.project_id in allowed_project_ids) or record.created_by == actor.id:
                return record
            raise MeetingAccessDenied(
                "PROJECT_ACCESS_DENIED",
                "Cuộc họp này thuộc dự án bạn chưa được cấp quyền truy cập.",
            )
        if record.visibility == MeetingVisibility.ORG_ALL.value or record.created_by == actor.id:
            return record
        if record.visibility == MeetingVisibility.DEPARTMENT.value:
            if actor.department_id is not None and actor.department_id == record.department_id:
                return record
            raise MeetingAccessDenied(
                "DEPARTMENT_ACCESS_DENIED",
                "Cuộc họp này thuộc phạm vi phòng ban khác.",
            )
        raise MeetingAccessDenied(
            "MEETING_ACCESS_DENIED",
            "Bạn không có quyền truy cập cuộc họp riêng tư này.",
        )

    async def get_for_actor(
        self,
        meeting_id: str,
        actor: UserResponse,
        *,
        allowed_project_ids: set[str] | None = None,
    ) -> MeetingRecord:
        """Đọc cuộc họp và xác thực quyền truy cập theo doanh nghiệp/dự án/phòng ban."""
        record = await self.get(meeting_id)
        return self.authorize_access(record, actor, allowed_project_ids=allowed_project_ids)

    async def list(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        actor: UserResponse | None = None,
        project_id: str | None = None,
        allowed_project_ids: set[str] | None = None,
    ) -> List[MeetingRecord]:
        """Liệt kê bản ghi theo bộ lọc tổ chức/dự án/phòng ban và giới hạn phân trang."""
        if actor is None:
            return await self._call(self.repository.list, limit=limit, offset=offset)
        return await self._call(
            self.repository.list,
            limit=limit,
            offset=offset,
            organization_id=actor.organization_id,
            actor_user_id=actor.id,
            actor_role=actor.role.value,
            actor_department_id=actor.department_id,
            project_id=project_id,
            allowed_project_ids=allowed_project_ids,
        )

    async def list_for_project(
        self,
        organization_id: str,
        project_id: str,
        *,
        limit: int = 100,
    ) -> List[MeetingRecord]:
        """Liệt kê toàn bộ cuộc họp thuộc một dự án trong tổ chức."""
        return await self._call(
            self.repository.list,
            limit=limit,
            offset=0,
            organization_id=organization_id,
            project_id=project_id,
        )

    async def update_metadata(
        self,
        meeting_id: str,
        *,
        title: str | None = None,
        project_id_provided: bool = False,
        project_id: str | None = None,
    ) -> MeetingRecord:
        """Cập nhật tiêu đề hoặc dự án của cuộc họp."""
        updated = await self._call(
            self.repository.update_meeting_metadata,
            meeting_id,
            title=title,
            project_id_provided=project_id_provided,
            project_id=project_id,
        )
        if updated is None:
            raise MeetingNotFound(meeting_id)
        return updated

    async def process(self, meeting_id: str, request: ProcessMeetingRequest) -> MeetingRecord:
        """Kiểm tra đầu vào và cập nhật nội dung đã xử lý của cuộc họp."""
        record = await self.get(meeting_id)
        request = enrich_request_with_local_proposals(request)
        if record.status == MeetingStatus.CREATED:
            record.status = transition(record.status, MeetingStatus.UPLOADING)
        record.status = transition(record.status, MeetingStatus.PROCESSING_SPEECH)

        evidence = [
            UtteranceEvidence(
                source_id=row.source_id,
                start_time=row.start_time,
                end_time=row.end_time,
                speaker_label=row.speaker_label,
                text=row.text,
            )
            for row in request.utterances
        ]
        await self._call(
            self.repository.add_utterances,
            meeting_id,
            [row.model_dump(by_alias=True) for row in request.utterances],
        )
        record.status = transition(record.status, MeetingStatus.ALIGNING_SPEAKERS)
        record.status = transition(record.status, MeetingStatus.EXTRACTING_LLM)

        evidence_by_id = {row.source_id: row for row in evidence}
        decisions = [self._decision(candidate, evidence_by_id) for candidate in self._all_decisions(request)]
        actions = [self._action(candidate, evidence_by_id) for candidate in request.action_items]
        validation = validate_summary_with(decisions + actions, evidence)

        accepted_decisions = [item for item in validation.accepted if isinstance(item, DecisionItem)]
        accepted_actions = [item for item in validation.accepted if isinstance(item, ActionItem)]
        unassigned = [item for item in accepted_actions if item.is_unassigned]
        record.summary = {
            "schemaVersion": "1.0.0",
            "meetingId": record.meeting_id,
            "anchorDatetime": record.anchor_datetime.isoformat(),
            "operationalMode": record.operational_mode.value,
            "executiveSummary8Groups": {
                "overview": request.overview,
                "discussionItems": [],
                "technicalTopics": request.technical_topics,
                "finalDecisions": [self._contract_item(item) for item in accepted_decisions if item.status.value == "FINAL"],
                "tentativeDecisions": [self._contract_item(item) for item in accepted_decisions if item.status.value == "TENTATIVE"],
                "unresolvedIssues": [self._contract_item(item) for item in accepted_decisions if item.status.value == "UNRESOLVED"],
                "actionItems": [self._contract_item(item) for item in accepted_actions],
                "unassignedAlerts": [self._contract_item(item) for item in unassigned],
                "lateJoinerBriefing": request.late_joiner_briefing,
            },
        }
        record.rejected_items = [{"itemId": row.item_id, "reason": row.reason} for row in validation.rejected]
        record.review_status = "VERIFIED"
        record.status = transition(record.status, MeetingStatus.VERIFIED_READY)
        await self._call(self.repository.save, record)
        return record

    async def utterances(self, meeting_id: str) -> List[dict[str, object]]:
        """Đọc các phát ngôn của cuộc họp theo thứ tự thời gian."""
        await self.get(meeting_id)
        return await self._call(self.repository.get_utterances, meeting_id)

    async def merge_speakers(self, meeting_id: str, source: str, target: str) -> int:
        """Giữ nguyên nội dung, source ID và timestamp khi gộp nhãn đã xác nhận."""
        record = await self.get(meeting_id)
        if record.status not in {MeetingStatus.TRANSCRIPT_READY, MeetingStatus.VERIFIED_READY, MeetingStatus.EXPORTED}:
            raise RuntimeError("Hãy đợi bản ghi hoàn tất trước khi gộp người nói.")
        if source == target:
            raise ValueError("Hãy chọn hai nhãn người nói khác nhau.")
        if "SPEAKER_UNKNOWN" in {source, target}:
            raise ValueError("Không thể gộp toàn bộ các đoạn chưa xác định người nói.")
        return await self._call(self.repository.merge_speakers, meeting_id, record.pipeline_revision, source, target)

    async def correct_utterance_speaker(self, meeting_id: str, source_id: str, speaker: str) -> None:
        record = await self.get(meeting_id)
        if record.status not in {MeetingStatus.TRANSCRIPT_READY, MeetingStatus.VERIFIED_READY, MeetingStatus.EXPORTED}:
            raise RuntimeError("Hãy đợi bản ghi hoàn tất trước khi sửa người nói.")
        await self._call(self.repository.correct_utterance_speaker, meeting_id, record.pipeline_revision, source_id, speaker)

    async def list_speakers(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê danh sách nhãn speaker và ánh xạ nhân viên trong cuộc họp."""
        await self.get(meeting_id)
        return await self._call(self.repository.list_speakers, meeting_id)

    async def assign_speaker(
        self,
        meeting_id: str,
        provider_label: str,
        *,
        user_id: str | None,
        display_name: str | None,
    ) -> dict[str, object]:
        """Gán thủ công một nhãn speaker trong cuộc họp tới nhân viên thật."""
        await self.get(meeting_id)
        return await self._call(
            self.repository.assign_speaker,
            meeting_id,
            provider_label,
            user_id=user_id,
            display_name=display_name,
            identity_source="MANUAL",
        )

    async def add_asset(self, meeting_id: str, asset: dict[str, object]) -> dict[str, object]:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        await self.get(meeting_id)
        return await self._call(self.repository.add_asset, meeting_id, asset)

    async def get_asset(self, meeting_id: str, asset_id: str) -> dict[str, object] | None:
        """Trả về tài sản từ cuộc họp application service."""
        await self.get(meeting_id)
        return await self._call(self.repository.get_asset, meeting_id, asset_id)

    async def assets(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        await self.get(meeting_id)
        return await self._call(self.repository.assets, meeting_id)

    async def stage_runs(self, meeting_id: str) -> List[dict[str, object]]:
        """Liệt kê trạng thái các giai đoạn pipeline của cuộc họp."""
        record = await self.get(meeting_id)
        return await self._call(self.repository.stage_runs, meeting_id, record.pipeline_revision)

    async def transcript_preview(self, meeting_id: str) -> dict:
        record = await self.get(meeting_id)
        snapshot = await self._call(self.repository.transcript_preview, meeting_id, record.pipeline_revision)
        return {**snapshot, "revision": record.pipeline_revision, "status": record.status.value}

    async def save_recording_preview(self, meeting_id: str, preview: dict, *, expected_revision: int | None = None) -> bool:
        record = await self.get(meeting_id)
        if expected_revision is not None and record.pipeline_revision != expected_revision:
            return False
        return bool(await self._call(self.repository.save_recording_preview, meeting_id, record.pipeline_revision, preview))

    async def update_asset_sha256(self, meeting_id: str, asset_id: str, sha256: str) -> dict[str, object] | None:
        """Lưu tài sản sha256 trong kho dữ liệu của thành phần."""
        await self.get(meeting_id)
        return await self._call(self.repository.update_asset_sha256, meeting_id, asset_id, sha256)

    async def save(self, record: MeetingRecord) -> MeetingRecord:
        """Ghi trạng thái mới của bản ghi vào repository."""
        return await self._call(self.repository.save, record)

    async def delete(self, meeting_id: str) -> MeetingRecord:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository."""
        record = await self.get(meeting_id)
        deleted = await self._call(self.repository.delete, meeting_id)
        if deleted is False or deleted is None:
            raise MeetingNotFound(meeting_id)
        return record

    @staticmethod
    async def _call(method: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Chạy nghiệp vụ thông qua giao diện callable của service."""
        result = method(*args, **kwargs)
        if inspect.isawaitable(result):
            return await result
        return result

    @staticmethod
    def _all_decisions(request: ProcessMeetingRequest) -> List[CandidateDecision]:
        """Thu thập toàn bộ quyết định đã lưu của cuộc họp."""
        return [*request.final_decisions, *request.tentative_decisions, *request.unresolved_issues]

    @staticmethod
    def _source_range(source_ids: List[str], evidence_by_id: dict[str, UtteranceEvidence]) -> tuple[float, float]:
        """Tính khoảng thời gian nguồn bao phủ các phát ngôn liên quan."""
        rows = [evidence_by_id[source_id] for source_id in source_ids if source_id in evidence_by_id]
        if not rows:
            return 0.0, 1.0
        return min(row.start_time for row in rows), max(row.end_time for row in rows)

    def _decision(self, candidate: CandidateDecision, evidence_by_id: dict[str, UtteranceEvidence]) -> DecisionItem:
        """Tìm quyết định theo ID để cập nhật hoặc xác nhận."""
        start_time, end_time = self._source_range(candidate.source_ids, evidence_by_id)
        return DecisionItem(
            decision_id=candidate.decision_id,
            status=candidate.status,
            statement=candidate.statement,
            rationale=candidate.rationale,
            source_ids=candidate.source_ids,
            exact_quote=candidate.exact_quote,
            start_time=start_time,
            end_time=end_time,
            verification_score=0,
        )

    def _action(self, candidate: CandidateActionItem, evidence_by_id: dict[str, UtteranceEvidence]) -> ActionItem:
        """Tìm việc cần làm theo ID để cập nhật."""
        start_time, end_time = self._source_range(candidate.source_ids, evidence_by_id)
        return ActionItem(
            task_id=candidate.task_id,
            task_description=candidate.task_description,
            assignee=candidate.assignee,
            priority=candidate.priority,
            category=candidate.category,
            deadline_iso=candidate.deadline_iso,
            status=candidate.status,
            source_ids=candidate.source_ids,
            exact_quote=candidate.exact_quote,
            start_time=start_time,
            end_time=end_time,
            verification_score=0,
        )

    @staticmethod
    def _contract_item(item: DecisionItem | ActionItem) -> dict[str, object]:
        """Serialize domain items without emitting null optional contract fields."""

        data = item.model_dump(mode="json", by_alias=True, exclude_none=True)
        if isinstance(item, ActionItem):
            # These fields are required by meeting-output.schema.json even when null.
            data["assignee"] = item.assignee
            data["deadlineIso"] = item.deadline_iso.isoformat() if item.deadline_iso else None
        return data
