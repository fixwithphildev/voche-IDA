-- Migration 022: Tasks and check-ins
-- Rules for migrations: README.md in this folder.
--
-- What someone in the staff area has to do, and how far it is. The deliverables of an agreement become
-- tasks when HR approves it.
CREATE TABLE IF NOT EXISTS staff_tasks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,  -- whose task it is
    kind VARCHAR(20) NOT NULL,                -- deliverable: from their agreement. assigned: by their lead or HR. own: by themselves
    agreement_id UUID REFERENCES staff_agreements(id) ON DELETE CASCADE,
    number SMALLINT,                          -- of the deliverable in the agreement
    assigned_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    title VARCHAR(500) NOT NULL,
    details VARCHAR(2000),                    -- for a deliverable: how you know it is done
    due_date DATE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'not_started',
    shared BOOLEAN NOT NULL DEFAULT FALSE,    -- the person's department and the people with the same lead see it too
    done_at TIMESTAMPTZ,
    confirmed_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    confirmed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_task_kind CHECK (kind IN ('deliverable', 'assigned', 'own')),
    CONSTRAINT check_staff_task_status CHECK (status IN ('not_started', 'in_progress', 'blocked', 'done', 'confirmed')),
    CONSTRAINT check_staff_task_deliverable CHECK ((kind = 'deliverable') = (agreement_id IS NOT NULL AND number IS NOT NULL)),
    CONSTRAINT check_staff_task_confirmed CHECK ((status = 'confirmed') = (confirmed_at IS NOT NULL))
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_tasks_deliverable ON staff_tasks (agreement_id, number);
CREATE INDEX IF NOT EXISTS idx_staff_tasks_staff_id ON staff_tasks (staff_id);

-- What happened to a task: a new status, a comment, or both
CREATE TABLE IF NOT EXISTS staff_task_notes (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id UUID NOT NULL REFERENCES staff_tasks(id) ON DELETE CASCADE,
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    status VARCHAR(20),                       -- the new one, if it changed
    text VARCHAR(1000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
    CONSTRAINT check_staff_task_note CHECK (status IS NOT NULL OR text IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_staff_task_notes_task_id ON staff_task_notes (task_id);

-- Each time someone went through their open tasks. How often they are asked to: organizations.checkin_every
CREATE TABLE IF NOT EXISTS staff_checkins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_staff_checkins_staff_id ON staff_checkins (staff_id, created_at);

-- How often a body's people check in: every two weeks, or once a month from the 1st
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS checkin_every VARCHAR(20) NOT NULL DEFAULT 'two_weeks';
ALTER TABLE organizations DROP CONSTRAINT IF EXISTS check_checkin_every;
ALTER TABLE organizations ADD CONSTRAINT check_checkin_every CHECK (checkin_every IN ('two_weeks', 'month'));

-- The agreements that were approved before this migration
INSERT INTO staff_tasks (staff_id, kind, agreement_id, number, title, details, due_date, shared)
SELECT a.staff_id, 'deliverable', a.id, d.number, d.item->>'what', d.item->>'done_when', (d.item->>'target_date')::date, TRUE
FROM staff_agreements a, JSONB_ARRAY_ELEMENTS(a.deliverables) WITH ORDINALITY AS d(item, number)
WHERE a.status = 'approved'
ON CONFLICT DO NOTHING;
