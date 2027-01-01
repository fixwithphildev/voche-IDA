"""Trial layer fields, guides, consent records and experience reviews (migration 010), and the layers API."""
import asyncpg
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.services.trial_links import contact_url_for
from app.tests.test_clinical_phase2 import trial, user
from app.tests.test_topics import event, link, linked_trial, resource, run, topic

MIGRATION = MIGRATIONS_DIR / "010_trial_layers_guides_reviews.sql"
RATINGS = ("communication_rating", "burden_rating", "travel_rating", "support_rating", "overall_rating")
HIV_TRIAL = "Sample: HIV Long-Acting Prevention Study"


async def review(conn, trial_id, author_id, **values):
    consent_id = await conn.fetchval(
        "INSERT INTO user_consents (user_id, consent_type, version, granted) "
        "VALUES ($1, 'experience_review', 'v1', TRUE) RETURNING id",
        author_id,
    )
    row = {"trial_id": trial_id, "author_id": author_id, "consent_id": consent_id, "overall_rating": 4,
           "review_text": "Visits started on time.", **values}
    marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
    return str(await conn.fetchval(
        f"INSERT INTO experience_reviews ({', '.join(row)}) VALUES ({marks}) RETURNING id", *row.values(),
    ))


async def guide(conn, slug, status="published", author_id=None):
    return str(await conn.fetchval(
        "INSERT INTO guides (title, slug, body_markdown, status, created_by) "
        "VALUES ('A guide', $1, 'Plain words.', $2, $3) RETURNING id",
        slug, status, author_id,
    ))


@pytest.mark.parametrize("column", RATINGS)
@pytest.mark.parametrize("rating", [0, 6])
async def test_review_ratings_must_be_1_to_5(client, column, rating):
    _, member = await user(client, "rater@example.com")
    trial_id = await trial("Rated")
    async with PostgresDB.get_pool().acquire() as conn:
        with pytest.raises(asyncpg.CheckViolationError):
            await review(conn, trial_id, member, **{column: rating})


async def test_one_review_per_member_per_trial(client):
    _, member = await user(client, "twice@example.com")
    first, second = await trial("First"), await trial("Second")
    async with PostgresDB.get_pool().acquire() as conn:
        await review(conn, first, member)
        await review(conn, second, member)
        with pytest.raises(asyncpg.UniqueViolationError):
            await review(conn, first, member)


async def test_migration_runs_twice_and_new_rows_get_defaults(client):
    _, member = await user(client, "defaults@example.com")
    trial_id = await trial("Defaults")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        assert await conn.fetchval(
            "SELECT registry_source FROM clinical_trials WHERE trial_id = $1", trial_id) == "manual"
        guide_id = await guide(conn, "defaults")
        await conn.execute("INSERT INTO trial_guides (trial_id, guide_id) VALUES ($1, $2)", trial_id, guide_id)
        g = await conn.fetchrow("SELECT * FROM guides WHERE id = $1", guide_id)
        assert (g["language"], g["audience"], g["trust_label"], g["place_codes"]) == (
            "en", "patient", "expert_reviewed", [])
        r = await conn.fetchrow("SELECT * FROM experience_reviews WHERE id = $1",
                                await review(conn, trial_id, member))
        assert (r["moderation_status"], r["trust_label"], r["audience"], r["enrolled_via_voche"]) == (
            "published", "lived_experience", "patient", False)


async def test_migration_adds_the_universal_guides_to_an_existing_database(client):
    async with PostgresDB.get_pool().acquire() as conn:
        for _ in range(2):
            await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        guides = await conn.fetch("SELECT * FROM guides ORDER BY slug")
    assert [g["slug"] for g in guides] == ["informed-consent", "participant-rights", "placebo", "questions-to-ask"]
    for g in guides:
        assert g["is_universal_trial_guide"] and g["status"] == "published" and g["last_reviewed_at"]
        assert (g["reading_time_mins"], g["language"], g["audience"], g["trust_label"]) == (
            3, "en", "patient", "expert_reviewed")


async def test_migration_marks_synced_trials_with_their_registry(client):
    synced, manual, chosen = await trial("Synced"), await trial("Manual"), await trial("Chosen")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE clinical_trials SET sync_source = 'clinicaltrials_gov' WHERE trial_id = ANY($1::uuid[])",
            [synced, chosen],
        )
        await conn.execute("UPDATE clinical_trials SET registry_source = 'ctis' WHERE trial_id = $1", chosen)
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        sources = [await conn.fetchval("SELECT registry_source FROM clinical_trials WHERE trial_id = $1", t)
                   for t in (synced, manual, chosen)]
    assert sources == ["clinicaltrials_gov", "manual", "ctis"]


