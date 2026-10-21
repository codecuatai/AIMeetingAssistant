-- Lưu checkpoint, sự kiện và dữ liệu pipeline để worker có thể chạy lại an toàn.
CREATE TABLE IF NOT EXISTS pipeline_stage_runs (
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    pipeline_revision INTEGER NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED')),
    output_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    error TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (meeting_id, pipeline_revision, stage)
);

CREATE TABLE IF NOT EXISTS pipeline_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    pipeline_revision INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS pipeline_events_meeting_time_idx
    ON pipeline_events (meeting_id, created_at DESC);
