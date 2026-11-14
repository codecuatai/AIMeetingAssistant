-- 0005_rag_pro.sql: Nâng cấp bảng transcript_chunks hỗ trợ Hybrid Search & Metadata
ALTER TABLE transcript_chunks
    ADD COLUMN IF NOT EXISTS tsv tsvector,
    ADD COLUMN IF NOT EXISTS speaker_id TEXT,
    ADD COLUMN IF NOT EXISTS speaker_name TEXT,
    ADD COLUMN IF NOT EXISTS start_time NUMERIC(10, 3),
    ADD COLUMN IF NOT EXISTS end_time NUMERIC(10, 3);

-- Hàm trigger tự động sinh tsvector từ chunk_text theo cấu hình simple (phù hợp tiếng Việt và thuật ngữ)
CREATE OR REPLACE FUNCTION transcript_chunks_tsv_update() RETURNS trigger AS $$
BEGIN
    new.tsv := to_tsvector('simple', coalesce(new.chunk_text, ''));
    RETURN new;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS transcript_chunks_tsv_trigger ON transcript_chunks;
CREATE TRIGGER transcript_chunks_tsv_trigger
    BEFORE INSERT OR UPDATE OF chunk_text ON transcript_chunks
    FOR EACH ROW EXECUTE FUNCTION transcript_chunks_tsv_update();

-- Chỉ mục GIN tăng tốc tìm kiếm toàn văn bản (Sparse Search)
CREATE INDEX IF NOT EXISTS transcript_chunks_tsv_idx
    ON transcript_chunks USING gin (tsv);

-- Chỉ mục hỗ trợ lọc nhanh theo meeting và thời gian
CREATE INDEX IF NOT EXISTS transcript_chunks_meeting_time_idx
    ON transcript_chunks (meeting_id, start_time);

-- Cập nhật dữ liệu cũ nếu đã tồn tại
UPDATE transcript_chunks
SET tsv = to_tsvector('simple', coalesce(chunk_text, ''))
WHERE tsv IS NULL;
