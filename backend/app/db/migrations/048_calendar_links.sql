-- Migration 048: The calendar of a member in their own calendar app
-- Rules for migrations: README.md in this folder.
--
-- A phone or calendar program opens the calendar without a sign-in, through a private link that only its owner gets. A
-- new link takes the place of the old one, which then stops working. The link itself is not kept here: it is made from
-- link_id and a secret of the server (event_calendar_service.py).
CREATE TABLE IF NOT EXISTS calendar_links (
    user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    link_id UUID NOT NULL UNIQUE DEFAULT uuid_generate_v4(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
