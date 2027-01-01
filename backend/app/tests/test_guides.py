"""Guide pages: reviewers, reading time, drafts, the topic hub and the guides of a trial (milestone 1.2)."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_clinical_phase2 import trial, user
from app.tests.test_topics import hub, link, run, titles, topic

API = "/api/v1/guides"
BODY = "Plain words for people thinking about a study."


@pytest.fixture
async def admin(client):
    # A test that is first in the run still has the universal guides the migration added
    await run("DELETE FROM guides")
    headers, _ = await user(client, "admin@example.com", "admin")
    return headers


async def doctor(client, email="doc@example.com", verified=True):
    headers, user_id = await user(client, email, "healthcare_professional", verified=verified)
    return headers, str(user_id)


async def create(client, admin, slug="consent", **values):
    res = await client.post(API, headers=admin,
                            json={"title": slug.title(), "slug": slug, "body_markdown": BODY, **values})
    assert res.status_code == 201, res.text
    return res.json()


async def listed(client, headers=None, **params):
    res = await client.get(API, headers=headers or {}, params=params)
    assert res.status_code == 200, res.text
    return [g["slug"] for g in res.json()]


async def pin(trial_id, guide, order):
    await run("INSERT INTO trial_guides (trial_id, guide_id, display_order) VALUES ($1, $2, $3)",
              trial_id, guide["id"], order)


async def trial_guides(client, trial_id, headers=None, **params):
    res = await client.get(f"/api/v1/trials/{trial_id}/guides", headers=headers or {}, params=params)
    assert res.status_code == 200, res.text
    return [g["slug"] for g in res.json()]


# ---------------------------------------------------------------- reviewers

async def test_guide_reviewers_must_be_verified_health_workers(client, admin):
    _, patient = await user(client, "patient@example.com", verified=True)
    _, unverified = await doctor(client, "new@example.com", verified=False)
    _, verified = await doctor(client)
    body = {"title": "Consent", "slug": "consent", "body_markdown": BODY}
    for bad in (str(patient), unverified, "00000000-0000-0000-0000-000000000000"):
        res = await client.post(API, headers=admin, json={**body, "reviewer_ids": [verified, bad]})
        assert res.status_code == 400 and "verified health worker" in res.json()["detail"], res.text
    assert await run("SELECT COUNT(*) FROM guides") == 0

    created = await create(client, admin, reviewer_ids=[verified, verified])
    res = await client.patch(f"{API}/{created['id']}", headers=admin,
                             json={"title": "Changed", "reviewer_ids": [str(patient)]})
    assert res.status_code == 400
    unchanged = (await client.get(f"{API}/consent")).json()
    assert unchanged["title"] == "Consent" and [r["id"] for r in unchanged["reviewers"]] == [verified]


async def test_reviewers_are_named_with_their_role(client, admin):
    _, first = await doctor(client, "ada@example.com")
    _, second = await doctor(client, "ben@example.com")
    await run("UPDATE user_profiles SET specialization = 'Infectious diseases' WHERE user_id = $1", first)
    created = await create(client, admin, reviewer_ids=[first, second])
    assert created["reviewers"] == [
        {"id": first, "name": await run("SELECT display_name FROM users WHERE id = $1", first),
         "role_title": "Infectious diseases"},
        {"id": second, "name": await run("SELECT display_name FROM users WHERE id = $1", second),
         "role_title": "Health worker"},
    ]
    # Someone who is no longer verified is no longer shown as a reviewer
    await run("UPDATE users SET is_verified = FALSE WHERE id = $1", second)
    assert [r["id"] for r in (await client.get(f"{API}/consent")).json()["reviewers"]] == [first]

    res = await client.patch(f"{API}/{created['id']}", headers=admin, json={"reviewer_ids": []})
    assert res.status_code == 200 and res.json()["reviewers"] == []


# ---------------------------------------------------------------- creating and editing

async def test_reading_time_from_words(client, admin):
    created = await create(client, admin, body_markdown="word " * 600)
    assert created["reading_time_mins"] == 3
    url = f"{API}/{created['id']}"
    assert (await create(client, admin, "short", body_markdown="Two words"))["reading_time_mins"] == 1
    assert (await create(client, admin, "given", reading_time_mins=9))["reading_time_mins"] == 9

    res = await client.patch(url, headers=admin, json={"body_markdown": "word " * 1400})
    assert res.json()["reading_time_mins"] == 7
    res = await client.patch(url, headers=admin, json={"reading_time_mins": 12})
    assert res.json()["reading_time_mins"] == 12
    # Editing something else keeps the chosen time
    res = await client.patch(url, headers=admin, json={"title": "New title"})
    assert res.json()["reading_time_mins"] == 12


async def test_a_new_guide_has_tags_topics_and_the_platform_label(client, admin):
    topic_id = await topic()
    created = await create(client, admin, topic_ids=[topic_id], place_codes=["ke"], language="fr",
                           trust_label="sponsored")
    assert created["trust_label"] is None  # sent by the user, and no reviewer to back a label
    assert (created["place_codes"], created["language"], created["audience"]) == (["KE"], "fr", "patient")
    assert created["patient_coauthored"] is False and created["last_reviewed_at"]
    assert created["topic_ids"] == [topic_id] and [t["slug"] for t in created["topics"]] == ["hiv"]

    res = await client.patch(f"{API}/{created['id']}", headers=admin,
                             json={"topic_ids": [], "patient_coauthored": True})
    assert res.json()["topics"] == [] and res.json()["patient_coauthored"] is True

    unknown = "00000000-0000-0000-0000-000000000000"
    res = await client.post(API, headers=admin,
                            json={"title": "Other", "slug": "other", "body_markdown": BODY, "topic_ids": [unknown]})
    assert res.status_code == 400
    res = await client.patch(f"{API}/{created['id']}", headers=admin,
                             json={"title": "Not saved", "topic_ids": [unknown]})
    assert res.status_code == 400
    assert await run("SELECT COUNT(*) FROM guides") == 1
    assert await run("SELECT title FROM guides") == "Consent"


@pytest.mark.parametrize("field, value", [
    ("slug", "ab"), ("slug", "Not A Slug"), ("slug", "-edge"), ("slug", "a" * 151), ("title", ""),
    ("body_markdown", ""), ("status", "gone"), ("reading_time_mins", 0),
])
async def test_bad_fields_are_refused(client, admin, field, value):
    body = {"title": "Consent", "slug": "consent", "body_markdown": BODY, field: value}
    assert (await client.post(API, headers=admin, json=body)).status_code == 422


async def test_slugs_are_unique_and_required_fields_cannot_be_emptied(client, admin):
    await create(client, admin)
    other = await create(client, admin, "placebo")
    body = {"title": "Again", "slug": "consent", "body_markdown": BODY}
    assert (await client.post(API, headers=admin, json=body)).status_code == 409
    url = f"{API}/{other['id']}"
    assert (await client.patch(url, headers=admin, json={"slug": "consent"})).status_code == 409
    for field in ("title", "slug", "body_markdown", "status"):
        assert (await client.patch(url, headers=admin, json={field: None})).status_code == 422
    res = await client.patch(f"{API}/00000000-0000-0000-0000-000000000000", headers=admin, json={"title": "X"})
    assert res.status_code == 404


async def test_only_admins_write_guides(client, admin):
    created = await create(client, admin)
    patient, _ = await user(client, "patient@example.com")
    body = {"title": "Mine", "slug": "mine", "body_markdown": BODY}
    assert (await client.post(API, headers=patient, json=body)).status_code == 403
    assert (await client.patch(f"{API}/{created['id']}", headers=patient, json={"title": "X"})).status_code == 403
    assert (await client.post(API, json=body)).status_code in (401, 403)


# ---------------------------------------------------------------- reading

async def test_draft_guides_are_hidden(client, admin):
    patient, _ = await user(client, "patient@example.com")
    await create(client, admin, "live")
    draft = await create(client, admin, "draft-one", status="draft")
    await create(client, admin, "old-one", status="archived")
    assert draft["last_reviewed_at"] is None

    for headers in (None, patient):
        assert await listed(client, headers) == ["live"]
        assert await listed(client, headers, status="draft") == ["live"]
        for slug in ("draft-one", "old-one", "nothing"):
            assert (await client.get(f"{API}/{slug}", headers=headers or {})).status_code == 404
    assert await listed(client, admin) == ["live"]
    assert await listed(client, admin, status="draft") == ["draft-one"]
    assert await listed(client, admin, status="archived") == ["old-one"]
    assert (await client.get(f"{API}/draft-one", headers=admin)).status_code == 200

    res = await client.patch(f"{API}/{draft['id']}", headers=admin, json={"status": "published"})
    reviewed = res.json()["last_reviewed_at"]
    assert reviewed
    # Publishing again keeps the first review date
    await client.patch(f"{API}/{draft['id']}", headers=admin, json={"status": "draft"})
    res = await client.patch(f"{API}/{draft['id']}", headers=admin, json={"status": "published"})
    assert res.json()["last_reviewed_at"] == reviewed


async def test_list_filters_by_topic_and_words(client, admin):
    topic_id = await topic()
    await create(client, admin, "about-hiv", topic_ids=[topic_id], body_markdown="Daily tablets.")
    await create(client, admin, "placebo", body_markdown="100% sure_thing")
    assert await listed(client, topic_id=topic_id) == ["about-hiv"]
    assert await listed(client, q="TABLETS") == ["about-hiv"]
    assert await listed(client, q="Placebo") == ["placebo"]
    assert await listed(client, q="100%") == ["placebo"]
    assert await listed(client, q="%%") == []
    assert sorted(await listed(client, q="   ")) == ["about-hiv", "placebo"]
    assert await listed(client, topic_id=topic_id, q="placebo") == []


async def test_list_orders_by_place_then_language(client, admin):
    await create(client, admin, "usa", place_codes=["US"])
    await create(client, admin, "anywhere")
    await create(client, admin, "kenya", place_codes=["KE"])
    await create(client, admin, "kenya-french", place_codes=["KE"], language="fr")
    assert await listed(client, place="KE", language="fr") == ["kenya-french", "kenya", "anywhere", "usa"]
    headers, _ = await user(client, "kenyan@example.com", country="Kenya")
    assert (await listed(client, headers))[2:] == ["anywhere", "usa"]


# ---------------------------------------------------------------- trials and topics

async def test_trial_guides_pinned_then_universal(client, admin):
    trial_id = await trial("A trial")
    universal = await create(client, admin, "universal-one", is_universal_trial_guide=True)
    await create(client, admin, "universal-two", is_universal_trial_guide=True, place_codes=["US"])
    await create(client, admin, "universal-draft", is_universal_trial_guide=True, status="draft")
    await create(client, admin, "unrelated")
    later = await create(client, admin, "pinned-later")
    first = await create(client, admin, "pinned-first")
    archived = await create(client, admin, "pinned-archived", status="archived")
    await pin(trial_id, later, 2)
    await pin(trial_id, first, 1)
    await pin(trial_id, archived, 0)

    assert await trial_guides(client, trial_id, place="KE") == [
        "pinned-first", "pinned-later", "universal-one", "universal-two"]
    # A universal guide that is also pinned is listed once, where it is pinned
    await pin(trial_id, universal, 3)
    assert await trial_guides(client, trial_id) == [
        "pinned-first", "pinned-later", "universal-one", "universal-two"]


async def test_trial_guides_of_draft_or_missing_trials_are_hidden(client, admin):
    draft = await trial("Draft trial", status="Draft")
    missing = "00000000-0000-0000-0000-000000000000"
    patient, _ = await user(client, "patient@example.com")
    for headers, trial_id in (({}, draft), (patient, draft), ({}, missing), (admin, missing)):
        assert (await client.get(f"/api/v1/trials/{trial_id}/guides", headers=headers)).status_code == 404
    assert await trial_guides(client, draft, admin) == []


async def test_hub_has_guides_section(client, admin):
    topic_id = await topic()
    created = await create(client, admin, "about-hiv", body_markdown="# Heading\n\nWhat HIV is.\n\nMore.")
    draft = await create(client, admin, "draft-one", status="draft")
    res = await client.put(f"/api/v1/topics/{topic_id}/links", headers=admin,
                           json={"block_type": "guide", "block_ids": [created["id"], draft["id"]]})
    assert res.status_code == 204, res.text

    body = await hub(client)
    assert titles(body, "guides") == ["About-Hiv"] and body["sections"]["guides"]["total"] == 1
    item = body["sections"]["guides"]["items"][0]
    assert item["url"] == "/guides/about-hiv" and item["trust_label"] is None
    assert item["summary"] == "What HIV is." and item["meta"] == {"reading_time_mins": 1}


async def test_guide_linked_by_helper_appears_on_its_page(client, admin):
    topic_id = await topic()
    created = await create(client, admin)
    await link(topic_id, "guide", created["id"])
    assert [t["slug"] for t in (await client.get(f"{API}/consent")).json()["topics"]] == ["hiv"]


# ---------------------------------------------------------------- trust label

async def test_trust_label_only_with_a_reviewer(client, admin):
    topic_id = await topic()
    trial_id = await trial("A trial")
    _, reviewer = await doctor(client)
    values = {"topic_ids": [topic_id], "is_universal_trial_guide": True}
    reviewed = await create(client, admin, "reviewed", reviewer_ids=[reviewer], **values)
    plain = await create(client, admin, "plain", **values)
    assert (reviewed["trust_label"], plain["trust_label"]) == ("expert_reviewed", None)

    expected = {"reviewed": "expert_reviewed", "plain": None}
    for url in (API, f"/api/v1/trials/{trial_id}/guides"):
        assert {g["slug"]: g["trust_label"] for g in (await client.get(url)).json()} == expected
    for slug, label in expected.items():
        assert (await client.get(f"{API}/{slug}")).json()["trust_label"] == label
    items = (await hub(client))["sections"]["guides"]["items"]
    assert {i["url"].rsplit("/", 1)[1]: i["trust_label"] for i in items} == expected


async def test_migrated_universal_guides_claim_no_patient_coauthor(client, admin):
    sql = (MIGRATIONS_DIR / "010_trial_layers_guides_reviews.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(sql)
        rows = await conn.fetch("SELECT patient_coauthored FROM guides")
    assert [r["patient_coauthored"] for r in rows] == [False] * 4


# ---------------------------------------------------------------- pinning

async def put_guides(client, headers, trial_id, *guides):
    ids = [g if isinstance(g, str) else g["id"] for g in guides]
    return await client.put(f"/api/v1/trials/{trial_id}/guides", headers=headers, json={"guide_ids": ids})


async def test_admin_pins_guides_in_order(client, admin):
    trial_id, other = await trial("A trial"), await trial("Draft trial", status="Draft")
    a, b, c = [await create(client, admin, slug) for slug in ("aaa", "bbb", "ccc")]
    assert (await put_guides(client, admin, other, a)).status_code == 204

    assert (await put_guides(client, admin, trial_id, c, a, b, c)).status_code == 204
    assert await trial_guides(client, trial_id) == ["ccc", "aaa", "bbb"]
    assert (await put_guides(client, admin, trial_id, b, a)).status_code == 204
    assert await trial_guides(client, trial_id) == ["bbb", "aaa"]
    assert (await put_guides(client, admin, trial_id)).status_code == 204
    assert await trial_guides(client, trial_id) == []
    assert await trial_guides(client, other, admin) == ["aaa"]


async def test_pinning_refuses_unknown_and_unpublished_guides(client, admin):
    trial_id = await trial("A trial")
    kept = await create(client, admin, "kept")
    new = await create(client, admin, "new")
    draft = await create(client, admin, "draft-one", status="draft")
    archived = await create(client, admin, "old-one", status="archived")
    assert (await put_guides(client, admin, trial_id, kept)).status_code == 204

    missing = "00000000-0000-0000-0000-000000000000"
    for bad in (draft, archived, missing):
        assert (await put_guides(client, admin, trial_id, new, bad)).status_code == 400
    assert await trial_guides(client, trial_id) == ["kept"]
    assert (await put_guides(client, admin, missing, kept)).status_code == 404

    patient, _ = await user(client, "patient@example.com")
    assert (await put_guides(client, patient, trial_id)).status_code == 403
    assert (await put_guides(client, {}, trial_id)).status_code in (401, 403)


# ---------------------------------------------------------------- re-review and reviewer privacy

async def test_mark_reviewed_records_a_new_review_date(client, admin):
    created = await create(client, admin)
    url = f"{API}/{created['id']}"
    await run("UPDATE guides SET last_reviewed_at = '2020-01-01'")

    for body in ({"title": "Changed"}, {"mark_reviewed": False}):
        res = await client.patch(url, headers=admin, json=body)
        assert res.json()["last_reviewed_at"].startswith("2020-01-01"), res.text
    res = await client.patch(url, headers=admin, json={"mark_reviewed": True})
    assert res.status_code == 200, res.text
    assert res.json()["last_reviewed_at"] > created["last_reviewed_at"]
    assert (await client.patch(url, headers=admin, json={"mark_reviewed": None})).status_code == 422


@pytest.mark.parametrize("visibility, role", [
    ("public", "Cardiology"), ("community_only", "Health worker"), ("private", "Health worker"),
])
async def test_reviewer_role_respects_profile_visibility(client, admin, visibility, role):
    _, reviewer = await doctor(client)
    await run("UPDATE user_profiles SET specialization = 'Cardiology', profile_visibility = $2 WHERE user_id = $1",
              reviewer, visibility)
    created = await create(client, admin, reviewer_ids=[reviewer])
    assert created["reviewers"][0]["role_title"] == role


async def test_trust_label_goes_when_no_reviewer_is_still_verified(client, admin):
    topic_id = await topic()
    _, reviewer = await doctor(client)
    await create(client, admin, "reviewed", reviewer_ids=[reviewer], topic_ids=[topic_id])

    for change in ("is_verified = FALSE", "is_verified = TRUE, user_type = 'patient'"):
        await run(f"UPDATE users SET {change} WHERE id = $1", reviewer)
        assert (await client.get(f"{API}/reviewed")).json()["trust_label"] is None
        assert (await client.get(API)).json()[0]["trust_label"] is None
        assert (await hub(client))["sections"]["guides"]["items"][0]["trust_label"] is None


# ---------------------------------------------------------------- audit log

async def actions(target_id):
    async with PostgresDB.get_pool().acquire() as conn:
        rows = await conn.fetch(
            "SELECT action, target_type, metadata->>'title' AS title FROM audit_logs "
            "WHERE target_id = $1 ORDER BY created_at", target_id,
        )
    return [tuple(r) for r in rows]


async def test_guide_changes_are_recorded_in_the_audit_log(client, admin):
    draft = await create(client, admin, "draft-one", status="draft")
    live = await create(client, admin, "live")
    url = f"{API}/{draft['id']}"
    for body in ({"title": "New"}, {"status": "published"}, {"status": "published"}):
        assert (await client.patch(url, headers=admin, json=body)).status_code == 200
    assert await actions(draft["id"]) == [
        ("guide.created", "guide", "Draft-One"), ("guide.updated", "guide", "New"),
        ("guide.published", "guide", "New"), ("guide.updated", "guide", "New"),
    ]
    assert await actions(live["id"]) == [("guide.published", "guide", "Live")]

    trial_id = await trial("A trial")
    assert (await put_guides(client, admin, trial_id, live)).status_code == 204
    assert await actions(trial_id) == [("guide.trial_guides_changed", "trial", "A trial")]

    res = await client.get("/api/v1/system/audit-logs", headers=admin, params={"category": "guide"})
    assert res.status_code == 200, res.text
    assert len(res.json()["data"]) == 6
