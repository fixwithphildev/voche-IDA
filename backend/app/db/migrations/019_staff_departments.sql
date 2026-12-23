-- Migration 019: Staff departments and work details
-- Rules for migrations: README.md in this folder.
--
-- The departments of each body. The lead and the HR contact are the people who sign for the
-- department's staff. The HR contact is someone with the hr role.
CREATE TABLE IF NOT EXISTS staff_departments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID NOT NULL REFERENCES organizations(org_id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    lead_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    hr_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_staff_departments_name ON staff_departments (org_id, LOWER(name));

-- What someone does in the position they have in staff_access. No row: nothing filled in yet.
CREATE TABLE IF NOT EXISTS staff_profiles (
    staff_id UUID PRIMARY KEY REFERENCES staff_access(id) ON DELETE CASCADE,
    department_id UUID REFERENCES staff_departments(id) ON DELETE SET NULL,
    job_title VARCHAR(120),
    reports_to UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- instead of the department's lead
    -- Filled in by the person
    pronouns VARCHAR(40),
    location VARCHAR(120),
    working_days VARCHAR(120),
    responsibilities VARCHAR(1000),
    skills TEXT[] NOT NULL DEFAULT '{}',
    profile_link VARCHAR(255),
    -- Contract: only shown to the person, their lead and HR
    contract_type VARCHAR(20),
    weekly_hours NUMERIC(4,1),
    start_date DATE,
    end_date DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_contract_type CHECK (contract_type IN ('staff', 'contributor', 'intern', 'volunteer', 'consultant')),
    CONSTRAINT check_staff_weekly_hours CHECK (weekly_hours > 0 AND weekly_hours <= 80),
    CONSTRAINT check_staff_dates CHECK (end_date >= start_date)
);

CREATE INDEX IF NOT EXISTS idx_staff_profiles_department_id ON staff_profiles (department_id);
