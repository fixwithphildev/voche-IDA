-- Migration 033: The projects of the staff
-- Rules for migrations: README.md in this folder.
--
-- Who leads a project, who works on it, until when, how far it is, and whether it goes well.
CREATE TABLE IF NOT EXISTS staff_projects (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    org_id UUID REFERENCES organizations(org_id) ON DELETE CASCADE,          -- whose it is. NULL: of all bodies together
    department_id UUID REFERENCES staff_departments(id) ON DELETE SET NULL,  -- which department runs it. The whole body sees it
    title VARCHAR(200) NOT NULL,
    details VARCHAR(5000),                    -- what it should achieve
    deadline DATE,
    link VARCHAR(500),                        -- such as its folder
    stage VARCHAR(20) NOT NULL DEFAULT 'planned',
    health VARCHAR(10) NOT NULL DEFAULT 'green',  -- as its leads see it
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,  -- NULL: an admin with their own account
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    edited_at TIMESTAMPTZ,
    CONSTRAINT check_staff_project_stage CHECK (stage IN ('planned', 'running', 'on_hold', 'finished', 'stopped')),
    CONSTRAINT check_staff_project_health CHECK (health IN ('green', 'amber', 'red')),
    CONSTRAINT check_staff_project_department CHECK (department_id IS NULL OR org_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_staff_projects_org_id ON staff_projects (org_id);

-- Its leads, and the others who work on it
CREATE TABLE IF NOT EXISTS staff_project_people (
    project_id UUID NOT NULL REFERENCES staff_projects(id) ON DELETE CASCADE,
    staff_id UUID NOT NULL REFERENCES staff_access(id) ON DELETE CASCADE,
    leads BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (project_id, staff_id)
);
CREATE INDEX IF NOT EXISTS idx_staff_project_people_staff_id ON staff_project_people (staff_id);

-- How it was going, each time someone said so. Without a stage and a health: something else changed, such as the deadline
CREATE TABLE IF NOT EXISTS staff_project_updates (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id UUID NOT NULL REFERENCES staff_projects(id) ON DELETE CASCADE,
    author_id UUID REFERENCES staff_access(id) ON DELETE SET NULL,
    stage VARCHAR(20),
    health VARCHAR(10),
    text VARCHAR(2000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
    CONSTRAINT check_staff_project_update CHECK ((stage IS NULL) = (health IS NULL) AND (stage IS NOT NULL OR text IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_staff_project_updates_project_id ON staff_project_updates (project_id, created_at);

-- A task of a project is a task of the person who does it. It stays theirs when the project is removed
ALTER TABLE staff_tasks ADD COLUMN IF NOT EXISTS project_id UUID REFERENCES staff_projects(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_staff_tasks_project_id ON staff_tasks (project_id);
ALTER TABLE staff_tasks DROP CONSTRAINT IF EXISTS check_staff_task_kind;
ALTER TABLE staff_tasks ADD CONSTRAINT check_staff_task_kind CHECK (kind IN ('deliverable', 'assigned', 'own', 'meeting', 'project'));
ALTER TABLE staff_tasks DROP CONSTRAINT IF EXISTS check_staff_task_project;
ALTER TABLE staff_tasks ADD CONSTRAINT check_staff_task_project CHECK (project_id IS NULL OR kind = 'project');
