-- Migration 021: Lead is a role in the staff area.
-- Leads a department or a project, and signs the agreements of the people who report to them. Who
-- leads what stays in staff_departments.lead_id and staff_profiles.reports_to: an admin or editor can
-- lead a department too.

ALTER TABLE staff_access DROP CONSTRAINT IF EXISTS check_staff_role;
ALTER TABLE staff_access ADD CONSTRAINT check_staff_role
    CHECK (role IN ('superadmin', 'hr', 'admin', 'lead', 'editor', 'viewer'));
