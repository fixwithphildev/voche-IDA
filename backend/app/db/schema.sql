-- ============================================================================
-- Voche Platform - Database Schema (MVP)
-- ============================================================================
--
-- Purpose: Create all database tables for the Voche clinical trials platform
-- Architecture: PostgreSQL 16+ with native async SQL (no ORM)
-- Standards: UUID primary keys, TIMESTAMP WITH TIME ZONE, JSONB for flexibility
--
-- Table Creation Order: Respects foreign key dependencies
-- 1. Core (users, organizations)
-- 2. User profiles and authentication
-- 3. Clinical trials
-- 4. Community and forums
-- 5. Collaboration (working groups)
-- 6. Events and resources
-- 7. Surveys and research
-- 8. System and engagement
--
-- See: docs/conception/dbStrucutre.md for full specification
-- The migrations in app/db/migrations/ run after this file (app/db/migrate.py)
-- ============================================================================

-- Enable required PostgreSQL extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";      -- UUID generation
CREATE EXTENSION IF NOT EXISTS "pg_trgm";        -- Full-text search support

-- Set timezone to UTC for all timestamps
SET timezone = 'UTC';

-- ============================================================================
-- 1. USER MANAGEMENT
-- ============================================================================

-- -----------------------------------------------------------------------------
-- users: Core identity and access control
-- -----------------------------------------------------------------------------
-- Purpose: Main user authentication and profile data
-- Types: patient, caregiver, healthcare_professional, researcher, student, civil_society,
--        policymaker, industry, other. Roles (platform_role): user, security, admin
-- Notes: Email is primary login credential, password_hash uses Argon2/Bcrypt
--        (NULL for Google sign-in users without a password)
-- -----------------------------------------------------------------------------

CREATE TABLE users (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Authentication
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255),

    -- User Identity
    user_type VARCHAR(50),                       -- one of 9 types, see check_user_type (NULL until chosen during onboarding)
    user_type_needs_review BOOLEAN NOT NULL DEFAULT FALSE, -- asked to choose their type again (former organisation members)
    platform_role VARCHAR(20) NOT NULL DEFAULT 'user', -- user, security, admin (the VOCHE Team)
    message_permission VARCHAR(20) NOT NULL DEFAULT 'same_community', -- who can start a chat: everyone, same_community, connections, nobody
    message_digest_sent_at TIMESTAMPTZ, -- when we last emailed them about unread messages
    audience VARCHAR(20) GENERATED ALWAYS AS (     -- worked out from user_type, see app/core/roles.py
        CASE user_type
            WHEN 'patient' THEN 'patient'
            WHEN 'caregiver' THEN 'patient'
            WHEN 'healthcare_professional' THEN 'health_worker'
            WHEN 'researcher' THEN 'researcher'
            WHEN 'student' THEN 'researcher'
            WHEN 'industry' THEN 'corporate'
            WHEN 'civil_society' THEN 'everyone'
            WHEN 'policymaker' THEN 'everyone'
            WHEN 'other' THEN 'everyone'
        END
    ) STORED,
    display_name VARCHAR(100) NOT NULL,
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    
    -- Localization
    country VARCHAR(100),
    language_preference VARCHAR(10) DEFAULT 'en',
    
    -- Account Status
    status VARCHAR(50) DEFAULT 'active',          -- active, onboarding, suspended, pending, deleted
    suspended_until TIMESTAMPTZ,                  -- NULL with status 'suspended' means banned
    suspended_reason TEXT,
    is_verified BOOLEAN DEFAULT FALSE,
    is_active BOOLEAN DEFAULT TRUE,
    profile_completed BOOLEAN DEFAULT FALSE,
    consent_given BOOLEAN DEFAULT FALSE,
    
    -- Profile
    avatar TEXT,
    
    -- Preferences and verification
    notification_preferences JSONB DEFAULT '{"emailAlerts": true, "pushNotifications": true, "frequency": "instant", "notificationTypes": {"trial_match": true, "trial_alert": true, "community_reply": true, "community_like": true, "event_reminder": true, "event_update": true, "org_request_update": true, "resource_update": true, "survey_available": true, "system_announcement": true}}'::jsonb,
    verification JSONB DEFAULT '{"status": "not_submitted"}'::jsonb,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_login TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    deletion_scheduled_at TIMESTAMPTZ,
    onboarding_completed_at TIMESTAMPTZ,

    -- Constraints
    CONSTRAINT check_user_type CHECK (user_type IN (
        'patient', 'caregiver', 'healthcare_professional', 'researcher', 'student',
        'civil_society', 'policymaker', 'industry', 'other'
    )),
    CONSTRAINT check_platform_role CHECK (platform_role IN ('user', 'security', 'admin')),
    CONSTRAINT check_message_permission CHECK (message_permission IN ('everyone', 'same_community', 'connections', 'nobody')),
    CONSTRAINT check_user_status CHECK (status IN ('active', 'onboarding', 'suspended', 'pending', 'deleted'))
);

COMMENT ON TABLE users IS 'Core user authentication and identity management';
COMMENT ON COLUMN users.user_type IS 'Who the user is: one of 9 self-declared types';
COMMENT ON COLUMN users.platform_role IS 'What the user may do: user, security or admin (never shown as superuser)';
COMMENT ON COLUMN users.consent_given IS 'GDPR/HIPAA consent acknowledgment flag';


-- -----------------------------------------------------------------------------
-- password_reset_tokens: Secure password recovery
-- -----------------------------------------------------------------------------
-- Purpose: Manage password reset tokens with expiration
-- Security: Tokens expire after 1 hour, marked as used to prevent reuse
-- Cleanup: Old tokens should be periodically removed via scheduled job
-- -----------------------------------------------------------------------------

CREATE TABLE password_reset_tokens (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- User Reference
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Token Details
    token VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    used BOOLEAN DEFAULT FALSE,
    used_at TIMESTAMPTZ
);

COMMENT ON TABLE password_reset_tokens IS 'Password reset tokens with expiration tracking';
COMMENT ON COLUMN password_reset_tokens.expires_at IS 'Token typically expires 1 hour after creation';


-- -----------------------------------------------------------------------------
-- user_oauth_accounts: Social sign-in accounts linked to a user
-- -----------------------------------------------------------------------------
-- Purpose: Link a Google account to a user (no provider tokens are stored)
-- -----------------------------------------------------------------------------

CREATE TABLE user_oauth_accounts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider VARCHAR(50) NOT NULL,
    provider_user_id VARCHAR(255) NOT NULL,
    provider_email VARCHAR(255),
    created_at TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT uq_oauth_provider_user UNIQUE (provider, provider_user_id),
    CONSTRAINT check_oauth_provider CHECK (provider IN ('google'))
);

COMMENT ON TABLE user_oauth_accounts IS 'Social sign-in accounts (Google) linked to users';


-- ============================================================================
-- 2. ORGANIZATIONS (required before user_profiles)
-- ============================================================================

-- -----------------------------------------------------------------------------
-- organizations: Institutional partners and verified organizations
-- -----------------------------------------------------------------------------
-- Purpose: Hospitals, research institutions, advocacy groups, pharma companies
-- Membership: Pending → Partner/Affiliated/Verified
-- -----------------------------------------------------------------------------

