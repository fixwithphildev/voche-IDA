-- Migration 010: the trial page layers, guides, consent records and experience reviews (milestone 1.2)
-- Rules for migrations: README.md in this folder.

-- 1. Trial layer fields ----------------------------------------------------------
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS registry_source VARCHAR(30) DEFAULT 'manual';
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS plain_summary TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS visits_and_time TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS costs_and_compensation TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS external_contact_url TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS lay_results_summary TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS sponsor_completion_record JSONB;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE clinical_trials DROP CONSTRAINT IF EXISTS check_trial_registry_source;
ALTER TABLE clinical_trials ADD CONSTRAINT check_trial_registry_source CHECK (registry_source IN ('manual', 'esperity', 'clinicaltrials_gov', 'ctis', 'ictrp'));

-- 2. Guides, consent records and reviews ------------------------------------------
-- guides: plain-language reading. Universal guides show on every trial.
CREATE TABLE IF NOT EXISTS guides (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(150) UNIQUE NOT NULL,
    body_markdown TEXT NOT NULL,
    reading_time_mins SMALLINT,
    is_universal_trial_guide BOOLEAN NOT NULL DEFAULT FALSE,
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    audience VARCHAR(20) NOT NULL DEFAULT 'patient',
    trust_label VARCHAR(40) NOT NULL DEFAULT 'expert_reviewed',
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    patient_coauthored BOOLEAN NOT NULL DEFAULT TRUE,
    last_reviewed_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'published',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_guide_status CHECK (status IN ('draft', 'published', 'archived')),
    CONSTRAINT check_guide_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_guide_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone')),
    CONSTRAINT check_guide_trust_label CHECK (trust_label IN (
        'verified_health_worker', 'verified_organisation', 'lived_experience',
        'expert_reviewed', 'sponsored', 'automated_feed'
    ))
);

-- guide_reviewers: the named health workers who reviewed a guide
CREATE TABLE IF NOT EXISTS guide_reviewers (
    guide_id UUID NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (guide_id, user_id)
);

-- trial_guides: guides pinned to one trial
CREATE TABLE IF NOT EXISTS trial_guides (
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    guide_id UUID NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    display_order SMALLINT NOT NULL DEFAULT 0,
    PRIMARY KEY (trial_id, guide_id)
);

-- user_consents: what a member agreed to, and which wording
CREATE TABLE IF NOT EXISTS user_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type VARCHAR(40) NOT NULL,
    version VARCHAR(20) NOT NULL,
    granted BOOLEAN NOT NULL,
    ip_hash VARCHAR(64),
    granted_at TIMESTAMPTZ DEFAULT NOW(),
    revoked_at TIMESTAMPTZ,
    CONSTRAINT check_consent_type CHECK (consent_type IN (
        'code_of_conduct', 'story_publish', 'experience_review', 'aggregated_insights', 'trial_contact'
    ))
);

-- experience_reviews: how a trial was run, from someone who took part
CREATE TABLE IF NOT EXISTS experience_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    author_id UUID REFERENCES users(id) ON DELETE SET NULL,
    consent_id UUID NOT NULL REFERENCES user_consents(id) ON DELETE RESTRICT,
    communication_rating SMALLINT,
    burden_rating SMALLINT,
    travel_rating SMALLINT,
    support_rating SMALLINT,
    overall_rating SMALLINT NOT NULL,
    review_text TEXT,
    participation_date DATE,
    is_anonymous_public BOOLEAN NOT NULL DEFAULT FALSE,
    moderation_status VARCHAR(20) NOT NULL DEFAULT 'published',
    side_effect_flagged BOOLEAN NOT NULL DEFAULT FALSE,
    enrolled_via_voche BOOLEAN NOT NULL DEFAULT FALSE,
    trust_label VARCHAR(40) NOT NULL DEFAULT 'lived_experience',
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    audience VARCHAR(20) NOT NULL DEFAULT 'patient',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (trial_id, author_id),
    CONSTRAINT check_communication_rating CHECK (communication_rating BETWEEN 1 AND 5),
    CONSTRAINT check_burden_rating CHECK (burden_rating BETWEEN 1 AND 5),
    CONSTRAINT check_travel_rating CHECK (travel_rating BETWEEN 1 AND 5),
    CONSTRAINT check_support_rating CHECK (support_rating BETWEEN 1 AND 5),
    CONSTRAINT check_overall_rating CHECK (overall_rating BETWEEN 1 AND 5),
    CONSTRAINT check_review_status CHECK (moderation_status IN ('published', 'hidden', 'removed')),
    CONSTRAINT check_review_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_review_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone')),
    CONSTRAINT check_review_trust_label CHECK (trust_label IN (
        'verified_health_worker', 'verified_organisation', 'lived_experience',
        'expert_reviewed', 'sponsored', 'automated_feed'
    ))
);

CREATE INDEX IF NOT EXISTS idx_guides_universal ON guides(is_universal_trial_guide);
CREATE INDEX IF NOT EXISTS idx_user_consents_user ON user_consents(user_id, consent_type);
CREATE INDEX IF NOT EXISTS idx_experience_reviews_trial ON experience_reviews(trial_id);
