-- Migration 027: The calendar of the staff
-- Rules for migrations: README.md in this folder.
--
-- Meetings, deadlines, events and days off for everyone, a body or a department, and the days someone is away.
-- The due dates of tasks are on the calendar too, but they stay in staff_tasks.
CREATE TABLE IF NOT EXISTS staff_calendar (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    kind VARCHAR(20) NOT NULL,                -- meeting, deadline, event, day_off (for all who see it), away (one person)
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,         -- who sees it. NULL: everyone
    department_id UUID REFERENCES staff_departments(id) ON DELETE CASCADE,  -- only this department of the body
    staff_id UUID REFERENCES staff_access(id) ON DELETE CASCADE,            -- who is away. Never why
    title VARCHAR(200),
    text VARCHAR(2000),
    link VARCHAR(500),
    starts_on DATE NOT NULL,                  -- the first one, if it repeats
    ends_on DATE NOT NULL,
    start_time TIME,                          -- a meeting: on the clock of time_zone, so that it stays at the same hour in summer
    end_time TIME,
    time_zone VARCHAR(60),
    repeats VARCHAR(20),                      -- week, two_weeks, month (such as every second Tuesday)
    repeats_until DATE,                       -- NULL: until someone removes it
    skipped DATE[] NOT NULL DEFAULT '{}',     -- these were removed one by one
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: an admin with their own account
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_calendar_kind CHECK (kind IN ('meeting', 'deadline', 'event', 'day_off', 'away')),
    CONSTRAINT check_staff_calendar_department CHECK (department_id IS NULL OR org_id IS NOT NULL),
    CONSTRAINT check_staff_calendar_away CHECK (
        CASE WHEN kind = 'away' THEN staff_id IS NOT NULL AND COALESCE(title, text, link) IS NULL AND org_id IS NULL
             ELSE staff_id IS NULL AND title IS NOT NULL END),
    CONSTRAINT check_staff_calendar_days CHECK (ends_on >= starts_on AND (kind NOT IN ('meeting', 'deadline') OR ends_on = starts_on)),
    CONSTRAINT check_staff_calendar_times CHECK (
        CASE WHEN kind = 'meeting' THEN num_nulls(start_time, end_time, time_zone) = 0 AND end_time > start_time
             ELSE num_nonnulls(start_time, end_time, time_zone) = 0 END),
    CONSTRAINT check_staff_calendar_repeats CHECK (
        CASE WHEN repeats IS NULL THEN repeats_until IS NULL
             ELSE repeats IN ('week', 'two_weeks', 'month') AND kind IN ('meeting', 'deadline') AND COALESCE(repeats_until >= starts_on, TRUE) END)
);

CREATE INDEX IF NOT EXISTS idx_staff_calendar_days ON staff_calendar (starts_on, ends_on);
