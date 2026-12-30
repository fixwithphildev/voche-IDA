-- Migration 051: Asking for a community, and which sections one uses
-- Rules for migrations: README.md in this folder.
--
-- The sections its admins switched off: discussions, events, resources, members. Nothing in them is deleted
ALTER TABLE communities ADD COLUMN IF NOT EXISTS sections_off TEXT[] NOT NULL DEFAULT '{}';
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_sections;
ALTER TABLE communities ADD CONSTRAINT check_community_sections CHECK (
    sections_off <@ ARRAY['discussions', 'events', 'resources', 'members']
);

ALTER TABLE communities ADD COLUMN IF NOT EXISTS language VARCHAR(2) NOT NULL DEFAULT 'en';  -- ISO code, as es

-- What was agreed with the organisation. own: VOCHE's. member: a member of IDA, so it is free. fee: a yearly fee.
-- Only for the VOCHE Team to read: VOCHE takes no payments
ALTER TABLE communities ADD COLUMN IF NOT EXISTS hosting VARCHAR(20) NOT NULL DEFAULT 'own';
ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_hosting;
ALTER TABLE communities ADD CONSTRAINT check_community_hosting CHECK (hosting IN ('own', 'member', 'fee'));

-- Organisations that ask for a community of their own
CREATE TABLE IF NOT EXISTS community_applications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    organisation VARCHAR(200) NOT NULL,
    name VARCHAR(100) NOT NULL,                   -- of the community
    purpose VARCHAR(1000) NOT NULL,
    run_by VARCHAR(500) NOT NULL,                 -- who will look after it, in their own words
    link VARCHAR(300),                            -- the website of the organisation
    language VARCHAR(2) NOT NULL DEFAULT 'en',
    membership VARCHAR(20) NOT NULL,              -- member of IDA: yes, no, unsure
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), -- the last change
    decided_by UUID REFERENCES users(id) ON DELETE SET NULL,
    decided_at TIMESTAMPTZ,
    reason TEXT,                                  -- why not: they read it
    community_id UUID REFERENCES communities(community_id) ON DELETE SET NULL, -- what a yes made
    CONSTRAINT check_community_application_membership CHECK (membership IN ('yes', 'no', 'unsure')),
    CONSTRAINT check_community_application_status CHECK (status IN ('pending', 'approved', 'refused'))
);
CREATE INDEX IF NOT EXISTS idx_community_applications_user ON community_applications (user_id, submitted_at DESC);
-- One at a time
CREATE UNIQUE INDEX IF NOT EXISTS uq_community_applications_pending ON community_applications (user_id) WHERE status = 'pending';
