-- Migration 045: Sharing a post, an event or a resource of a community with others
-- Rules for migrations: README.md in this folder.
--
-- What is in a community stays there unless someone shares it on purpose: with another community, committee or working
-- group, or with all of VOCHE (shared_with IS NULL). It still belongs to the community it comes from (shared_from).
-- The other side says yes first: the moderators there, or the VOCHE Team when it is for all of VOCHE.
CREATE TABLE IF NOT EXISTS community_shares (
    share_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    post_id UUID REFERENCES forum_posts(post_id) ON DELETE CASCADE,
    event_id UUID REFERENCES events(event_id) ON DELETE CASCADE,
    resource_id UUID REFERENCES resources(resource_id) ON DELETE CASCADE,
    shared_from UUID NOT NULL REFERENCES communities(community_id) ON DELETE CASCADE,
    shared_with UUID REFERENCES communities(community_id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    shared_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    decided_at TIMESTAMPTZ,
    CONSTRAINT check_community_share_item CHECK (num_nonnulls(post_id, event_id, resource_id) = 1),
    CONSTRAINT check_community_share_status CHECK (status IN ('pending', 'accepted', 'declined')),
    CONSTRAINT check_community_share_elsewhere CHECK (shared_with IS DISTINCT FROM shared_from)
);

-- Once with each community, and once with all of VOCHE
CREATE UNIQUE INDEX IF NOT EXISTS uq_community_shares_post ON community_shares
    (post_id, COALESCE(shared_with, '00000000-0000-0000-0000-000000000000')) WHERE post_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_community_shares_event ON community_shares
    (event_id, COALESCE(shared_with, '00000000-0000-0000-0000-000000000000')) WHERE event_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_community_shares_resource ON community_shares
    (resource_id, COALESCE(shared_with, '00000000-0000-0000-0000-000000000000')) WHERE resource_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_community_shares_with ON community_shares (shared_with, status);
CREATE INDEX IF NOT EXISTS idx_community_shares_from ON community_shares (shared_from);

-- Its admins can always share. This lets the members and moderators do it too
ALTER TABLE communities ADD COLUMN IF NOT EXISTS members_can_share BOOLEAN NOT NULL DEFAULT FALSE;
