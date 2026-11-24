"""Kết nối trạng thái, sự kiện và dữ liệu của worker; lưu dữ liệu cuộc họp cho pipeline worker."""

from __future__ import annotations

import json
from typing import Any


class MeetingStore:
    """Small synchronous PostgreSQL adapter for worker-owned stage I/O."""

    def __init__(self, database_url: str) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        if not database_url:
            raise ValueError("DATABASE_URL is required")
        self.database_url = database_url
        self._connection = None

    def _connect(self):
        """Mở kết nối tới kho dữ liệu theo cấu hình hiện hành."""
        if self._connection is None or self._connection.closed:
            import psycopg

            self._connection = psycopg.connect(self.database_url, autocommit=True)
        return self._connection

    def meeting(self, meeting_id: str) -> dict[str, Any]:
        """Đọc metadata cuộc họp để pipeline xác định media, tổ chức và revision."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                "SELECT id, anchor_datetime, operational_mode, status, pipeline_revision, "
                "organization_id, department_id FROM meetings WHERE id=%s",
                (meeting_id,),
            )
            row = cursor.fetchone()
        if row is None:
            raise KeyError(f"meeting not found: {meeting_id}")
        return {
            "meetingId": str(row[0]),
            "anchorDatetime": row[1].isoformat(),
            "operationalMode": row[2],
            "status": row[3],
            "revision": row[4],
            "organizationId": str(row[5]) if row[5] else None,
            "departmentId": str(row[6]) if row[6] else None,
        }

    def voice_profiles(
        self,
        organization_id: str,
        *,
        embedding_model: str = "pyannote/wespeaker-voxceleb-resnet34-LM",
    ) -> list[dict[str, Any]]:
        """Đọc danh sách voiceprint đang hoạt động thuộc doanh nghiệp để đối chiếu người nói."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                SELECT vp.user_id, u.display_name, m.department_id, vp.embedding::text
                FROM user_voice_profiles vp
                JOIN organization_memberships m
                  ON m.user_id = vp.user_id AND m.organization_id = vp.organization_id
                JOIN users u ON u.id = vp.user_id
                WHERE vp.organization_id = %s
                  AND vp.embedding_model = %s
                  AND m.status = 'ACTIVE'
                  AND u.deleted_at IS NULL
                """,
                (organization_id, embedding_model),
            )
            rows = cursor.fetchall()
        profiles: list[dict[str, Any]] = []
        for row in rows:
            raw_vec = str(row[3] or "").strip("[]")
            embedding = [float(x) for x in raw_vec.split(",") if x.strip()] if raw_vec else []
            if embedding:
                profiles.append(
                    {
                        "userId": str(row[0]),
                        "displayName": str(row[1]),
                        "departmentId": str(row[2]) if row[2] else None,
                        "embedding": embedding,
                    }
                )
        return profiles

    def assets(self, meeting_id: str, kind: str | None = None) -> list[dict[str, Any]]:
        """Liệt kê metadata các tài sản gắn với cuộc họp."""
        query = "SELECT id, kind, object_key, content_type, byte_size, sha256 FROM meeting_assets WHERE meeting_id=%s"
        params: list[Any] = [meeting_id]
        if kind:
            query += " AND kind=%s"
            params.append(kind)
        query += " ORDER BY created_at"
        with self._connect().cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()
        return [
            {
                "assetId": str(row[0]),
                "kind": row[1],
                "objectKey": row[2],
                "contentType": row[3],
                "byteSize": row[4],
                "sha256": row[5],
            }
            for row in rows
        ]

    def replace_utterances(
        self,
        meeting_id: str,
        rows: list[dict[str, Any]],
        *,
        speaker_identities: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Lưu utterances và ánh xạ danh tính người nói (giữ nguyên nhãn đã gán thủ công)."""
        identities = speaker_identities or {}
        with self._connect().cursor() as cursor:
            cursor.execute("DELETE FROM utterances WHERE meeting_id=%s", (meeting_id,))
            for row in rows:
                speaker_id = None
                label = row.get("speakerLabel")
                if label:
                    identity = identities.get(str(label))
                    if identity and identity.get("userId"):
                        cursor.execute(
                            """
                            INSERT INTO speakers (meeting_id, provider_label, display_name, user_id, identity_source, match_score)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (meeting_id, provider_label) DO UPDATE SET
                                display_name = CASE WHEN speakers.identity_source = 'MANUAL' THEN speakers.display_name ELSE EXCLUDED.display_name END,
                                user_id = CASE WHEN speakers.identity_source = 'MANUAL' THEN speakers.user_id ELSE EXCLUDED.user_id END,
                                identity_source = CASE WHEN speakers.identity_source = 'MANUAL' THEN speakers.identity_source ELSE EXCLUDED.identity_source END,
                                match_score = CASE WHEN speakers.identity_source = 'MANUAL' THEN speakers.match_score ELSE EXCLUDED.match_score END
                            RETURNING id
                            """,
                            (
                                meeting_id,
                                label,
                                identity.get("displayName"),
                                identity.get("userId"),
                                identity.get("identitySource", "AUTO_VOICEPRINT"),
                                identity.get("matchScore"),
                            ),
                        )
                    else:
                        cursor.execute(
                            """
                            INSERT INTO speakers (meeting_id, provider_label) VALUES (%s, %s)
                            ON CONFLICT (meeting_id, provider_label) DO UPDATE SET provider_label=EXCLUDED.provider_label
                            RETURNING id
                            """,
                            (meeting_id, label),
                        )
                    speaker_id = cursor.fetchone()[0]
                cursor.execute(
                    """
                    INSERT INTO utterances (meeting_id, source_id, start_time_seconds, end_time_seconds,
                    speaker_id, text, translated_text, confidence, is_retracted)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        meeting_id,
                        row["sourceId"],
                        row["startTime"],
                        row["endTime"],
                        speaker_id,
                        row["text"],
                        row.get("translatedText"),
                        row.get("confidence"),
                        row.get("isRetracted", False),
                    ),
                )

    def utterances(self, meeting_id: str) -> list[dict[str, Any]]:
        """Đọc các phát ngôn của cuộc họp theo thứ tự thời gian."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                "SELECT u.source_id, u.start_time_seconds, u.end_time_seconds, u.text, u.translated_text, u.confidence, u.is_retracted, s.provider_label FROM utterances u LEFT JOIN speakers s ON s.id=u.speaker_id WHERE u.meeting_id=%s ORDER BY u.start_time_seconds",
                (meeting_id,),
            )
            rows = cursor.fetchall()
        return [
            {
                "sourceId": row[0],
                "startTime": float(row[1]),
                "endTime": float(row[2]),
                "text": row[3],
                "translatedText": row[4],
                "confidence": float(row[5]) if row[5] is not None else None,
                "isRetracted": row[6],
                "speakerLabel": row[7],
            }
            for row in rows
        ]

    def update_status(self, meeting_id: str, status: str, revision: int) -> None:
        """Lưu trạng thái trong kho dữ liệu của thành phần."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                "UPDATE meetings SET status=%s, pipeline_revision=%s, updated_at=now() WHERE id=%s",
                (status, revision, meeting_id),
            )

    def save_summary(self, meeting_id: str, summary: dict[str, Any], rejected: list[dict[str, Any]]) -> None:
        """Lưu biên bản trong kho dữ liệu của thành phần."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO summary_documents (meeting_id, schema_version, status, output_json, rejected_items, verified_at)
                VALUES (%s, %s, 'VERIFIED', %s, %s, now())
                ON CONFLICT (meeting_id) DO UPDATE SET output_json=EXCLUDED.output_json,
                rejected_items=EXCLUDED.rejected_items, status='VERIFIED', verified_at=now(), updated_at=now()
                """,
                (meeting_id, summary.get("schemaVersion", "1.0.0"), json.dumps(summary), json.dumps(rejected)),
            )

    def save_asset(self, meeting_id: str, asset: dict[str, Any]) -> None:
        """Lưu tài sản trong kho dữ liệu của thành phần."""
        import uuid

        with self._connect().cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO meeting_assets (id, meeting_id, kind, object_key, content_type, byte_size, sha256)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (object_key) DO UPDATE SET byte_size=EXCLUDED.byte_size, sha256=EXCLUDED.sha256
                """,
                (
                    uuid.UUID(str(asset["assetId"])),
                    meeting_id,
                    asset["kind"],
                    asset["objectKey"],
                    asset["contentType"],
                    asset["byteSize"],
                    asset["sha256"],
                ),
            )

    def save_chunks(self, meeting_id: str, chunks: list[dict[str, Any]], embeddings: list[list[float]]) -> None:
        """Lưu chunks trong kho dữ liệu của thành phần."""
        with self._connect().cursor() as cursor:
            cursor.execute("DELETE FROM transcript_chunks WHERE meeting_id=%s", (meeting_id,))
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                vector = "[" + ",".join(str(float(value)) for value in embedding) + "]"
                source_ids = chunk.get("sourceIds") or [chunk.get("sourceId", "s1")]
                speaker_id = chunk.get("speakerId") or chunk.get("speaker_id")
                speaker_name = chunk.get("speakerName") or chunk.get("speaker_name")
                start_time = chunk.get("startTime") or chunk.get("start_time")
                end_time = chunk.get("endTime") or chunk.get("end_time")
                cursor.execute(
                    """
                    INSERT INTO transcript_chunks (
                        meeting_id, source_id, chunk_text, embedding,
                        speaker_id, speaker_name, start_time, end_time
                    ) VALUES (%s, %s, %s, %s::vector, %s, %s, %s, %s)
                    """,
                    (
                        meeting_id,
                        ",".join(str(s) for s in source_ids),
                        chunk["text"],
                        vector,
                        str(speaker_id) if speaker_id else None,
                        str(speaker_name) if speaker_name else None,
                        float(start_time) if start_time is not None else None,
                        float(end_time) if end_time is not None else None,
                    ),
                )

    def chunks(self, meeting_id: str) -> list[dict[str, Any]]:
        """Đọc các đoạn transcript đã lập chỉ mục của cuộc họp."""
        with self._connect().cursor() as cursor:
            cursor.execute("SELECT source_id, chunk_text FROM transcript_chunks WHERE meeting_id=%s", (meeting_id,))
            rows = cursor.fetchall()
        return [{"sourceIds": tuple(row[0].split(",")), "text": row[1]} for row in rows]
