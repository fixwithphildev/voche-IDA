"""Topics, topic links, place codes and the tags on trials and events (migration 009)."""
import json
import re

import asyncpg
import pytest

from app.core.places import COUNTRY_CODES, place_code_for
from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_clinical_phase2 import trial, user

MIGRATION = MIGRATIONS_DIR / "009_topics_and_tags.sql"


def test_place_code_for_names_and_codes():
    assert place_code_for("Kenya") == "KE"
    assert place_code_for(" south africa ") == "ZA"
    assert place_code_for("ng") == "NG"
    assert place_code_for("Atlantis") is None and place_code_for(None) is None


def test_schema_and_migration_define_the_same_place_code_function():
    def definition(path):
        sql = path.read_text(encoding="utf-8")
        return re.search(r"CREATE OR REPLACE FUNCTION place_codes_from_countries.*?EXECUTE FUNCTION \w+\(\);", sql, re.S).group(0)

    assert definition(MIGRATION) == definition(MIGRATIONS_DIR.parent / "schema.sql")


async def test_sql_and_python_use_the_same_country_list(client):
    async with PostgresDB.get_pool().acquire() as conn:
        for name, code in COUNTRY_CODES.items():
            for value in (name, f" {name.upper() if name.isascii() else name} ", code.lower()):
                found = await conn.fetchval("SELECT place_codes_from_countries($1::jsonb)", json.dumps([value]))
                assert found == [code] and place_code_for(value) == code, value


@pytest.mark.parametrize("countries, codes", [
    ('["Uganda", "Atlantis", "Kenya", "uganda", "KE"]', ["UG", "KE"]),
    ('[]', []),
    ('null', []),
    ('{"country": "Kenya"}', []),
    (None, []),
])
async def test_place_codes_keep_order_and_drop_unknown_and_repeats(client, countries, codes):
    async with PostgresDB.get_pool().acquire() as conn:
        assert await conn.fetchval("SELECT place_codes_from_countries($1::jsonb)", countries) == codes


async def test_migration_backfills_trial_place_codes(client):
    trial_id = await trial("Backfill me", countries=("Kenya", "Uganda"))
    async with PostgresDB.get_pool().acquire() as conn:
        # A row from before 009 has no place codes (changing place_codes alone doesn't fire the trigger)
        await conn.execute("UPDATE clinical_trials SET place_codes = '{}' WHERE trial_id = $1", trial_id)
        # Running the file again backfills the row, and shows it is safe to run twice
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        row = await conn.fetchrow(
            "SELECT place_codes, language, audience, trust_label FROM clinical_trials WHERE trial_id = $1", trial_id
        )
    assert row["place_codes"] == ["KE", "UG"]
    assert (row["language"], row["audience"], row["trust_label"]) == ("en", "patient", "automated_feed")


async def test_new_and_changed_trials_get_place_codes(client):
    insert = """
        INSERT INTO clinical_trials (title, disease_area, phase, status, sponsor, countries, place_codes)
        VALUES ('t', 'Malaria', 'Phase 2', 'Recruiting', 's', '["Kenya"]', $1) RETURNING trial_id, place_codes
    """
    codes = "SELECT place_codes FROM clinical_trials WHERE trial_id = $1"
    synced = await trial("Synced after 009", countries=("Kenya",))  # leaves place_codes to the database
    async with PostgresDB.get_pool().acquire() as conn:
        assert await conn.fetchval(codes, synced) == ["KE"]
        assert (await conn.fetchrow(insert, []))["place_codes"] == ["KE"]
        chosen = await conn.fetchrow(insert, ["US"])
        assert chosen["place_codes"] == ["US"]
        # Chosen codes survive a change of countries; empty ones are filled by it
        await conn.execute("UPDATE clinical_trials SET countries = '[\"Uganda\"]' WHERE trial_id = $1", chosen["trial_id"])
        assert await conn.fetchval(codes, chosen["trial_id"]) == ["US"]
        await conn.execute("UPDATE clinical_trials SET countries = '[]', place_codes = '{}' WHERE trial_id = $1", synced)
        await conn.execute("UPDATE clinical_trials SET countries = '[\"Uganda\"]' WHERE trial_id = $1", synced)
        assert await conn.fetchval(codes, synced) == ["UG"]


