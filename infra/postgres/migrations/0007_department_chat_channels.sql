-- 0007_department_chat_channels.sql: Trò chuyện nội bộ theo Doanh nghiệp (# Chung) và Phòng ban

CREATE TABLE IF NOT EXISTS chat_channels (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    channel_type TEXT NOT NULL CHECK (channel_type IN ('ORG_GENERAL', 'DEPARTMENT', 'CUSTOM_GROUP', 'DIRECT')),
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    description TEXT,
    is_announcement_only BOOLEAN NOT NULL DEFAULT FALSE,
    auto_post_meeting_summary BOOLEAN NOT NULL DEFAULT TRUE,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_chat_channel_department_binding CHECK (
        (channel_type = 'ORG_GENERAL' AND department_id IS NULL)
        OR (channel_type = 'DEPARTMENT' AND (department_id IS NOT NULL OR archived_at IS NOT NULL))
        OR (channel_type IN ('CUSTOM_GROUP', 'DIRECT'))
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_org_general
    ON chat_channels (organization_id)
    WHERE channel_type = 'ORG_GENERAL' AND archived_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_department
    ON chat_channels (department_id)
    WHERE channel_type = 'DEPARTMENT' AND department_id IS NOT NULL AND archived_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_chat_channels_org_active
    ON chat_channels (organization_id, channel_type)
    WHERE archived_at IS NULL;

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    sender_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    message_type TEXT NOT NULL DEFAULT 'TEXT'
        CHECK (message_type IN ('TEXT', 'SYSTEM', 'MEETING_CARD', 'AI_ANSWER', 'UTTERANCE_QUOTE', 'ACTION_ITEM_CARD')),
    content TEXT NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    reply_to_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL,
    edited_at TIMESTAMPTZ,
    deleted_at TIMESTAMPTZ,
    deleted_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_channel_timeline
    ON chat_messages (channel_id, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_chat_messages_org_created
    ON chat_messages (organization_id, created_at DESC);

CREATE TABLE IF NOT EXISTS chat_read_states (
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_read_message_id UUID REFERENCES chat_messages(id) ON DELETE SET NULL,
    last_read_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (channel_id, user_id)
);

-- Backfill kênh Chung (mặc định is_announcement_only = TRUE) và kênh Phòng ban cho dữ liệu hiện có
INSERT INTO chat_channels (organization_id, channel_type, name, description, is_announcement_only)
SELECT o.id, 'ORG_GENERAL', 'Chung', 'Kênh thông báo chung của toàn doanh nghiệp', TRUE
FROM organizations o
WHERE NOT EXISTS (
    SELECT 1 FROM chat_channels c
    WHERE c.organization_id = o.id AND c.channel_type = 'ORG_GENERAL' AND c.archived_at IS NULL
);

INSERT INTO chat_channels (organization_id, channel_type, department_id, name, description, is_announcement_only)
SELECT d.organization_id, 'DEPARTMENT', d.id, d.name, 'Kênh trao đổi nội bộ phòng ' || d.name, FALSE
FROM departments d
WHERE NOT EXISTS (
    SELECT 1 FROM chat_channels c
    WHERE c.department_id = d.id AND c.channel_type = 'DEPARTMENT' AND c.archived_at IS NULL
);
