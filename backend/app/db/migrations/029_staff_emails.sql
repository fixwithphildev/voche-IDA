-- Migration 029: The emails to the staff
-- Rules for migrations: README.md in this folder.
--
-- One email in the morning with what waits for someone in the staff area, and only when there is
-- something new. Someone without a row here has changed nothing and got nothing yet.
CREATE TABLE IF NOT EXISTS staff_emails (
    login_id UUID PRIMARY KEY REFERENCES staff_logins(id) ON DELETE CASCADE,
    how_often VARCHAR(10) NOT NULL DEFAULT 'daily',
    left_out TEXT[] NOT NULL DEFAULT '{}',    -- what they don't want to hear about
    told JSONB NOT NULL DEFAULT '{}',         -- what still waits and was in an email, with the day of that email
    checked_on DATE,                          -- the last morning VOCHE looked if there was something to say
    CONSTRAINT check_staff_email_how_often CHECK (how_often IN ('daily', 'weekly', 'never')),
    CONSTRAINT check_staff_email_left_out CHECK (left_out <@ ARRAY['tasks', 'lists', 'calendar', 'news'])
);
