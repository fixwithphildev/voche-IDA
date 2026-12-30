-- Migration 053: More details of events and resources
-- Rules for migrations: README.md in this folder.

-- Events: who speaks, in which language, and when the people who registered were told about the slides
ALTER TABLE events ADD COLUMN IF NOT EXISTS speakers JSONB NOT NULL DEFAULT '[]'; -- [{"name": "...", "about": "..."}]
ALTER TABLE events ADD COLUMN IF NOT EXISTS language VARCHAR(10); -- NULL: nobody said
ALTER TABLE events ADD COLUMN IF NOT EXISTS slides_told_at TIMESTAMPTZ;

-- Resources
ALTER TABLE resources ADD COLUMN IF NOT EXISTS disease_area VARCHAR(100);
ALTER TABLE resources ADD COLUMN IF NOT EXISTS version_note VARCHAR(300); -- "Second edition, June 2026"
ALTER TABLE resources ADD COLUMN IF NOT EXISTS version_at TIMESTAMPTZ;    -- when its file or link was last replaced
CREATE INDEX IF NOT EXISTS idx_resources_disease_area ON resources (disease_area) WHERE disease_area IS NOT NULL;

-- The recording and the slides of an event are resources too, so that people find them there. They follow the event
ALTER TABLE resources ADD COLUMN IF NOT EXISTS event_id UUID REFERENCES events(event_id) ON DELETE CASCADE;
ALTER TABLE resources ADD COLUMN IF NOT EXISTS event_part VARCHAR(20);
ALTER TABLE resources DROP CONSTRAINT IF EXISTS check_resource_event;
ALTER TABLE resources ADD CONSTRAINT check_resource_event CHECK (
    (event_id IS NULL AND event_part IS NULL) OR (event_id IS NOT NULL AND event_part IS NOT NULL AND event_part IN ('recording', 'slides'))
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_resources_event_part ON resources (event_id, event_part) WHERE event_id IS NOT NULL;

-- The recordings that are there already
INSERT INTO resources (
    title, type, category, description, url, language, author, published_date,
    approval_status, submitted_by, reviewed_by, reviewed_at, community_id, event_id, event_part, created_at
)
SELECT LEFT('Recording: ' || title, 500), 'video', 'Events', description, recording_link, COALESCE(language, 'en'), organizer,
       COALESCE(recording_added_at::date, CURRENT_DATE), 'approved', recording_added_by, recording_added_by,
       recording_added_at, community_id, event_id, 'recording', COALESCE(recording_added_at, NOW())
FROM events
WHERE recording_link IS NOT NULL AND approval_status = 'approved' AND status IS DISTINCT FROM 'cancelled'
ON CONFLICT DO NOTHING;
