# Developer 1, Phase 2: Topics, the 5-layer trial page, Main Door, search and 4 languages

Status: approved approach, design for review. Owner: Gideon Okanlawon. Branch: `dev-1-phase2`.
Source: "Full Gap Analysis & Developer 1 Work Plan" (Milestones 1.1 to 1.3) and the
"Complete Database Architecture & Schema Specification" (reference only).

## 1. Why

VOCHE is pivoting to a neutral, topic-centred health marketplace. VOCHE does not run its own trial
search engine: it wraps external trials in plain-language context, guides and reviews from people who
took part, and links out to Esperity or the public registry. Developer 1 builds the parts a patient
walks through. Success is the acceptance journey in section 9: a visitor with no account searches a
condition, opens its Topic page, opens a Trial, checks eligibility, reads a Guide, reads reviews and
clicks out to Esperity.

## 2. Scope

In scope: Milestone 1.1 (migration 009), 1.2 (migration 010) and 1.3 (migration 011).

Not in scope:
- Milestone 1.4 (groups, HealthFund Hub, IDPJ outputs, stories, questions, multi-calendar). Queued after acceptance.
- Anything Developer 2 (Philip) owns: requests, organisations, messaging, connections, the security portal,
  trust labels and reports (`docs/contracts/shared-blocks.md`), user types and audiences, migrations 012 to 016.
- Renaming `clinical_trials` to `trials`, or any other table from the database document that this work does not need.

Anti-goals (a failure even if it works):
- A page that needs an account to answer "is this trial for me?".
- A review form that invites comments on whether the treatment worked.
- A dead-end empty state: every empty list says why and offers the next step.
- Restyling `TrustBadge` or `ReportButton`, or writing a second report endpoint.

## 3. Constraints

- Stack as today: FastAPI with raw asyncpg, Pydantic v2, PostgreSQL 16, React 18 + Vite + TS + Tailwind v4, TanStack Query, axios `apiClient`, sonner toasts.
- Migrations run once each and are recorded in `schema_migrations` (`backend/app/db/migrations/README.md`).
  Only numbers 009, 010 and 011 are mine. Every change is mirrored in `schema.sql`, `indexes.sql` and `seed.py`.
  Tables, columns and indexes use `IF NOT EXISTS`; allowed values use `VARCHAR + CHECK`.
- Shared contract (`docs/contracts/shared-blocks.md`): tags are validated by `BlockTags` / `BlockLabels`
  (`backend/app/schemas/blocks.py`), mirrored in `frontend/src/types/blocks.ts`. Trust labels are set by the
  platform, never by the user, and shown with `TrustBadge`. Reports go through `POST /api/v1/moderation/reports`;
  each new reportable table adds one `REPORTABLE` entry in `moderation_model.py` and one `CONTENT_FILTERS`
  line in `ModerationQueue.tsx`.
- Users: 9 user types in `users.user_type`; audience is the generated column `users.audience`
  (`core/roles.py`); `users.platform_role` is `user`, `security` or `admin`. Country is free text in `users.country`.
- Requests (Philip): listed with `GET /api/v1/requests?topic_id=&place=&language=&q=`, which already hides what
  the member may not see. Requests keep their own `topic_ids UUID[]` column.
- Tailwind v4 does not load `tailwind.config.ts`; theme colours are used through `hsl(var(--…))` or the helper
  classes in `index.css`. The project's own tokens and components win over any reference.
- Hosting: Vercel (frontend), Render (backend). Keys are added in hosting by the admin, never committed.
- Commits are authored by Gideon Okanlawon and never mention AI.

## 4. Approaches considered

| Decision | Options | Picked and why |
|---|---|---|
| Where the new trial fields go | A. Extend `clinical_trials`. B. New `trials` table per the database document. | **A.** Referrals, consent, alerts, managers, sync and Philip's trial reports all use `clinical_trials`; B rewrites them before anything new ships. The database document gets a note. |
| Topic tags on my blocks | A. `block_topics` link table. B. `topic_ids UUID[]` per table, like requests. | **A.** Named by the database document and the shared contract. Requests keep their array and are read through Philip's listing. |
| Search | A. `global_search_index` table kept current by triggers. B. Live query across tables. | **A.** One fast, typo-tolerant query (`pg_trgm` + full text). Requests are not indexed; they come from Philip's listing so his visibility rules always apply. |
| Content translation | DeepL, Google Cloud Translation, self-hosted LibreTranslate. | **DeepL.** Good French/Spanish/Arabic, free tier of 500,000 characters a month. With no key set, the original text is shown. |
| Who may post an experience review | A. Any signed-in member who says they took part. B. Only members enrolled through VOCHE. | **A.** Most trials are external, so B would leave Layer 3 empty. VOCHE enrolments are marked. |
| Delivery | One PR at the end, or one PR per milestone. | **One PR per milestone**, one commit per task. |

