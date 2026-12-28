-- Migration 042: Events and resources of one community
-- Rules for migrations: README.md in this folder.
--
-- An event or a resource with a community follows the rules of that community: who reads it, sees them.
-- Without one it is for all of VOCHE, as before. Deleting a community with events or resources is refused on purpose:
-- without their community they would become public.
ALTER TABLE events ADD COLUMN IF NOT EXISTS community_id UUID REFERENCES communities(community_id);
ALTER TABLE resources ADD COLUMN IF NOT EXISTS community_id UUID REFERENCES communities(community_id);

CREATE INDEX IF NOT EXISTS idx_events_community ON events (community_id) WHERE community_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_resources_community ON resources (community_id) WHERE community_id IS NOT NULL;
