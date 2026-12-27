-- Migration 036: What the staff have learned
-- Rules for migrations: README.md in this folder.
--
-- A learning goal of their agreement that is reached, a course from the staff links that is finished, or a training
-- of their own. The goals themselves stay in staff_agreements, and the courses in staff_links.
CREATE TABLE IF NOT EXISTS staff_learning (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    agreement_id UUID REFERENCES staff_agreements(id) ON DELETE CASCADE,  -- with goal: which goal of which agreement
    goal SMALLINT,                                                        -- 0 is the first one
    course_id UUID REFERENCES staff_links(id) ON DELETE SET NULL,
    title VARCHAR(500) NOT NULL,              -- of a goal or a course: as it was on that day
    finished_on DATE NOT NULL,
    text VARCHAR(2000),
    link VARCHAR(500),                        -- such as the certificate
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_learning_goal CHECK ((agreement_id IS NULL) = (goal IS NULL) AND (goal IS NULL OR course_id IS NULL)),
    CONSTRAINT unique_staff_learning_goal UNIQUE (agreement_id, goal)
);
CREATE INDEX IF NOT EXISTS idx_staff_learning_staff_id ON staff_learning (staff_id);

ALTER TABLE staff_links DROP CONSTRAINT IF EXISTS check_staff_link_kind;
ALTER TABLE staff_links ADD CONSTRAINT check_staff_link_kind CHECK (kind IN ('policy', 'course', 'report', 'template', 'drive', 'slack', 'other'));
