-- Migration 010: the trial page layers, guides, consent records and experience reviews (milestone 1.2)
-- Rules for migrations: README.md in this folder.

-- 1. Trial layer fields ----------------------------------------------------------
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS registry_source VARCHAR(30) DEFAULT 'manual';
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS plain_summary TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS visits_and_time TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS costs_and_compensation TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS external_contact_url TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS lay_results_summary TEXT;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS sponsor_completion_record JSONB;
ALTER TABLE clinical_trials ADD COLUMN IF NOT EXISTS reviewed_by UUID REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE clinical_trials DROP CONSTRAINT IF EXISTS check_trial_registry_source;
ALTER TABLE clinical_trials ADD CONSTRAINT check_trial_registry_source CHECK (registry_source IN ('manual', 'esperity', 'clinicaltrials_gov', 'ctis', 'ictrp'));

-- Trials the sync brought in came from that registry
UPDATE clinical_trials SET registry_source = 'clinicaltrials_gov'
WHERE sync_source = 'clinicaltrials_gov' AND registry_source = 'manual';

-- 2. Guides, consent records and reviews ------------------------------------------
-- guides: plain-language reading. Universal guides show on every trial.
CREATE TABLE IF NOT EXISTS guides (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(150) UNIQUE NOT NULL,
    body_markdown TEXT NOT NULL,
    reading_time_mins SMALLINT,
    is_universal_trial_guide BOOLEAN NOT NULL DEFAULT FALSE,
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    audience VARCHAR(20) NOT NULL DEFAULT 'patient',
    trust_label VARCHAR(40) NOT NULL DEFAULT 'expert_reviewed',
    created_by UUID REFERENCES users(id) ON DELETE SET NULL,
    patient_coauthored BOOLEAN NOT NULL DEFAULT TRUE,
    last_reviewed_at TIMESTAMPTZ,
    status VARCHAR(20) NOT NULL DEFAULT 'published',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT check_guide_status CHECK (status IN ('draft', 'published', 'archived')),
    CONSTRAINT check_guide_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_guide_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone')),
    CONSTRAINT check_guide_trust_label CHECK (trust_label IN (
        'verified_health_worker', 'verified_organisation', 'lived_experience',
        'expert_reviewed', 'sponsored', 'automated_feed'
    ))
);

-- guide_reviewers: the named health workers who reviewed a guide
CREATE TABLE IF NOT EXISTS guide_reviewers (
    guide_id UUID NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (guide_id, user_id)
);

-- trial_guides: guides pinned to one trial
CREATE TABLE IF NOT EXISTS trial_guides (
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    guide_id UUID NOT NULL REFERENCES guides(id) ON DELETE CASCADE,
    display_order SMALLINT NOT NULL DEFAULT 0,
    PRIMARY KEY (trial_id, guide_id)
);

-- user_consents: what a member agreed to, and which wording
CREATE TABLE IF NOT EXISTS user_consents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consent_type VARCHAR(40) NOT NULL,
    version VARCHAR(20) NOT NULL,
    granted BOOLEAN NOT NULL,
    ip_hash VARCHAR(64),
    granted_at TIMESTAMPTZ DEFAULT NOW(),
    revoked_at TIMESTAMPTZ,
    CONSTRAINT check_consent_type CHECK (consent_type IN (
        'code_of_conduct', 'story_publish', 'experience_review', 'aggregated_insights', 'trial_contact'
    ))
);