async def test_guide_and_review_are_reportable(client):
    author_headers, author = await user(client, "author@example.com")
    reader, _ = await user(client, "reader@example.com")
    admin, _ = await user(client, "admin@example.com", user_type="admin")
    trial_id = await trial("Reviewed trial")
    async with PostgresDB.get_pool().acquire() as conn:
        guide_id = await guide(conn, "a-guide", author_id=author)
        review_id = await review(conn, trial_id, author)

    for target_type, target_id in (("guide", guide_id), ("experience_review", review_id)):
        res = await client.post("/api/v1/moderation/reports", headers=reader,
                                json={"target_type": target_type, "target_id": target_id, "reason": "spam"})
        assert res.status_code == 201, res.text

    res = await client.get("/api/v1/moderation/queue", headers=admin)
    found = {i["target_type"]: (i["target_title"], i["target_link"], i["current_content"])
             for i in res.json()["data"]}
    assert found == {
        "guide": ("A guide", "/guides/a-guide", "Plain words."),
        "experience_review": ("Review of Reviewed trial", f"/trials/{trial_id}#reviews", "Visits started on time."),
    }


async def test_unpublished_guides_and_hidden_reviews_cannot_be_reported(client):
    _, author = await user(client, "writer@example.com")
    reader, _ = await user(client, "visitor@example.com")
    trial_id = await trial("Hidden review")
    async with PostgresDB.get_pool().acquire() as conn:
        targets = [("guide", await guide(conn, "draft", "draft")),
                   ("guide", await guide(conn, "old", "archived")),
                   ("experience_review", await review(conn, trial_id, author, moderation_status="hidden"))]
    for target_type, target_id in targets:
        res = await client.post("/api/v1/moderation/reports", headers=reader,
                                json={"target_type": target_type, "target_id": target_id, "reason": "spam"})
        assert res.status_code == 404, res.text


async def test_sample_data_has_universal_guides_and_hiv_reviews(setup_test_db):
    from app.db.seed import seed_db

    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))  # as on a new database: migrations, then seed
        await seed_db(conn)
        guides = await conn.fetch("SELECT * FROM guides ORDER BY slug")
        assert [g["slug"] for g in guides] == [
            "informed-consent", "participant-rights", "placebo", "questions-to-ask"]
        for g in guides:
            assert g["is_universal_trial_guide"] and g["status"] == "published" and g["last_reviewed_at"]
            assert (g["language"], g["audience"], g["trust_label"]) == ("en", "patient", "expert_reviewed")
            assert 3 <= g["reading_time_mins"] <= 5
            assert 250 <= len(g["body_markdown"].split()) <= 450, g["slug"]
            assert "health worker" in g["body_markdown"].strip().splitlines()[-1]
        assert await conn.fetchval("""
            SELECT COUNT(*) FROM guide_reviewers r JOIN users u ON u.id = r.user_id
            WHERE u.is_verified AND u.user_type = 'healthcare_professional'
        """) == 4
        assert await conn.fetchval("SELECT COUNT(*) FROM trial_guides") == 0

        reviews = await conn.fetch("""
            SELECT r.*, c.title, u.user_type, uc.user_id AS consenter, uc.consent_type, uc.version, uc.granted
            FROM experience_reviews r
            JOIN clinical_trials c USING (trial_id)
            JOIN users u ON u.id = r.author_id
            JOIN user_consents uc ON uc.id = r.consent_id
        """)
        assert len(reviews) == 3 and len({r["author_id"] for r in reviews}) == 3
        for r in reviews:
            assert (r["title"], r["user_type"], r["moderation_status"]) == (HIV_TRIAL, "patient", "published")
            assert (r["consenter"], r["consent_type"], r["version"], r["granted"]) == (
                r["author_id"], "experience_review", "v1", True)
            assert r["participation_date"] < r["created_at"].date() and r["review_text"]
        assert sum(r["is_anonymous_public"] for r in reviews) == 1


# ---------------------------------------------------------------- layers API

def layers_url(trial_id):
    return f"/api/v1/trials/{trial_id}/layers"


