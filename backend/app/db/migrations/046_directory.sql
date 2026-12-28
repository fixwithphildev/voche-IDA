-- Migration 046: The people directory
-- Rules for migrations: README.md in this folder.
--
-- Nobody is in it unless they ask to be: someone who isn't has no row here. They write what others may read, apart from
-- the bio, interests and location of their account, which were never meant for this. The VOCHE Team reads it first.
-- Taking yourself out deletes the row.
CREATE TABLE IF NOT EXISTS directory_profiles (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    role_title VARCHAR(120),
    country VARCHAR(2),
    about VARCHAR(600),
    languages TEXT[] NOT NULL DEFAULT '{}',
    topics TEXT[] NOT NULL DEFAULT '{}',
    link VARCHAR(300),
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    decided_at TIMESTAMPTZ,
    reason TEXT,
    CONSTRAINT check_directory_profile_status CHECK (status IN ('pending', 'listed', 'refused'))
);
CREATE INDEX IF NOT EXISTS idx_directory_profiles_status ON directory_profiles (status, submitted_at);
