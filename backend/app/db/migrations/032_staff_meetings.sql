-- Migration 032: The meeting notes of the staff
-- Rules for migrations: README.md in this folder.
--
-- The agenda, who was there, what was said and what was decided. They belong to one day of a meeting on the
-- calendar, or to a meeting that wasn't on it. They stay when that is removed from the calendar.
CREATE TABLE IF NOT EXISTS staff_meetings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,         -- who reads them. NULL: everyone
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,  -- only this department of the body
    calendar_id UUID REFERENCES staff_calendar(id) ON DELETE SET NULL,
    held_on DATE NOT NULL,
    title VARCHAR(200) NOT NULL,
    link VARCHAR(500),                        -- such as the slides or the recording
    agenda VARCHAR(5000),
    minutes VARCHAR(20000),
    decisions VARCHAR(5000),
    guests VARCHAR(500),                      -- who was there and isn't in staff_meeting_people
    version INTEGER NOT NULL DEFAULT 1,       -- goes up with each change, so that two people don't overwrite each other
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: an admin with their own account
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_meeting_department CHECK (department_id IS NULL OR org_id IS NOT NULL),
    CONSTRAINT uq_staff_meeting_day UNIQUE (calendar_id, held_on)
);
CREATE INDEX IF NOT EXISTS idx_staff_meetings_held_on ON staff_meetings (held_on);

-- Who was there
CREATE TABLE IF NOT EXISTS staff_meeting_people (
    meeting_id UUID NOT NULL REFERENCES staff_meetings(id) ON DELETE CASCADE,
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    PRIMARY KEY (meeting_id, staff_id)
);

-- An action item of a meeting is a task of the person who does it. It stays theirs when the notes are removed
ALTER TABLE staff_tasks ADD COLUMN IF NOT EXISTS meeting_id UUID REFERENCES staff_meetings(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_staff_tasks_meeting_id ON staff_tasks (meeting_id);
ALTER TABLE staff_tasks DROP CONSTRAINT IF EXISTS check_staff_task_kind;
ALTER TABLE staff_tasks ADD CONSTRAINT check_staff_task_kind CHECK (kind IN ('deliverable', 'assigned', 'own', 'meeting'));
ALTER TABLE staff_tasks DROP CONSTRAINT IF EXISTS check_staff_task_meeting;
ALTER TABLE staff_tasks ADD CONSTRAINT check_staff_task_meeting CHECK (meeting_id IS NULL OR kind = 'meeting');