async def test_a_resync_moves_derived_place_codes_but_keeps_chosen_ones(client):
    synced = await trial("Synced", countries=("Kenya",))
    chosen = await trial("Chosen", countries=("Kenya",))
    move = "UPDATE clinical_trials SET countries = '[\"Uganda\"]' WHERE trial_id = $1 RETURNING place_codes"
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE clinical_trials SET place_codes = '{US}' WHERE trial_id = $1", chosen)
        assert await conn.fetchval(move, synced) == ["UG"]
        assert await conn.fetchval(move, chosen) == ["US"]


async def test_block_topics_rejects_unknown_block_type(client):
    async with PostgresDB.get_pool().acquire() as conn:
        topic_id = await conn.fetchval(
            "INSERT INTO topics (name, slug, topic_type, plain_summary) "
            "VALUES ('Malaria', 'malaria', 'condition', 'About malaria.') RETURNING id"
        )
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                "INSERT INTO block_topics (block_type, block_id, topic_id) VALUES ('spaceship', gen_random_uuid(), $1)",
                topic_id,
            )


async def test_sample_data_has_topics_and_trial_place_codes(setup_test_db):
    from app.db.seed import seed_db

    async with PostgresDB.get_pool().acquire() as conn:
        await seed_db(conn)
        topics = await conn.fetch("SELECT slug, topic_type, is_featured, key_facts FROM topics ORDER BY slug")
        assert [t["slug"] for t in topics] == ["hiv", "malaria", "tuberculosis"]
        assert all(t["topic_type"] == "condition" and t["is_featured"] for t in topics)
        assert all(len(json.loads(t["key_facts"])) == 3 for t in topics)
        assert await conn.fetchval(
            "SELECT COUNT(*) FROM clinical_trials WHERE place_codes = '{US,FR,GB}'"
        ) == 5
        linked = await conn.fetch("""
            SELECT t.slug, c.title, c.status, c.place_codes, c.nct_id
            FROM block_topics b JOIN topics t ON t.id = b.topic_id JOIN clinical_trials c ON c.trial_id = b.block_id
            WHERE b.block_type = 'trial' ORDER BY t.slug
        """)
        assert [(r["slug"], r["status"], r["nct_id"]) for r in linked] == [
            ("hiv", "Recruiting", None), ("malaria", "Recruiting", None),
        ]
        assert linked[0]["title"] == "Sample: HIV Long-Acting Prevention Study"
        assert linked[0]["place_codes"] == ["KE", "UG"]
        samples = await conn.fetch(
            "SELECT title, sponsor FROM clinical_trials WHERE nct_id IS NULL ORDER BY title"
        )
        assert [tuple(r) for r in samples] == [
            ("Sample: HIV Long-Acting Prevention Study", "Sample Research Network"),
            ("Sample: Malaria Prevention in Young Children Study", "Sample Research Network"),
        ]
        # Every trial whose disease area is a topic is linked to it
        assert await conn.fetchval("""
            SELECT COUNT(*) FROM clinical_trials c JOIN topics t ON lower(t.name) = lower(c.disease_area)
            WHERE NOT EXISTS (SELECT 1 FROM block_topics b
                              WHERE b.block_type = 'trial' AND b.block_id = c.trial_id AND b.topic_id = t.id)
        """) == 0


# ---------------------------------------------------------------- Topics API

API = "/api/v1/topics"


async def run(query, *args):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.fetchval(query, *args)


async def topic(slug="hiv", featured=False):
    return str(await run(
        "INSERT INTO topics (name, slug, topic_type, plain_summary, key_facts, is_featured) "
        "VALUES ($1, $2, 'condition', 'About it.', '[\"One fact\"]'::jsonb, $3) RETURNING id",
        slug.upper(), slug, featured,
    ))


async def link(topic_id, block_type, block_id):
    await run("INSERT INTO block_topics (block_type, block_id, topic_id) VALUES ($1, $2, $3)",
              block_type, block_id, topic_id)


