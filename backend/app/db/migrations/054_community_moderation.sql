-- Migration 054: Warnings and mutes in a community, a last day for guests, telling members about an announcement
-- Rules for migrations: README.md in this folder.

-- guest_until: the last day a guest can read (NULL: no end). muted_until: until then they read, but don't write
ALTER TABLE community_members ADD COLUMN IF NOT EXISTS guest_until DATE;
ALTER TABLE community_members ADD COLUMN IF NOT EXISTS muted_until TIMESTAMPTZ;

-- What the moderators of a community decide about a member. NULL: the VOCHE Team decided, for all of VOCHE
ALTER TABLE moderation_actions ADD COLUMN IF NOT EXISTS community_id UUID REFERENCES communities(community_id) ON DELETE SET NULL;
ALTER TABLE moderation_actions DROP CONSTRAINT IF EXISTS check_moderation_action_type;
ALTER TABLE moderation_actions ADD CONSTRAINT check_moderation_action_type CHECK (action_type IN (
    'approve_content', 'hide_content', 'delete_content',
    'warn_user', 'mute_user', 'suspend_user', 'ban_user', 'resolve_report'
));

-- When the members were told about an announcement. Nobody hears about the ones they could already read
ALTER TABLE forum_posts ADD COLUMN IF NOT EXISTS members_told_at TIMESTAMPTZ;
UPDATE forum_posts SET members_told_at = NOW()
WHERE post_type = 'announcement' AND members_told_at IS NULL AND moderation_status <> 'pending';