CREATE TABLE organizations (
    -- Primary Key
    org_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Organization Details
    org_name VARCHAR(255) UNIQUE NOT NULL,
    org_type VARCHAR(100) NOT NULL,              -- see check_org_type; corporate = industry
    description TEXT,
    country VARCHAR(100) NOT NULL,
    website VARCHAR(255),
    logo VARCHAR(255),
    
    -- Membership
    membership_status VARCHAR(50) DEFAULT 'pending', -- pending, partner, affiliated, verified
    verification_status VARCHAR(20) NOT NULL DEFAULT 'unverified', -- unverified, pending, verified, rejected (by Security)
    conflicts_of_interest TEXT,                  -- given by the organisation, shown on its sponsored content
    is_ida_member BOOLEAN NOT NULL DEFAULT FALSE,
    joined_date DATE DEFAULT NOW(),
    contact_email VARCHAR(255) NOT NULL,
    
    -- Statistics
    member_count INTEGER DEFAULT 0,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_org_type CHECK (org_type IN (
    'hospital', 'research_institution', 'member_research', 'corporate', 'patient_group',
    'coalition', 'ngo', 'other'
    )),
    CONSTRAINT check_org_verification_status CHECK (verification_status IN ('unverified', 'pending', 'verified', 'rejected')),
    CONSTRAINT check_membership_status CHECK (membership_status IN ('pending', 'partner', 'affiliated', 'verified'))
);

COMMENT ON TABLE organizations IS 'Institutional partners and verified organizations';
COMMENT ON COLUMN organizations.membership_status IS 'Organization verification status on platform';


-- -----------------------------------------------------------------------------
-- user_profiles: Extended user information and preferences
-- -----------------------------------------------------------------------------
-- Purpose: One-to-one with users table, stores additional profile data
-- Privacy: profile_visibility controls public display of information
-- Preferences: Notification settings, trial matching preferences
-- -----------------------------------------------------------------------------

CREATE TABLE user_profiles (
    -- Primary Key
    profile_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- User Reference (one-to-one)
    user_id UUID UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Role-Specific Fields
    condition VARCHAR(255),                       -- For patients
    specialization VARCHAR(255),                  -- For HCPs
    license_number VARCHAR(100),                  -- For HCPs
    organization_id UUID REFERENCES organizations(org_id),
    
    -- Profile Content
    bio TEXT,
    interests JSONB DEFAULT '[]',                 -- Array of disease areas/topics
    location VARCHAR(255),                        -- City/region for trial matching
    
    -- Privacy Settings
    profile_visibility VARCHAR(50) DEFAULT 'public', -- public, community_only, private
    show_saved_trials BOOLEAN DEFAULT FALSE,
    show_organization BOOLEAN NOT NULL DEFAULT TRUE, -- listed as a member of their organisations and working groups
    
    -- Notification Preferences
    notification_enabled BOOLEAN DEFAULT TRUE,
    email_alerts BOOLEAN DEFAULT TRUE,
    push_notifications BOOLEAN DEFAULT FALSE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_profile_visibility CHECK (profile_visibility IN ('public', 'community_only', 'private'))
);

COMMENT ON TABLE user_profiles IS 'Extended user information and preferences (one-to-one with users)';
COMMENT ON COLUMN user_profiles.interests IS 'JSONB array of disease areas/topics user is interested in';
COMMENT ON COLUMN user_profiles.location IS 'Used for geographic matching against trial sites';


-- ============================================================================
-- 3. CLINICAL TRIALS
-- ============================================================================

-- -----------------------------------------------------------------------------
-- clinical_trials: Central registry of clinical trial information
-- -----------------------------------------------------------------------------
-- Purpose: Store trial data from ClinicalTrials.gov and other sources
-- Search: Title and summary are indexed for full-text search
-- Metadata: JSONB field stores additional flexible trial data
-- -----------------------------------------------------------------------------

CREATE TABLE clinical_trials (
    -- Primary Key
    trial_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Trial Identifiers
    nct_id VARCHAR(50) UNIQUE,                    -- ClinicalTrials.gov NCT ID
    
    -- Trial Description  
    title VARCHAR(500) NOT NULL,
    summary TEXT,
    disease_area VARCHAR(255) NOT NULL,
    
    -- Trial Status
    phase VARCHAR(50) NOT NULL,                   -- Phase 1, Phase 2, Phase 3, Phase 4, Post-Market
    status VARCHAR(50) NOT NULL,                  -- Draft, Not yet recruiting, Recruiting, Active, Completed, Suspended, Terminated
    
    -- Organization
    sponsor VARCHAR(255) NOT NULL,
    countries JSONB DEFAULT '[]',                 -- Array of countries where trial runs
    
    -- Eligibility
    eligibility_criteria TEXT,                    -- Human-readable criteria text
    eligibility_rules JSONB NOT NULL DEFAULT '{}', -- min_age, max_age, gender, conditions, inclusion_list, exclusion_list

    -- Sync
    sync_source VARCHAR(50) NOT NULL DEFAULT 'manual', -- manual, clinicaltrials_gov
    last_synced_at TIMESTAMPTZ,
    managed_by_id UUID REFERENCES users(id) ON DELETE SET NULL, -- verified HCP who runs the trial (migration 007)
    
    -- Timeline
    start_date DATE,
    estimated_completion DATE,
    
    -- Enrollment
    enrollment INTEGER DEFAULT 0,
    max_enrollment INTEGER,
    
    -- Contact
    contact VARCHAR(255),
    
    -- Additional Data
    metadata JSONB DEFAULT '{}',                  -- Flexible additional trial data

    -- Tags and trust label (migration 009)
    place_codes TEXT[] NOT NULL DEFAULT '{}',     -- ISO 3166 codes, from countries
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    audience VARCHAR(20) NOT NULL DEFAULT 'patient',
    trust_label VARCHAR(40) NOT NULL DEFAULT 'automated_feed',

    -- Trial page layers (migration 010)
    registry_source VARCHAR(30) DEFAULT 'manual',
    plain_summary TEXT,
    visits_and_time TEXT,
    costs_and_compensation TEXT,
    external_contact_url TEXT,
    lay_results_summary TEXT,
    sponsor_completion_record JSONB,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    
    -- Timestamps
    last_updated TIMESTAMPTZ DEFAULT NOW(),       -- Last data sync/update
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_trial_phase CHECK (phase IN ('Phase 1', 'Phase 2', 'Phase 3', 'Phase 4', 'Post-Market')),
    CONSTRAINT check_trial_status CHECK (status IN ('Draft', 'Not yet recruiting', 'Recruiting', 'Active', 'Completed', 'Suspended', 'Terminated')),
    CONSTRAINT check_trial_registry_source CHECK (registry_source IN ('manual', 'esperity', 'clinicaltrials_gov', 'ctis', 'ictrp')),
    CONSTRAINT check_trial_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_trial_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone')),
    CONSTRAINT check_trial_trust_label CHECK (trust_label IN (
    'verified_health_worker', 'verified_organisation', 'lived_experience',
    'expert_reviewed', 'sponsored', 'automated_feed'
))
);

COMMENT ON TABLE clinical_trials IS 'Central registry of clinical trial information from various sources';
COMMENT ON COLUMN clinical_trials.nct_id IS 'ClinicalTrials.gov NCT identifier (e.g., NCT04123456)';
COMMENT ON COLUMN clinical_trials.metadata IS 'Flexible JSONB storage for additional trial-specific data';


-- -----------------------------------------------------------------------------
-- trial_sites: Physical locations where trials are conducted
-- -----------------------------------------------------------------------------
-- Purpose: Geographic locations for trials (one trial can have many sites)
-- Matching: Country and city indexed for location-based trial matching
-- -----------------------------------------------------------------------------

