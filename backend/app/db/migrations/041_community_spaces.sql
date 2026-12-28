-- Migration 041: Communities with a space of their own
-- Rules for migrations: README.md in this folder.
--
-- A community with a slug (its address, /community/ida) has its own page, members, admins, rules and look.
-- One without a slug is what the forums always were: open to everyone on VOCHE, without members.
ALTER TABLE communities ADD COLUMN IF NOT EXISTS slug VARCHAR(60);
ALTER TABLE communities ADD COLUMN IF NOT EXISTS short_name VARCHAR(20);
ALTER TABLE communities ADD COLUMN IF NOT EXISTS visibility VARCHAR(20) NOT NULL DEFAULT 'public';
ALTER TABLE communities ADD COLUMN IF NOT EXISTS joining VARCHAR(20) NOT NULL DEFAULT 'open';
ALTER TABLE communities ADD COLUMN IF NOT EXISTS rules TEXT;
ALTER TABLE communities ADD COLUMN IF NOT EXISTS colour VARCHAR(20) NOT NULL DEFAULT 'blue';
ALTER TABLE communities ADD COLUMN IF NOT EXISTS invite_token VARCHAR(64);
ALTER TABLE communities ADD COLUMN IF NOT EXISTS invite_expires_at TIMESTAMPTZ;

CREATE UNIQUE INDEX IF NOT EXISTS uq_communities_slug ON communities (slug);

-- public: anyone reads it. listed: anyone sees that it exists, members read it. hidden: only its members know it.
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_visibility;
ALTER TABLE communities ADD CONSTRAINT check_community_visibility CHECK (visibility IN ('public', 'listed', 'hidden'));
-- open: anyone joins. request: an admin of the community accepts. invite: only with its invitation link.
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_joining;
ALTER TABLE communities ADD CONSTRAINT check_community_joining CHECK (joining IN ('open', 'request', 'invite'));
-- A hidden community is invite only, and an open forum stays open to everyone
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_space;
ALTER TABLE communities ADD CONSTRAINT check_community_space CHECK (
    (visibility <> 'hidden' OR joining = 'invite') AND (slug IS NOT NULL OR visibility = 'public')
);

-- guest reads. member also writes. moderator also approves posts. admin also decides who enters and changes the
-- settings. owner also chooses the admins.
-- requested: waits for an admin. removed: was put out, and can only come back when an admin accepts (was_removed
-- remembers it while they ask).
CREATE TABLE IF NOT EXISTS community_members (
    community_id UUID NOT NULL REFERENCES communities(community_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL DEFAULT 'member',
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    request_note VARCHAR(500),
    was_removed BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (community_id, user_id),
    CONSTRAINT check_community_member_role CHECK (role IN ('guest', 'member', 'moderator', 'admin', 'owner')),
    CONSTRAINT check_community_member_status CHECK (status IN ('active', 'requested', 'removed'))
);
CREATE INDEX IF NOT EXISTS idx_community_members_user ON community_members (user_id);

-- The founding communities. Their own admins write the rest. Private by default: members read, and an admin lets
-- people in. The Clinical Trials Portal is for everyone.
INSERT INTO communities (slug, name, short_name, description, type, visibility, joining, colour)
VALUES
    ('ida', 'Infectious Disease Alliance', 'IDA', 'The home of the Infectious Disease Alliance and its member organisations.', 'general', 'listed', 'request', 'blue'),
    ('phcc', 'Primary Healthcare Coalition', 'PHCC', 'The home of the Primary Healthcare Coalition and its partners.', 'general', 'listed', 'request', 'teal'),
    ('ghfc', 'Global Health Finance Coalition', 'GHFC', 'The home of the Global Health Finance Coalition and its members.', 'general', 'listed', 'request', 'purple'),
    ('clinical-trials', 'Clinical Trials Portal', NULL, 'Questions and experiences about taking part in clinical trials.', 'general', 'public', 'open', 'coral'),
    ('global-left', 'Global Left', NULL, 'The home of Global Left.', 'general', 'listed', 'request', 'ink'),
    ('global-infectious-disease', 'Global Infectious Disease', NULL, 'The home of Global Infectious Disease.', 'general', 'listed', 'request', 'green')
ON CONFLICT DO NOTHING;

-- Adds community_update to whatever types the database allows, so types added by other migrations stay allowed
DO $$
DECLARE
    definition TEXT;
BEGIN
    SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint
    WHERE conname = 'check_notification_type' AND conrelid = 'notifications'::regclass;
    IF definition IS NOT NULL AND position('''community_update''' IN definition) = 0 THEN
        ALTER TABLE notifications DROP CONSTRAINT check_notification_type;
        EXECUTE 'ALTER TABLE notifications ADD CONSTRAINT check_notification_type '
            || replace(definition, 'ARRAY[', 'ARRAY[''community_update''::character varying, ');
    END IF;
END $$;
