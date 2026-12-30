-- Migration 055: The chat of a whole community, group chats that members start, turning the notifications of a chat off
-- Rules for migrations: README.md in this folder.

-- Working groups have a chat already. Everywhere else an admin switches it on, because nobody approves a chat message
-- before the others read it
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = current_schema() AND table_name = 'communities' AND column_name = 'has_chat'
    ) THEN
        ALTER TABLE communities ADD COLUMN has_chat BOOLEAN NOT NULL DEFAULT FALSE;
        UPDATE communities SET has_chat = TRUE WHERE is_group;
    END IF;
END $$;

-- member_group: started by a member, with their connections. A group_chat belongs to a Request
ALTER TABLE chat_channels DROP CONSTRAINT IF EXISTS check_channel_type;
ALTER TABLE chat_channels ADD CONSTRAINT check_channel_type CHECK (channel_type IN ('direct', 'group_chat', 'community_chat', 'member_group'));

-- No pop-ups, no number in the menu and no email about this chat
ALTER TABLE chat_members ADD COLUMN IF NOT EXISTS is_quiet BOOLEAN NOT NULL DEFAULT FALSE;
