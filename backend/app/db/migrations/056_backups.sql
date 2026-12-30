-- Migration 056: What the daily backup did (services/backup_service.py). The backups themselves are kept elsewhere
-- Rules for migrations: README.md in this folder.

CREATE TABLE IF NOT EXISTS backups (
    backup_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    made_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    place VARCHAR(100) NOT NULL,              -- as s3:<bucket>
    size_bytes BIGINT,                        -- as it is kept, without the files of the members
    read_bytes BIGINT,                        -- what was read from the database: the free plan counts it
    row_count BIGINT,
    file_count INTEGER,                       -- files of the members that are in it
    error VARCHAR(500)                        -- why it failed. NULL: it worked, and could be read back
);

CREATE INDEX IF NOT EXISTS idx_backups_made_at ON backups(made_at DESC);