async def linked_trial(topic_id, title, **kwargs):
    trial_id = await trial(title, **kwargs)
    await link(topic_id, "trial", trial_id)
    return trial_id


async def event(title, days=7, approval="approved", status="upcoming"):
    return str(await run(
        "INSERT INTO events (title, description, type, organizer, event_date, event_time, approval_status, status) "
        "VALUES ($1, 'Talk.', 'webinar', 'VOCHE', CURRENT_DATE + $2::int, '10:00', $3, $4) RETURNING event_id",
        title, days, approval, status,
    ))


async def resource(title, approval="approved", language="en"):
    return str(await run(
        "INSERT INTO resources (title, type, category, description, approval_status, language) "
        "VALUES ($1, 'document', 'HIV', 'Read me.', $2, $3) RETURNING resource_id",
        title, approval, language,
    ))


async def open_request(topic_id, title, audience="everyone"):
    return str(await run(
        "INSERT INTO requests (request_type, title, description, target_audience, status, topic_ids, opened_at) "
        "VALUES ('participants', $1, 'Help.', $2, 'open', ARRAY[$3::uuid], NOW()) RETURNING id",
        title, audience, topic_id,
    ))


async def hub(client, headers=None, slug="hiv", **params):
    res = await client.get(f"{API}/{slug}", headers=headers or {}, params=params)
    assert res.status_code == 200, res.text
    return res.json()


def titles(body, section):
    return [item["title"] for item in body["sections"][section]["items"]]


async def test_hub_shows_three_per_block_with_totals(client):
    topic_id = await topic()
    for n in range(5):
        await linked_trial(topic_id, f"Trial {n}")
    section = (await hub(client))["sections"]["trials"]
    assert len(section["items"]) == 3 and section["total"] == 5


async def test_hub_items_carry_labels_urls_and_meta(client):
    topic_id = await topic()
    trial_id = await linked_trial(topic_id, "A trial")
    event_id = await event("A talk")
    await link(topic_id, "event", event_id)
    resource_id = await resource("A leaflet", language="sw")
    await link(topic_id, "resource", resource_id)
    request_id = await open_request(topic_id, "A request")

    body = await hub(client)
    assert body["topic"]["key_facts"] == ["One fact"] and body["topic"]["following"] is False
    assert list(body["sections"]) == ["trials", "guides", "reviews", "requests", "events", "resources"]
    found = {name: section["items"][0] for name, section in body["sections"].items() if name not in ("guides", "reviews")}

    assert found["trials"]["url"] == f"/trials/{trial_id}"
    assert found["trials"]["trust_label"] == "automated_feed"
    assert found["trials"]["meta"] == {"status": "Recruiting", "phase": "Phase 2"}
    assert found["events"]["url"] == f"/events/{event_id}"
    assert found["events"]["trust_label"] is None
    assert found["events"]["meta"]["date"]
    assert found["resources"]["url"] == f"/resources/{resource_id}"
    assert found["resources"]["trust_label"] is None
    assert found["resources"]["language"] == "en" and found["resources"]["place_codes"] == []
    assert found["requests"]["url"] == f"/requests/{request_id}"
    assert found["requests"]["trust_label"] is None
    assert found["requests"]["meta"] == {"request_type": "participants", "deadline": None}


async def test_hub_orders_by_place_then_language(client):
    topic_id = await topic()
    await linked_trial(topic_id, "Kenya", countries=("Kenya",))
    await linked_trial(topic_id, "Anywhere", countries=())
    await linked_trial(topic_id, "US", countries=("United States",))
    assert titles(await hub(client, place="ke"), "trials") == ["Kenya", "Anywhere", "US"]

    french = await linked_trial(topic_id, "Kenya French", countries=("Kenya",))
    await run("UPDATE clinical_trials SET language = 'fr', created_at = NOW() - INTERVAL '1 day' "
              "WHERE trial_id = $1", french)
    assert titles(await hub(client, place="KE", language="fr"), "trials") == ["Kenya French", "Kenya", "Anywhere"]


