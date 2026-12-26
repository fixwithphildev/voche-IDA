-- Migration 024: Onboarding checklists
-- Rules for migrations: README.md in this folder.
--
-- What a new colleague goes through in their first weeks. HR and the IT department write the steps once;
-- everyone who starts gets those that fit their body, department and role.
CREATE TABLE IF NOT EXISTS staff_onboarding_steps (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    title VARCHAR(200) NOT NULL,
    details VARCHAR(1000),
    link VARCHAR(500),
    days SMALLINT NOT NULL,                   -- due this many days after the start date
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,            -- NULL: every body
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,     -- NULL: every department
    role VARCHAR(20),                         -- one of those in staff_access. NULL: every role
    ticked_by VARCHAR(20) NOT NULL,           -- person, lead, hr, or what VOCHE sees by itself:
                                              -- signed_in (has a password), details (filled in), agreement (approved)
    removed_at TIMESTAMPTZ,                   -- not for anyone new; those who ticked it keep it
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_step_days CHECK (days BETWEEN 0 AND 365),
    CONSTRAINT check_staff_step_ticked_by CHECK (ticked_by IN ('person', 'lead', 'hr', 'signed_in', 'details', 'agreement')),
    CONSTRAINT check_staff_step_department CHECK (department_id IS NULL OR org_id IS NOT NULL)
);

-- Who has a checklist. It starts by itself for those with a recent start date, or HR starts it
CREATE TABLE IF NOT EXISTS staff_onboarding (
    staff_id UUID PRIMARY KEY REFERENCES staff_access(id) ON DELETE CASCADE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,  -- FALSE: HR removed it, so it doesn't start by itself again
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ                   -- from then on steps that are added or changed are not for them
);

CREATE TABLE IF NOT EXISTS staff_onboarding_ticks (
    staff_id UUID NOT NULL REFERENCES staff_onboarding(staff_id) ON DELETE CASCADE,
    step_id UUID NOT NULL REFERENCES staff_onboarding_steps(id) ON DELETE CASCADE,
    done_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: VOCHE itself
    done_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (staff_id, step_id)
);

-- Something to begin with. HR and the IT department change it in the staff area
INSERT INTO staff_onboarding_steps (title, details, days, ticked_by)
SELECT * FROM (VALUES
    ('Choose a password for the staff area', NULL, 1, 'signed_in'),
    ('Join Slack and your team''s channels', 'Say hello there. Ask your lead if you have no invitation yet.', 3, 'person'),
    ('Open the shared Google Drive folders', 'Check that you can open the folders of your team. Ask your lead if you can''t.', 3, 'person'),
    ('Fill in your own details', 'Your location, working days and skills, in the staff directory. That is how colleagues find you.', 7, 'details'),
    ('Have a first talk with your lead', 'About the work, the team, and who to ask for what.', 7, 'lead'),
    ('Read the staff handbook and the policies', 'HR tells you where they are. Tick this once you have read them all.', 14, 'person'),
    ('Get your goals and learning agreement approved', 'Write it together with your lead. You sign it first, then your lead, then HR.', 30, 'agreement')
) AS first_steps (title, details, days, ticked_by)
WHERE NOT EXISTS (SELECT 1 FROM staff_onboarding_steps);
