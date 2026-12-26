-- Migration 020: Goals and learning agreements
-- Rules for migrations: README.md in this folder.
--
-- What someone will deliver and learn in the position they have in staff_access. Signed by the person,
-- then their lead, then HR. Only these three see it.
CREATE TABLE IF NOT EXISTS staff_agreements (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'draft',
    summary VARCHAR(2000),                       -- what they will do in their role
    deliverables JSONB NOT NULL DEFAULT '[]',    -- up to 5: what, done_when, target_date
    learning_goals JSONB NOT NULL DEFAULT '[]',  -- up to 3: goal, type
    round INTEGER NOT NULL DEFAULT 0,            -- raised when the person signs: the lead and HR sign the round they read
    -- A signature is the signer's name on the staff list, typed by themselves. Cleared when changes are asked for
    person_signature VARCHAR(255),
    person_signed_at TIMESTAMPTZ,
    lead_signature VARCHAR(255),
    lead_signed_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    lead_signed_at TIMESTAMPTZ,
    hr_signature VARCHAR(255),
    hr_signed_by UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    hr_signed_at TIMESTAMPTZ,
    -- The last time changes were asked for
    changes_text VARCHAR(2000),
    changes_by VARCHAR(255),
    changes_at TIMESTAMPTZ,
    -- Kept on approval: the person's details of that day, and the signed PDF
    details JSONB,
    pdf BYTEA,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_agreement_status
        CHECK (status IN ('draft', 'waiting_for_lead', 'changes_requested', 'waiting_for_hr', 'approved')),
    CONSTRAINT check_staff_agreement_approved
        CHECK (status <> 'approved' OR (person_signature IS NOT NULL AND lead_signature IS NOT NULL
                                        AND hr_signature IS NOT NULL AND details IS NOT NULL AND pdf IS NOT NULL))
);

-- One at a time. Approved ones stay
CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_agreements_open ON staff_agreements (staff_id) WHERE status <> 'approved';
CREATE INDEX IF NOT EXISTS idx_staff_agreements_staff_id ON staff_agreements (staff_id);
