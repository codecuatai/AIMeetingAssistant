-- 0006_enterprise_departments_voice.sql: Hỗ trợ Doanh nghiệp, Phòng ban, Teamwork và Hồ sơ giọng nói
ALTER TABLE organizations
    ADD COLUMN IF NOT EXISTS workspace_type TEXT NOT NULL DEFAULT 'TEAM',
    ADD COLUMN IF NOT EXISTS company_code TEXT,
    ADD COLUMN IF NOT EXISTS require_member_approval BOOLEAN NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS require_voice_enrollment BOOLEAN NOT NULL DEFAULT true;

ALTER TABLE organizations DROP CONSTRAINT IF EXISTS organizations_workspace_type_check;
ALTER TABLE organizations
    ADD CONSTRAINT organizations_workspace_type_check
    CHECK (workspace_type IN ('ENTERPRISE', 'TEAM'));

UPDATE organizations
SET company_code = 'TEAM-' || UPPER(SUBSTRING(REPLACE(id::text, '-', ''), 1, 6))
WHERE company_code IS NULL;

ALTER TABLE organizations
    ALTER COLUMN company_code SET NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS organizations_company_code_idx
    ON organizations (company_code);

CREATE TABLE IF NOT EXISTS departments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, slug),
    UNIQUE (organization_id, name)
);

ALTER TABLE organization_memberships
    ADD COLUMN IF NOT EXISTS department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'ACTIVE',
    ADD COLUMN IF NOT EXISTS approved_by UUID REFERENCES users(id),
    ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS removed_by UUID REFERENCES users(id),
    ADD COLUMN IF NOT EXISTS removed_at TIMESTAMPTZ;

ALTER TABLE organization_memberships DROP CONSTRAINT IF EXISTS organization_memberships_status_check;
ALTER TABLE organization_memberships
    ADD CONSTRAINT organization_memberships_status_check
    CHECK (status IN ('PENDING', 'ACTIVE', 'REMOVED'));

CREATE INDEX IF NOT EXISTS org_memberships_org_status_dept_idx
    ON organization_memberships (organization_id, status, department_id);

ALTER TABLE meetings
    ADD COLUMN IF NOT EXISTS department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS visibility TEXT NOT NULL DEFAULT 'ORG_ALL';

ALTER TABLE meetings DROP CONSTRAINT IF EXISTS meetings_visibility_check;
ALTER TABLE meetings
    ADD CONSTRAINT meetings_visibility_check
    CHECK (visibility IN ('ORG_ALL', 'DEPARTMENT', 'PRIVATE'));

CREATE INDEX IF NOT EXISTS meetings_org_dept_created_idx
    ON meetings (organization_id, department_id, created_at DESC);

ALTER TABLE speakers
    ADD COLUMN IF NOT EXISTS user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS identity_source TEXT NOT NULL DEFAULT 'UNASSIGNED',
    ADD COLUMN IF NOT EXISTS match_score NUMERIC(5, 4);

ALTER TABLE speakers DROP CONSTRAINT IF EXISTS speakers_identity_source_check;
ALTER TABLE speakers
    ADD CONSTRAINT speakers_identity_source_check
    CHECK (identity_source IN ('UNASSIGNED', 'AUTO_VOICEPRINT', 'MANUAL'));

ALTER TABLE speakers DROP CONSTRAINT IF EXISTS speakers_match_score_check;
ALTER TABLE speakers
    ADD CONSTRAINT speakers_match_score_check
    CHECK (match_score IS NULL OR (match_score >= 0 AND match_score <= 1));

CREATE TABLE IF NOT EXISTS user_voice_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sample_object_key TEXT,
    embedding vector(256) NOT NULL,
    embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM',
    sample_duration_seconds NUMERIC(6, 2) NOT NULL CHECK (sample_duration_seconds > 0),
    sample_rms NUMERIC(8, 6) NOT NULL CHECK (sample_rms >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, organization_id)
);

CREATE INDEX IF NOT EXISTS user_voice_profiles_org_model_idx
    ON user_voice_profiles (organization_id, embedding_model);
