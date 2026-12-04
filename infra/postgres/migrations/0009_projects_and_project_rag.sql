-- 0009_projects_and_project_rag.sql: Quản lý theo Dự án (Projects), phân quyền Manager & Project-level RAG

CREATE TABLE IF NOT EXISTS projects (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    code TEXT,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    manager_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    department_id UUID REFERENCES departments(id) ON DELETE SET NULL,
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE projects DROP CONSTRAINT IF EXISTS projects_status_check;
ALTER TABLE projects
    ADD CONSTRAINT projects_status_check
    CHECK (status IN ('ACTIVE', 'ARCHIVED'));

CREATE INDEX IF NOT EXISTS projects_org_status_idx
    ON projects (organization_id, status, updated_at DESC);

CREATE TABLE IF NOT EXISTS project_members (
    project_id UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL DEFAULT 'MEMBER',
    added_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (project_id, user_id)
);

ALTER TABLE project_members DROP CONSTRAINT IF EXISTS project_members_role_check;
ALTER TABLE project_members
    ADD CONSTRAINT project_members_role_check
    CHECK (role IN ('MANAGER', 'MEMBER', 'VIEWER'));

CREATE INDEX IF NOT EXISTS project_members_user_idx
    ON project_members (user_id, project_id);

ALTER TABLE meetings
    ADD COLUMN IF NOT EXISTS project_id UUID REFERENCES projects(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS meetings_project_anchor_idx
    ON meetings (project_id, anchor_datetime DESC);

ALTER TABLE transcript_chunks
    ADD COLUMN IF NOT EXISTS project_id UUID REFERENCES projects(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS chunk_type TEXT NOT NULL DEFAULT 'TRANSCRIPT';

CREATE INDEX IF NOT EXISTS transcript_chunks_project_idx
    ON transcript_chunks (project_id, chunk_type);
