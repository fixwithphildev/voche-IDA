-- Migration 039: Recordings of events
-- Rules for migrations: README.md in this folder.
--
-- VOCHE only keeps the link: the video itself stays on YouTube, Zoom or wherever the team put it.
-- recording_told_at: when the people who registered were told. It stays when the link is changed or removed,
-- so nobody is told twice.
ALTER TABLE events ADD COLUMN IF NOT EXISTS recording_link VARCHAR(500);
ALTER TABLE events ADD COLUMN IF NOT EXISTS recording_added_at TIMESTAMPTZ;
ALTER TABLE events ADD COLUMN IF NOT EXISTS recording_added_by UUID REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE events ADD COLUMN IF NOT EXISTS recording_told_at TIMESTAMPTZ;
