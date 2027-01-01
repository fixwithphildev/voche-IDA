-- Migration 060: A topic can be a draft or hidden, like a guide. Topics that are there already stay public.
-- Rules for migrations: README.md in this folder.

ALTER TABLE topics ADD COLUMN IF NOT EXISTS is_published BOOLEAN NOT NULL DEFAULT TRUE;

-- The same as in migration 058, except that the search leaves out topics that aren't public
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
      AND t.is_published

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
