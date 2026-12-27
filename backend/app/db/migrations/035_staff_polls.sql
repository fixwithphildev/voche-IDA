-- Migration 035: Short polls for the staff
-- Rules for migrations: README.md in this folder.
--
-- HR and management ask everyone, a body or a department a few questions, with or without names.
CREATE TABLE IF NOT EXISTS staff_polls (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,         -- who is asked. NULL: everyone
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,  -- only this department of the body
    title VARCHAR(200) NOT NULL,
    text VARCHAR(2000),
    questions JSONB NOT NULL,                 -- up to 10: kind (choice, rating, text), question, choices. Never changed
    anonymous BOOLEAN NOT NULL,
    closes_on DATE NOT NULL,                  -- the last day to answer
    closed_at TIMESTAMPTZ,                    -- closed before that. It never opens again
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_poll_department CHECK (department_id IS NULL OR org_id IS NOT NULL)
);

-- Who has answered, so that nobody is asked twice
CREATE TABLE IF NOT EXISTS staff_poll_people (
    poll_id UUID NOT NULL REFERENCES staff_polls(id) ON DELETE CASCADE,
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    PRIMARY KEY (poll_id, staff_id)
);

-- What they answered. In an anonymous poll without who it was, and never with a time
CREATE TABLE IF NOT EXISTS staff_poll_answers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    poll_id UUID NOT NULL REFERENCES staff_polls(id) ON DELETE CASCADE,
    staff_id UUID REFERENCES staff_access(id) ON DELETE CASCADE,  -- NULL: anonymous
    answers JSONB NOT NULL                    -- one for each question, in the same order
);
CREATE INDEX IF NOT EXISTS idx_staff_poll_answers_poll_id ON staff_poll_answers (poll_id);
