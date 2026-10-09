ALTER TABLE summary_documents
    ADD COLUMN IF NOT EXISTS rejected_items JSONB NOT NULL DEFAULT '[]'::jsonb;
