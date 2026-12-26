-- Migration 025: Leaving
-- Rules for migrations: README.md in this folder.
--
-- What has to happen when someone leaves: the handover, the exit survey, the certificate, and their access.
-- It starts by itself 30 days before the end date in staff_profiles, which is their last day.
CREATE TABLE IF NOT EXISTS staff_leaving (
    staff_id UUID PRIMARY KEY REFERENCES staff_access(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    stopped_at TIMESTAMPTZ,                   -- they stay after all, or for longer. Removed 30 days after that
    access_ended_at TIMESTAMPTZ,              -- when VOCHE switched their access off. NULL: not yet, or the IT department did it
    handover VARCHAR(5000),                   -- for their lead, HR and management
    handover_at TIMESTAMPTZ,
    survey JSONB,                             -- reason, rating, went_well, could_be_better. Only HR reads it
    survey_at TIMESTAMPTZ,
    show_as_alumni BOOLEAN NOT NULL DEFAULT FALSE,  -- they agree that former colleagues find them in the alumni list
    contact VARCHAR(255),                     -- how to reach them afterwards
    certificate BYTEA,                        -- the PDF
    certificate_at TIMESTAMPTZ,
    certificate_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    CONSTRAINT check_staff_leaving_handover CHECK ((handover IS NULL) = (handover_at IS NULL)),
    CONSTRAINT check_staff_leaving_survey CHECK ((survey IS NULL) = (survey_at IS NULL)),
    CONSTRAINT check_staff_leaving_certificate CHECK ((certificate IS NULL) = (certificate_at IS NULL))
);

-- The steps someone ticked. The others VOCHE sees by itself. All steps: staff_leaving_service.py
CREATE TABLE IF NOT EXISTS staff_leaving_ticks (
    staff_id UUID NOT NULL REFERENCES staff_leaving(staff_id) ON DELETE CASCADE,
    step VARCHAR(20) NOT NULL,
    done_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: a VOCHE admin with their own account
    done_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (staff_id, step),
    CONSTRAINT check_staff_leaving_step
        CHECK (step IN ('handover', 'files', 'survey', 'handover_checked', 'certificate', 'slack', 'drive'))
);
