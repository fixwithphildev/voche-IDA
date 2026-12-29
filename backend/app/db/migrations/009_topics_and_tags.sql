-- Migration 009: topics and the 4 tags (milestone 1.1)
-- Rules for migrations: README.md in this folder.

-- 1. Topics ---------------------------------------------------------------------
-- topics: the condition or theme that other blocks hang from
CREATE TABLE IF NOT EXISTS topics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(150) NOT NULL,
    slug VARCHAR(120) UNIQUE NOT NULL,
    topic_type VARCHAR(20) NOT NULL,
    plain_summary TEXT NOT NULL,
    key_facts JSONB NOT NULL DEFAULT '[]',             -- short strings
    lead_group_id UUID,                                -- no foreign key: groups come in Milestone 1.4
    is_featured BOOLEAN NOT NULL DEFAULT FALSE,
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    audience VARCHAR(20) NOT NULL DEFAULT 'everyone',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_topic_type CHECK (topic_type IN ('condition', 'theme')),
    CONSTRAINT check_topic_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_topic_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone'))
);

-- block_topics: the topic tag of every block. A new block type widens the check in a new migration.
CREATE TABLE IF NOT EXISTS block_topics (
    block_type VARCHAR(30) NOT NULL,
    block_id UUID NOT NULL,
    topic_id UUID NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    PRIMARY KEY (block_type, block_id, topic_id),
    CONSTRAINT check_block_topic_type CHECK (block_type IN (
        'trial', 'guide', 'experience_review', 'topic', 'event', 'resource'
    ))
);

-- user_topic_interests: the topics a member follows
CREATE TABLE IF NOT EXISTS user_topic_interests (
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    topic_id UUID NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, topic_id)
);

CREATE INDEX IF NOT EXISTS idx_topics_type ON topics(topic_type);
CREATE INDEX IF NOT EXISTS idx_topics_featured ON topics(is_featured);
CREATE INDEX IF NOT EXISTS idx_block_topics_topic ON block_topics(topic_id, block_type);

-- 2. Tags on trials and events ---------------------------------------------------
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS place_codes TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS language VARCHAR(10) NOT NULL DEFAULT 'en';
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS audience VARCHAR(20) NOT NULL DEFAULT 'patient';
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS trust_label VARCHAR(40) NOT NULL DEFAULT 'automated_feed';
ALTER TABLE clinical_trials DROP CONSTRAINT IF EXISTS check_trial_language;
ALTER TABLE clinical_trials ADD CONSTRAINT check_trial_language CHECK (language IN ('en', 'fr', 'es', 'ar'));
ALTER TABLE clinical_trials DROP CONSTRAINT IF EXISTS check_trial_audience;
ALTER TABLE clinical_trials ADD CONSTRAINT check_trial_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone'));
ALTER TABLE clinical_trials DROP CONSTRAINT IF EXISTS check_trial_trust_label;
ALTER TABLE clinical_trials ADD CONSTRAINT check_trial_trust_label CHECK (trust_label IN (
    'verified_health_worker', 'verified_organisation', 'lived_experience',
    'expert_reviewed', 'sponsored', 'automated_feed'
));

ALTER TABLE events ADD COLUMN IF NOT EXISTS place_codes TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE events ADD COLUMN IF NOT EXISTS language VARCHAR(10) NOT NULL DEFAULT 'en';
ALTER TABLE events ADD COLUMN IF NOT EXISTS audience VARCHAR(20) NOT NULL DEFAULT 'everyone';
ALTER TABLE events DROP CONSTRAINT IF EXISTS check_event_language;
ALTER TABLE events ADD CONSTRAINT check_event_language CHECK (language IN ('en', 'fr', 'es', 'ar'));
ALTER TABLE events DROP CONSTRAINT IF EXISTS check_event_audience;
ALTER TABLE events ADD CONSTRAINT check_event_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone'));

