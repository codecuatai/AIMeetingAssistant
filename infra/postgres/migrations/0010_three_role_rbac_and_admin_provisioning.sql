-- 0010_three_role_rbac_and_admin_provisioning.sql:
-- Chuẩn hóa 3 vai trò doanh nghiệp (ADMIN, MANAGER, MEMBER) và hỗ trợ Admin cấp phát tài khoản + đổi mật khẩu.

DO $$
DECLARE
    con_name TEXT;
BEGIN
    FOR con_name IN
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'organization_memberships'::regclass
          AND contype = 'c'
          AND pg_get_constraintdef(oid) ILIKE '%role%'
    LOOP
        EXECUTE format('ALTER TABLE organization_memberships DROP CONSTRAINT IF EXISTS %I', con_name);
    END LOOP;
END $$;

UPDATE organization_memberships
SET role = CASE
    WHEN role IN ('OWNER', 'ADMIN') THEN 'ADMIN'
    WHEN role = 'HOST' THEN 'MANAGER'
    ELSE 'MEMBER'
END
WHERE role NOT IN ('ADMIN', 'MANAGER', 'MEMBER');

ALTER TABLE organization_memberships
    ADD CONSTRAINT organization_memberships_role_check
    CHECK (role IN ('ADMIN', 'MANAGER', 'MEMBER'));

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ;
