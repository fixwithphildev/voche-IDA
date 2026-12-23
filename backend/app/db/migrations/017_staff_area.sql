-- Migration 017: Staff area
-- Rules for migrations: README.md in this folder.
--
-- The main bodies that run VOCHE together. Each one is an organisation with is_lead_body set.
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS short_name VARCHAR(20);
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS is_lead_body BOOLEAN NOT NULL DEFAULT FALSE;

-- Their editors complete the details in the staff area.
INSERT INTO organizations (org_name, short_name, org_type, country, contact_email, membership_status, is_lead_body)
VALUES
    ('Infectious Disease Alliance', 'IDA', 'ngo', 'Switzerland', 'info@id-alliance.org', 'affiliated', TRUE),
    ('Global Health Finance Coalition', 'GHFC', 'coalition', 'International', 'info@id-alliance.org', 'affiliated', TRUE),
    ('Primary Healthcare Coalition', 'PHCC', 'coalition', 'International', 'info@id-alliance.org', 'affiliated', TRUE),
    ('Global Left', NULL, 'other', 'International', 'info@id-alliance.org', 'affiliated', TRUE),
    ('Global Infectious Disease', NULL, 'other', 'International', 'info@id-alliance.org', 'affiliated', TRUE)
ON CONFLICT (org_name) DO UPDATE SET short_name = EXCLUDED.short_name, is_lead_body = TRUE;

-- Who may open the staff area, by the exact email address they sign in to Google with.
-- superadmin (the IT department) and hr work across all bodies, so they have no org_id.
-- admin, editor and viewer belong to one body. Someone working for two bodies has two rows.
CREATE TABLE IF NOT EXISTS staff_access (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    added_by UUID REFERENCES users(id) ON DELETE SET NULL,
    last_seen_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_email CHECK (email = LOWER(email)),
    CONSTRAINT check_staff_role CHECK (role IN ('superadmin', 'hr', 'admin', 'editor', 'viewer')),
    CONSTRAINT check_staff_scope CHECK ((role IN ('superadmin', 'hr')) = (org_id IS NULL))
);

-- One role per person in each body, and one across all bodies
CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_access_body ON staff_access (email, org_id) WHERE org_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_access_all_bodies ON staff_access (email) WHERE org_id IS NULL;
CREATE INDEX IF NOT EXISTS idx_staff_access_org_id ON staff_access (org_id);
