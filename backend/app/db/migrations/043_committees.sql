-- Migration 043: Committees inside a community
-- Rules for migrations: README.md in this folder.
--
-- A committee, board or team is a community with a parent: same page, roles and settings, and its own members. It can
-- be more private than its parent. The app allows one level: a committee has no committees of its own.
ALTER TABLE communities ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES communities(community_id);
CREATE INDEX IF NOT EXISTS idx_communities_parent ON communities (parent_id) WHERE parent_id IS NOT NULL;

ALTER TABLE communities DROP CONSTRAINT IF EXISTS check_community_parent;
ALTER TABLE communities ADD CONSTRAINT check_community_parent CHECK (
    parent_id IS NULL OR (slug IS NOT NULL AND parent_id <> community_id)
);

-- Two communities can each have an "Advisory Board"
ALTER TABLE communities DROP CONSTRAINT IF EXISTS communities_name_key;
CREATE UNIQUE INDEX IF NOT EXISTS uq_communities_name ON communities (name) WHERE parent_id IS NULL;

-- IDA's 12 committees, named as on id-alliance.org, and its Board. Nobody is in them yet: IDA's admins choose who
-- runs each committee, and a VOCHE admin does it for the Board, because IDA's admins can't see a hidden one.
INSERT INTO communities (parent_id, slug, name, short_name, description, type, visibility, joining, colour)
SELECT ida.community_id, new.slug, new.name, new.short_name, 'The ' || new.name || ' of the Infectious Disease Alliance.',
       'general', new.visibility, new.joining, ida.colour
FROM communities ida, (VALUES
    ('ida-airborne-respiratory-pathogens', 'Airborne & Respiratory Pathogens Committee', 'ARP', 'listed', 'request'),
    ('ida-antimicrobial-resistance', 'Antimicrobial Resistance (AMR) Committee', 'AMR', 'listed', 'request'),
    ('ida-climate-change-health', 'Climate Change & Health Committee', 'CCH', 'listed', 'request'),
    ('ida-digital-health-technology', 'Digital Health & Technology Committee', 'DHT', 'listed', 'request'),
    ('ida-gender-equality-in-health', 'Gender Equality in Health Committee', 'GEH', 'listed', 'request'),
    ('ida-hiv-aids-stis', 'HIV/AIDS & STIs Committee', 'HIV', 'listed', 'request'),
    ('ida-policy-advocacy', 'Infectious Diseases Policy & Advocacy Committee', 'IDPA', 'listed', 'request'),
    ('ida-ntds-vector-borne-diseases', 'NTDs & Vector-Borne Diseases Committee', 'NTD', 'listed', 'request'),
    ('ida-one-health', 'One Health Committee', 'OH', 'listed', 'request'),
    ('ida-pandemic-preparedness', 'Pandemic Preparedness & Healthcare Emergency Committee', 'PPHE', 'listed', 'request'),
    ('ida-vaccine-preventable-diseases', 'Vaccine-Preventable Diseases Committee', 'VPD', 'listed', 'request'),
    ('ida-zoonotic-diseases', 'Zoonotic Diseases Committee', 'ZD', 'listed', 'request'),
    ('ida-board', 'Board of Directors', 'Board', 'hidden', 'invite')
) AS new (slug, name, short_name, visibility, joining)
WHERE ida.slug = 'ida'
ON CONFLICT DO NOTHING;
