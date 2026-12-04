"""RagService điều phối trọn gói pipeline RAG Pro cho cuộc họp."""

from __future__ import annotations

from typing import Any
from sqlalchemy.ext.asyncio import AsyncEngine

from ai_runtime.embeddings import EmbeddingProvider, build_embedding_provider
from core.config import Settings
from modules.intelligence.chat import answer_from_evidence

from .chunker import SpeakerAwareChunker
from .hybrid_retriever import HybridRetriever
from .query_rewriter import rewrite_conversational_query
from .reranker import SemanticReRanker
from .router import GREETING_RESPONSE, is_greeting_or_chitchat


class RagService:
    """Dịch vụ RAG Pro điều phối Intent -> Rewrite -> Hybrid Retrieve -> Re-rank -> Grounded Answer."""

    def __init__(
        self,
        settings: Settings,
        engine: AsyncEngine | None = None,
        embedder: EmbeddingProvider | None = None,
    ) -> None:
        self.settings = settings
        self.engine = engine
        provider_name = getattr(settings, "embedding_provider", "hashing")
        if settings.ai_mode == "api_key" or (settings.ai_mode == "auto" and settings.gemini_api_keys):
            provider_name = "gemini"

        self.embedder = embedder or build_embedding_provider(
            provider_name=provider_name,
            dimension=getattr(settings, "embedding_dimension", 1536),
            gemini_api_keys=getattr(settings, "gemini_api_keys", ()),
            base_url=getattr(settings, "llm_base_url", ""),
            model="gemini-embedding-001",
            api_key=getattr(settings, "llm_api_key", ""),
        )
        self.chunker = SpeakerAwareChunker(max_chars=800, overlap_turns=1)
        self.retriever = HybridRetriever(embedder=self.embedder, engine=self.engine, chunker=self.chunker)
        self.reranker = SemanticReRanker(top_k=6)

    async def answer(
        self,
        meeting_id: str,
        question: str,
        utterances: list[dict[str, Any]],
        chat_history: list[dict[str, str]] | None = None,
        limit: int = 6,
        settings: Settings | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Xử lý toàn bộ luồng RAG Pro và trả lời có trích dẫn."""
        effective_settings = settings or self.settings

        # 1. Intent Classifier: Kiểm tra xem có phải lời chào hỏi xã giao
        if is_greeting_or_chitchat(question):
            return GREETING_RESPONSE, []

        if not utterances:
            return "Chưa có dữ liệu bản ghi lời thoại của cuộc họp này để trả lời.", []

        # 2. Multi-turn Conversational Query Rewriting
        effective_query = rewrite_conversational_query(question, chat_history)

        # 3. Hybrid Retrieval (Dense Vector + Sparse Keyword Search qua RRF)
        candidates = await self.retriever.retrieve(
            meeting_id=meeting_id,
            query=effective_query,
            utterances=utterances,
            limit=25,
        )

        # 4. Cross-Encoder Semantic Re-Ranking
        top_citations = self.reranker.rerank(
            query=effective_query,
            candidates=candidates,
        )

        if not top_citations:
            top_citations = candidates[:limit]

        # 5. Grounded Generation với kiểm chứng trích dẫn
        answer, verified_citations = answer_from_evidence(
            question=effective_query,
            citations=top_citations[:limit],
            settings=effective_settings,
        )

        return answer, verified_citations

    @staticmethod
    def _build_project_structured_candidates(meetings: list[Any]) -> list[dict[str, Any]]:
        """Tạo ứng viên bằng chứng từ Quyết định, Việc cần làm và Phát ngôn của mọi cuộc họp trong dự án."""
        items: list[dict[str, Any]] = []
        for idx, m in enumerate(meetings):
            date_label = m.anchor_datetime.strftime("%d/%m/%Y")
            for row in m.utterances or []:
                speaker = str(row.get("speakerDisplayName") or row.get("speakerLabel") or "SPEAKER_00")
                raw_text = str(row.get("text") or "").strip()
                if not raw_text:
                    continue
                orig_source = str(row.get("sourceId") or "s1")
                items.append(
                    {
                        "syntheticId": f"m{idx}_{orig_source}",
                        "sourceId": orig_source,
                        "meetingId": m.meeting_id,
                        "meetingTitle": m.title,
                        "meetingDate": m.anchor_datetime,
                        "startTime": float(row.get("startTime", 0.0)),
                        "endTime": float(row.get("endTime", 0.0)),
                        "speakerLabel": speaker,
                        "chunkType": "TRANSCRIPT",
                        "rawQuote": raw_text,
                        "text": f"[Cuộc họp: {m.title} | Ngày: {date_label} | {speaker}] {raw_text}",
                    }
                )
            groups = (m.summary or {}).get("executiveSummary8Groups") if isinstance(m.summary, dict) else None
            if not isinstance(groups, dict):
                continue
            for key, label in (
                ("finalDecisions", "Quyết định đã chốt"),
                ("tentativeDecisions", "Quyết định tạm thời"),
                ("unresolvedIssues", "Vấn đề chưa chốt"),
            ):
                for d_idx, dec in enumerate(groups.get(key) or []):
                    if not isinstance(dec, dict):
                        continue
                    stmt = str(dec.get("statement") or "").strip()
                    if not stmt:
                        continue
                    ev = (dec.get("evidence") or [None])[0] if isinstance(dec.get("evidence"), list) else None
                    orig_source = str(ev.get("sourceId") if isinstance(ev, dict) and ev.get("sourceId") else f"d{d_idx + 1}")
                    start_t = float(ev["startTime"]) if isinstance(ev, dict) and ev.get("startTime") is not None else 0.0
                    end_t = float(ev["endTime"]) if isinstance(ev, dict) and ev.get("endTime") is not None else start_t
                    items.append(
                        {
                            "syntheticId": f"m{idx}_dec_{d_idx}",
                            "sourceId": orig_source,
                            "meetingId": m.meeting_id,
                            "meetingTitle": m.title,
                            "meetingDate": m.anchor_datetime,
                            "startTime": start_t,
                            "endTime": end_t,
                            "speakerLabel": label,
                            "chunkType": "DECISION",
                            "rawQuote": stmt,
                            "text": f"[{label} | Cuộc họp: {m.title} | Ngày: {date_label}] {stmt}",
                        }
                    )
            for a_idx, act in enumerate(groups.get("actionItems") or []):
                if not isinstance(act, dict):
                    continue
                desc = str(act.get("taskDescription") or act.get("description") or "").strip()
                if not desc:
                    continue
                assignee = str(act.get("assignee") or "Chưa giao")
                st = str(act.get("status") or "OPEN")
                deadline = str(act.get("deadlineIso") or "")
                detail = f"{desc} (Phụ trách: {assignee}, Trạng thái: {st}{f', Hạn: {deadline}' if deadline else ''})"
                ev = (act.get("evidence") or [None])[0] if isinstance(act.get("evidence"), list) else None
                orig_source = str(ev.get("sourceId") if isinstance(ev, dict) and ev.get("sourceId") else f"a{a_idx + 1}")
                start_t = float(ev["startTime"]) if isinstance(ev, dict) and ev.get("startTime") is not None else 0.0
                end_t = float(ev["endTime"]) if isinstance(ev, dict) and ev.get("endTime") is not None else start_t
                items.append(
                    {
                        "syntheticId": f"m{idx}_act_{a_idx}",
                        "sourceId": orig_source,
                        "meetingId": m.meeting_id,
                        "meetingTitle": m.title,
                        "meetingDate": m.anchor_datetime,
                        "startTime": start_t,
                        "endTime": end_t,
                        "speakerLabel": f"Việc cần làm · {assignee}",
                        "chunkType": "ACTION_ITEM",
                        "rawQuote": detail,
                        "text": f"[Việc cần làm | Cuộc họp: {m.title} | Ngày: {date_label}] {detail}",
                    }
                )
        return items

    async def answer_project(
        self,
        project_id: str,
        question: str,
        meetings: list[Any],
        chat_history: list[dict[str, str]] | None = None,
        limit: int = 6,
        settings: Settings | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        """Hỏi đáp xuyên suốt nhiều cuộc họp trong cùng 1 dự án với trích dẫn nhảy đúng cuộc họp & mốc giờ."""
        effective_settings = settings or self.settings

        if is_greeting_or_chitchat(question):
            return GREETING_RESPONSE, []

        if not meetings:
            return "Dự án này chưa có cuộc họp nào để hỏi đáp.", []

        effective_query = rewrite_conversational_query(question, chat_history)
        pool = self._build_project_structured_candidates(meetings)
        if not pool:
            return "Các cuộc họp trong dự án này chưa có bản ghi lời thoại hoặc biên bản để trả lời.", []

        tokens = [t for t in effective_query.lower().split() if len(t) >= 2]
        min_ts = min(item["meetingDate"].timestamp() for item in pool)
        max_ts = max(item["meetingDate"].timestamp() for item in pool)
        ts_span = max(1.0, max_ts - min_ts)

        scored: list[tuple[float, dict[str, Any]]] = []
        for item in pool:
            haystack = item["text"].lower()
            hits = sum(1 for tok in tokens if tok in haystack)
            recency = (item["meetingDate"].timestamp() - min_ts) / ts_span
            type_bonus = 0.25 if item["chunkType"] in {"DECISION", "ACTION_ITEM"} else 0.0
            score = float(hits) + type_bonus + 0.15 * recency
            scored.append((score, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        matched_only = [item for score, item in scored if score >= 0.8]
        shortlist = (matched_only or [item for _, item in scored])[:20]

        rerank_input = [
            {
                "sourceId": item["syntheticId"],
                "text": item["text"],
                "speakerLabel": item["speakerLabel"],
                "startTime": item["startTime"],
                "endTime": item["endTime"],
            }
            for item in shortlist
        ]
        reranked = self.reranker.rerank(query=effective_query, candidates=rerank_input) or rerank_input
        top_for_llm = reranked[:limit]
        by_synth = {item["syntheticId"]: item for item in shortlist}

        answer, verified = answer_from_evidence(
            question=effective_query,
            citations=top_for_llm,
            settings=effective_settings,
        )

        project_citations: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        for row in verified:
            synth = str(row.get("sourceId") or "")
            origin = by_synth.get(synth)
            if origin is None:
                continue
            dedup = (origin["meetingId"], origin["sourceId"])
            if dedup in seen_keys:
                continue
            seen_keys.add(dedup)
            project_citations.append(
                {
                    "meetingId": origin["meetingId"],
                    "meetingTitle": origin["meetingTitle"],
                    "meetingDate": origin["meetingDate"],
                    "sourceId": origin["sourceId"],
                    "startTime": origin["startTime"],
                    "endTime": origin["endTime"],
                    "speakerLabel": origin["speakerLabel"],
                    "quote": str(row.get("quote") or origin["rawQuote"]),
                    "chunkType": origin["chunkType"],
                }
            )
        return answer, project_citations