async def manager(client, trial_id, email="manager@example.com"):
    headers, uid = await user(client, email, "healthcare_professional", verified=True)
    await run("UPDATE clinical_trials SET managed_by_id = $2 WHERE trial_id = $1", trial_id, uid)
    return headers, uid


async def row(query, *args):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.fetchrow(query, *args)


@pytest.mark.parametrize("fields, url", [
    ({"external_contact_url": "https://team.example.org/join", "nct_id": "NCT01234567"},
     "https://team.example.org/join"),
    ({"external_contact_url": None, "nct_id": "NCT01234567"}, "https://clinicaltrials.gov/study/NCT01234567"),
    ({"external_contact_url": "", "nct_id": "PACTR2024"}, "https://id-alliance.org/clinical-trial"),
    ({"external_contact_url": None, "nct_id": None}, "https://id-alliance.org/clinical-trial"),
])
def test_contact_url_rules(fields, url):
    assert contact_url_for(fields) == url


async def test_trial_detail_has_layers_without_login(client):
    topic_id = await topic()
    trial_id = await linked_trial(topic_id, "Layered")
    await run(
        "UPDATE clinical_trials SET nct_id = 'NCT00000001', plain_summary = 'Plain.', visits_and_time = 'Two visits.', "
        "costs_and_compensation = 'Free.', lay_results_summary = 'It ran.', "
        """sponsor_completion_record = '{"completed": true}' WHERE trial_id = $1""",
        trial_id,
    )
    res = await client.get(f"/api/v1/trials/{trial_id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["plain_summary"], body["visits_and_time"], body["costs_and_compensation"],
            body["lay_results_summary"]) == ("Plain.", "Two visits.", "Free.", "It ran.")
    assert body["sponsor_completion_record"] == {"completed": True}
    assert body["registry_source"] == "manual"
    assert body["contact_url"] == "https://clinicaltrials.gov/study/NCT00000001"
    assert body["external_contact_url"] is None  # the link shown is the fallback, not one somebody set
    assert [t["slug"] for t in body["topics"]] == ["hiv"] and body["topic_ids"] == [topic_id]
    assert (body["place_codes"], body["language"], body["audience"], body["trust_label"]) == (
        ["KE"], "en", "patient", "automated_feed")


async def test_trial_with_nothing_added_has_empty_layers(client):
    trial_id = await trial("Bare")
    body = (await client.get(f"/api/v1/trials/{trial_id}")).json()
    assert body["topics"] == [] and body["plain_summary"] is None and body["sponsor_completion_record"] is None
    res = await client.get(f"/api/v1/trials/{trial_id}/related")
    assert res.status_code == 200 and res.json() == {
        "events": [], "resources": [], "events_total": 0, "resources_total": 0}