-- experience_reviews: how a trial was run, from someone who took part
CREATE TABLE IF NOT EXISTS experience_reviews (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trial_id UUID NOT NULL REFERENCES clinical_trials(trial_id) ON DELETE CASCADE,
    author_id UUID REFERENCES users(id) ON DELETE SET NULL,
    consent_id UUID NOT NULL REFERENCES user_consents(id) ON DELETE RESTRICT,
    communication_rating SMALLINT,
    burden_rating SMALLINT,
    travel_rating SMALLINT,
    support_rating SMALLINT,
    overall_rating SMALLINT NOT NULL,
    review_text TEXT,
    participation_date DATE,
    is_anonymous_public BOOLEAN NOT NULL DEFAULT FALSE,
    moderation_status VARCHAR(20) NOT NULL DEFAULT 'published',
    side_effect_flagged BOOLEAN NOT NULL DEFAULT FALSE,
    enrolled_via_voche BOOLEAN NOT NULL DEFAULT FALSE,
    trust_label VARCHAR(40) NOT NULL DEFAULT 'lived_experience',
    language VARCHAR(10) NOT NULL DEFAULT 'en',
    place_codes TEXT[] NOT NULL DEFAULT '{}',
    audience VARCHAR(20) NOT NULL DEFAULT 'patient',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (trial_id, author_id),
    CONSTRAINT check_communication_rating CHECK (communication_rating BETWEEN 1 AND 5),
    CONSTRAINT check_burden_rating CHECK (burden_rating BETWEEN 1 AND 5),
    CONSTRAINT check_travel_rating CHECK (travel_rating BETWEEN 1 AND 5),
    CONSTRAINT check_support_rating CHECK (support_rating BETWEEN 1 AND 5),
    CONSTRAINT check_overall_rating CHECK (overall_rating BETWEEN 1 AND 5),
    CONSTRAINT check_review_status CHECK (moderation_status IN ('published', 'hidden', 'removed')),
    CONSTRAINT check_review_language CHECK (language IN ('en', 'fr', 'es', 'ar')),
    CONSTRAINT check_review_audience CHECK (audience IN ('patient', 'health_worker', 'researcher', 'corporate', 'everyone')),
    CONSTRAINT check_review_trust_label CHECK (trust_label IN (
        'verified_health_worker', 'verified_organisation', 'lived_experience',
        'expert_reviewed', 'sponsored', 'automated_feed'
    ))
);

CREATE INDEX IF NOT EXISTS idx_guides_universal ON guides(is_universal_trial_guide);
CREATE INDEX IF NOT EXISTS idx_user_consents_user ON user_consents(user_id, consent_type);
CREATE INDEX IF NOT EXISTS idx_experience_reviews_trial ON experience_reviews(trial_id);

