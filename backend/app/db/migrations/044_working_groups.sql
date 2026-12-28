-- Migration 044: Working groups inside a community or a committee
-- Rules for migrations: README.md in this folder.
--
-- A working group is a small space to get one thing done: a community with a parent, as a committee is, with a goal
-- (its description), a target date and an end. Its parent is a community or a committee, never another group.
-- finished_at: the work is done, so it can only be read. outcome: what came out of it.
ALTER TABLE communities ADD COLUMN IF NOT EXISTS is_group BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE communities ADD COLUMN IF NOT EXISTS due_on DATE;
ALTER TABLE communities ADD COLUMN IF NOT EXISTS finished_at TIMESTAMPTZ;
ALTER TABLE communities ADD COLUMN IF NOT EXISTS outcome VARCHAR(1000);
-- A committee takes its working groups with it when it is closed. The same moment in closed_at says which ones
-- open again with it.
ALTER TABLE communities ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ;

ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_group;
ALTER TABLE communities ADD CONSTRAINT check_community_group CHECK (
    CASE WHEN is_group THEN parent_id IS NOT NULL ELSE due_on IS NULL AND finished_at IS NULL AND outcome IS NULL END
);

-- The chat of a working group: one channel. Its chat_members follow community_members (services/community_chat.py).
ALTER TABLE chat_channels ADD COLUMN IF NOT EXISTS community_id UUID REFERENCES communities(community_id);
ALTER TABLE chat_channels DROP CONSTRAINT IF EXISTS check_community_chat;
ALTER TABLE chat_channels ADD CONSTRAINT check_community_chat CHECK ((channel_type = 'community_chat') = (community_id IS NOT NULL));
CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_channels_community ON chat_channels (community_id) WHERE community_id IS NOT NULL;
