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
        """Đọc metadata cuộc họp để pipeline xác định media và revision."""
        with self._connect().cursor() as cursor:
            cursor.execute(
                "SELECT id, anchor_datetime, operational_mode, status, pipeline_revision FROM meetings WHERE id=%s",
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
        }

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

    def replace_utterances(self, meeting_id: str, rows: list[dict[str, Any]]) -> None:
        """Lưu utterances trong kho dữ liệu của thành phần."""
        with self._connect().cursor() as cursor:
            cursor.execute("DELETE FROM utterances WHERE meeting_id=%s", (meeting_id,))
            for row in rows:
                speaker_id = None
                if row.get("speakerLabel"):
                    cursor.execute(
                        """
                        INSERT INTO speakers (
                            meeting_id, provider_label, display_name, voice_profile_id, identity_source, match_confidence
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (meeting_id, provider_label) DO UPDATE SET
                            display_name=EXCLUDED.display_name,
                            voice_profile_id=EXCLUDED.voice_profile_id,
                            identity_source=EXCLUDED.identity_source,
                            match_confidence=EXCLUDED.match_confidence
                        RETURNING id
                        """,
                        (
                            meeting_id,
                            row["speakerLabel"],
                            row.get("displayName"),
                            row.get("voiceProfileId"),
                            row.get("identitySource") or "DIARIZER",
                            row.get("matchConfidence"),
                        ),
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
                "SELECT u.source_id, u.start_time_seconds, u.end_time_seconds, u.text, u.translated_text, "
                "u.confidence, u.is_retracted, s.provider_label, s.display_name, s.voice_profile_id, "
                "s.identity_source, s.match_confidence "
                "FROM utterances u LEFT JOIN speakers s ON s.id=u.speaker_id "
                "WHERE u.meeting_id=%s ORDER BY u.start_time_seconds",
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
                "displayName": row[8],
                "voiceProfileId": str(row[9]) if row[9] else None,
                "identitySource": row[10] or "DIARIZER",
                "matchConfidence": float(row[11]) if row[11] is not None else None,
            }
            for row in rows
        ]

    def active_voice_profiles(self, meeting_id: str) -> list[dict[str, Any]]:
        """Đọc danh sách hồ sơ giọng nói đang kích hoạt thuộc cùng tổ chức với cuộc họp."""
        try:
            with self._connect().cursor() as cursor:
                cursor.execute(
                    """
                    SELECT vp.id, vp.display_name, vp.centroid_embedding
                    FROM voice_profiles vp
                    JOIN meetings m ON m.organization_id = vp.organization_id
                    WHERE m.id = %s AND vp.status = 'ACTIVE' AND vp.display_name IS NOT NULL
                    """,
                    (meeting_id,),
                )
                rows = cursor.fetchall()
        except Exception:
            return []
        profiles: list[dict[str, Any]] = []
        for row in rows:
            raw = row[2]
            centroid = json.loads(raw) if isinstance(raw, str) else list(raw or [])
            if row[1] and centroid:
                profiles.append(
                    {
                        "profileId": str(row[0]),
                        "displayName": str(row[1]),
                        "centroid": [float(x) for x in centroid],
                    }
                )
        return profiles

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