-- 3. The universal guides -----------------------------------------------------------
-- Added here because existing databases never run seed.py. Reviewers are named per database.
INSERT INTO guides (title, slug, body_markdown, reading_time_mins, is_universal_trial_guide, patient_coauthored, last_reviewed_at)
VALUES
('What informed consent means', 'informed-consent', $guide$Informed consent means that you agree to join a study only after you understand what it involves. It is more than a signature on a form. It is a conversation that starts before you join and carries on for as long as you take part.

## What you should be told

Before you decide, the study team should explain in words you understand:

- why the study is being done
- what will happen to you, how many visits there are and how long it lasts
- the known risks and discomforts, and any possible benefits
- the other choices you have, including not joining
- how your personal information will be protected
- who to contact with questions or complaints
- whether there are costs, and whether travel or time is paid back

## Taking your time

You can take the information home, read it again and talk it over with family, friends or someone you trust. You can ask the same question more than once. If the form is not in a language you read well, ask for one that is, or for someone to explain it to you. If reading is difficult, the team should go through it with you, and an independent witness may be present.

Nobody should rush you, pressure you or promise that the study will help you. A study is research: its purpose is to answer a question, and the answer is not yet known.

## Children and others who need support

When a child or an adult who cannot decide alone is invited, a parent or legal representative is asked to give permission. Where possible, the person taking part is also asked whether they agree.

## Changing your mind

Consent is not permanent. You can stop taking part at any time, without giving a reason, and your usual care should not suffer because of it. Ask what happens to information and samples already collected, and whether any final check-up is advised for your safety.

If something new is learned during the study that could affect your choice, the team should tell you and ask whether you still want to continue.

Talk to your health worker before making decisions about your care or a trial.
$guide$, 3, TRUE, FALSE, NOW()),
('What a placebo is', 'placebo', $guide$A placebo is something that looks like the treatment being studied but does not contain the active medicine. It might be a tablet, an injection or a liquid that looks, and often tastes, the same.

## Why some studies use one

People can feel better or worse for many reasons: the passing of time, extra attention from health workers, or what they expect to happen. To find out what a new treatment itself does, researchers compare a group that receives it with a group that does not. A placebo helps make the two groups as alike as possible.

## How people are placed in groups

In many studies, a computer decides by chance which group you join. This is called randomisation. Often you do not know which group you are in, and sometimes the study staff do not know either. This is called blinding. It helps stop hopes and expectations from changing the results. The information can be found quickly if it is needed for your safety.

## What this means for you

If a study uses a placebo, you must be told before you agree to join, including your chance of receiving it. You might not receive the new treatment at all.

A placebo does not always mean no care. In many studies everyone continues to receive the usual recommended care, and the placebo or new treatment is added to it. In other studies the new treatment is compared with an existing one, and no placebo is used. Ethics rules limit when a placebo can be used, especially when a proven treatment exists.

## Questions you could ask

- Is there a placebo in this study?
- What is my chance of receiving it?
- Will I still get my usual care?
- Will I be told which group I was in, and when?
- What happens if my health gets worse while I am taking part?
- After the study ends, can people in the placebo group receive the treatment if it is found to work?

It is fine to decide that a study with a placebo is not for you. Saying no should not change the care you normally receive.

Talk to your health worker before making decisions about your care or a trial.
$guide$, 3, TRUE, FALSE, NOW()),
('Your rights as a trial participant', 'participant-rights', $guide$Joining a study does not mean giving up your rights. Clinical research is expected to follow ethical rules that protect the people who take part.

## Your choice is voluntary

You decide whether to join. You can say no, and you can leave later, without giving a reason. Neither choice should affect the care you are normally entitled to. Nobody, including a health worker, employer or family member, should force you.

## You have the right to information

You should receive a clear explanation of the study in a language you understand, and a copy of the consent form to keep. You can ask questions at any time. If researchers learn something new that could change your decision, they should tell you.

## Your safety comes first

An ethics committee, sometimes called an institutional review board, should approve the study before it starts. It checks that the risks are reasonable and that participants are treated fairly. Many studies also need approval from a national medicines regulator. The team should watch your health during the study and tell you what to do if you feel unwell. You may be taken out of the study if continuing is not safe for you.

## Your privacy

Your personal information should be kept confidential. Study records usually use a code in place of your name. Ask who can see your information, how long it is kept and whether it may be used for other research.

## Costs, payment and harm

Ask whether anything will cost you money. Some studies repay travel costs or pay for your time. Payment should never be so large that it pushes you to accept risks. Ask what care and compensation are available if you are harmed because of the study.

## Raising a concern

You should be given a contact for the study team and, separately, for the ethics committee. You can use them to ask questions or make a complaint. You should not be treated worse for speaking up.

## After the study

You can ask how and when you will hear about the results, and what care will be available once your part ends.

Talk to your health worker before making decisions about your care or a trial.
$guide$, 3, TRUE, FALSE, NOW()),
('Questions to ask before you join a trial', 'questions-to-ask', $guide$It is normal to have questions before joining a study. Write them down, take them with you, and bring someone you trust if that helps. Ask again if an answer is not clear.

## About the study

- What question is this study trying to answer?
- Who is paying for it, and who is running it?
- Has an ethics committee approved it?
- What is already known about what is being tested?

## About what happens to you

- What will I need to do that I would not do otherwise?
- How many visits are there, how long does each one take, and how long is the whole study?
- Which tests or procedures are involved?
- Will I be placed in a group by chance? Is there a placebo?
- Do I have to stop or change any medicine I take now?

## About risks and benefits

- What are the known risks and side effects?
- Who do I contact if I feel unwell, including at night or at weekends?
- What could I gain, and what happens if I gain nothing?
- What other choices do I have?

## About time, money and daily life

- Will it cost me anything?
- Is travel repaid, and how soon?
- Will I need time off work or help with childcare?
- Can the visits fit around my week?

## About your information

- Who will see my records and samples?
- How will my name be protected?
- Will anything be sent to another country or used in later research?

## About stopping and afterwards

- Can I leave at any time, and what happens if I do?
- What care will I have when the study ends?
- Will I be told the results, in words I can understand?

## Before you sign

Take the consent form home if you can. You do not have to decide on the same day. If something worries you, say so. A good study team welcomes questions, and saying no is always an acceptable answer.

Talk to your health worker before making decisions about your care or a trial.
$guide$, 3, TRUE, FALSE, NOW())
ON CONFLICT (slug) DO NOTHING;