async def test_audience_then_newest_break_ties(client):
    topic_id = await topic()
    older = await linked_trial(topic_id, "Older patient")
    await linked_trial(topic_id, "Newer patient")
    research = await linked_trial(topic_id, "Researchers")
    await run("UPDATE clinical_trials SET created_at = NOW() - INTERVAL '1 day' WHERE trial_id = $1", older)
    await run("UPDATE clinical_trials SET audience = 'researcher' WHERE trial_id = $1", research)
    assert titles(await hub(client, audience="patient"), "trials") == ["Newer patient", "Older patient", "Researchers"]
    assert titles(await hub(client, audience="researcher"), "trials")[0] == "Researchers"


async def test_signed_in_place_comes_from_country(client):
    topic_id = await topic()
    await linked_trial(topic_id, "Kenya", countries=("Kenya",))
    await linked_trial(topic_id, "US", countries=("United States",))
    headers, _ = await user(client, "kenyan@example.com", country="Kenya")
    assert titles(await hub(client, headers), "trials") == ["Kenya", "US"]
    assert titles(await hub(client, headers, place="US"), "trials") == ["US", "Kenya"]


async def test_empty_topic_has_empty_sections(client):
    await topic()
    sections = (await hub(client))["sections"]
    assert set(sections) == {"trials", "guides", "reviews", "requests", "events", "resources"}
    assert all(section == {"items": [], "total": 0} for section in sections.values())


async def test_hub_hides_drafts_and_unapproved_events(client):
    topic_id = await topic()
    await linked_trial(topic_id, "Draft trial", status="Draft")
    for title, kwargs in (("Pending", {"approval": "pending"}), ("Rejected", {"approval": "rejected"}),
                          ("Past", {"days": -1}), ("Cancelled", {"status": "cancelled"}), ("Today", {"days": 0})):
        await link(topic_id, "event", await event(title, **kwargs))
    await link(topic_id, "resource", await resource("Waiting", approval="pending"))

    body = await hub(client)
    assert body["sections"]["trials"] == {"items": [], "total": 0}
    assert body["sections"]["resources"] == {"items": [], "total": 0}
    assert titles(body, "events") == ["Today"] and body["sections"]["events"]["total"] == 1


async def test_requests_section_for_visitors_only_everyone_audience(client):
    topic_id = await topic()
    await open_request(topic_id, "For health workers", audience="health_worker")
    assert titles(await hub(client), "requests") == []
    # The audience parameter only changes the order, never what may be seen
    assert titles(await hub(client, audience="health_worker"), "requests") == []

    patient, _ = await user(client, "patient@example.com")
    assert titles(await hub(client, patient, audience="health_worker"), "requests") == []
    doctor, _ = await user(client, "doc@example.com", "healthcare_professional", verified=True)
    body = await hub(client, doctor)
    assert titles(body, "requests") == ["For health workers"] and body["sections"]["requests"]["total"] == 1


async def test_topic_list_puts_featured_first(client):
    await topic("asthma")
    await topic("malaria", featured=True)
    res = await client.get(API)
    assert res.status_code == 200, res.text
    assert [item["slug"] for item in res.json()] == ["malaria", "asthma"]
    assert "trust_label" not in res.json()[0]
    assert "trust_label" not in (await hub(client, slug="malaria"))["topic"]
    res = await client.get(API, params={"featured": "false"})
    assert [item["slug"] for item in res.json()] == ["asthma"]
    assert (await client.get(f"{API}/nothing")).status_code == 404


