"""Search: the index kept by triggers (migration 011), GET /search, and the translation cache."""

import asyncio
import re

import asyncpg
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.models import search_model
from app.models.guide_model import GuideModel
from app.models.topic_model import TopicModel
from app.services.ordering import Viewer
from app.tests.test_clinical_phase2 import trial
from app.tests.test_reviews import member
from app.tests.test_topics import event, link, open_request, run, topic

MIGRATION = MIGRATIONS_DIR / "011_search_and_translations.sql"


async def entry(block_id):
    async with PostgresDB.get_pool().acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM global_search_index WHERE block_id = $1", block_id
        )
    return dict(row) if row else None


async def finds(block_id, words):
    return bool(
        await run(
            "SELECT 1 FROM global_search_index WHERE block_id = $1 "
            "AND search_vector @@ plainto_tsquery('simple', search_unaccent($2))",
            block_id,
            words,
        )
    )


async def guide(slug, status="published", title="Placebo basics"):
    return str(
        await run(
            "INSERT INTO guides (title, slug, body_markdown, status) "
            "VALUES ($1, $2, '## Heading\n\nA first plain line.', $3) RETURNING id",
            title,
            slug,
            status,
        )
    )


async def user(email, user_type="patient", verified=False):
    return str(
        await run(
            "INSERT INTO users (email, display_name, user_type, is_verified) VALUES ($1, 'Ada', $2, $3) RETURNING id",
            email,
            user_type,
            verified,
        )
    )


async def review(trial_id, status="published", text="The team explained every visit."):
    author = await user(f"{status}-{trial_id}@example.com")
    consent = await run(
        "INSERT INTO user_consents (user_id, consent_type, version, granted) "
        "VALUES ($1, 'experience_review', 'v1', TRUE) RETURNING id",
        author,
    )
    return str(
        await run(
            "INSERT INTO experience_reviews (trial_id, author_id, consent_id, overall_rating, review_text, moderation_status) "
            "VALUES ($1, $2, $3, 4, $4, $5) RETURNING id",
            trial_id,
            author,
            consent,
            text,
            status,
        )
    )


# ---------------------------------------------------------------- trials


async def test_new_trial_enters_index(setup_test_db):
    trial_id = await trial("Étude sur le paludisme")
    found = await entry(trial_id)
    assert (found["block_type"], found["title"], found["url"]) == (
        "trial",
        "Étude sur le paludisme",
        f"/trials/{trial_id}",
    )
    assert (
        found["place_codes"],
        found["language"],
        found["audience"],
        found["trust_label"],
    ) == (["KE"], "en", "patient", "automated_feed")
    assert found["topic_ids"] == []
    assert await finds(trial_id, "etude PALUDISME")


async def test_an_edit_reaches_the_index(setup_test_db):
    trial_id = await trial("A study")
    await run(
        "UPDATE clinical_trials SET summary = 'Registry words' WHERE trial_id = $1",
        trial_id,
    )
    assert (await entry(trial_id))["plain_summary"] == "Registry words"
    await run(
        "UPDATE clinical_trials SET title = 'Sleep study', plain_summary = 'Easy words' "
        "WHERE trial_id = $1",
        trial_id,
    )
    found = await entry(trial_id)
    assert (found["title"], found["plain_summary"]) == ("Sleep study", "Easy words")
    assert await finds(trial_id, "sleep easy")


async def test_trial_back_to_draft_leaves_index(setup_test_db):
    trial_id = await trial("A study")
    await run(
        "UPDATE clinical_trials SET status = 'Draft' WHERE trial_id = $1", trial_id
    )
    assert await entry(trial_id) is None
    await run(
        "UPDATE clinical_trials SET status = 'Recruiting' WHERE trial_id = $1", trial_id
    )
    assert await entry(trial_id)


