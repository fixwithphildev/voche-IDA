-- Migration 026: News for the staff
-- Rules for migrations: README.md in this folder.
--
-- Posts by management, HR, the IT department, the bodies and the departments. A welcome post appears
-- by itself when someone new starts: it has about_id, and no title of its own.
CREATE TABLE IF NOT EXISTS staff_news (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,         -- who reads it. NULL: everyone
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,  -- only this department of the body
    about_id UUID UNIQUE REFERENCES staff_access(id) ON DELETE CASCADE,     -- a welcome post: the new colleague
    title VARCHAR(200),
    text VARCHAR(5000),                       -- NULL on a welcome post: VOCHE writes it from their job title and department
    link VARCHAR(500),
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: VOCHE itself, or an admin with their own account
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    removed_at TIMESTAMPTZ,                   -- only for a welcome post, so that it doesn't come back
    CONSTRAINT check_staff_news_department CHECK (department_id IS NULL OR org_id IS NOT NULL),
    CONSTRAINT check_staff_news_written CHECK (about_id IS NOT NULL OR (title IS NOT NULL AND text IS NOT NULL)),
    CONSTRAINT check_staff_news_removed CHECK (removed_at IS NULL OR about_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_staff_news_created_at ON staff_news (created_at DESC);

-- What was posted after this is new to them. NULL: they never opened the news
ALTER TABLE staff_logins ADD COLUMN IF NOT EXISTS news_seen_at TIMESTAMPTZ;
