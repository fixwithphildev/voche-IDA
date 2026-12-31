-- Migration 057: The five invented trials of seed.py say that they are samples, now that real trials stand next to them.
-- In the name itself, so that lists, choices, emails and the assistant say it too.
-- The invented email addresses go: the domain could belong to somebody.
-- Rules for migrations: README.md in this folder.

UPDATE clinical_trials
SET title = 'Sample: ' || title,
    summary = 'This is not a real trial. It is an example for trying out VOCHE. ' || COALESCE(summary, ''),
    contact = NULL,
    metadata = COALESCE(metadata, '{}'::jsonb) || '{"sample": true}'
WHERE sync_source = 'manual'
  AND (nct_id, title) IN (
    ('NCT00000001', 'Breast Cancer Advanced Study'),
    ('NCT00000002', 'Type 2 Diabetes Insulin Trial'),
    ('NCT00000003', 'Lung Cancer Early Detection'),
    ('NCT00000004', 'Alzheimer''s Prevention Study'),
    ('NCT00000005', 'Cardiovascular Risk Reduction')
  );
