-- Mở rộng schema cho các tính năng backend sau bản migration ban đầu.
ALTER TABLE summary_documents
    ADD COLUMN IF NOT EXISTS rejected_items JSONB NOT NULL DEFAULT '[]'::jsonb;
