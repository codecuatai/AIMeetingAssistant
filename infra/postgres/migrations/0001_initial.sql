-- Tạo extension và bảng nền tảng cho dữ liệu cuộc họp, transcript và đầu ra.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE organizations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at TIMESTAMPTZ
);

CREATE TABLE organization_memberships (
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('OWNER', 'ADMIN', 'HOST', 'PARTICIPANT', 'REVIEWER')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (organization_id, user_id)
);

CREATE TABLE meetings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    title TEXT NOT NULL,
    anchor_datetime TIMESTAMPTZ NOT NULL,
    operational_mode TEXT NOT NULL CHECK (operational_mode IN ('REALTIME_STREAMING', 'HYBRID_AUDIT')),
    status TEXT NOT NULL CHECK (status IN ('CREATED', 'RECORDING', 'UPLOADING', 'PROCESSING_SPEECH', 'ALIGNING_SPEAKERS', 'TRANSCRIPT_READY', 'EXTRACTING_LLM', 'VERIFIED_READY', 'EXPORTED', 'FAILED')),
    pipeline_revision INTEGER NOT NULL DEFAULT 1,
    created_by UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX meetings_org_status_idx ON meetings (organization_id, status, created_at DESC);

CREATE TABLE meeting_assets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('ORIGINAL_MEDIA', 'DECODED_AUDIO', 'ECHO_REDUCED_AUDIO', 'NOISE_REDUCED_AUDIO', 'VOICE_ACTIVITY_AUDIO', 'NORMALIZED_AUDIO', 'PEAKS', 'VOICE_SAMPLE', 'EXPORT')),
    object_key TEXT NOT NULL UNIQUE,
    content_type TEXT NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    sha256 TEXT NOT NULL,
    retention_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE speakers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    provider_label TEXT NOT NULL,
    display_name TEXT,
    voice_sample_asset_id UUID REFERENCES meeting_assets(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (meeting_id, provider_label)
);

CREATE TABLE utterances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    speaker_id UUID REFERENCES speakers(id),
    start_time_seconds NUMERIC(12, 3) NOT NULL CHECK (start_time_seconds >= 0),
    end_time_seconds NUMERIC(12, 3) NOT NULL CHECK (end_time_seconds > start_time_seconds),
    text TEXT NOT NULL,
    translated_text TEXT,
    confidence NUMERIC(5, 4) CHECK (confidence >= 0 AND confidence <= 1),
    is_retracted BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (meeting_id, source_id)
);

CREATE INDEX utterances_meeting_time_idx ON utterances (meeting_id, start_time_seconds);

CREATE TABLE summary_documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL UNIQUE REFERENCES meetings(id) ON DELETE CASCADE,
    schema_version TEXT NOT NULL DEFAULT '1.0.0',
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'VERIFIED', 'CONFIRMED', 'REJECTED')),
    output_json JSONB NOT NULL,
    rejected_items JSONB NOT NULL DEFAULT '[]'::jsonb,
    verified_at TIMESTAMPTZ,
    confirmed_by UUID REFERENCES users(id),
    confirmed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE decisions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    decision_key TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('FINAL', 'TENTATIVE', 'UNRESOLVED')),
    statement TEXT NOT NULL,
    rationale TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (meeting_id, decision_key)
);

CREATE TABLE action_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    task_key TEXT NOT NULL,
    task_description TEXT NOT NULL,
    assignee_user_id UUID REFERENCES users(id),
    is_unassigned BOOLEAN NOT NULL DEFAULT false,
    priority TEXT NOT NULL CHECK (priority IN ('HIGH', 'MEDIUM', 'LOW')),
    category TEXT NOT NULL,
    deadline_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('PROPOSED_BY_AI', 'UNASSIGNED_ALERT', 'CONFIRMED_BY_HUMAN', 'IN_PROGRESS', 'DONE', 'REJECTED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (meeting_id, task_key),
    CHECK ((is_unassigned AND assignee_user_id IS NULL) OR (NOT is_unassigned))
);

CREATE TABLE evidence_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    entity_type TEXT NOT NULL CHECK (entity_type IN ('DECISION', 'ACTION_ITEM', 'SUMMARY', 'CHAT_MESSAGE')),
    entity_id UUID NOT NULL,
    exact_quote TEXT NOT NULL,
    verification_score NUMERIC(5, 4) NOT NULL CHECK (verification_score >= 0 AND verification_score <= 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX evidence_links_lookup_idx ON evidence_links (meeting_id, source_id);

CREATE TABLE transcript_chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    meeting_id UUID NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    source_id TEXT NOT NULL,
    chunk_text TEXT NOT NULL,
    embedding vector(1536),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (meeting_id, source_id)
);

CREATE INDEX transcript_chunks_embedding_idx ON transcript_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id),
    actor_user_id UUID REFERENCES users(id),
    meeting_id UUID REFERENCES meetings(id) ON DELETE SET NULL,
    event_type TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX audit_events_meeting_time_idx ON audit_events (meeting_id, created_at DESC);
