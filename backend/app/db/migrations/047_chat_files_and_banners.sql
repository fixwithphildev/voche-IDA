-- Migration 047: Files in chats, and a banner for each community
-- Rules for migrations: README.md in this folder.
--
-- A message can have up to 3 files, with or without a text. They are in the private storage: only the people in the chat
-- can open them, and the VOCHE Team while a report about the message is open. When the message is deleted, or the account
-- of who sent it, the files go too; file_count then still says how many there were.
ALTER TABLE direct_messages ADD COLUMN IF NOT EXISTS file_count SMALLINT NOT NULL DEFAULT 0;
ALTER TABLE direct_messages DROP CONSTRAINT IF EXISTS check_message_body;
ALTER TABLE direct_messages ADD CONSTRAINT check_message_body
    CHECK (is_deleted OR (char_length(body) <= 4000 AND (char_length(body) > 0 OR file_count > 0)));

CREATE TABLE IF NOT EXISTS message_files (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    message_id UUID NOT NULL REFERENCES direct_messages(id) ON DELETE CASCADE,
    file_key VARCHAR(500) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(100) NOT NULL,
    file_size INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS idx_message_files_message ON message_files (message_id);

-- A wide picture at the top of its page. Public, like its logo (icon)
ALTER TABLE communities ADD COLUMN IF NOT EXISTS banner VARCHAR(255);
