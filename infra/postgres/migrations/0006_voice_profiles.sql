-- 0006_voice_profiles.sql: Voice enrollment profiles, audio samples, and speaker identity linkage

CREATE TABLE IF NOT EXISTS voice_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    display_name TEXT,
    department TEXT,
    status TEXT NOT NULL DEFAULT 'PENDING_REVIEW'
        CHECK (status IN ('PENDING_REVIEW', 'ACTIVE', 'ARCHIVED')),
    embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM',
    embedding_dim INTEGER NOT NULL DEFAULT 256 CHECK (embedding_dim > 0),
    centroid_embedding JSONB NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 1 CHECK (sample_count >= 1),
    total_duration_seconds NUMERIC(10, 3) NOT NULL CHECK (total_duration_seconds > 0),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (status <> 'ACTIVE' OR (display_name IS NOT NULL AND length(btrim(display_name)) > 0))
);

CREATE INDEX IF NOT EXISTS voice_profiles_org_status_idx
    ON voice_profiles (organization_id, status, updated_at DESC);

CREATE TABLE IF NOT EXISTS voice_profile_samples (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    voice_profile_id UUID NOT NULL REFERENCES voice_profiles(id) ON DELETE CASCADE,
    object_key TEXT NOT NULL UNIQUE,
    content_type TEXT NOT NULL DEFAULT 'audio/wav',
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    sha256 TEXT NOT NULL,
    duration_seconds NUMERIC(10, 3) NOT NULL CHECK (duration_seconds > 0),
    rms NUMERIC(8, 6) NOT NULL CHECK (rms >= 0),
    embedding JSONB NOT NULL,
    source_meeting_id UUID REFERENCES meetings(id) ON DELETE SET NULL,
    source_speaker_label TEXT,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS voice_profile_samples_profile_idx
    ON voice_profile_samples (voice_profile_id, created_at DESC);

ALTER TABLE speakers
    ADD COLUMN IF NOT EXISTS voice_profile_id UUID REFERENCES voice_profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'DIARIZER'
        CHECK (identity_source IN ('DIARIZER', 'AUTO_VOICE_MATCH', 'MANUAL')),
    ADD COLUMN IF NOT EXISTS match_confidence NUMERIC(5, 4)
        CHECK (match_confidence IS NULL OR (match_confidence >= 0 AND match_confidence <= 1));

CREATE INDEX IF NOT EXISTS speakers_voice_profile_idx
    ON speakers (voice_profile_id) WHERE voice_profile_id IS NOT NULL;