-- 3. Place codes for the trials we already have ----------------------------------
-- The same country list as app/core/places.py. Names we don't know are left out.
CREATE OR REPLACE FUNCTION place_codes_from_countries(countries JSONB) RETURNS TEXT[]
LANGUAGE sql IMMUTABLE AS $$
    WITH known (name, code) AS (
        VALUES
            ('algeria', 'DZ'), ('angola', 'AO'), ('benin', 'BJ'), ('botswana', 'BW'), ('burkina faso', 'BF'),
            ('burundi', 'BI'), ('cabo verde', 'CV'), ('cape verde', 'CV'), ('cameroon', 'CM'),
            ('central african republic', 'CF'), ('chad', 'TD'), ('comoros', 'KM'), ('congo', 'CG'),
            ('republic of the congo', 'CG'), ('democratic republic of the congo', 'CD'), ('dr congo', 'CD'),
            ('congo, the democratic republic of the', 'CD'), ('côte d''ivoire', 'CI'), ('cote d''ivoire', 'CI'),
            ('ivory coast', 'CI'), ('djibouti', 'DJ'), ('egypt', 'EG'), ('equatorial guinea', 'GQ'),
            ('eritrea', 'ER'), ('eswatini', 'SZ'), ('swaziland', 'SZ'), ('ethiopia', 'ET'), ('gabon', 'GA'),
            ('gambia', 'GM'), ('the gambia', 'GM'), ('ghana', 'GH'), ('guinea', 'GN'), ('guinea-bissau', 'GW'),
            ('kenya', 'KE'), ('lesotho', 'LS'), ('liberia', 'LR'), ('libya', 'LY'), ('madagascar', 'MG'),
            ('malawi', 'MW'), ('mali', 'ML'), ('mauritania', 'MR'), ('mauritius', 'MU'), ('morocco', 'MA'),
            ('mozambique', 'MZ'), ('namibia', 'NA'), ('niger', 'NE'), ('nigeria', 'NG'), ('rwanda', 'RW'),
            ('sao tome and principe', 'ST'), ('são tomé and príncipe', 'ST'), ('senegal', 'SN'),
            ('seychelles', 'SC'), ('sierra leone', 'SL'), ('somalia', 'SO'), ('south africa', 'ZA'),
            ('south sudan', 'SS'), ('sudan', 'SD'), ('tanzania', 'TZ'), ('united republic of tanzania', 'TZ'),
            ('togo', 'TG'), ('tunisia', 'TN'), ('uganda', 'UG'), ('zambia', 'ZM'), ('zimbabwe', 'ZW'),
            ('united states', 'US'), ('united states of america', 'US'), ('usa', 'US'), ('united kingdom', 'GB'),
            ('uk', 'GB'), ('france', 'FR'), ('spain', 'ES'), ('canada', 'CA'), ('germany', 'DE'),
            ('india', 'IN'), ('brazil', 'BR'), ('china', 'CN'), ('australia', 'AU'), ('switzerland', 'CH'),
            ('belgium', 'BE'), ('netherlands', 'NL'), ('saudi arabia', 'SA'), ('united arab emirates', 'AE')
    ),
    given AS (
        SELECT lower(btrim(value)) AS value, position
        FROM jsonb_array_elements_text(
            CASE WHEN jsonb_typeof(countries) = 'array' THEN countries ELSE '[]'::jsonb END
        ) WITH ORDINALITY AS c(value, position)
    )
    SELECT COALESCE(array_agg(code ORDER BY position), '{}')
    FROM (
        SELECT known.code, MIN(given.position) AS position
        FROM given
        JOIN known ON given.value IN (known.name, lower(known.code))
        GROUP BY known.code
    ) AS found
$$;

-- New and synced trials get their place codes too. When countries change, codes that came from
-- the old countries follow them; codes that were set by hand are kept.
CREATE OR REPLACE FUNCTION fill_trial_place_codes() RETURNS trigger AS $$
BEGIN
    IF NEW.place_codes = '{}' THEN
        NEW.place_codes := place_codes_from_countries(NEW.countries);
    ELSIF TG_OP = 'UPDATE' THEN  -- OLD only exists on update
        IF NEW.place_codes = OLD.place_codes AND OLD.place_codes = place_codes_from_countries(OLD.countries) THEN
            NEW.place_codes := place_codes_from_countries(NEW.countries);
        END IF;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS clinical_trials_place_codes ON clinical_trials;
CREATE TRIGGER clinical_trials_place_codes
    BEFORE INSERT OR UPDATE OF countries ON clinical_trials
    FOR EACH ROW EXECUTE FUNCTION fill_trial_place_codes();

UPDATE clinical_trials SET place_codes = place_codes_from_countries(countries) WHERE place_codes = '{}';
