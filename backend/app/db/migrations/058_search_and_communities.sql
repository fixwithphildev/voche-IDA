-- Migration 058: The search and the topics (009 to 011) together with the communities (041 to 052)
-- Rules for migrations: README.md in this folder.

-- An event can be in any language, or nobody said. For databases that had an earlier version of 009 and 011
ALTER TABLE events DROP CONSTRAINT IF EXISTS check_event_language;
ALTER TABLE events ALTER COLUMN language DROP NOT NULL;
ALTER TABLE events ALTER COLUMN language DROP DEFAULT;
ALTER TABLE global_search_index DROP CONSTRAINT IF EXISTS check_search_language;

-- What the index should hold: one block, or every block when both arguments are NULL.
-- The WHERE clauses say what the public may see, as BLOCKS in app/models/topic_model.py does.
CREATE OR REPLACE FUNCTION search_source(p_type TEXT, p_id UUID)
RETURNS TABLE (
    block_type VARCHAR, block_id UUID, title TEXT, plain_summary TEXT, trust_label VARCHAR,
    topic_ids UUID[], place_codes TEXT[], language VARCHAR, audience VARCHAR, url TEXT
)
LANGUAGE sql STABLE AS $$
    -- A topic is tagged with itself, so filtering by a topic finds it
    SELECT 'topic'::varchar, t.id, t.name::text, t.plain_summary, NULL::varchar,
           ARRAY(SELECT t.id UNION SELECT bt.topic_id FROM block_topics bt
                 WHERE bt.block_type = 'topic' AND bt.block_id = t.id),
           t.place_codes, t.language, t.audience, '/topics/' || t.slug
    FROM topics t
    WHERE (p_type IS NULL OR p_type = 'topic') AND (p_id IS NULL OR t.id = p_id)

    UNION ALL
    SELECT 'trial'::varchar, c.trial_id, c.title::text, COALESCE(c.plain_summary, c.summary), c.trust_label,
           ARRAY(SELECT bt.topic_id FROM block_topics bt
                 WHERE bt.block_type = 'trial' AND bt.block_id = c.trial_id ORDER BY bt.topic_id),
           c.place_codes, c.language, c.audience, '/trials/' || c.trial_id
    FROM clinical_trials c
    WHERE (p_type IS NULL OR p_type = 'trial') AND (p_id IS NULL OR c.trial_id = p_id)
      AND c.status <> 'Draft'

    UNION ALL
    -- The summary and the label follow GuideModel: the first plain line, and a label only
    -- while a verified health worker is named as reviewer
    SELECT 'guide'::varchar, g.id, g.title::text,
           left(substring(g.body_markdown from '(?n)^[^#>|*`[:space:]-].*$'), 200),
           CASE WHEN EXISTS (SELECT 1 FROM guide_reviewers gr JOIN users u ON u.id = gr.user_id
                             WHERE gr.guide_id = g.id AND u.is_verified
                               AND u.user_type = 'healthcare_professional')
                THEN g.trust_label END,
           ARRAY(SELECT bt.topic_id FROM block_topics bt
                 WHERE bt.block_type = 'guide' AND bt.block_id = g.id ORDER BY bt.topic_id),
           g.place_codes, g.language, g.audience, '/guides/' || g.slug
    FROM guides g
    WHERE (p_type IS NULL OR p_type = 'guide') AND (p_id IS NULL OR g.id = p_id)
      AND g.status = 'published'

    UNION ALL
    -- A review belongs to the topics of its trial
    SELECT 'experience_review'::varchar, r.id, 'Review of ' || c.title, left(r.review_text, 200), r.trust_label,
           ARRAY(SELECT bt.topic_id FROM block_topics bt
                 WHERE bt.block_type = 'trial' AND bt.block_id = r.trial_id ORDER BY bt.topic_id),
           r.place_codes, r.language, r.audience, '/trials/' || r.trial_id || '#reviews'
    FROM experience_reviews r JOIN clinical_trials c ON c.trial_id = r.trial_id
    WHERE (p_type IS NULL OR p_type = 'experience_review') AND (p_id IS NULL OR r.id = p_id)
      AND r.moderation_status = 'published' AND c.status <> 'Draft'

    UNION ALL
    -- A date passing fires no trigger: whoever reads the index must still leave out past events
    SELECT 'event'::varchar, e.event_id, e.title::text, e.description, NULL::varchar,
           ARRAY(SELECT bt.topic_id FROM block_topics bt
                 WHERE bt.block_type = 'event' AND bt.block_id = e.event_id ORDER BY bt.topic_id),
           e.place_codes, COALESCE(e.language, 'en'), e.audience, '/events/' || e.event_id
    FROM events e
    WHERE (p_type IS NULL OR p_type = 'event') AND (p_id IS NULL OR e.event_id = p_id)
      AND e.approval_status = 'approved' AND e.status IS DISTINCT FROM 'cancelled' AND e.event_date >= CURRENT_DATE
      -- What belongs to a community stays there, unless it was shared with all of VOCHE
      AND (e.community_id IS NULL OR EXISTS (
          SELECT 1 FROM community_shares s JOIN communities home ON home.community_id = s.shared_from AND home.is_active
          WHERE s.event_id = e.event_id AND s.status = 'accepted' AND s.shared_with IS NULL))
$$;

DROP TRIGGER IF EXISTS events_search ON events;
CREATE TRIGGER events_search
    AFTER INSERT OR DELETE OR UPDATE OF title, description, event_date, status, approval_status,
        place_codes, language, audience, community_id ON events
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('event', 'event_id');

-- An event of a community can be found while it is shared with all of VOCHE and its community is open
CREATE OR REPLACE FUNCTION refresh_shared_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM index_search_block('event', CASE WHEN TG_OP = 'DELETE' THEN OLD.event_id ELSE NEW.event_id END);
    RETURN NULL;
END $$;
CREATE OR REPLACE FUNCTION refresh_events_of_community() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM index_search_block('event', s.event_id) FROM community_shares s
    WHERE s.shared_from = NEW.community_id AND s.event_id IS NOT NULL AND s.shared_with IS NULL;
    RETURN NULL;
END $$;
DROP TRIGGER IF EXISTS community_shares_search ON community_shares;
CREATE TRIGGER community_shares_search AFTER INSERT OR UPDATE OF status OR DELETE ON community_shares
    FOR EACH ROW EXECUTE FUNCTION refresh_shared_event();
DROP TRIGGER IF EXISTS communities_search ON communities;
CREATE TRIGGER communities_search AFTER UPDATE OF is_active ON communities
    FOR EACH ROW WHEN (OLD.is_active IS DISTINCT FROM NEW.is_active)
    EXECUTE FUNCTION refresh_events_of_community();

-- Take out what a community did not share, and put in what it did
SELECT index_search_block('event', event_id) FROM events;
