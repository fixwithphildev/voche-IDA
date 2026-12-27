-- Migration 038: Who accepted the Code of Conduct
-- Rules for migrations: README.md in this folder.
--
-- The version someone accepted last, and when. Without the current one (app/core/conduct.py) they can read everything,
-- download their data and delete their account, but not post, reply or write to other members.
ALTER TABLE users ADD COLUMN IF NOT EXISTS conduct_version VARCHAR(20);
ALTER TABLE users ADD COLUMN IF NOT EXISTS conduct_accepted_at TIMESTAMPTZ;
