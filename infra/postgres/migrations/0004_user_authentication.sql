-- 0004_user_authentication.sql: Add password authentication to users table
ALTER TABLE users
    ADD COLUMN IF NOT EXISTS password_hash TEXT;

CREATE INDEX IF NOT EXISTS users_email_active_idx
    ON users (email) WHERE deleted_at IS NULL;
