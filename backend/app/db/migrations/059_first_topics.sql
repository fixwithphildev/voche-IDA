-- Migration 059: the first three topics, for databases that don't run seed.py, and the trials that belong to them.
-- The same text as in seed.py. An admin can change it later: a topic that is there already is left alone.
-- Rules for migrations: README.md in this folder.

INSERT INTO topics (name, slug, topic_type, plain_summary, key_facts, is_featured) VALUES
    ('HIV', 'hiv', 'condition',
     'HIV is a virus that weakens the immune system, the body''s defence against illness. With ongoing treatment, people with HIV can live long and healthy lives.',
     '["A test is the only way to know your HIV status.", "Treatment is called antiretroviral therapy (ART).", "Condoms and preventive medicine lower the risk of getting HIV."]',
     TRUE),
    ('Malaria', 'malaria', 'condition',
     'Malaria is an illness caused by a parasite that is spread by the bite of some mosquitoes. It can become serious quickly, but it can be prevented and treated.',
     '["Fever, headache and chills are common signs.", "A quick blood test can confirm malaria.", "Sleeping under an insecticide-treated net helps prevent it."]',
     TRUE),
    ('Tuberculosis', 'tuberculosis', 'condition',
     'Tuberculosis (TB) is an infection caused by bacteria that most often affects the lungs. It spreads through the air and can usually be cured with the right medicines.',
     '["A cough that lasts for weeks is a common sign.", "Treatment usually takes several months.", "Finishing the full course of medicine matters, even after you feel better."]',
     TRUE)
ON CONFLICT (slug) DO NOTHING;

-- An imported trial can be about two of them: metadata.areas has every condition it was found for.
-- New ones are linked by trial_sync_service.py.
INSERT INTO block_topics (block_type, block_id, topic_id)
SELECT 'trial', c.trial_id, t.id
FROM clinical_trials c
JOIN topics t ON lower(t.name) = lower(c.disease_area)
    OR lower(t.name) IN (
        SELECT lower(area) FROM jsonb_array_elements_text(
            CASE WHEN jsonb_typeof(c.metadata -> 'areas') = 'array' THEN c.metadata -> 'areas' ELSE '[]'::jsonb END
        ) AS area
    )
ON CONFLICT DO NOTHING;
