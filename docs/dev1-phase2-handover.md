# Developer 1, Phase 2: notes for Philip and the admin

Branch: `dev-1-phase2`. Design: `docs/specs/2026-12-29-dev1-phase2-design.md`. Plan: `docs/plans/2026-12-29-dev1-phase2.md`.

This file lists what the rest of the team needs to know before this branch is merged: database steps, hosting settings, and the places where this work touches Developer 2's code. It is updated as the remaining work lands.

## Status

| Milestone | What | State |
|---|---|---|
| 1.1 | Topics, the 4 tags, Topic pages, shared block cards (migration 009) | Done |
| 1.2 | Trial page in 5 layers, guides, experience reviews, link out to the trial team (migration 010) | Done |
| 1.3 | Search index and translation cache (migration 011) | Done |
| 1.3 | Search API `GET /api/v1/search` | Done |
| 1.3 | DeepL translation `GET /api/v1/translate` | Done |
| 1.3 | VOCHE brand: logo, favicon, blue primary colour, Montserrat headings | Done |
| 1.3 | Search box, Main Door home page, English/French/Spanish/Arabic with right-to-left Arabic | Still to do |
| 1.4 | Queued until 1.1 to 1.3 are accepted | Not started |

## For the admin: database and hosting

### Migrations 009, 010 and 011

- They run on their own when the backend starts, once each, through `schema_migrations`. Numbers 009 to 011 were reserved for this work. A database that already has Philip's 012 to 016 still gets 009 to 011 on the next start.
- Each one is applied in a single transaction: it either fully applies or not at all. If one fails, the backend log says which, and the ones after it wait.
- Do not edit 009, 010 or 011 after they have run anywhere. A change goes in a new migration.
- 010 inserts the 4 guides every trial shows (informed consent, placebo, participant rights, questions to ask), so hosted databases get them without running the seed.

### Postgres extensions

- 011 uses two extensions: `unaccent` (search ignores accents, so "tuberculose" finds "Tuberculose") and `pg_trgm` (search tolerates typos, so "malria" finds "Malaria").
- If the database role cannot create them, 011 still applies and logs a warning in the Postgres server log. Search then works without accent matching, or without typo matching.
- To get full search, allow both extensions on the hosted database: `CREATE EXTENSION IF NOT EXISTS unaccent; CREATE EXTENSION IF NOT EXISTS pg_trgm;`
- If `unaccent` is enabled after 011 has already run, rebuild the search index once:
  `SELECT index_search_block(block_type, block_id) FROM search_source(NULL, NULL);`
- Note: `schema.sql` on `main` already creates `pg_trgm` without a fallback, so setting up a brand-new database from `schema.sql` needs `pg_trgm` regardless of this branch.

### Settings to add in hosting (Render, backend)

| Setting | Value | Without it |
|---|---|---|
| `DEEPL_API_KEY` | The DeepL API key (free tier: 500,000 characters a month) | Pages show the original text; nothing breaks |
| `DEEPL_API_URL` | `https://api-free.deepl.com/v2/translate` for the free tier, `https://api.deepl.com/v2/translate` for a paid plan | Defaults to the free-tier address |

`backend/.env.example` lists both, empty. No other new settings, and no new frontend settings.

After adding the key, open one translated guide and check that its links still work: DeepL was not reachable while this was built, so Markdown links were only tested against a stand-in.

How translation behaves:
- Only published content is translated, and each result is saved, so each text is sent to DeepL once per language (again only if the text is edited). There is no rate limit on the endpoint for that reason.
- If DeepL is slow, out of quota or down, pages show the original text. The database connection is released while waiting for DeepL, so a slow DeepL does not slow the rest of the site.
- Reviews are written without a language tag, so DeepL detects each review's language. Without a key, a review keeps the language saved with it, which is English by default.
- Saved translations live in `translations_cache`. For reviews, `translated_text` starts with the detected language and a line break; read it through `translation_service.translate_fields`, not directly.

## For Philip: where this work touches Developer 2's code

Every change below is an addition; nothing of yours was removed or reworked.

- **`trials` is `clinical_trials`.** The database document calls the table `trials`; this work extends the existing `clinical_trials` table instead of adding a new one.
- **Shared contract (`docs/contracts/shared-blocks.md`, `test_shared_blocks.py`).** `guide` and `experience_review` are now reportable: one `REPORTABLE` entry each in `moderation_model.py` and one `CONTENT_FILTERS` line each in `ModerationQueue.tsx`. The contract's example now uses `story`, because `guide` stopped being a free name.
- **Moderation decisions (`moderation_service.py`, `ModerationQueue.tsx`).** Hide and Delete work on the two new types: a review becomes hidden or removed (Restore publishes it again); a guide is archived. Approving a report never changes a guide's status. The queue shows archive wording for guides.
- **Flagging rules (`moderation_rules.py`).** Three new rules flag described side effects ("I had a high fever after the second visit") and stop-treatment advice ("stop your pills"). They flag only and never hide anything, but they also run on posts and requests. Known false flags are listed in the final review notes, for example "You don't need to stop your treatment".
- **Audit log (`admin_service.py`, `system.py`, `AuditPanel.tsx`, `adminService.ts`).** New categories `topic` and `guide`. Every new staff route records its action and is listed in `RECORDED_AS`, so `test_acceptance_dev2::test_a_new_staff_route_must_say_what_it_records` passes.
- **Requests page (`Requests.tsx`).** Reads `?topic_id=` from the address and passes it to the existing list call, so "See all" on a Topic page opens the filtered list. It also returns to page 1 when the topic changes.
- **Requests in search and on Topic pages** are read only through `RequestModel(conn).listed(...)` with `audiences_for(user)`; visitors see `everyone` requests only.
- **Brand colour, site-wide (`index.css`, `ThemeContext.tsx`).** The primary colour is now the VOCHE blue on every page, yours included. Text and buttons use a darker blue (6.06:1 on white; 8.16:1 in dark mode); `#0096FF` is kept for the logo and large accents. `ThemeContext` used to set an emerald `--primary` inline for everyone, which hid `index.css`; it now sets colours inline only for a member who picked their own, so custom colours still work. `--secondary` and `--accent` are still set inline for everyone, so editing them in `index.css` has no effect.
- **Logo.** `Navigation.tsx` shows `frontend/src/assets/brand/` logos (full colour in light mode, reversed in dark), and the old `ida.webp` logo is no longer used.
- **Seen on your pages, not changed:** the "Post a Request" button on the Requests banner is slate on blue and hard to read, and the Messages page has very tight side padding on phones.

## After the merge with `dev-2-phase2`

- **Database.** Events can be in any language, or in none (migration 053), so 009 and 011 no longer force one of the four. Migration 058 does the same for a database that ran the earlier versions, and keeps the events of a community out of the search and the topic pages, unless they are shared with all of VOCHE.
- **Topics.** Migration 059 adds HIV, Malaria and Tuberculosis and links their trials. The daily import links each new trial once.
- **Trials.** The list is paged by the server. An imported trial has no "Connect with Trial" button, because nobody on VOCHE gets the request: "Contact the trial team" opens its page in the register.
- **Logo and colours.** One logo component is left, `components/ui/VocheLogo.tsx`, and the colours in `index.css` are the ones of the VOCHE theme document. `PageHeader` has no `variant` any more.
- **Members' data.** Reviews, consents, followed topics and guide reviewers are in "Download my data". Followed topics go when an account is deleted.

## Test baseline

`main` has 71 backend tests that fail or error locally (most need Redis or outside services). This branch has the same 71 and no others; the list is checked by test name after each task.
