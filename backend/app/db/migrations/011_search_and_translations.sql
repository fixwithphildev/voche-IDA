-- Migration 011: the global search index and the translation cache (milestone 1.3)
-- Rules for migrations: README.md in this folder.

-- unaccent and pg_trgm are optional: a hosted database may not allow them, or the role may lack CREATE.
-- Without unaccent, search does not ignore accents; without pg_trgm, there is no trigram index on titles.
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS unaccent;
EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'Search will not ignore accents, the unaccent extension could not be created: %', SQLERRM;
END $$;
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'No trigram index for search, the pg_trgm extension could not be created: %', SQLERRM;
END $$;

-- unaccent() where the extension exists, otherwise the text as it is. Use it for search queries too.
CREATE OR REPLACE FUNCTION search_unaccent(value TEXT) RETURNS TEXT
LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF to_regprocedure('unaccent(text)') IS NOT NULL THEN
        RETURN unaccent(value);
    END IF;
    RETURN value;
END $$;

-- global_search_index: one row for each block the public may see. Triggers keep it current.
CREATE TABLE IF NOT EXISTS global_search_index (
    block_type VARCHAR(30) NOT NULL,
    block_id UUID NOT NULL,
    title TEXT NOT NULL,
    plain_summary TEXT,
    trust_label VARCHAR(40),
    topic_ids UUID[] NOT NULL DEFAULT '{}',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    audience VARCHAR(20) NOT NULL DEFAULT 'everyone',
    url TEXT NOT NULL,
    search_vector TSVECTOR NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (block_type, block_id),
    CONSTRAINT check_search_block_type CHECK (block_type IN ('topic', 'trial', 'guide', 'experience_review', 'event')),
    CONSTRAINT check_search_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_search_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone'))
);

-- translations_cache: machine translations, kept until the source text changes (source_hash)
CREATE TABLE IF NOT EXISTS translations_cache (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    source_table VARCHAR(40) NOT NULL,
    source_id UUID NOT NULL,
    field_name VARCHAR(40) NOT NULL,
    target_lang VARCHAR(10) NOT NULL,
    translated_text TEXT NOT NULL,
    source_hash CHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_table, source_id, field_name, target_lang),
    CONSTRAINT check_translation_language CHECK (target_lang IN ('en', 'fr', 'es', 'ar'))
);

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
           e.place_codes, e.language, e.audience, '/events/' || e.event_id
    FROM events e
    WHERE (p_type IS NULL OR p_type = 'event') AND (p_id IS NULL OR e.event_id = p_id)
      AND e.approval_status = 'approved' AND e.status IS DISTINCT FROM 'cancelled' AND e.event_date >= CURRENT_DATE
$$;

-- Write one block's entry, or remove it if the public may no longer see the block
CREATE OR REPLACE FUNCTION index_search_block(p_type TEXT, p_id UUID) RETURNS void
LANGUAGE plpgsql SET plan_cache_mode = force_custom_plan AS $$
BEGIN
    -- Wait for anyone who is changing whether this block is visible, so that a change made at the
    -- same time (a new topic link, say) can't put back a block that was just withdrawn
    IF p_type = 'trial' THEN
        PERFORM 1 FROM clinical_trials WHERE trial_id = p_id FOR NO KEY UPDATE;
    ELSIF p_type = 'experience_review' THEN
        PERFORM 1 FROM clinical_trials
        WHERE trial_id = (SELECT trial_id FROM experience_reviews WHERE id = p_id) FOR NO KEY UPDATE;
    ELSIF p_type = 'guide' THEN
        PERFORM 1 FROM guides WHERE id = p_id FOR NO KEY UPDATE;
    ELSIF p_type = 'event' THEN
        PERFORM 1 FROM events WHERE event_id = p_id FOR NO KEY UPDATE;
    END IF;

    INSERT INTO global_search_index AS i (
        block_type, block_id, title, plain_summary, trust_label, topic_ids, place_codes, language,
        audience, url, search_vector, updated_at
    )
    SELECT s.*,
           setweight(to_tsvector('simple', search_unaccent(s.title)), 'A')
           || setweight(to_tsvector('simple', search_unaccent(coalesce(s.plain_summary, ''))), 'B'),
           NOW()
    FROM search_source(p_type, p_id) s
    ON CONFLICT (block_type, block_id) DO UPDATE SET
        title = EXCLUDED.title, plain_summary = EXCLUDED.plain_summary, trust_label = EXCLUDED.trust_label,
        topic_ids = EXCLUDED.topic_ids, place_codes = EXCLUDED.place_codes, language = EXCLUDED.language,
        audience = EXCLUDED.audience, url = EXCLUDED.url, search_vector = EXCLUDED.search_vector,
        updated_at = EXCLUDED.updated_at;

    IF NOT FOUND THEN
        DELETE FROM global_search_index WHERE block_type = p_type AND block_id = p_id;
    END IF;
