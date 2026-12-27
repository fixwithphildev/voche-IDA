-- Migration 034: The board room
-- Rules for migrations: README.md in this folder.
--
-- Papers, minutes and resolutions, only for the members of the board. The IT department says who they are, and
-- that alone doesn't let the IT department in.
ALTER TABLE staff_access ADD COLUMN IF NOT EXISTS board VARCHAR(10) NOT NULL DEFAULT 'no';  -- reads: a member. keeps: also adds and changes
ALTER TABLE staff_access DROP CONSTRAINT IF EXISTS check_staff_board;
ALTER TABLE staff_access ADD CONSTRAINT check_staff_board CHECK (board IN ('no', 'reads', 'keeps'));
ALTER TABLE staff_logins ADD COLUMN IF NOT EXISTS board_seen_at TIMESTAMPTZ;  -- what was added to the board room after this is new to them

CREATE TABLE IF NOT EXISTS staff_board_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    kind VARCHAR(20) NOT NULL,
    title VARCHAR(200) NOT NULL,
    dated DATE NOT NULL,                      -- of the meeting, or of the decision
    text VARCHAR(10000),
    link VARCHAR(500),                        -- the file stays where the board keeps it, such as Google Drive
    outcome VARCHAR(20),                      -- only a resolution
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_board_kind CHECK (kind IN ('paper', 'minutes', 'resolution')),
    CONSTRAINT check_staff_board_outcome CHECK ((kind = 'resolution') = (outcome IS NOT NULL) AND outcome IN ('proposed', 'adopted', 'rejected')),
    CONSTRAINT check_staff_board_written CHECK (text IS NOT NULL OR link IS NOT NULL)
);