async def test_drafts_and_deleted_rows_are_not_indexed(setup_test_db):
    draft = await trial("Draft study", status="Draft")
    assert await entry(draft) is None
    trial_id = await trial("A study")
    review_id = await review(trial_id)
    await run("DELETE FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert await entry(trial_id) is None and await entry(review_id) is None


async def test_topic_tags_follow_the_links(setup_test_db):
    hiv, tb = await topic("hiv"), await topic("tb")
    trial_id = await trial("A study")
    review_id = await review(trial_id)
    await link(hiv, "trial", trial_id)
    await link(tb, "trial", trial_id)
    for block in (trial_id, review_id):
        assert sorted(map(str, (await entry(block))["topic_ids"])) == sorted([hiv, tb])
    await run("DELETE FROM topics WHERE id = $1", tb)
    for block in (trial_id, review_id):
        assert [str(t) for t in (await entry(block))["topic_ids"]] == [hiv]
    assert await entry(tb) is None


# ---------------------------------------------------------------- topics, guides, reviews, events


async def test_topic_is_indexed_and_tagged_with_itself(setup_test_db):
    hiv = await topic("hiv")
    found = await entry(hiv)
    assert (
        found["block_type"],
        found["title"],
        found["plain_summary"],
        found["url"],
    ) == ("topic", "HIV", "About it.", "/topics/hiv")
    assert [str(t) for t in found["topic_ids"]] == [hiv]


async def test_unpublished_guide_not_indexed(setup_test_db):
    draft, archived = await guide("draft", "draft"), await guide("old", "archived")
    assert await entry(draft) is None and await entry(archived) is None
    guide_id = await guide("placebo")
    found = await entry(guide_id)
    assert (found["block_type"], found["url"], found["plain_summary"]) == (
        "guide",
        "/guides/placebo",
        "A first plain line.",
    )
    for status in ("archived", "published", "draft"):
        await run("UPDATE guides SET status = $2 WHERE id = $1", guide_id, status)
        assert bool(await entry(guide_id)) == (status == "published")


async def test_guide_trust_label_needs_a_verified_reviewer(setup_test_db):
    guide_id = await guide("placebo")
    assert (await entry(guide_id))["trust_label"] is None
    doctor = await user("doc@example.com", "healthcare_professional", verified=True)
    await run(
        "INSERT INTO guide_reviewers (guide_id, user_id) VALUES ($1, $2)",
        guide_id,
        doctor,
    )
    assert (await entry(guide_id))["trust_label"] == "expert_reviewed"
    await run("UPDATE users SET is_verified = FALSE WHERE id = $1", doctor)
    assert (await entry(guide_id))["trust_label"] is None
    await run("UPDATE users SET is_verified = TRUE WHERE id = $1", doctor)
    await run("DELETE FROM guide_reviewers WHERE guide_id = $1", guide_id)
    assert (await entry(guide_id))["trust_label"] is None


async def test_review_is_indexed_only_while_published(setup_test_db):
    trial_id = await trial("A study")
    review_id = await review(trial_id)
    found = await entry(review_id)
    assert (
        found["block_type"],
        found["title"],
        found["url"],
        found["trust_label"],
    ) == (
        "experience_review",
        "Review of A study",
        f"/trials/{trial_id}#reviews",
        "lived_experience",
    )
    assert found["plain_summary"] == "The team explained every visit."
    for status in ("hidden", "published", "removed"):
        await run(
            "UPDATE experience_reviews SET moderation_status = $2 WHERE id = $1",
            review_id,
            status,
        )
        assert bool(await entry(review_id)) == (status == "published")


async def test_review_follows_its_trial(setup_test_db):
    trial_id = await trial("A study")
    review_id = await review(trial_id)
    await run(
        "UPDATE clinical_trials SET title = 'New name' WHERE trial_id = $1", trial_id
    )
    assert (await entry(review_id))["title"] == "Review of New name"
    await run(
        "UPDATE clinical_trials SET status = 'Draft' WHERE trial_id = $1", trial_id
    )
    assert await entry(review_id) is None
    await run(
        "UPDATE clinical_trials SET status = 'Active' WHERE trial_id = $1", trial_id
    )
    assert await entry(review_id)


async def test_only_events_the_public_hub_lists_are_indexed(setup_test_db):
    for hidden in (
        await event("Pending", approval="pending"),
        await event("No", approval="rejected"),
        await event("Off", status="cancelled"),
        await event("Past", days=-1),
    ):
        assert await entry(hidden) is None
    event_id = await event("Malaria webinar")
    found = await entry(event_id)
    assert (
        found["block_type"],
        found["url"],
        found["plain_summary"],
        found["trust_label"],
    ) == ("event", f"/events/{event_id}", "Talk.", None)
    await run("UPDATE events SET status = 'cancelled' WHERE event_id = $1", event_id)
    assert await entry(event_id) is None


async def test_only_changes_to_indexed_columns_rewrite_an_entry(setup_test_db):
    event_id, trial_id = await event("Webinar"), await trial("A study")
    before = [(await entry(block))["updated_at"] for block in (event_id, trial_id)]
    await run("UPDATE events SET participants = participants + 1, updated_at = NOW() WHERE event_id = $1", event_id)
    await run("UPDATE clinical_trials SET enrollment = enrollment + 1, last_updated = NOW() WHERE trial_id = $1", trial_id)
    assert [(await entry(block))["updated_at"] for block in (event_id, trial_id)] == before
    # countries rewrites place_codes in a BEFORE trigger, which UPDATE OF place_codes alone would miss
    await run("""UPDATE clinical_trials SET countries = '["Uganda"]' WHERE trial_id = $1""", trial_id)
    assert (await entry(trial_id))["place_codes"] == ["UG"]


async def test_the_index_holds_what_the_public_listings_show(setup_test_db):
    hiv = await topic("hiv")
    shown, withdrawn = await trial("Shown"), await trial("Withdrawn", status="Draft")
    for block_type, ids in (
        ("trial", (shown, withdrawn)),
        ("guide", (await guide("live"), await guide("draft", "draft"), await guide("old", "archived"))),
        ("event", (await event("Next"), await event("Pending", approval="pending"), await event("No", approval="rejected"),
                   await event("Off", status="cancelled"), await event("Past", days=-1))),
    ):
        for block_id in ids:
            await link(hiv, block_type, block_id)
    for trial_id, status in ((shown, "published"), (shown, "hidden"), (shown, "removed"), (withdrawn, "published")):
        await review(trial_id, status, text=f"{status} review")

    async with PostgresDB.get_pool().acquire() as conn:
        indexed = {}
        for row in await conn.fetch("SELECT block_type, block_id FROM global_search_index"):
            indexed.setdefault(row["block_type"], set()).add(str(row["block_id"]))
        model = TopicModel(conn)
        public = {"topic": {str(t["id"]) for t in await model.listed()}}
        for block_type in ("trial", "guide", "experience_review", "event"):
            section = await model.linked_blocks([hiv], block_type, Viewer(None, None, None), limit=100)
            public[block_type] = {str(item.id) for item in section.items}
        guides = {str(g["id"]) for g in await GuideModel(conn).listed(Viewer(None, None, None))}
    assert all(public.values()) and indexed == public
    assert indexed["guide"] == guides


# ---------------------------------------------------------------- without unaccent

async def test_search_still_indexes_without_the_unaccent_extension(setup_test_db):
    async with PostgresDB.get_pool().acquire() as conn:
        transaction = conn.transaction()
        await transaction.start()
        try:  # DDL is transactional: the extension is back after the rollback
            await conn.execute("DROP EXTENSION unaccent")
            trial_id = await conn.fetchval(
                "INSERT INTO clinical_trials (title, disease_area, phase, status, sponsor) "
                "VALUES ('Étude', 'Malaria', 'Phase 2', 'Recruiting', 'S') RETURNING trial_id")
            assert await conn.fetchval("SELECT search_unaccent('Étude')") == "Étude"
            assert await conn.fetchval(
                "SELECT search_vector @@ plainto_tsquery('simple', search_unaccent('étude')) "
                "FROM global_search_index WHERE block_id = $1", trial_id)
        finally:
            await transaction.rollback()
        assert await conn.fetchval("SELECT search_unaccent('Étude')") == "Etude"


# ---------------------------------------------------------------- concurrency


async def test_a_link_added_while_a_trial_is_withdrawn_does_not_bring_it_back(
    setup_test_db,
):
    hiv = await topic("hiv")
    trial_id = await trial("A study")
    pool = PostgresDB.get_pool()
    async with pool.acquire() as withdrawing:
        transaction = withdrawing.transaction()
        await transaction.start()
        await withdrawing.execute(
            "UPDATE clinical_trials SET status = 'Draft' WHERE trial_id = $1", trial_id
        )
        linking = asyncio.create_task(link(hiv, "trial", trial_id))
        await asyncio.sleep(0.3)
        await transaction.commit()
        await linking
    assert await entry(trial_id) is None


# ---------------------------------------------------------------- the migration

def test_schema_and_migration_define_the_same_search_objects():
    def read(path):
        return path.read_text(encoding="utf-8")

    def section(text, first, last):
        return re.search(f"{re.escape(first)}.*?{re.escape(last)}", text, re.DOTALL).group(0)

    db = MIGRATIONS_DIR.parent
    first, newer, schema = read(MIGRATION), read(MIGRATIONS_DIR / "058_search_and_communities.sql"), read(db / "schema.sql")
    # 058 and 060 have newer versions of these two, because of the communities and the topics that aren't public
    for replacing, replaced in (
        (read(MIGRATIONS_DIR / "060_topics_can_wait.sql"), ("CREATE OR REPLACE FUNCTION search_source", "\n$$;")),
        (newer, ("DROP TRIGGER IF EXISTS events_search", "EXECUTE FUNCTION refresh_search_entry('event', 'event_id');")),
    ):
        first = first.replace(section(first, *replaced), section(replacing, *replaced))
    objects = ("-- unaccent and pg_trgm are optional", "EXECUTE FUNCTION refresh_reviewed_guides();")
    assert section(first, *objects) == section(schema, *objects)
    shared = ("CREATE OR REPLACE FUNCTION refresh_shared_event", "EXECUTE FUNCTION refresh_events_of_community();")
    assert section(newer, *shared) == section(schema, *shared)
    indexes = ("CREATE INDEX IF NOT EXISTS idx_search_vector", "gin_trgm_ops);\n    END IF;\nEND $$;")
    assert section(first, *indexes) == section(read(db / "indexes.sql"), *indexes)


async def test_backfill_indexes_existing_rows(setup_test_db):
    hiv = await topic("hiv")
    trial_id = await trial("A study")
    await link(hiv, "trial", trial_id)
    expected = {
        hiv,
        trial_id,
        await guide("placebo"),
        await review(trial_id),
        await event("Webinar"),
    }
    await trial("Draft study", status="Draft")
    await guide("draft", "draft")
    await run("DELETE FROM global_search_index")

    async with PostgresDB.get_pool().acquire() as conn:
        # Safe to run again. With the newer ones, or the tests after this one would use the first version of the search
        for name in (MIGRATION.name, "058_search_and_communities.sql", "060_topics_can_wait.sql"):
            await conn.execute((MIGRATIONS_DIR / name).read_text(encoding="utf-8"))
        rows = await conn.fetch("SELECT block_id FROM global_search_index")
    assert {str(row["block_id"]) for row in rows} == expected
    assert [str(t) for t in (await entry(trial_id))["topic_ids"]] == [hiv]


async def test_translation_cache_holds_one_text_per_field_and_language(setup_test_db):
    insert = (
        "INSERT INTO translations_cache (source_table, source_id, field_name, target_lang, translated_text, source_hash) "
        "VALUES ('guides', $1, 'title', 'fr', 'Bonjour', repeat('a', 64))"
    )
    source = await guide("placebo")
    await run(insert, source)
    with pytest.raises(asyncpg.UniqueViolationError):
        await run(insert, source)


# ---------------------------------------------------------------- GET /search


async def search(client, q=None, headers=None, **params):
    if q is not None:
        params["q"] = q
    res = await client.get("/api/v1/search", params=params, headers=headers or {})
    assert res.status_code == 200, res.text
    return res.json()


def group(body, block_type):
    return next((g for g in body["groups"] if g["block_type"] == block_type), None)


def found(body, block_type):
    return [item["title"] for item in (group(body, block_type) or {}).get("items", [])]


async def test_everyday_query_groups_results(client):
    hiv = await topic("hiv", featured=True)
    kenyan = await trial("HIV prevention injection", disease="HIV")
    await trial("HIV prevention injection", disease="HIV", countries=("Uganda",))
    await trial("Sleep habits in Kenya", disease="Sleep")
    await link(hiv, "trial", kenyan)
    body = await search(client, "  HIV pill trial Kenya ")
    assert body["query"] == "HIV pill trial Kenya"
    assert [g["block_type"] for g in body["groups"]] == ["topic", "trial"]
    assert found(body, "topic") == ["HIV"]
    trials = group(body, "trial")
    assert (trials["label"], trials["total"], trials["see_all_url"]) == ("Trials", 2, None)
    assert trials["items"][0] == {
        "block_type": "trial", "id": kenyan, "title": "HIV prevention injection", "summary": None,
        "url": f"/trials/{kenyan}", "topic_ids": [hiv], "place_codes": ["KE"], "language": "en",
        "audience": "patient", "trust_label": "automated_feed",
    }
    assert body["suggestions"] == []


async def test_blocks_matching_every_word_leave_out_partial_matches(client):
    await trial("Sleeping under nets: what families in rural districts told us about malaria")
    await trial("Malaria vaccine study")
    assert found(await search(client, "malaria vaccine"), "trial") == ["Malaria vaccine study"]


async def test_country_and_filler_words_do_not_narrow_the_matches(client):
    await trial("Malaria trial in Kenya", countries=("Uganda",))
    await trial("Malaria nets")
    for q in ("malaria Kenya", "malaria trials in Kenya"):
        assert found(await search(client, q), "trial") == ["Malaria nets", "Malaria trial in Kenya"]
    # A country alone finds what is there, then what mentions it
    assert found(await search(client, "Kenya"), "trial") == ["Malaria nets", "Malaria trial in Kenya"]


@pytest.mark.parametrize("q", ["trials in Kenya", "Kenya", "clinical trials near me in Kenya", "essais cliniques au Kenya"])
async def test_a_country_alone_finds_the_blocks_placed_there(client, q):
    await trial("HIV prevention", disease="HIV", countries=("Kenya", "Uganda"))
    await trial("Diabetes in adults", countries=("Ghana",))
    body = await search(client, q)
    assert [g["block_type"] for g in body["groups"]] == ["trial"]
    assert found(body, "trial") == ["HIV prevention"]


@pytest.mark.parametrize("q", [
    "studies near me", "how do I join a vaccine study", "where can I join a clinical trial?",
    "comment puis-je participer à une étude", "¿Cómo puedo participar en un estudio?",
])
async def test_filler_and_question_words_match_nothing(client, q):
    await topic("hiv", featured=True)
    trial_id = await trial("How I can join: what to do near me")
    await review(trial_id, text="I can tell you how the team near me does it, and where to join.")
    await guide("join", title="Questions to ask where you can join")
    await open_request(await topic("other"), "Studies near me")
    body = await search(client, q)
    assert body["groups"] == []
    assert len(body["suggestions"]) == 1


async def test_groups_keep_their_order_and_limit(client):
    trial_id = await trial("Zika trial")
    await trial("Zika follow-up")
    await review(trial_id, text="The zika team explained every visit.")
    await topic("zika")
    await guide("zika", title="Zika basics")
    await event("Zika evening")
    await open_request(await topic("other"), "Zika speakers wanted")
    body = await search(client, "zika", limit=1)
    assert [(g["block_type"], g["label"], len(g["items"])) for g in body["groups"]] == [
        ("topic", "Topics", 1), ("trial", "Trials", 1), ("guide", "Guides", 1),
        ("experience_review", "Reviews", 1), ("request", "Requests", 1), ("event", "Events", 1),
    ]
    assert group(body, "trial")["total"] == 2
    assert all(g["see_all_url"] is None for g in body["groups"])


@pytest.mark.parametrize("trigram", [True, False])
async def test_without_pg_trgm_titles_are_matched_by_ilike(client, monkeypatch, trigram):
    monkeypatch.setattr(search_model, "_trigram", trigram)
    await topic("malaria")
    assert found(await search(client, "alari"), "topic") == ([] if trigram else ["MALARIA"])
    assert found(await search(client, "malria"), "topic") == (["MALARIA"] if trigram else [])
    assert found(await search(client, "m%a"), "topic") == []  # not a wildcard
    assert found(await search(client, "m_laria"), "topic") == ([] if not trigram else ["MALARIA"])


async def test_typo_still_matches(client):
    await topic("malaria")
    assert found(await search(client, "malria"), "topic") == ["MALARIA"]


async def test_accents_ignored(client):
    await guide("tb", title="Tuberculose")
    await guide("vih", title="Vivre avec le vih")
    assert found(await search(client, "tuberculose"), "guide") == ["Tuberculose"]
    assert found(await search(client, "Tubérculosé"), "guide") == ["Tuberculose"]
    assert found(await search(client, "VIH!!"), "guide") == ["Vivre avec le vih"]


async def test_nothing_found_gives_suggestions(client):
    await topic("asthma")
    await topic("hiv", featured=True)
    body = await search(client, "zzzzqqq")
    assert body["groups"] == []
    assert [t["slug"] for t in body["suggestions"]] == ["hiv"]


async def test_suggestions_without_featured_topics(client):
    await topic("asthma")
    assert [t["slug"] for t in (await search(client, "zzzzqqq"))["suggestions"]] == ["asthma"]


@pytest.mark.parametrize("q", [None, "", "  ", "!!", "é", "e\u0301", "a", "' OR 1=1 --", "a\x00", '"', "-zzzz", "x" * 5000])
async def test_odd_input_is_safe(client, q):
    await topic("hiv", featured=True)
    await open_request(await topic("other"), "Help !! needed")
    body = await search(client, q)
    assert body["groups"] == []
    assert len(body["suggestions"]) == 1
    assert len(body["query"]) <= 200
    for name in ("place", "language", "audience"):
        for value in ("\x00", "k\x00e"):
            res = await client.get("/api/v1/search", params={"q": "hiv", name: value})
            assert res.status_code == 422, (name, value, res.text)


@pytest.mark.parametrize("limit", [0, 21, "many"])
async def test_bad_limit_is_refused(client, limit):
    assert (await client.get("/api/v1/search", params={"q": "hiv", "limit": limit})).status_code == 422


async def test_drafts_and_past_events_are_not_found(client):
    await trial("Dengue draft", status="Draft")
    await guide("dengue", "draft", title="Dengue guide")
    passed = await event("Dengue evening")
    # The date passes without any write, so the index still holds the event
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("ALTER TABLE events DISABLE TRIGGER events_search")
        await conn.execute("UPDATE events SET event_date = CURRENT_DATE - 1 WHERE event_id = $1", passed)
        await conn.execute("ALTER TABLE events ENABLE TRIGGER events_search")
    assert await entry(passed)
    assert (await search(client, "dengue"))["groups"] == []


async def test_place_language_and_audience_filter(client):
    await trial("Cholera in Kenya")
    await trial("Cholera in Uganda", countries=("Uganda",))
    await guide("cholera", title="Cholera everywhere")
    both = await search(client, "cholera", place=" ke ")
    assert found(both, "trial") == ["Cholera in Kenya"]
    assert found(both, "guide") == ["Cholera everywhere"]  # no place: for anywhere
    assert (await search(client, "cholera", language="fr"))["groups"] == []
    # Trials are for patients
    await run("UPDATE guides SET audience = 'everyone'")
    body = await search(client, "cholera", audience="researcher")
    assert [g["block_type"] for g in body["groups"]] == ["guide"]


async def test_signed_in_place_orders_but_does_not_filter(client):
    await trial("Measles study", countries=("Uganda",))
    await trial("Measles study", countries=("Kenya",))
    headers, user_id = await member(client, "pat@example.com")
    await run("UPDATE users SET country = 'Uganda' WHERE id = $1", user_id)
    items = group(await search(client, "measles", headers=headers), "trial")["items"]
    assert [item["place_codes"] for item in items] == [["UG"], ["KE"]]


async def test_requests_group_respects_audience(client):
    topic_id = await topic("hiv")
    await open_request(topic_id, "Speakers for all")
    await open_request(topic_id, "Speakers who are health workers", audience="health_worker")
    assert found(await search(client, "speakers"), "request") == ["Speakers for all"]
    # Asking for an audience never widens what a visitor may see
    assert found(await search(client, "speakers", audience="health_worker"), "request") == ["Speakers for all"]
    headers, _ = await member(client, "doc@example.com", "healthcare_professional")
    body = await search(client, "speakers", headers=headers)
    assert sorted(found(body, "request")) == ["Speakers for all", "Speakers who are health workers"]
    assert group(body, "request")["items"][0]["url"].startswith("/requests/")