## 5. Data model (migrations 009, 010, 011)

### 009_topics_and_tags.sql
- `topics`: `id UUID PK DEFAULT gen_random_uuid()`, `name VARCHAR(150) NOT NULL`, `slug VARCHAR(120) UNIQUE NOT NULL`,
  `topic_type VARCHAR(20) NOT NULL CHECK (condition, theme)`, `plain_summary TEXT NOT NULL`, `key_facts JSONB NOT NULL DEFAULT '[]'`
  (list of short strings), `lead_group_id UUID NULL` (no foreign key: `groups` is Milestone 1.4), `is_featured BOOLEAN DEFAULT false`,
  the 4 tags (`place_codes TEXT[] DEFAULT '{}'`, `language`, `audience`), `created_at`, `updated_at`. Index on `topic_type`, `is_featured`.
- `block_topics`: `block_type VARCHAR(30) CHECK (trial, guide, experience_review, topic, event, resource)`, `block_id UUID`,
  `topic_id UUID REFERENCES topics ON DELETE CASCADE`, PK `(block_type, block_id, topic_id)`, index `(topic_id, block_type)`.
  The check list is widened later by a new migration when other blocks join.
- `user_topic_interests`: `(user_id, topic_id)` PK, both cascade, `created_at`. Feeds the signed-in Home.
- Tags on trials: `clinical_trials` gains `place_codes TEXT[] DEFAULT '{}'`, `language VARCHAR(10) DEFAULT 'en'`,
  `audience VARCHAR(20) DEFAULT 'patient'`, `trust_label VARCHAR(40) DEFAULT 'automated_feed'` (all with the contract's CHECKs).
  Existing rows: `place_codes` filled from `countries` through a country-name to ISO lookup in the migration.
- Events gain the same 4 tags (Topic Hub and Main Door show public events). Events stay Philip's for approvals; I only add columns.

### 010_trial_layers_guides_reviews.sql
- `clinical_trials` gains: `registry_source VARCHAR(30) DEFAULT 'manual' CHECK (manual, esperity, clinicaltrials_gov, ctis, ictrp)`,
  `plain_summary TEXT`, `visits_and_time TEXT`, `costs_and_compensation TEXT`, `external_contact_url TEXT`,
  `lay_results_summary TEXT`, `sponsor_completion_record JSONB`, `reviewed_by UUID REFERENCES users ON DELETE SET NULL`.
  Contact link rule: `external_contact_url`, else the registry page built from `nct_id`, else Esperity
  (`https://id-alliance.org/clinical-trial`).
- `guides`: as the database document (`title`, `slug`, `body_markdown`, `reading_time_mins`, `is_universal_trial_guide`,
  `language`, `place_codes`, `audience DEFAULT 'patient'`, `trust_label DEFAULT 'expert_reviewed'`, `created_by`, `patient_coauthored`,
  `last_reviewed_at`, `status VARCHAR(20) DEFAULT 'published' CHECK (draft, published, archived)`, `created_at`, `updated_at`).
  `guide_reviewers (guide_id, user_id)` replaces the single `reviewed_by`, because the PDF asks for named reviewers (plural).
- `trial_guides (trial_id, guide_id, display_order)`: guides pinned to one trial. Universal guides
  (`is_universal_trial_guide = true`: informed consent, placebo, participant rights, questions to ask) appear on every trial.
- `user_consents`: exactly as the database document (`consent_type` includes `experience_review`), `IF NOT EXISTS`
  so Philip can reuse it.
- `experience_reviews`: as the database document, plus `enrolled_via_voche BOOLEAN DEFAULT false` (set by the server when the
  author has an `enrolled` referral for that trial). `UNIQUE (trial_id, author_id)`. `trust_label` fixed at `lived_experience`.
- Committee context (Layer 5): no new table. The trial page lists approved events and published resources that share a topic with the trial.
- `REPORTABLE` gains `guide` and `experience_review`.

### 011_search_and_translations.sql
- `CREATE EXTENSION IF NOT EXISTS unaccent`.
- `global_search_index`: `(block_type, block_id)` PK, `title`, `plain_summary`, `trust_label`, `topic_ids UUID[]`, `place_codes TEXT[]`,
  `language`, `audience`, `url TEXT`, `search_vector TSVECTOR`, `updated_at`. GIN on `search_vector`, GIN trigram on `title`.
  Triggers keep it current for `topics`, `clinical_trials` (not Draft), `guides` (published), `experience_reviews` (published), and approved `events`.
  The migration backfills existing rows. Text search uses the `simple` configuration with `unaccent`, so all 4 languages behave the same.
- `translations_cache`: as the database document, unique `(source_table, source_id, field_name, target_lang)`; `source_hash` makes a changed source re-translate.

## 6. API (all under `/api/v1`)

Public endpoints need no login. Personal ordering uses, in order: query params (`place`, `language`, `audience`), then the signed-in
user (`users.country` mapped to a place code, UI language, `users.audience`), then `everyone`.

| Endpoint | Who | What |
|---|---|---|
| `GET /topics`, `GET /topics/{slug}` | Public | List (featured first) and the hub: topic, plus up to 3 each of trials, guides, reviews, requests and events, with a total per block for "See all". Ordered: matching place first, then language, then audience, then newest. |
| `POST /topics`, `PATCH /topics/{id}` | Admin | Create and edit topics. |
| `POST /topics/{id}/follow`, `DELETE …/follow` | Signed in | Interest for the signed-in Home. |
| `PUT /topics/{id}/links` | Admin | Set which trials, guides, events and resources belong to a topic (one list per block type). This is how events and resources get topics without changing Philip's forms. |
| `GET /trials/{id}` (extended) | Public | Adds the layer fields, the contact link, topics and the 4 tags. |
| `PATCH /trials/{id}/layers` | Admin or the trial's manager | Edit plain summary, visits, costs, contact link, lay results, completion record, topics, tags. |
| `GET /trials/{id}/guides` | Public | Universal guides plus pinned ones, in order. |
| `GET /guides`, `GET /guides/{slug}` | Public | Guides with reading time, languages, last reviewed date and named reviewers. |
| `POST /guides`, `PATCH /guides/{id}` | Admin | Create and edit. Reviewers must be verified health workers. |
| `GET /trials/{id}/reviews` | Public | Published reviews, average ratings per dimension, count. |
| `POST /trials/{id}/reviews` | Signed in | One per member per trial. Requires `consent: true`, which writes a `user_consents` row. Side-effect words flag the review for Security (moderation service). |
| `GET /search?q=&place=&language=&audience=` | Public | Results grouped by block (topics, trials, guides, reviews, events, plus requests from Philip's listing), up to 5 per group, with "See all" links. No results: suggested topics plus the trial and guide directories. |
| `GET /translate?source_table=&source_id=&fields=&lang=` | Public | Cached DeepL translation of a block's text fields; returns the original when no key is set or the language matches. |

## 7. Frontend

- `BlockCard` (`components/blocks/BlockCard.tsx`): one card for topics, trials, guides, reviews, requests and events, used in search
  results, topic hubs, directories and related lists. It shows the block kind, title, one-line summary, `TrustBadge`, up to 2 tags
  and one primary action ("View trial", "Read guide"…).
- Topic page (`/topics/:slug`): answer first (plain summary and key facts), then one section per block with 3 cards and "See all", and a
  Follow button. Topics directory at `/topics`.
- Trial page (`/trials/:id`) rebuilt in 5 layers:
  1. **Is this trial for me?** Plain summary, recruiting status, locations, visits and time, costs and compensation, the existing
     eligibility check (works without an account), and one primary button: "Contact the trial team" (opens the external link in a new tab).
     The existing "Start Enrollment" step stays inside the eligibility result for recruiting trials: an eligible patient may still sign the
     digital consent there (it asks them to sign in). It is secondary to "Contact the trial team", which stays the one primary button.
  2. **Before you decide:** linked guides.
  3. **People like you:** review averages, 3 reviews, "See all", and "Share your experience" (sign-in first). The form says, before
     the fields, that reviews are about how the trial was run, not whether the treatment worked.
  4. **Results:** lay summary and sponsor completion record, or a plain "No results yet" with when to expect them.
  5. **Bigger picture:** related events and resources by topic.
  A persistent patient disclaimer ("Talk to your health worker before making decisions") stays on the page. Existing referral,
  consent, save and alert features stay where they are.
- Guides: `/guides` and `/guides/:slug` (Markdown rendered with the existing `react-markdown`).
- Branding (from the VOCHE logo package, `docs/brand/README.md`): the header shows `voche-logo-fullcolour.svg` (reversed version
  in dark mode) at no less than 120 px wide, replacing the IDA logo and the "VOCHE" text; the browser tab uses the VOCHE favicon.
  The theme's primary colour moves from green to the VOCHE blue, through the theme variables in `index.css`, so every page follows.
  `#0096FF` is only used for the logo and large accents; text links and buttons use a darker blue of the same hue that passes AA.
  Coral, teal and purple are accents. Headings use Montserrat ExtraBold (added from Google Fonts with `font-display: swap`);
  body text stays Inter.
- Main Door (`Home.tsx`): neutral VOCHE branding (no IDA logo). Public: what VOCHE is, the search box, featured topics,
  upcoming public events, open requests. Signed in: a feed from followed topics, the member's upcoming registered events, and requests
  matching their audience and place. No forums on either.
- Global search: one search box in `Navigation.tsx` on every page, opening `/search?q=`.
- Languages: `react-i18next` with `en`, `fr`, `es`, `ar` JSON files for interface text; the language picker in the navigation; Arabic
  sets `dir="rtl"` and `lang` on `<html>`. New and touched components use logical Tailwind classes (`ms-*`, `me-*`, `ps-*`, `pe-*`,
  `start-*`, `end-*`). Portuguese is removed from `utils/languages.ts`. Translated content shows "Translated · Show original".
  Content is translated on detail pages only (topic summary and key facts, trial layers, guide body, reviews shown on a trial page);
  cards in lists show the source text with its language tag, so a list never costs one DeepL call per card. When DeepL has no key,
  errors, or the monthly quota is used up, the original text is shown quietly and the failure is logged.
- References: Mobbin patterns for the topic hub, trial page, search results and review form; adapted to the project's own components.

**Starter pages** (acceptance 4 and 6): Main Door (Home), Navigation and search box, Search results, Topics directory and Topic page,
Trial page, Guides directory and Guide page, and the review form. Other existing pages are not reworked for RTL or accessibility.

## 8. Calls left to the builder

Seed content (3 topics, the 4 universal guides, sample reviews), file and component names inside these folders, the side-effect word
list (start from the moderation service's), exact ranking weights, and which existing pages gain logical classes (only the ones a task touches).

Calls made in this design (check them): admins create topics and guides, and link events and resources to topics from the topic's admin edit;
the theme's primary colour changes site-wide, Philip's pages included (he is told in the PR);
resources get no place, language or audience columns (they are linked by topic only); content is translated on detail pages only; reviewers must be verified health workers; `lead_group_id`
has no foreign key until groups exist; Layer 5 reuses events and resources instead of a committee table; place for signed-in members comes
from `users.country`.

## 9. Acceptance criteria

1. With no account: search "HIV" from any page, see grouped results, open the HIV topic, open a trial, run the eligibility check,
   open a linked guide, read the trial's reviews, and click "Contact the trial team" to the external page.
2. Every topic, trial and guide page shows its answer at the top, at most 3 items per related section with "See all", ordered by place,
   language and audience (tested by API ordering tests).
3. A signed-in member can post one review per trial after giving consent; a review mentioning a side effect appears in the Security queue;
   a review can be reported; text about efficacy is discouraged in the form copy.
4. Switching to Arabic turns the interface right-to-left with no overlapping or mirrored-wrong layout on the starter pages; "Show original"
   restores the source text; with no DeepL key the original shows and nothing errors.
5. A search with no matches shows suggestions, never an empty page.
6. The starter pages pass WCAG 2.2 AA contrast and keyboard checks, and load on a throttled "Slow 4G" profile without layout breaking.
7. Backend tests cover each endpoint's rules; the full suite shows no new failures against `main`.