async def test_manager_edits_layers_and_label_becomes_expert_reviewed(client):
    trial_id = await trial("Managed", status="Draft")
    headers, uid = await manager(client, trial_id)
    topic_id = await topic()
    res = await client.patch(layers_url(trial_id), headers=headers, json={
        "plain_summary": "In plain words.", "external_contact_url": "https://team.example.org/join",
        "sponsor_completion_record": {"completed": True}, "topic_ids": [topic_id], "place_codes": ["ug"],
        "language": "fr", "audience": "everyone", "trust_label": "sponsored",
    })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["plain_summary"] == "In plain words." and body["contact_url"] == "https://team.example.org/join"
    assert body["external_contact_url"] == "https://team.example.org/join"
    assert (body["trust_label"], body["place_codes"], body["language"], body["audience"]) == (
        "expert_reviewed", ["UG"], "fr", "everyone")
    assert [t["id"] for t in body["topics"]] == [topic_id]
    assert (await row("SELECT reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id))[0] == uid
    log = await row("SELECT user_id, target_id FROM audit_logs WHERE action = 'trial_layers_updated'")
    assert log["user_id"] == uid and str(log["target_id"]) == trial_id


@pytest.mark.parametrize("field, value", [
    ("plain_summary", "x"), ("visits_and_time", "x"), ("costs_and_compensation", "x"), ("lay_results_summary", "x"),
    ("sponsor_completion_record", {"completed": True}), ("external_contact_url", "https://team.example.org/join"),
    ("plain_summary", None),
])
async def test_editing_a_content_field_marks_the_trial_reviewed(client, field, value):
    trial_id = await trial("Content")
    admin, uid = await user(client, "admin@example.com", "admin")
    res = await client.patch(layers_url(trial_id), headers=admin, json={field: value})
    assert res.status_code == 200, res.text
    saved = await row("SELECT trust_label, reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert tuple(saved) == ("expert_reviewed", uid)


@pytest.mark.parametrize("body", [
    {"place_codes": ["UG"]}, {"language": "fr"}, {"audience": "everyone"}, {"topic_ids": []},
])
async def test_tags_or_topics_alone_leave_the_review_label(client, body):
    trial_id = await trial("Tags only")
    admin, _ = await user(client, "admin@example.com", "admin")
    res = await client.patch(layers_url(trial_id), headers=admin, json=body)
    assert res.status_code == 200, res.text
    assert res.json()["trust_label"] == "automated_feed"
    saved = await row("SELECT trust_label, reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert tuple(saved) == ("automated_feed", None)

    # A review already given stays with the person who gave it
    manager_headers, manager_id = await manager(client, trial_id)
    await client.patch(layers_url(trial_id), headers=manager_headers, json={"plain_summary": "Reviewed."})
    await client.patch(layers_url(trial_id), headers=admin, json=body)
    saved = await row("SELECT trust_label, reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert tuple(saved) == ("expert_reviewed", manager_id)


async def test_only_sent_fields_change_and_null_clears(client):
    trial_id = await trial("Partial")
    admin, _ = await user(client, "admin@example.com", "admin")
    topic_id = await topic()
    await link(topic_id, "trial", trial_id)
    await client.patch(layers_url(trial_id), headers=admin,
                       json={"plain_summary": "Kept.", "visits_and_time": "Cleared later."})
    res = await client.patch(layers_url(trial_id), headers=admin, json={"visits_and_time": "  "})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["plain_summary"] == "Kept." and body["visits_and_time"] is None
    assert [t["id"] for t in body["topics"]] == [topic_id]
    res = await client.patch(layers_url(trial_id), headers=admin, json={"topic_ids": []})
    assert res.json()["topics"] == []


@pytest.mark.parametrize("body", [
    {}, {"trust_label": "sponsored"}, {"external_contact_url": "javascript:alert(1)"},
    {"language": None}, {"topic_ids": None},
])
async def test_layers_bad_body_is_rejected(client, body):
    trial_id = await trial("Bad body")
    admin, _ = await user(client, "admin@example.com", "admin")
    res = await client.patch(layers_url(trial_id), headers=admin, json=body)
    assert res.status_code in (400, 422), res.text
    saved = await row("SELECT trust_label, reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert tuple(saved) == ("automated_feed", None)


async def test_other_doctor_cannot_edit_layers(client):
    trial_id = await trial("Not yours")
    await manager(client, trial_id)
    other, _ = await user(client, "other@example.com", "healthcare_professional", verified=True)
    patient, _ = await user(client, "patient@example.com")
    for headers in (other, patient):
        res = await client.patch(layers_url(trial_id), headers=headers, json={"plain_summary": "Mine now."})
        assert res.status_code == 403, res.text
    assert (await client.patch(layers_url(trial_id), json={"plain_summary": "x"})).status_code in (401, 403)
    assert (await row("SELECT plain_summary FROM clinical_trials WHERE trial_id = $1", trial_id))[0] is None


async def test_unverified_manager_cannot_edit_layers(client):
    trial_id = await trial("Lapsed")
    headers, uid = await manager(client, trial_id)
    await run("UPDATE users SET is_verified = FALSE WHERE id = $1", uid)
    res = await client.patch(layers_url(trial_id), headers=headers, json={"plain_summary": "x"})
    assert res.status_code == 403, res.text


async def test_layers_missing_trial_is_404(client):
    admin, _ = await user(client, "admin@example.com", "admin")
    res = await client.patch(layers_url("00000000-0000-0000-0000-000000000000"), headers=admin,
                             json={"plain_summary": "x"})
    assert res.status_code == 404


async def test_layers_unknown_topic_id_is_400(client):
    topic_id = await topic()
    trial_id = await linked_trial(topic_id, "Unchanged")
    admin, _ = await user(client, "admin@example.com", "admin")
    res = await client.patch(layers_url(trial_id), headers=admin, json={
        "plain_summary": "Not saved.", "topic_ids": [topic_id, "00000000-0000-0000-0000-000000000000"],
    })
    assert res.status_code == 400, res.text
    saved = await row("SELECT plain_summary, trust_label, reviewed_by FROM clinical_trials WHERE trial_id = $1", trial_id)
    assert tuple(saved) == (None, "automated_feed", None)
    assert (await row("SELECT COUNT(*) FROM block_topics WHERE block_id = $1", trial_id))[0] == 1
    assert (await row("SELECT COUNT(*) FROM audit_logs WHERE action = 'trial_layers_updated'"))[0] == 0


async def test_related_events_and_resources_share_a_topic(client):
    hiv, malaria, unrelated = await topic(), await topic("malaria"), await topic("asthma")
    trial_id = await linked_trial(hiv, "Related")
    await link(malaria, "trial", trial_id)
    for title, kwargs, topics in (
        ("Both topics", {}, (hiv, malaria)),
        ("Unapproved", {"approval": "pending"}, (hiv,)),
        ("Past", {"days": -1}, (hiv,)),
        ("Cancelled", {"status": "cancelled"}, (hiv,)),
        ("Elsewhere", {}, (unrelated,)),
    ):
        event_id = await event(title, **kwargs)
        for topic_id in topics:
            await link(topic_id, "event", event_id)
    for n in range(4):
        await link(malaria, "resource", await resource(f"Leaflet {n}", language="fr" if n == 0 else "en"))
    await link(hiv, "resource", await resource("Waiting", approval="pending"))

    res = await client.get(f"/api/v1/trials/{trial_id}/related", params={"language": "fr"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert [e["title"] for e in body["events"]] == ["Both topics"]
    assert len(body["resources"]) == 3 and body["resources"][0]["title"] == "Leaflet 0"
    # The totals say whether there is more than the three shown
    assert (body["events_total"], body["resources_total"]) == (1, 4)
    assert body["events"][0]["block_type"] == "event" and body["events"][0]["trust_label"] is None


async def test_related_hides_drafts_except_from_admins(client):
    trial_id = await trial("Hidden", status="Draft")
    admin, _ = await user(client, "admin@example.com", "admin")
    url = f"/api/v1/trials/{trial_id}/related"
    assert (await client.get(url)).status_code == 404
    assert (await client.get(url, headers=admin)).status_code == 200
    assert (await client.get("/api/v1/trials/00000000-0000-0000-0000-000000000000/related")).status_code == 404


async def test_trials_list_filters_by_topic_slug(client):
    hiv, malaria = await topic("hiv"), await topic("malaria")
    await linked_trial(hiv, "HIV study")
    await linked_trial(malaria, "Malaria study")
    await linked_trial(hiv, "HIV draft", status="Draft")

    async def listed(**params):
        res = await client.get("/api/v1/trials", params=params)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["total"] == len(body["items"])
        return sorted(item["title"] for item in body["items"])

    assert await listed(topic="hiv") == ["HIV study"]
    assert await listed(topic="nothing-here") == []
    assert await listed() == ["HIV study", "Malaria study"]


async def test_trials_list_carries_what_a_card_shows(client):
    trial_id = await trial("Carded")
    await run("UPDATE clinical_trials SET summary = 'Registry text.' WHERE trial_id = $1", trial_id)
    item = (await client.get("/api/v1/trials")).json()["items"][0]
    assert item["summary"] == "Registry text." and item["trust_label"]
    assert item["disease_area"] == "Malaria"
    await run("UPDATE clinical_trials SET plain_summary = 'Plain words.' WHERE trial_id = $1", trial_id)
    assert (await client.get("/api/v1/trials")).json()["items"][0]["summary"] == "Plain words."


async def test_review_list_marks_the_readers_own_review(client):
    headers, member = await user(client, "mine@example.com")
    _, other = await user(client, "other@example.com")
    trial_id = await trial("Mine")
    async with PostgresDB.get_pool().acquire() as conn:
        mine = await review(conn, trial_id, member, is_anonymous_public=True)
        await review(conn, trial_id, other)
    url = f"/api/v1/trials/{trial_id}/reviews"
    signed_in = (await client.get(url, headers=headers)).json()["reviews"]
    assert [r["id"] for r in signed_in if r["is_mine"]] == [mine]
    assert not any(r["is_mine"] for r in (await client.get(url)).json()["reviews"])
