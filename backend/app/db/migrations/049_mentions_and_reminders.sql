-- Migration 049: Mentions with @ in discussions, and reminders before an event
-- Rules for migrations: README.md in this folder.
--
-- Who is mentioned in a post or reply. The text itself has "@" and the name as it was then, so it reads well everywhere;
-- this says who it is, and whether they were told (mention_service.py).
CREATE TABLE IF NOT EXISTS content_mentions (
    mention_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    post_id UUID NOT NULL REFERENCES forum_posts(post_id) ON DELETE CASCADE,
    comment_id UUID REFERENCES comments(comment_id) ON DELETE CASCADE,  -- NULL: in the post itself
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,   -- as it is in the text
    told_at TIMESTAMPTZ,          -- NULL until the text is published
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_content_mentions_once ON content_mentions(post_id, COALESCE(comment_id, post_id), user_id);
CREATE INDEX IF NOT EXISTS idx_content_mentions_comment ON content_mentions(comment_id) WHERE comment_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_content_mentions_user ON content_mentions(user_id);

-- The start of the event that the last reminder was about. When the event moves, people are reminded of the new one.
ALTER TABLE event_registrations ADD COLUMN IF NOT EXISTS day_reminder_for TIMESTAMPTZ;
ALTER TABLE event_registrations ADD COLUMN IF NOT EXISTS soon_reminder_for TIMESTAMPTZ;

-- Adds community_mention to whatever types the database allows, so types added by other migrations stay allowed
DO $$
DECLARE
    definition TEXT;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conname = 'check_notification_type' AND conrelid = 'notifications'::regclass;
    IF definition IS NOT NULL AND position('''community_mention''' IN definition) = 0 THEN
        ALTER TABLE notifications DROP CONSTRAINT check_notification_type;
        EXECUTE 'ALTER TABLE notifications ADD CONSTRAINT check_notification_type '
            || replace(definition, 'ARRAY[', 'ARRAY[''community_mention''::character varying, ');
    END IF;
END $$;