CREATE TABLE trial_sites (
    -- Primary Key
    site_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Trial Reference
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    
    -- Site Information
    site_name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    city VARCHAR(100) NOT NULL,
    address TEXT,
    
    -- Contact
    contact_email VARCHAR(255),
    contact_phone VARCHAR(50),
    
    -- Status
    is_recruiting BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE trial_sites IS 'Physical locations where clinical trials are conducted';
COMMENT ON COLUMN trial_sites.is_recruiting IS 'Whether this specific site is actively recruiting participants';


-- -----------------------------------------------------------------------------
-- trial_saves: User bookmarks for trials
-- -----------------------------------------------------------------------------
-- Purpose: Allow users to save/favorite trials for later review
-- Privacy: Visibility controlled by user_profiles.show_saved_trials
-- Notes: User can add personal notes about why they saved a trial
-- -----------------------------------------------------------------------------

CREATE TABLE trial_saves (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    
    -- User Data
    notes TEXT,
    
    -- Timestamps
    saved_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Prevent duplicate saves
    CONSTRAINT unique_user_trial_save UNIQUE(user_id, trial_id)
);

COMMENT ON TABLE trial_saves IS 'User bookmarks/favorites for clinical trials';
COMMENT ON COLUMN trial_saves.notes IS 'User''s personal notes about why they saved this trial';


-- -----------------------------------------------------------------------------
-- trial_alerts: User subscriptions for trial notifications
-- -----------------------------------------------------------------------------
-- Purpose: Subscribe to notifications about new trials matching criteria
-- Criteria: Can be trial-specific OR criteria-based (disease, location, phase)
-- Frequency: Instant, daily, or weekly notifications
-- -----------------------------------------------------------------------------

CREATE TABLE trial_alerts (
    -- Primary Key
    alert_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- User Reference
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Alert Criteria
    trial_id UUID REFERENCES clinical_trials(trial_id) ON DELETE CASCADE, -- Specific trial (or NULL for criteria-based)
    disease_area VARCHAR(255),
    location VARCHAR(255),
    phase VARCHAR(50),
    filter_criteria JSONB DEFAULT '{}',          -- Additional flexible filters
    
    -- Notification Settings
    alert_frequency VARCHAR(50) DEFAULT 'weekly', -- instant, daily, weekly
    last_notified TIMESTAMPTZ,
    is_active BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_alert_frequency CHECK (alert_frequency IN ('instant', 'daily', 'weekly'))
);

COMMENT ON TABLE trial_alerts IS 'User subscriptions for trial notifications based on criteria or specific trials';
COMMENT ON COLUMN trial_alerts.filter_criteria IS 'JSONB for flexible additional filtering (e.g., age range, gender)';

-- -----------------------------------------------------------------------------
-- trial_referrals / trial_sync_logs (Phase 2, migration 004_clinical_trials_phase2.sql)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS trial_referrals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    hcp_user_id UUID REFERENCES users(id) ON DELETE CASCADE, -- NULL = patient self-enrolled (migration 007)
    patient_user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    patient_email VARCHAR(255),                   -- for patients without a Voche account yet
    clinical_notes TEXT,
    status VARCHAR(30) NOT NULL DEFAULT 'sent',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT check_referral_status CHECK (status IN ('sent', 'viewed', 'consent_pending', 'enrolled', 'declined', 'ineligible')),
    CONSTRAINT check_referral_patient CHECK (patient_user_id IS NOT NULL OR patient_email IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS trial_sync_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    sync_started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sync_completed_at TIMESTAMPTZ,
    records_fetched INTEGER NOT NULL DEFAULT 0,
    records_inserted INTEGER NOT NULL DEFAULT 0,
    records_updated INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    error_details TEXT,
    CONSTRAINT check_sync_status CHECK (status IN ('running', 'success', 'failed'))
);

-- trial_consents (Phase 2, migration 006_oauth_and_account_states.sql)
CREATE TABLE IF NOT EXISTS trial_consents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    referral_id UUID NOT NULL UNIQUE REFERENCES trial_referrals(id) ON DELETE CASCADE,
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_version VARCHAR(20) NOT NULL,
    consent_text TEXT NOT NULL,                    -- exact text the patient agreed to
    signed_name VARCHAR(200) NOT NULL,
    signed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);




-- ============================================================================
-- 4. COMMUNITY & FORUMS
-- ============================================================================

-- -----------------------------------------------------------------------------
-- communities: Forum categories and discussion groups
-- -----------------------------------------------------------------------------
-- Purpose: Organize forums by disease area, topic, or audience type
-- Moderation: Supports open, pre-moderated, or restricted communities
-- Types: disease_specific, general, hcp_only
-- -----------------------------------------------------------------------------

CREATE TABLE communities (
    -- Primary Key
    community_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Community Identity
    name VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    type VARCHAR(50) NOT NULL,                    -- disease_specific, general, hcp_only
    icon VARCHAR(255),
    
    -- Moderation
    moderation_level VARCHAR(50) DEFAULT 'open',  -- open, pre_moderated, restricted
    
    -- Statistics
    member_count INTEGER DEFAULT 0,
    post_count INTEGER DEFAULT 0,
    
    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_community_type CHECK (type IN ('disease_specific', 'general', 'hcp_only')),
    CONSTRAINT check_moderation_level CHECK (moderation_level IN ('open', 'pre_moderated', 'restricted'))
);

COMMENT ON TABLE communities IS 'Forum categories and discussion groups organized by topic or disease area';
COMMENT ON COLUMN communities.moderation_level IS 'Level of content moderation required before posts appear';


-- -----------------------------------------------------------------------------
-- forum_posts: User-generated discussion threads
-- -----------------------------------------------------------------------------
-- Purpose: Main discussion threads within communities
-- Moderation: Posts can be pending, approved, flagged, or removed
-- Search: Title and content indexed for full-text search
-- Engagement: Tracks views, replies, upvotes/downvotes
-- -----------------------------------------------------------------------------

CREATE TABLE forum_posts (
    -- Primary Key
    post_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    user_id UUID REFERENCES users(id) ON DELETE SET NULL, -- Preserve content if user deleted
    community_id UUID NOT NULL REFERENCES communities(community_id) ON DELETE CASCADE,
    
    -- Post Content
    title VARCHAR(500) NOT NULL,
    content TEXT NOT NULL,
    post_type VARCHAR(50) DEFAULT 'discussion',   -- question, story, discussion, announcement
    tags JSONB DEFAULT '[]',
    
    -- Moderation
    moderation_status VARCHAR(50) DEFAULT 'approved', -- draft, pending (held), approved, flagged, hidden, removed
    moderation_score REAL DEFAULT 0,              -- Automatic filter score, 0 to 1
    flagged_reason VARCHAR(255),                  -- Why the filter or reports flagged it
    edited_at TIMESTAMPTZ,                        -- Last edit by the author

    -- Engagement Metrics
    views_count INTEGER DEFAULT 0,
    replies_count INTEGER DEFAULT 0,
    likes_count INTEGER DEFAULT 0,
    
    -- Post Flags
    is_pinned BOOLEAN DEFAULT FALSE,              -- Pinned to top of community
    is_locked BOOLEAN DEFAULT FALSE,              -- Prevents new replies
    is_deleted BOOLEAN DEFAULT FALSE,             -- Soft delete
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_post_type CHECK (post_type IN ('question', 'story', 'discussion', 'announcement')),
    CONSTRAINT check_post_moderation_status CHECK (moderation_status IN ('draft', 'pending', 'approved', 'flagged', 'hidden', 'removed'))
);

COMMENT ON TABLE forum_posts IS 'User-generated discussion threads in communities';
COMMENT ON COLUMN forum_posts.content IS 'Markdown-formatted post content';
COMMENT ON COLUMN forum_posts.is_deleted IS 'Soft delete preserves data for audit trail';


-- -----------------------------------------------------------------------------
-- comments: Replies to forum posts
-- -----------------------------------------------------------------------------
-- Purpose: Allow users to reply to posts and other comments (nested)
-- Threading: parent_comment_id enables nested comment threads
-- Moderation: Comments can be pending, approved, flagged, or removed
-- -----------------------------------------------------------------------------