async def test_admin_creates_and_edits_a_topic(client):
    admin, _ = await user(client, "admin@example.com", "admin")
    body = {"name": "HIV", "slug": "hiv", "topic_type": "condition", "plain_summary": "A virus.",
            "key_facts": ["Treatable"], "place_codes": ["ke"]}
    res = await client.post(API, json=body, headers=admin)
    assert res.status_code == 201, res.text
    created = res.json()
    assert "trust_label" not in created
    assert created["key_facts"] == ["Treatable"] and created["place_codes"] == ["KE"]

    assert (await client.post(API, json=body, headers=admin)).status_code == 409
    assert (await client.post(API, json={**body, "slug": "Not a slug"}, headers=admin)).status_code == 422

    url = f"{API}/{created['id']}"
    res = await client.patch(url, json={"is_featured": True}, headers=admin)
    assert res.status_code == 200, res.text
    assert res.json()["is_featured"] is True
    assert res.json()["place_codes"] == ["KE"] and res.json()["key_facts"] == ["Treatable"]
    assert (await client.patch(url, json={"name": None}, headers=admin)).status_code == 422
    res = await client.patch(f"{API}/00000000-0000-0000-0000-000000000000", json={"name": "X y"}, headers=admin)
    assert res.status_code == 404


async def test_only_admins_create_topics_and_links(client):
    topic_id = await topic()
    patient, _ = await user(client, "patient@example.com")
    body = {"name": "TB", "slug": "tb", "topic_type": "condition", "plain_summary": "Lungs."}
    links = {"block_type": "trial", "block_ids": []}
    assert (await client.post(API, json=body, headers=patient)).status_code == 403
    assert (await client.patch(f"{API}/{topic_id}", json={"name": "New"}, headers=patient)).status_code == 403
    assert (await client.put(f"{API}/{topic_id}/links", json=links, headers=patient)).status_code == 403


async def test_admin_links_replace_one_block_type(client):
    topic_id = await topic()
    admin, _ = await user(client, "admin@example.com", "admin")
    first, second = await trial("First"), await trial("Second")
    await link(topic_id, "event", await event("Kept"))
    url = f"{API}/{topic_id}/links"

    for ids in ([first], [second, second]):
        res = await client.put(url, json={"block_type": "trial", "block_ids": ids}, headers=admin)
        assert res.status_code == 204, res.text
    body = await hub(client)
    assert titles(body, "trials") == ["Second"] and titles(body, "events") == ["Kept"]

    unknown = "00000000-0000-0000-0000-000000000000"
    for bad in ({"block_type": "trial", "block_ids": [first, unknown]},
                {"block_type": "request", "block_ids": []}):
        assert (await client.put(url, json=bad, headers=admin)).status_code == 400
    assert titles(await hub(client), "trials") == ["Second"]
    res = await client.put(f"{API}/{unknown}/links", json={"block_type": "trial", "block_ids": []}, headers=admin)
    assert res.status_code == 404


async def test_follow_and_unfollow(client):
    topic_id = await topic()
    headers, user_id = await user(client, "fan@example.com")
    url = f"{API}/{topic_id}/follow"
    assert (await client.post(url)).status_code in (401, 403)

    for _ in range(2):
        assert (await client.post(url, headers=headers)).status_code == 204
    assert await run("SELECT COUNT(*) FROM user_topic_interests WHERE user_id = $1", user_id) == 1
    assert (await hub(client, headers))["topic"]["following"] is True
    assert (await hub(client))["topic"]["following"] is False

    assert (await client.delete(url, headers=headers)).status_code == 204
    assert (await hub(client, headers))["topic"]["following"] is False
    missing = f"{API}/00000000-0000-0000-0000-000000000000/follow"
    assert (await client.post(missing, headers=headers)).status_code == 404


async def test_topic_changes_are_recorded_in_the_audit_log(client):
    admin, _ = await user(client, "admin@example.com", "admin")
    body = {"name": "HIV", "slug": "hiv", "topic_type": "condition", "plain_summary": "A virus."}
    topic_id = (await client.post(API, json=body, headers=admin)).json()["id"]
    await client.patch(f"{API}/{topic_id}", json={"name": "HIV care"}, headers=admin)
    await client.put(f"{API}/{topic_id}/links", json={"block_type": "trial", "block_ids": []}, headers=admin)

    res = await client.get("/api/v1/system/audit-logs", headers=admin, params={"category": "topic"})
    assert res.status_code == 200, res.text
    found = sorted((e["action"], e["target_type"], str(e["target_id"])) for e in res.json()["data"])
    assert found == [("topic.created", "topic", topic_id), ("topic.links_changed", "topic", topic_id),
                     ("topic.updated", "topic", topic_id)]