END $$;

-- The arguments are the block type and the column holding its id; block_topics rows name both themselves
CREATE OR REPLACE FUNCTION refresh_search_entry() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    changed JSONB := to_jsonb(CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END);
    kind TEXT := COALESCE(TG_ARGV[0], changed ->> 'block_type');
    id_value UUID := (changed ->> COALESCE(TG_ARGV[1], 'block_id'))::uuid;
    reviews_too BOOLEAN := TG_TABLE_NAME = 'block_topics' AND kind = 'trial';
BEGIN
    PERFORM index_search_block(kind, id_value);

    -- A trial's reviews take its name, topics and visibility from it
    IF TG_TABLE_NAME = 'clinical_trials' AND TG_OP = 'UPDATE' THEN
        reviews_too := (to_jsonb(OLD) ->> 'status', to_jsonb(OLD) ->> 'title')
            IS DISTINCT FROM (changed ->> 'status', changed ->> 'title');
    END IF;
    IF reviews_too THEN
        PERFORM index_search_block('experience_review', r.id) FROM experience_reviews r WHERE r.trial_id = id_value;
    END IF;
    RETURN NULL;
END $$;

-- A guide's label depends on its reviewers still being verified health workers
CREATE OR REPLACE FUNCTION refresh_reviewed_guides() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM index_search_block('guide', gr.guide_id) FROM guide_reviewers gr WHERE gr.user_id = NEW.id;
    RETURN NULL;
END $$;

DROP TRIGGER IF EXISTS topics_search ON topics;
CREATE TRIGGER topics_search AFTER INSERT OR UPDATE OR DELETE ON topics
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('topic', 'id');
DROP TRIGGER IF EXISTS clinical_trials_search ON clinical_trials;
CREATE TRIGGER clinical_trials_search
    -- countries is listed because it rewrites place_codes (fill_trial_place_codes)
    AFTER INSERT OR DELETE OR UPDATE OF title, summary, plain_summary, status, trust_label,
        countries, place_codes, language, audience ON clinical_trials
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('trial', 'trial_id');
DROP TRIGGER IF EXISTS guides_search ON guides;
CREATE TRIGGER guides_search AFTER INSERT OR UPDATE OR DELETE ON guides
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('guide', 'id');
DROP TRIGGER IF EXISTS experience_reviews_search ON experience_reviews;
CREATE TRIGGER experience_reviews_search AFTER INSERT OR UPDATE OR DELETE ON experience_reviews
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('experience_review', 'id');
DROP TRIGGER IF EXISTS events_search ON events;
CREATE TRIGGER events_search
    AFTER INSERT OR DELETE OR UPDATE OF title, description, event_date, status, approval_status,
        place_codes, language, audience ON events
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('event', 'event_id');
DROP TRIGGER IF EXISTS block_topics_search ON block_topics;
CREATE TRIGGER block_topics_search AFTER INSERT OR DELETE ON block_topics
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry();
DROP TRIGGER IF EXISTS guide_reviewers_search ON guide_reviewers;
CREATE TRIGGER guide_reviewers_search AFTER INSERT OR DELETE ON guide_reviewers
    FOR EACH ROW EXECUTE FUNCTION refresh_search_entry('guide', 'guide_id');
DROP TRIGGER IF EXISTS users_search ON users;
CREATE TRIGGER users_search AFTER UPDATE OF is_verified, user_type ON users
    FOR EACH ROW WHEN ((OLD.is_verified, OLD.user_type) IS DISTINCT FROM (NEW.is_verified, NEW.user_type))
    EXECUTE FUNCTION refresh_reviewed_guides();

CREATE INDEX IF NOT EXISTS idx_search_vector ON global_search_index USING GIN (search_vector);
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
        CREATE INDEX IF NOT EXISTS idx_search_title_trgm ON global_search_index USING GIN (title gin_trgm_ops);
    END IF;
END $$;

-- Index what is already there
SELECT index_search_block(block_type, block_id) FROM search_source(NULL, NULL);
