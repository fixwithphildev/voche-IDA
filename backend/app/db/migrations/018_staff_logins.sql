-- Migration 018: Staff logins
-- Rules for migrations: README.md in this folder.
--
-- Staff have their own login for the staff area, apart from their VOCHE account if they have one.
-- The IT department or HR makes a one-time code. The person signs in with their address and that
-- code, and chooses a password. One login per address, whatever the number of bodies.
CREATE TABLE IF NOT EXISTS staff_logins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) NOT NULL UNIQUE,
    code_hash VARCHAR(255),              -- NULL once used
    code_expires_at TIMESTAMPTZ,
    password_hash VARCHAR(255),          -- NULL until chosen, and again after a new code
    failed_tries INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ,
    session_version INTEGER NOT NULL DEFAULT 1,  -- raised to end every open session
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_staff_login_email CHECK (email = LOWER(email))
);
