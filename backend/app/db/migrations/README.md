# Migrations

Each `.sql` file here runs **once** per database, in number order, when the backend starts. `schema_migrations` records what was applied. The code is in `app/db/migrate.py`.

## Adding one

1. Name it with the next number you were given: `009_topics.sql` (3 digits, lowercase, underscores).
2. Make the same change in `schema.sql` (and `indexes.sql`, `seed.py` if needed), so new databases match.
3. Use `IF NOT EXISTS` for tables, columns and indexes. A new database gets `schema.sql` first and then every migration.
4. For a list of allowed values, drop the old constraint and add the new one.

## Rules

- **Never edit a migration that is already on `main`.** It won't run again; you only get a warning in the logs. Write a new one.
- **Two files can't share a number.** The backend refuses to apply any migration until one is renumbered.
- A lower number merged later is still applied, so we don't have to merge in order.
- If one fails, it is rolled back and the ones after it wait. The backend still starts, and the log says which file failed and why.

## Numbers

| Numbers | Who |
|---|---|
| 001 to 008 | Applied before run-once tracking. 006 and 007 were two files each and are now one each |
| 009 to 011 | Gideon |
| 012 to 014 | Philip |
| 015 | Philip (Security portal) |
| 016 | Philip (Privacy settings) |
| 017 | Philip (Staff area) |
| 018 | Philip (Staff logins) |
| 019 | Philip (Staff departments) |
| 020 | Philip (Staff agreements) |
| 021 | Philip (Staff role Lead) |
| 022 | Philip (Staff tasks and check-ins) |
| 023 | Philip (Staff role Management) |
| 024 | Philip (Staff onboarding checklist) |
| 025 | Philip (Staff leaving) |
| 026 | Philip (Staff news) |
| 027 | Philip (Staff calendar) |
| 028 | Philip (Staff handbook and links) |
| 029 | Philip (Staff emails) |
| 030 | Philip (Staff import) |
| 031 | Philip (Staff fundraising list) |
| 032 | Philip (Staff meeting notes) |
| 033 | Philip (Staff projects) |
| 034 | Philip (Staff board room) |
| 035 | Philip (Staff polls) |
| 036 | Philip (Staff learning) |
| 037 | Philip (Posts wait for approval) |
| 038 | Philip (Code of Conduct) |
| 039 | Philip (Event recordings) |
| 040 | Philip (Why an event was cancelled) |
| 041 | Philip (Communities with a space of their own) |
| 042 | Philip (Events and resources of one community) |
| 043 | Philip (Committees inside a community) |
| 044 | Philip (Working groups and their chat) |
| 045 | Philip (Sharing between communities) |
| 046 | Philip (People directory) |
| 047 | Philip (Files in chats, community banners) |
| 048 | Philip (Private calendar links) |
| 049 | Philip (Mentions in discussions, event reminders) |
| 050 | Philip (Following a discussion, reactions, files in posts) |
| 051 | Philip (Asking for a community, sections of a community) |
| 052 | Philip (Joint spaces of two or more communities) |
| 053 | Philip (More details of events and resources) |
| 054 | Philip (Warnings and mutes in a community, guests with a last day) |
| 055 | Philip (Chat of a whole community, group chats of members, quiet chats) |
| 056 | Philip (What the daily backup did) |
| 057 | Philip (The invented trials of seed.py say that they are samples) |
| 058 | Philip (Search and topics together with the communities) |
| 059 | Philip (The first three topics, and their trials) |
| 060 | Philip (Topics that are a draft or hidden) |
