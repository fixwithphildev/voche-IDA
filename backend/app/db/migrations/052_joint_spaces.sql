-- Migration 052: Joint spaces, which two or more communities run together
-- Rules for migrations: README.md in this folder.
--
-- It isn't inside one of them: they all have the same say. It is never hidden, or one could shut the others out
ALTER TABLE communities ADD COLUMN IF NOT EXISTS is_joint BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_joint;
ALTER TABLE communities ADD CONSTRAINT check_community_joint CHECK (
    NOT is_joint OR (slug IS NOT NULL AND parent_id IS NULL AND visibility <> 'hidden')
);

-- Only the names of the communities themselves are unique: the admins who name a joint space don't know the hidden ones
DROP INDEX IF EXISTS uq_communities_name;
CREATE UNIQUE INDEX uq_communities_name ON communities (name) WHERE parent_id IS NULL AND NOT is_joint;

-- Which communities run it. A no, or leaving, deletes the row
CREATE TABLE IF NOT EXISTS community_partners (
    space_id UUID NOT NULL REFERENCES communities(community_id) ON DELETE CASCADE,
    community_id UUID NOT NULL REFERENCES communities(community_id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'invited', -- invited: its admins still have to say yes. active: it runs the space
    since TIMESTAMPTZ NOT NULL DEFAULT NOW(),      -- the invitation, or the yes
    PRIMARY KEY (space_id, community_id),
    CONSTRAINT check_community_partner_status CHECK (status IN ('invited', 'active')),
    CONSTRAINT check_community_partner_other CHECK (space_id <> community_id)
);
CREATE INDEX IF NOT EXISTS idx_community_partners_community ON community_partners (community_id, status);