CREATE TABLE comments (
    -- Primary Key
    comment_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    post_id UUID NOT NULL REFERENCES forum_posts(post_id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    parent_comment_id UUID REFERENCES comments(comment_id) ON DELETE CASCADE, -- For nested replies
    
    -- Content
    content TEXT NOT NULL,
    
    -- Engagement
    likes_count INTEGER DEFAULT 0,
    
    -- Moderation
    moderation_status VARCHAR(50) DEFAULT 'approved',
    moderation_score REAL DEFAULT 0,
    flagged_reason VARCHAR(255),
    edited_at TIMESTAMPTZ,
    is_deleted BOOLEAN DEFAULT FALSE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_comment_moderation_status CHECK (moderation_status IN ('draft', 'pending', 'approved', 'flagged', 'hidden', 'removed'))
);

COMMENT ON TABLE comments IS 'Replies to forum posts with support for nested threading';
COMMENT ON COLUMN comments.parent_comment_id IS 'NULL for top-level comments, references another comment for nested replies';


-- -----------------------------------------------------------------------------
-- content_reports: User-flagged content for moderation
-- -----------------------------------------------------------------------------
-- Purpose: Allow users to report inappropriate content
-- Targets: Any public block (post, comment, trial, request, profile...)
-- Workflow: pending → reviewed → resolved
-- Moderation: Tracks moderator actions and resolution
-- -----------------------------------------------------------------------------

CREATE TABLE content_reports (
    -- Primary Key
    report_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Reporter
    reporter_id UUID REFERENCES users(id) ON DELETE SET NULL,
    
    -- Target
    target_type VARCHAR(50) NOT NULL,             -- post, comment, user, trial... (see check_target_type)
    target_id UUID NOT NULL,
    target_content TEXT,                           -- Snapshot at report time

    -- Report Details
    reason VARCHAR(100) NOT NULL,                  -- misinformation, harassment, spam, medical_advice, side_effect, other, self_harm, inappropriate_content
    description TEXT,
    source VARCHAR(20) DEFAULT 'user',             -- user, auto_filter (no reporter)
    priority VARCHAR(20) DEFAULT 'normal',         -- normal, high, critical

    -- Status
    status VARCHAR(50) DEFAULT 'pending',          -- pending, under_review, actioned, dismissed (old: reviewed, resolved)

    -- Moderation
    moderator_id UUID REFERENCES users(id),
    resolution_notes TEXT,
    action_taken VARCHAR(100),                     -- approved, removed, warned, banned

    -- Escalation (migration 015): possible side effects go to pharmacovigilance, possible medical advice to legal
    escalation VARCHAR(20),                        -- pharmacovigilance, legal, or NULL
    escalation_sent_at TIMESTAMPTZ,                -- when the VOCHE Team passed it on
    escalation_sent_by UUID REFERENCES users(id) ON DELETE SET NULL,
    escalation_note TEXT,                          -- to whom, or a reference number
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ,
    
    -- Constraints
    CONSTRAINT check_target_type CHECK (target_type IN (
        'post', 'comment', 'resource', 'user', 'organisation', 'trial', 'treatment', 'guide',
        'output', 'story', 'experience_review', 'question', 'answer', 'event', 'course',
        'funding_call', 'request', 'message', 'group'
    )),
    CONSTRAINT check_report_reason CHECK (reason IN ('misinformation', 'harassment', 'spam', 'medical_advice', 'other', 'self_harm', 'inappropriate_content', 'side_effect')),
    CONSTRAINT check_report_status CHECK (status IN ('pending', 'reviewed', 'resolved', 'under_review', 'actioned', 'dismissed')),
    CONSTRAINT check_report_source CHECK (source IN ('user', 'auto_filter')),
    CONSTRAINT check_report_priority CHECK (priority IN ('normal', 'high', 'critical')),
    CONSTRAINT check_report_escalation CHECK (escalation IS NULL OR escalation IN ('pharmacovigilance', 'legal'))
);

COMMENT ON TABLE content_reports IS 'User reports of inappropriate content for moderator review';
COMMENT ON COLUMN content_reports.target_content IS 'Snapshot of reported content preserved for review';


-- -----------------------------------------------------------------------------
-- moderation_actions: Every moderator decision
-- -----------------------------------------------------------------------------
-- Purpose: Record what a moderator did, to whom and why (an author's history)
-- Actions: approve, hide or delete content; warn, suspend or ban the author; resolve a report
-- -----------------------------------------------------------------------------

CREATE TABLE moderation_actions (
    action_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    moderator_id UUID REFERENCES users(id) ON DELETE SET NULL,
    target_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    report_id UUID REFERENCES content_reports(report_id) ON DELETE SET NULL,
    target_type VARCHAR(20),                       -- same values as content_reports.target_type
    target_id UUID,
    action_type VARCHAR(30) NOT NULL,
    reason TEXT,
    duration_hours INTEGER,                        -- Suspensions only
    created_at TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT check_moderation_action_type CHECK (action_type IN (
        'approve_content', 'hide_content', 'delete_content',
        'warn_user', 'suspend_user', 'ban_user', 'resolve_report'
    ))
);

COMMENT ON TABLE moderation_actions IS 'Moderator decisions on reported content and their authors';


-- ============================================================================
-- 5. COLLABORATION (Working Groups)
-- ============================================================================

-- -----------------------------------------------------------------------------
-- working_groups: Collaborative research and advocacy groups
-- -----------------------------------------------------------------------------
-- Purpose: Allow users to form groups for collaboration
-- Privacy: public, private, or invitation_only
-- Types: research, advocacy, patient_support
-- -----------------------------------------------------------------------------

CREATE TABLE working_groups (
    -- Primary Key
    group_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Group Identity
    name VARCHAR(255) NOT NULL,
    description TEXT,
    type VARCHAR(50) NOT NULL,                    -- research, advocacy, patient_support
    
    -- Organization Reference
    organization_id UUID REFERENCES organizations(org_id),
    
    -- Privacy
    privacy_level VARCHAR(50) DEFAULT 'public',   -- public, private, invitation_only
    
    -- Statistics
    member_count INTEGER DEFAULT 0,
    
    -- Status
    is_active BOOLEAN DEFAULT TRUE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_group_type CHECK (type IN ('research', 'advocacy', 'patient_support')),
    CONSTRAINT check_privacy_level CHECK (privacy_level IN ('public', 'private', 'invitation_only'))
);

COMMENT ON TABLE working_groups IS 'Collaborative groups for research, advocacy, or patient support';
COMMENT ON COLUMN working_groups.privacy_level IS 'Controls who can see and join the working group';


-- -----------------------------------------------------------------------------
-- organization_members: User membership in organizations
-- -----------------------------------------------------------------------------
-- Purpose: Link users to organizations with roles
-- Roles: admin, moderator, member
-- Status: pending, approved, rejected
-- -----------------------------------------------------------------------------

CREATE TABLE organization_members (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Membership Details
    role VARCHAR(50) DEFAULT 'member',            -- admin, moderator, member
    status VARCHAR(50) DEFAULT 'pending',         -- pending, approved, rejected
    
    -- Timestamps
    joined_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Prevent duplicate memberships
    CONSTRAINT unique_org_user_membership UNIQUE(org_id, user_id),
    
    -- Constraints
    CONSTRAINT check_org_member_role CHECK (role IN ('admin', 'moderator', 'member')),
    CONSTRAINT check_org_member_status CHECK (status IN ('pending', 'approved', 'rejected'))
);

COMMENT ON TABLE organization_members IS 'User memberships in organizations with roles and approval status';


-- -----------------------------------------------------------------------------
-- working_group_members: User membership in working groups
-- -----------------------------------------------------------------------------
-- Purpose: Link users to working groups with roles
-- Roles: admin, moderator, member
-- Status: pending, approved, rejected (for private/invite-only groups)
-- -----------------------------------------------------------------------------

CREATE TABLE working_group_members (
    -- Primary Key
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    group_id UUID NOT NULL REFERENCES working_groups(group_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Membership Details
    role VARCHAR(50) DEFAULT 'member',
    status VARCHAR(50) DEFAULT 'approved',
    
    -- Timestamps
    joined_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Prevent duplicate memberships
    CONSTRAINT unique_group_user_membership UNIQUE(group_id, user_id),
    
    -- Constraints
    CONSTRAINT check_group_member_role CHECK (role IN ('admin', 'moderator', 'member')),
    CONSTRAINT check_group_member_status CHECK (status IN ('pending', 'approved', 'rejected'))
);

COMMENT ON TABLE working_group_members IS 'User memberships in working groups with roles';


-- ============================================================================
-- 6. EVENTS & RESOURCES
-- ============================================================================

-- -----------------------------------------------------------------------------
-- events: Educational events, webinars, and conferences
-- -----------------------------------------------------------------------------
-- Purpose: Manage platform events and registrations
-- Types: webinar, conference, training, roundtable
-- Location: Physical location or "Virtual" + virtual_link
-- -----------------------------------------------------------------------------

CREATE TABLE events (
    -- Primary Key
    event_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Event Details
    title VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    type VARCHAR(50) NOT NULL,                    -- webinar, conference, training, roundtable
    organizer VARCHAR(255) NOT NULL,
    
    -- Timing
    event_date DATE NOT NULL,
    event_time TIME NOT NULL,
    timezone VARCHAR(50) DEFAULT 'UTC',
    
    -- Location
    location VARCHAR(255),                        -- Physical location or "Virtual"
    virtual_link VARCHAR(500),
    
    -- Capacity
    participants INTEGER DEFAULT 0,
    max_participants INTEGER,
    registration_deadline TIMESTAMPTZ,
    
    -- Status
    status VARCHAR(50) DEFAULT 'upcoming',        -- upcoming, ongoing, completed, cancelled

    -- Approval: members suggest events, an admin approves them (admins' own events go live directly)
    approval_status VARCHAR(20) NOT NULL DEFAULT 'approved', -- pending, approved, rejected
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    rejection_reason TEXT,

    -- Additional Info
    tags JSONB DEFAULT '[]',
    banner_image VARCHAR(255),

    -- Tags (migration 009)
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    audience VARCHAR(20) NOT NULL DEFAULT 'everyone',

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    -- Constraints
    CONSTRAINT check_event_type CHECK (type IN ('webinar', 'conference', 'training', 'roundtable')),
    CONSTRAINT check_event_status CHECK (status IN ('upcoming', 'ongoing', 'completed', 'cancelled')),
    CONSTRAINT check_event_approval_status CHECK (approval_status IN ('pending', 'approved', 'rejected')),
    CONSTRAINT check_event_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_event_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone'))
);

COMMENT ON TABLE events IS 'Educational events, webinars, and conferences';
COMMENT ON COLUMN events.virtual_link IS 'Zoom, Teams, or other virtual meeting link';


-- -----------------------------------------------------------------------------
-- event_registrations: User registrations for events
-- -----------------------------------------------------------------------------
-- Purpose: Track who registered for which events
-- Status: registered, attended, no_show, cancelled
-- -----------------------------------------------------------------------------

CREATE TABLE event_registrations (
    -- Primary Key
    registration_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    event_id UUID NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Registration Details
    status VARCHAR(50) DEFAULT 'registered',      -- registered, attended, no_show, cancelled
    confirmation_sent BOOLEAN DEFAULT FALSE,
    
    -- Timestamps
    registered_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Prevent duplicate registrations
    CONSTRAINT unique_event_user_registration UNIQUE(event_id, user_id),
    
    -- Constraints
    CONSTRAINT check_registration_status CHECK (status IN ('registered', 'attended', 'no_show', 'cancelled'))
);

COMMENT ON TABLE event_registrations IS 'User registrations for events with attendance tracking';


-- -----------------------------------------------------------------------------
-- resources: Educational materials and toolkits
-- -----------------------------------------------------------------------------
-- Purpose: Library of educational content
-- Types: video, document, toolkit, course
-- Ratings: Users can rate resources (average stored here)
-- -----------------------------------------------------------------------------

CREATE TABLE resources (
    -- Primary Key
    resource_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Resource Details
    title VARCHAR(500) NOT NULL,
    type VARCHAR(50) NOT NULL,                    -- video, document, toolkit, course
    category VARCHAR(100) NOT NULL,
    description TEXT NOT NULL,
    url VARCHAR(500),
    
    -- Multi-language
    language VARCHAR(10) DEFAULT 'en',
    
    -- Metadata
    duration VARCHAR(50),                         -- For videos or page count for documents
    author VARCHAR(255),
    organization_id UUID REFERENCES organizations(org_id),
    tags JSONB DEFAULT '[]',
    published_date DATE,
    
    -- Engagement
    downloads INTEGER DEFAULT 0,
    rating DECIMAL(3,2) DEFAULT 0.00,            -- Average rating 0.00-5.00
    
    -- Flags
    featured BOOLEAN DEFAULT FALSE,
    requires_auth BOOLEAN DEFAULT FALSE,

    -- Approval: submissions wait for an admin (admins' own resources are published directly)
    approval_status VARCHAR(20) NOT NULL DEFAULT 'approved', -- draft, pending, approved, rejected, archived
    submitted_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TIMESTAMPTZ,
    rejection_reason TEXT,

    -- Uploaded file (private storage, served through the API once approved)
    file_key VARCHAR(500),
    file_name VARCHAR(255),
    file_type VARCHAR(100),
    file_size INTEGER,

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    -- Constraints
    CONSTRAINT check_resource_type CHECK (type IN ('video', 'document', 'toolkit', 'course')),
    CONSTRAINT check_resource_rating CHECK (rating >= 0 AND rating <= 5),
    CONSTRAINT check_resource_approval_status CHECK (approval_status IN ('draft', 'pending', 'approved', 'rejected', 'archived'))
);

COMMENT ON TABLE resources IS 'Educational materials, videos, documents, and toolkits';
COMMENT ON COLUMN resources.rating IS 'Calculated average rating from resource_ratings table';


-- ============================================================================
-- 7. VERIFICATION (health workers, organisations, company reps)
-- ============================================================================

-- -----------------------------------------------------------------------------
-- verifications: requests reviewed by Security (was doctor_verifications)
-- -----------------------------------------------------------------------------
-- health_worker: a licence. organisation: an organisation's registration, sent by
-- one of its admins. corporate_rep: a company employee and the company they represent.
-- Workflow: submitted -> pending -> approved or rejected; approved can be revoked
-- -----------------------------------------------------------------------------

CREATE TABLE verifications (
    verification_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    target_type VARCHAR(20) NOT NULL DEFAULT 'health_worker', -- health_worker, organisation, corporate_rep
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE, -- who sent it
    organisation_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,
    license_number VARCHAR(100) NOT NULL,       -- licence or registration number
    issuing_authority VARCHAR(255),
    role_title VARCHAR(150),                    -- company reps: their job
    conflicts_of_interest TEXT,                 -- organisations and company reps
    institution VARCHAR(255),                   -- health workers only
    country VARCHAR(100),
    specialization VARCHAR(100),
    status VARCHAR(50) DEFAULT 'pending', -- pending, approved, rejected, revoked
    reviewed_by UUID REFERENCES users(id),
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    rejection_reason TEXT,
    review_notes TEXT,                    -- Security's note, also when approving or revoking
    document_url TEXT,                    -- Uploaded document (private file)
    issuing_region VARCHAR(100),
    expiration_date DATE,

    CONSTRAINT check_verification_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked')),
    CONSTRAINT check_verification_target CHECK (
        target_type = 'health_worker'
        OR (target_type IN ('organisation', 'corporate_rep') AND organisation_id IS NOT NULL)
    )
);

COMMENT ON TABLE verifications IS 'Verification requests reviewed by Security: health workers, organisations, company reps';


-- ============================================================================
-- 8. CLINICAL OBSERVATIONS
-- ============================================================================

-- -----------------------------------------------------------------------------
-- clinical_observations: Trial feedback from verified doctors
-- -----------------------------------------------------------------------------
-- Purpose: Allow verified HCPs to submit clinical observations on trials
-- Access: Restricted to verified doctors only
-- Flags: Critical observations are auto-flagged for review
-- -----------------------------------------------------------------------------

CREATE TABLE clinical_observations (
    observation_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    doctor_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    feedback_data JSONB DEFAULT '{}', -- structured feedback fields
    severity_level VARCHAR(50) NOT NULL, -- low, medium, high, critical
    flagged BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    CONSTRAINT check_severity_level CHECK (severity_level IN ('low', 'medium', 'high', 'critical'))
);

COMMENT ON TABLE clinical_observations IS 'Clinical observations submitted by verified doctors for specific trials';


-- -----------------------------------------------------------------------------
-- resource_ratings: User ratings and reviews for resources
-- -----------------------------------------------------------------------------
-- Purpose: Allow users to rate and review resources
-- Ratings: 1-5 stars with optional text review
-- One rating per user per resource
-- -----------------------------------------------------------------------------

CREATE TABLE resource_ratings (
    -- Primary Key
    rating_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    resource_id UUID NOT NULL REFERENCES resources(resource_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Rating Details
    rating INTEGER NOT NULL,                      -- 1-5 stars
    review TEXT,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- One rating per user per resource
    CONSTRAINT unique_resource_user_rating UNIQUE(resource_id, user_id),
    
    -- Constraints
    CONSTRAINT check_rating_value CHECK (rating >= 1 AND rating <= 5)
);

COMMENT ON TABLE resource_ratings IS 'User ratings and reviews for educational resources';


-- -----------------------------------------------------------------------------
-- resource_progress: Track user progress for educational resources
-- -----------------------------------------------------------------------------
-- Purpose: Track learning progression (e.g. video watch time, course completion)
-- Updates: Frequently updated via PATCH requests
-- -----------------------------------------------------------------------------

CREATE TABLE resource_progress (
    -- References
    resource_id UUID NOT NULL REFERENCES resources(resource_id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Progress Data
    progress INTEGER NOT NULL DEFAULT 0,          -- 0 to 100
    last_position VARCHAR(50),                    -- For video timestamp or page marker
    
    -- Timestamps
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Composite Primary Key (1 progress per user/resource)
    PRIMARY KEY (resource_id, user_id),
    
    -- Constraints
    CONSTRAINT check_progress_value CHECK (progress >= 0 AND progress <= 100)
);

COMMENT ON TABLE resource_progress IS 'Track user progress for educational resources such as courses and videos';


-- ============================================================================
-- 7. SURVEYS & RESEARCH
-- ============================================================================

-- -----------------------------------------------------------------------------
-- surveys: Research surveys and feedback instruments
-- -----------------------------------------------------------------------------
-- Purpose: Platform for academic and patient research surveys
-- Status: draft, active, closed
-- Ethics: consent_text must be acknowledged before participation
-- -----------------------------------------------------------------------------

CREATE TABLE surveys (
    -- Primary Key
    survey_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Survey Details
    title VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    consent_text TEXT,
    
    -- Targeting
    target_audience JSONB DEFAULT '[]',           -- Array of user types (empty = everyone)
    estimated_time VARCHAR(50),
    
    -- Status
    status VARCHAR(50) DEFAULT 'draft',           -- draft, active, closed
    
    -- Incentive
    incentive TEXT,
    
    -- Timeline
    published_date DATE,
    closing_date DATE,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_survey_status CHECK (status IN ('draft', 'active', 'closed'))
);

COMMENT ON TABLE surveys IS 'Research surveys and feedback instruments with consent management';
COMMENT ON COLUMN surveys.consent_text IS 'Required consent statement users must acknowledge';


-- -----------------------------------------------------------------------------
-- survey_questions: Individual questions within surveys
-- -----------------------------------------------------------------------------
-- Purpose: Define questions for each survey
-- Types: multiple_choice, scale, open_text, yes_no
-- Order: order_position determines question sequence
-- -----------------------------------------------------------------------------

CREATE TABLE survey_questions (
    -- Primary Key
    question_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- Survey Reference
    survey_id UUID NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
    
    -- Question Details
    question_text TEXT NOT NULL,
    question_type VARCHAR(50) NOT NULL,           -- single_choice, multiple_choice, scale, open_text, yes_no, number, date
    order_position INTEGER NOT NULL,
    required BOOLEAN DEFAULT FALSE,
    
    -- Options (for multiple choice)
    options JSONB,                                 -- Array of available options

    -- Branching: which question comes next for a given answer
    branching_rules JSONB NOT NULL DEFAULT '[]',   -- [{"condition": "equals", "value": "yes", "next_question_id": "<uuid>"}]
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_question_type CHECK (question_type IN ('single_choice', 'multiple_choice', 'scale', 'open_text', 'yes_no', 'number', 'date'))
);

COMMENT ON TABLE survey_questions IS 'Individual questions within surveys with ordering';
COMMENT ON COLUMN survey_questions.options IS 'JSONB array of choices for multiple_choice questions';
-- -----------------------------------------------------------------------------
-- survey_completions: Tracks overall survey completion
-- -----------------------------------------------------------------------------
-- Purpose: Track when a user completes a survey
-- Benefits: Analytics, duplicate prevention, progress tracking
-- -----------------------------------------------------------------------------

CREATE TABLE survey_completions (
    completion_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    survey_id UUID NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    submitted_at TIMESTAMPTZ DEFAULT NOW(),
    is_anonymous BOOLEAN DEFAULT FALSE,
    
    -- Prevent duplicate completions for non-anonymous users
    CONSTRAINT unique_user_survey_completion UNIQUE(survey_id, user_id)
);

COMMENT ON TABLE survey_completions IS 'Tracks overall survey completion per user';

CREATE INDEX idx_survey_completions_user ON survey_completions(user_id);
CREATE INDEX idx_survey_completions_survey ON survey_completions(survey_id);


-- -----------------------------------------------------------------------------
-- survey_responses: User responses to surveys
-- -----------------------------------------------------------------------------
-- Purpose: Store individual answers to survey questions
-- Privacy: user_id can be NULL for anonymous responses
-- Flexibility: answer stored as JSONB to handle various question types
-- -----------------------------------------------------------------------------

CREATE TABLE survey_responses (
    -- Primary Key
    response_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- References
    survey_id UUID NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL, -- NULL for anonymous responses
    question_id UUID NOT NULL REFERENCES survey_questions(question_id) ON DELETE CASCADE,
    completion_id UUID NOT NULL REFERENCES survey_completions(completion_id) ON DELETE CASCADE,
    
    -- Response Data
    answer JSONB NOT NULL,                         -- Flexible format for different question types
    is_anonymous BOOLEAN DEFAULT FALSE,
    
    -- Timestamps
    submitted_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE survey_responses IS 'User responses to survey questions with anonymity support';
COMMENT ON COLUMN survey_responses.answer IS 'JSONB flexible format to handle various answer types';

-- -----------------------------------------------------------------------------
-- survey_assignments (Phase 2, migration 005_surveys_phase2.sql)
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS survey_assignments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    survey_id UUID NOT NULL REFERENCES surveys(survey_id) ON DELETE CASCADE,
    patient_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assigned_by_id UUID REFERENCES users(id) ON DELETE SET NULL,
    trial_id UUID REFERENCES clinical_trials(trial_id) ON DELETE SET NULL,
    due_date TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    draft_answers JSONB NOT NULL DEFAULT '{}',    -- {"<question_id>": <answer>} saved while in progress
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT check_assignment_status CHECK (status IN ('pending', 'in_progress', 'completed', 'expired')),
    CONSTRAINT unique_survey_assignment UNIQUE (survey_id, patient_user_id)
);


CREATE INDEX idx_survey_responses_completion ON survey_responses(completion_id);


-- ============================================================================
-- 8. SYSTEM & ENGAGEMENT
-- ============================================================================

-- -----------------------------------------------------------------------------
-- notifications: User notification inbox
-- -----------------------------------------------------------------------------
-- Purpose: In-app notifications for users
-- Types: trial, community, event, system
-- Lifecycle: Created → Delivered → Read
-- Cleanup: Optional expires_at for temporary notifications
-- -----------------------------------------------------------------------------

CREATE TABLE notifications (
    -- Primary Key
    notification_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- User Reference
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    
    -- Notification Content
    type VARCHAR(50) NOT NULL,                    -- trial, community, event, system
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    link VARCHAR(500),
    
    -- Status
    read BOOLEAN DEFAULT FALSE,
    expires_at TIMESTAMPTZ,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Constraints
    CONSTRAINT check_notification_type CHECK (type IN (
        'trial_match', 'trial_alert', 
        'community_reply', 'community_like', 
        'event_reminder', 'event_update', 'org_request_update', 
        'resource_update', 'survey_available', 'system_announcement',
        'verification_update', 'moderation_action', 'request_update', 'connection_update'
    ))
);

COMMENT ON TABLE notifications IS 'User notification inbox with read status tracking';
COMMENT ON COLUMN notifications.link IS 'Optional deep link to related content';


-- -----------------------------------------------------------------------------
-- user_activity_log: Audit trail and analytics tracking
-- -----------------------------------------------------------------------------
-- Purpose: Track user actions for analytics and security
-- Privacy: Consider GDPR retention policies for logs
-- Usage: Search, views, downloads, registrations, etc.
-- -----------------------------------------------------------------------------

CREATE TABLE user_activity_log (
    -- Primary Key
    activity_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    
    -- User Reference
    user_id UUID REFERENCES users(id) ON DELETE SET NULL, -- NULL for anonymous users
    
    -- Action Details
    action VARCHAR(100) NOT NULL,                  -- e.g., search_trial, view_resource, register_event
    entity_type VARCHAR(50),
    entity_id UUID,
    metadata JSONB DEFAULT '{}',                   -- Additional context (e.g., search query)
    
    -- Technical Details
    ip_address VARCHAR(50),
    user_agent TEXT,
    
    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW()
);

COMMENT ON TABLE user_activity_log IS 'Audit trail and analytics for user actions on the platform';
COMMENT ON COLUMN user_activity_log.metadata IS 'JSONB for flexible contextual data (e.g., search terms, filters)';
COMMENT ON COLUMN user_activity_log.ip_address IS 'Store with GDPR considerations and retention policy';


-- ============================================================================
-- 9. AUDIT LOGS (Phase 2)
-- ============================================================================

-- -----------------------------------------------------------------------------
-- audit_logs: Immutable record of all security-sensitive actions
-- -----------------------------------------------------------------------------
-- Purpose: Track admin actions, moderation decisions, verification reviews
-- Security: Append-only — no UPDATE or DELETE permitted
-- Usage: HCP verification, user suspension, content moderation, trial management
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS audit_logs (
    -- Primary Key
    log_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Actor
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,  -- NULL for system actions

    -- Action Details
    action VARCHAR(100) NOT NULL,                          -- e.g., user_suspended, hcp_verified
    target_type VARCHAR(50),                               -- user, trial, report, resource
    target_id UUID,                                        -- ID of entity acted upon

    -- Context
    metadata JSONB DEFAULT '{}',                           -- Additional context (old/new values, reason)
    ip_address VARCHAR(50),                                -- Actor's IP

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW()                   -- Immutable timestamp
);

COMMENT ON TABLE audit_logs IS 'Immutable audit trail for security-sensitive admin and system actions';
COMMENT ON COLUMN audit_logs.metadata IS 'JSONB for contextual data: old values, new values, decision reason';

-- Append-only (migration 015): entries can't be changed or deleted. The one change allowed is the
-- database's own when an account is deleted: user_id becomes NULL and the entry stays.
CREATE OR REPLACE FUNCTION protect_audit_logs() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE'
       AND OLD.user_id IS NOT NULL AND NEW.user_id IS NULL
       AND (NEW.log_id, NEW.action, NEW.target_type, NEW.target_id, NEW.metadata, NEW.ip_address, NEW.created_at)
           IS NOT DISTINCT FROM
           (OLD.log_id, OLD.action, OLD.target_type, OLD.target_id, OLD.metadata, OLD.ip_address, OLD.created_at)
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'Audit log entries can''t be changed or deleted'
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs;
CREATE TRIGGER audit_logs_append_only
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION protect_audit_logs();


-- ============================================================================
-- 10. PLATFORM FEEDBACK 
-- ============================================================================

-- -----------------------------------------------------------------------------
-- platform_feedback: User feedback with star ratings
-- -----------------------------------------------------------------------------
-- Purpose: Collect user feedback with category, message, and star rating
-- Ratings: 1-5 stars (required)
-- Categories: platform, trial, patient, feature, bug, other
-- -----------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS platform_feedback (
    -- Primary Key
    feedback_id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- User Reference
    user_id UUID REFERENCES users(id) ON DELETE CASCADE, -- Optional for anonymous feedback

    -- Feedback Content
    category VARCHAR(50) NOT NULL,                          -- platform, trial, patient, feature, bug, other
    message TEXT NOT NULL,
    rating INTEGER NOT NULL,                                -- 1-5 stars

    -- Technical Details
    ip_address VARCHAR(50),
    user_agent TEXT,

    -- Timestamps
    created_at TIMESTAMPTZ DEFAULT NOW(),

    -- Constraints
    CONSTRAINT check_feedback_category CHECK (category IN ('platform', 'trial', 'patient', 'feature', 'bug', 'other')),
    CONSTRAINT check_feedback_rating CHECK (rating >= 1 AND rating <= 5)
);

COMMENT ON TABLE platform_feedback IS 'User feedback with star ratings and categorization';
COMMENT ON COLUMN platform_feedback.rating IS 'Star rating from 1 (poor) to 5 (excellent)';


-- ============================================================================
-- 9. AI ASSISTANT (Phase 2, migration 003_ai_chatbot.sql)
-- ============================================================================

CREATE TABLE IF NOT EXISTS chat_conversations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255),
    context_type VARCHAR(50) NOT NULL DEFAULT 'general',
    context_reference_id UUID,                    -- trial or resource id, depending on context_type
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT check_chat_context_type CHECK (context_type IN ('general', 'trial_inquiry', 'symptom_guidance', 'resource_qa'))
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    conversation_id UUID NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE,
    sender_role VARCHAR(20) NOT NULL,
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]',        -- [{"type": "trial"|"resource", "id": "<uuid>", "title": "..."}]
    token_count INTEGER,
    safety_flagged BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT check_chat_sender_role CHECK (sender_role IN ('user', 'assistant', 'system'))
);

CREATE TABLE IF NOT EXISTS chat_feedback (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    message_id UUID NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating SMALLINT NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT check_chat_feedback_rating CHECK (rating IN (-1, 1)),
    CONSTRAINT unique_chat_feedback_per_user UNIQUE (message_id, user_id)
);


-- ============================================================================
-- REQUEST MARKETPLACE (migration 012)
-- ============================================================================

-- requests: what people ask for or offer (the 8 types are seeking or offering)
-- Lifecycle: draft -> pending_security_check (when needed) -> open -> responses_received
--            -> matched -> closed -> feedback_completed. Security can send it back
--            (changes_requested) or refuse it (rejected); the author can cancel it at any stage.
CREATE TABLE IF NOT EXISTS requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_type VARCHAR(30) NOT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    target_audience VARCHAR(20) NOT NULL,
    offer_summary TEXT,                               -- what responders get: a certificate, travel costs, a course...
    compensation_amount NUMERIC(12, 2),               -- recorded only: VOCHE never processes payments
    compensation_currency CHAR(3),
    compensation_details TEXT,
    participants_needed INTEGER NOT NULL DEFAULT 1,   -- it closes once this many people are matched
    is_sponsored BOOLEAN NOT NULL DEFAULT FALSE,      -- posted by industry or for a corporate organisation
    trust_label VARCHAR(40),                          -- set by the platform when it is submitted
    status VARCHAR(30) NOT NULL DEFAULT 'draft',
    posted_by_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    organisation_id UUID REFERENCES organizations(org_id) ON DELETE SET NULL,
    security_reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL,
    security_reviewed_at TIMESTAMPTZ,
    security_note TEXT,                               -- Security's written reason, fair pay included
    deadline_at TIMESTAMPTZ,                          -- closed automatically once it has passed
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    place_codes TEXT[] NOT NULL DEFAULT '{}',         -- ISO 3166 country or region codes: KE, EAST_AFRICA
    topic_ids UUID[] NOT NULL DEFAULT '{}',           -- topics(id) once the topics table exists
    submitted_at TIMESTAMPTZ,
    opened_at TIMESTAMPTZ,
    closed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_request_type CHECK (request_type IN (
        'participants', 'patient_input', 'partner', 'speaker', 'translator',
        'course', 'mentoring', 'funding'
    )),
    CONSTRAINT check_request_status CHECK (status IN (
        'draft', 'pending_security_check', 'changes_requested', 'rejected', 'open',
        'responses_received', 'matched', 'closed', 'feedback_completed', 'cancelled'
    )),
    CONSTRAINT check_request_audience CHECK (target_audience IN (
        'patient', 'health_worker', 'researcher', 'corporate', 'everyone'
    )),
    CONSTRAINT check_request_trust_label CHECK (trust_label IS NULL OR trust_label IN (
        'verified_health_worker', 'verified_organisation', 'lived_experience',
        'expert_reviewed', 'sponsored', 'automated_feed'
    )),
    CONSTRAINT check_request_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_request_participants CHECK (participants_needed BETWEEN 1 AND 10000),
    CONSTRAINT check_request_compensation CHECK (compensation_amount IS NULL OR compensation_amount >= 0),
    CONSTRAINT check_request_currency CHECK (compensation_currency IS NULL OR compensation_currency ~ '^[A-Z]{3}$')
);

COMMENT ON TABLE requests IS 'Request marketplace: what members and organisations ask for or offer';

-- request_responses: answers to a Request. Enablers (VOCHE Team staff) can point the author to one.
CREATE TABLE IF NOT EXISTS request_responses (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    responder_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    suggested_by_enabler_id UUID REFERENCES users(id) ON DELETE SET NULL,
    pitch_text TEXT NOT NULL,
    availability TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'submitted',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_request_response_status CHECK (status IN (
        'submitted', 'shortlisted', 'matched', 'declined', 'withdrawn'
    )),
    CONSTRAINT unique_request_response UNIQUE (request_id, responder_user_id)
);

-- request_response_files: attachments to a response, kept in private storage
CREATE TABLE IF NOT EXISTS request_response_files (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    response_id UUID NOT NULL REFERENCES request_responses(id) ON DELETE CASCADE,
    file_key VARCHAR(500) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(100) NOT NULL,
    file_size INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- request_feedback: once a Request is closed, each side of a match rates the other (1 to 5).
-- Only the two sides and the VOCHE Team can see it.
CREATE TABLE IF NOT EXISTS request_feedback (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
    from_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    to_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    rating SMALLINT NOT NULL,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_request_feedback_rating CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT unique_request_feedback UNIQUE (request_id, from_user_id, to_user_id)
);

-- marketplace_demand_logs: one row per change in a Request's life, with no personal data,
-- so VOCHE can measure demand (per type and tag, time in each stage, match rate).
CREATE TABLE IF NOT EXISTS marketplace_demand_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    request_id UUID REFERENCES requests(id) ON DELETE SET NULL,
    event_type VARCHAR(40) NOT NULL,
    from_status VARCHAR(30),
    to_status VARCHAR(30),
    request_type VARCHAR(30) NOT NULL,
    audience VARCHAR(20) NOT NULL,
    language VARCHAR(10),
    topic_ids UUID[] NOT NULL DEFAULT '{}',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    has_compensation BOOLEAN NOT NULL DEFAULT FALSE,
    is_sponsored BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================================
-- CONNECTIONS AND MESSAGING (migration 014)
-- ============================================================================

-- Who may contact whom is decided in services/messaging_rules.py: message_permission, blocks,
-- and the firewall between companies and patients or caregivers (only inside an approved Request).

CREATE TABLE IF NOT EXISTS user_connections (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    requester_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    addressee_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    responded_at TIMESTAMPTZ,
    CONSTRAINT check_connection_status CHECK (status IN ('pending', 'accepted', 'declined')),
    CONSTRAINT check_connection_not_self CHECK (requester_id <> addressee_id)
);

CREATE TABLE IF NOT EXISTS user_blocks (
    blocker_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (blocker_id, blocked_id),
    CONSTRAINT check_block_not_self CHECK (blocker_id <> blocked_id)
);

CREATE TABLE IF NOT EXISTS chat_channels (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    channel_type VARCHAR(20) NOT NULL,
    request_id UUID REFERENCES requests(id) ON DELETE SET NULL,
    direct_key VARCHAR(80),                 -- direct chats: the two people's ids, in order
    title VARCHAR(150),
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_message_at TIMESTAMPTZ,
    CONSTRAINT check_channel_type CHECK (channel_type IN ('direct', 'group_chat', 'community_chat')),
    CONSTRAINT check_direct_key CHECK ((channel_type = 'direct') = (direct_key IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS chat_members (
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL DEFAULT 'member',  -- owner: runs a group chat
    joined_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_read_at TIMESTAMPTZ,
    PRIMARY KEY (channel_id, user_id),
    CONSTRAINT check_chat_member_role CHECK (role IN ('owner', 'member'))
);

CREATE TABLE IF NOT EXISTS direct_messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    channel_id UUID NOT NULL REFERENCES chat_channels(id) ON DELETE CASCADE,
    sender_id UUID REFERENCES users(id) ON DELETE SET NULL,
    body TEXT NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ,
    CONSTRAINT check_message_body CHECK (is_deleted OR char_length(body) BETWEEN 1 AND 4000)
);


-- Topics and place codes (migration 009)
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


-- Guides, consent records and experience reviews (migration 010)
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


-- ============================================================================
-- SEARCH AND TRANSLATIONS (migration 011)
-- ============================================================================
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

-- ============================================================================
-- SCHEMA CREATION COMPLETE
-- ============================================================================

COMMENT ON SCHEMA public IS 'Voche Platform MVP Schema - See docs/conception/dbStrucutre.md for full specification';
