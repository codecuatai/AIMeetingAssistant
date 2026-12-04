-- 0008_org_voice_directory.sql: Danh bạ giọng nói nội bộ (cho phép quản trị viên/người dùng tự gán tên & mẫu giọng cho bất kỳ ai mà không cần tạo tài khoản riêng)
CREATE TABLE IF NOT EXISTS org_voice_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    display_name TEXT NOT NULL,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    note TEXT,
    linked_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    sample_object_key TEXT,
    embedding vector(256) NOT NULL,
    embedding_model TEXT NOT NULL DEFAULT 'pyannote/wespeaker-voxceleb-resnet34-LM',
    sample_duration_seconds NUMERIC(6, 2) NOT NULL CHECK (sample_duration_seconds > 0),
    sample_rms NUMERIC(8, 6) NOT NULL CHECK (sample_rms >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS org_voice_profiles_org_model_idx
    ON org_voice_profiles (organization_id, embedding_model);

CREATE INDEX IF NOT EXISTS org_voice_profiles_org_name_idx
    ON org_voice_profiles (organization_id, display_name);
