-- Migration 030: HR's lists from before VOCHE
-- Rules for migrations: README.md in this folder.
--
-- The agreements that were signed in HR's old system. VOCHE only knows who signed them and when from
-- the list, so there is no PDF of its own: old_link is where the signed one is kept.
ALTER TABLE staff_agreements ADD COLUMN IF NOT EXISTS imported_at TIMESTAMPTZ;
ALTER TABLE staff_agreements ADD COLUMN IF NOT EXISTS old_link VARCHAR(500);

ALTER TABLE staff_agreements DROP CONSTRAINT IF EXISTS check_staff_agreement_approved;
ALTER TABLE staff_agreements ADD CONSTRAINT check_staff_agreement_approved
    CHECK (status <> 'approved' OR (hr_signed_at IS NOT NULL AND details IS NOT NULL
                                    AND (imported_at IS NOT NULL
                                         OR (person_signature IS NOT NULL AND lead_signature IS NOT NULL
                                             AND hr_signature IS NOT NULL AND pdf IS NOT NULL))));
