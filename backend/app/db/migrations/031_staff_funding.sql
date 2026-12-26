-- Migration 031: The fundraising list of the staff
-- Rules for migrations: README.md in this folder.
--
-- The calls for proposals each body looks at, and how far each one is. It takes the place of the team's sheet.
CREATE TABLE IF NOT EXISTS staff_funding_calls (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,  -- the body that goes for it, and sees it
    stage VARCHAR(30) NOT NULL DEFAULT 'available',
    funder VARCHAR(200) NOT NULL,
    title VARCHAR(300) NOT NULL,
    call_ref VARCHAR(120),                    -- the funder's own ID of the call
    deadline DATE,
    second_deadline DATE,                     -- when there is a first stage, and only some are asked for the second
    budget VARCHAR(200),                      -- in words: "6 to 8 million euros for each project"
    coordinator VARCHAR(500),                 -- the organisation that leads the proposal, and whom to ask there
    partners VARCHAR(2000),
    work_packages VARCHAR(300),               -- those we take part in
    link VARCHAR(2000),                       -- the call at the funder
    proposal_link VARCHAR(2000),              -- our proposal, such as in Google Drive
    notes VARCHAR(2000),
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_funding_stage CHECK (stage IN (
        'forthcoming', 'available', 'pursuing_coordinator', 'coordinator_found', 'in_consortium', 'writing',
        'submitted', 'awarded', 'unsuccessful', 'no_go')),
    CONSTRAINT check_staff_funding_deadlines CHECK (second_deadline IS NULL OR (deadline IS NOT NULL AND second_deadline > deadline))
);

-- The focal points of a call: who looks after it, and hears of its deadlines
CREATE TABLE IF NOT EXISTS staff_funding_people (
    call_id UUID NOT NULL REFERENCES staff_funding_calls(id) ON DELETE CASCADE,
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    PRIMARY KEY (call_id, staff_id)
);
