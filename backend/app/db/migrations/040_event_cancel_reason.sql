-- Migration 040: Why an event was cancelled
-- Rules for migrations: README.md in this folder.
--
-- Shown on the event's page. Who cancelled it, and when, is in the audit log.
ALTER TABLE events ADD COLUMN IF NOT EXISTS cancel_reason VARCHAR(500);
