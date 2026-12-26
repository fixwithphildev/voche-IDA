-- Migration 028: The handbook and the links of the staff
-- Rules for migrations: README.md in this folder.
--
-- Where the staff find the handbook and the policies, the templates, the Drive folders and the Slack
-- channels. VOCHE only keeps the link: Google Drive and Slack decide who can open it.
CREATE TABLE IF NOT EXISTS staff_links (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    kind VARCHAR(20) NOT NULL,
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,         -- who sees it. NULL: everyone
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,  -- only this department of the body
    title VARCHAR(200) NOT NULL,
    text VARCHAR(500),
    link VARCHAR(500) NOT NULL,
    version VARCHAR(50),                      -- these two: only the handbook and the policies
    dated DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_link_kind CHECK (kind IN ('policy', 'report', 'template', 'drive', 'slack', 'other')),
    CONSTRAINT check_staff_link_department CHECK (department_id IS NULL OR org_id IS NOT NULL),
    CONSTRAINT check_staff_link_dated CHECK ((kind = 'policy') = (dated IS NOT NULL) AND (kind = 'policy' OR version IS NULL))
);

-- The first onboarding steps can now say where to look. Not if HR or the IT department have written something else
UPDATE staff_onboarding_steps s SET details = said.now, updated_at = NOW()
FROM (VALUES
    ('Say hello there. Ask your lead if you have no invitation yet.',
     'The channels are under "Handbook and links". Say hello there. Ask your lead if you have no invitation yet.'),
    ('Check that you can open the folders of your team. Ask your lead if you can''t.',
     'They are under "Handbook and links". Check that you can open those of your team. Ask your lead if you can''t.'),
    ('HR tells you where they are. Tick this once you have read them all.',
     'They are under "Handbook and links". Tick this once you have read them all.')
) AS said (before, now)
WHERE s.details = said.before;
