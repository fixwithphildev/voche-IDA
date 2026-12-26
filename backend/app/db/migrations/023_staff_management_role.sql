-- Migration 023: Management is a role in the staff area.
-- For the executive director: sees the people of every body with their contract, agreements and
-- tasks, and the dashboard, without changing any of it. Works across all bodies, like HR.

ALTER TABLE staff_access DROP CONSTRAINT IF EXISTS check_staff_role;
ALTER TABLE staff_access ADD CONSTRAINT check_staff_role
    CHECK (role IN ('superadmin', 'hr', 'management', 'admin', 'lead', 'editor', 'viewer'));

ALTER TABLE staff_access DROP CONSTRAINT IF EXISTS check_staff_scope;
ALTER TABLE staff_access ADD CONSTRAINT check_staff_scope
    CHECK ((role IN ('superadmin', 'hr', 'management')) = (org_id IS NULL));
