"""What the admin portal needs to write topics and guides: every row, drafts, links one by one, and who was faster."""
import pytest

from app.tests.test_clinical_phase2 import trial, user
from app.tests.test_guides import create, doctor
from app.tests.test_topics import event, hub, link, resource, run, titles, topic

TOPICS = "/api/v1/topics"
GUIDES = "/api/v1/guides"
NOBODY = "00000000-0000-0000-0000-000000000000"
BODY = {"name": "Mpox", "slug": "mpox", "topic_type": "condition", "plain_summary": "A virus."}


@pytest.fixture
async def admin(client):
    await run("DELETE FROM guides")
    await run("DELETE FROM topics")
    headers, _ = await user(client, "admin@example.com", "admin")
    return headers


async def actions(target_id):
    return await run("SELECT array_agg(action ORDER BY created_at) FROM audit_logs WHERE target_id = $1", str(target_id))


async def links(client, headers, topic_id, block_type="trial", **params):
    res = await client.get(f"{TOPICS}/{topic_id}/links", headers=headers, params={"block_type": block_type, **params})
    assert res.status_code == 200, res.text
    return res.json()


def names(body):
    return [item["title"] for item in body["items"]]


# ---------------------------------------------------------------- drafts and hidden topics

async def test_only_admins_see_a_topic_that_is_not_public(client, admin):
    patient, _ = await user(client, "patient@example.com")
    res = await client.post(TOPICS, json={**BODY, "is_published": False}, headers=admin)
    assert res.status_code == 201, res.text
    made = res.json()
    assert made["is_published"] is False
    trial_id = await trial("A trial")
    await link(made["id"], "trial", trial_id)

    async def seen(headers):
        listed = [t["slug"] for t in (await client.get(TOPICS, headers=headers)).json()]
        page = (await client.get(f"{TOPICS}/mpox", headers=headers)).status_code
        follow = (await client.post(f"{TOPICS}/{made['id']}/follow", headers=patient)).status_code
        on_trial = [t["slug"] for t in (await client.get(f"/api/v1/trials/{trial_id}", headers=headers)).json()["topics"]]
        words = (await client.get("/api/v1/translate", params={"source_table": "topics", "source_id": made["id"], "lang": "fr"})).status_code
        found = await run("SELECT COUNT(*) FROM global_search_index WHERE block_type = 'topic' AND block_id = $1", made["id"])
        return listed, page, follow, on_trial, words, found

    for headers in ({}, patient):
        assert await seen(headers) == ([], 404, 404, [], 404, 0)
    assert (await hub(client, admin, "mpox"))["topic"]["is_published"] is False

    url = f"{TOPICS}/{made['id']}"
    assert (await client.patch(url, json={"is_published": True}, headers=admin)).status_code == 200
    for headers in ({}, patient):
        assert await seen(headers) == (["mpox"], 200, 204, ["mpox"], 200, 1)
    assert (await client.patch(url, json={"is_published": False}, headers=admin)).status_code == 200
    assert await seen(patient) == ([], 404, 404, [], 404, 0)
    assert (await client.patch(url, json={"name": "Mpox virus"}, headers=admin)).status_code == 200
    assert await actions(made["id"]) == ["topic.created", "topic.published", "topic.hidden", "topic.updated"]


async def test_a_topic_is_public_unless_it_says_otherwise(client, admin):
    assert (await client.post(TOPICS, json=BODY, headers=admin)).json()["is_published"] is True


async def test_admins_list_every_topic_with_what_belongs_to_it(client, admin):
    hiv, hidden = await topic("hiv"), await topic("asthma")
    await run("UPDATE topics SET is_published = FALSE WHERE id = $1", hidden)
    for title in ("One", "Two"):
        await link(hiv, "trial", await trial(title))
    await link(hiv, "resource", await resource("Leaflet"))
    await link(hiv, "guide", NOBODY)  # left behind by something that was deleted
    _, fan = await user(client, "fan@example.com")
    await run("INSERT INTO user_topic_interests (user_id, topic_id) VALUES ($1, $2)", fan, hiv)

    res = await client.get(f"{TOPICS}/admin/all", headers=admin)
    assert res.status_code == 200, res.text
    assert [(t["slug"], t["is_published"], t["followers"], t["links"]) for t in res.json()] == [
        ("asthma", False, 0, {}), ("hiv", True, 1, {"trial": 2, "resource": 1})]


async def test_a_new_topic_gets_the_trials_of_its_name(client, admin):
    by_area, other, second = await trial("By its condition"), await trial("Other"), await trial("Two conditions")
    await run("UPDATE clinical_trials SET disease_area = 'MPOX' WHERE trial_id = $1", by_area)
    await run("UPDATE clinical_trials SET disease_area = 'Flu' WHERE trial_id = $1", other)
    await run("""UPDATE clinical_trials SET disease_area = 'Flu', metadata = '{"areas": ["Flu", "Mpox"]}' WHERE trial_id = $1""", second)
    made = (await client.post(TOPICS, json=BODY, headers=admin)).json()
    assert names(await links(client, admin, made["id"])) == ["By its condition", "Two conditions"]


async def test_a_change_to_an_older_topic_is_refused(client, admin):
    made = (await client.post(TOPICS, json=BODY, headers=admin)).json()
    url = f"{TOPICS}/{made['id']}"
    first = await client.patch(url, json={"name": "First", "version": made["updated_at"]}, headers=admin)
    assert first.status_code == 200, first.text
    late = await client.patch(url, json={"name": "Late", "version": made["updated_at"]}, headers=admin)
    assert late.status_code == 409 and "Someone else" in late.json()["detail"]
    again = await client.patch(url, json={"name": "Again", "version": first.json()["updated_at"]}, headers=admin)
    assert again.json()["name"] == "Again"


# ---------------------------------------------------------------- what belongs to a topic

async def test_links_one_by_one(client, admin):
    hiv = await topic("hiv")
    kept, added = await trial("Kept"), await trial("Added later")
    await trial("A draft", status="Draft")
    await link(hiv, "trial", kept)

    assert names(await links(client, admin, hiv)) == ["Kept"]
    assert names(await links(client, admin, hiv, linked="false")) == ["Added later"]
    url = f"{TOPICS}/{hiv}/links/trial/{added}"
    for _ in range(2):
        assert (await client.put(url, headers=admin)).status_code == 204
    assert names(await links(client, admin, hiv)) == ["Added later", "Kept"]
    assert sorted(titles(await hub(client), "trials")) == ["Added later", "Kept"]

    for _ in range(2):  # the second time there is nothing to take out, and nothing to record
        assert (await client.delete(url, headers=admin)).status_code == 204
    assert names(await links(client, admin, hiv)) == ["Kept"]
    assert await actions(hiv) == ["topic.links_changed"] * 3
    assert await run("SELECT metadata->>'removed' FROM audit_logs WHERE metadata ? 'removed'") == "Added later"


async def test_links_search_and_pages(client, admin):
    hiv = await topic("hiv")
    for title in ("Alpha 100%", "Beta", "Alpha two", "Alpha one"):
        await trial(title)
    first = await links(client, admin, hiv, linked="false", q="alpha", limit=2)
    assert names(first) == ["Alpha 100%", "Alpha one"] and first["total"] == 3
    assert names(await links(client, admin, hiv, linked="false", q="alpha", limit=2, offset=2)) == ["Alpha two"]
    assert names(await links(client, admin, hiv, linked="false", q="0%")) == ["Alpha 100%"]
    assert await links(client, admin, hiv, q="alpha") == {"items": [], "total": 0}


async def test_what_is_not_public_cannot_be_added_but_can_be_taken_out(client, admin):
    hiv = await topic("hiv")
    draft = await create(client, admin, "draft", status="draft")
    private = await event("Only for a community")
    await run("UPDATE events SET community_id = $2 WHERE event_id = $1", private, await run(
        "INSERT INTO communities (name, type) VALUES ('Closed', 'general') RETURNING community_id"))
    hidden = {"trial": await trial("Draft", status="Draft"), "guide": draft["id"], "event": private,
              "resource": await resource("Waiting", approval="pending")}
    for block_type, block_id in hidden.items():
        assert (await links(client, admin, hiv, block_type, linked="false"))["items"] == [], block_type
        res = await client.put(f"{TOPICS}/{hiv}/links/{block_type}/{block_id}", headers=admin)
        assert res.status_code == 404, block_type

        await link(hiv, block_type, block_id)
        found = (await links(client, admin, hiv, block_type))["items"]
        assert [(i["id"], i["is_public"]) for i in found] == [(str(block_id), False)]
        assert (await client.delete(f"{TOPICS}/{hiv}/links/{block_type}/{block_id}", headers=admin)).status_code == 204
        assert (await links(client, admin, hiv, block_type))["total"] == 0

    for block_type, block_id in {"event": await event("Talk"), "resource": await resource("Leaflet"),
                                 "guide": (await create(client, admin, "public"))["id"]}.items():
        assert (await client.put(f"{TOPICS}/{hiv}/links/{block_type}/{block_id}", headers=admin)).status_code == 204
        assert (await links(client, admin, hiv, block_type))["items"][0]["is_public"] is True


async def test_a_trial_can_be_in_ten_topics(client, admin):
    trial_id = await trial("Busy")
    made = [await topic(f"topic-{n}") for n in range(11)]
    for topic_id in made[:10]:
        assert (await client.put(f"{TOPICS}/{topic_id}/links/trial/{trial_id}", headers=admin)).status_code == 204
    assert (await client.put(f"{TOPICS}/{made[0]}/links/trial/{trial_id}", headers=admin)).status_code == 204  # it is there
    res = await client.put(f"{TOPICS}/{made[10]}/links/trial/{trial_id}", headers=admin)
    assert res.status_code == 400 and "10 topics" in res.json()["detail"]


async def test_bad_links(client, admin):
    hiv, trial_id = await topic("hiv"), await trial("A trial")
    for wrong in ("request", "experience_review", "nothing"):
        assert (await client.get(f"{TOPICS}/{hiv}/links", headers=admin, params={"block_type": wrong})).status_code == 400
        for method in (client.put, client.delete):
            assert (await method(f"{TOPICS}/{hiv}/links/{wrong}/{trial_id}", headers=admin)).status_code == 400
    assert (await client.get(f"{TOPICS}/{NOBODY}/links", headers=admin, params={"block_type": "trial"})).status_code == 404
    assert (await client.put(f"{TOPICS}/{NOBODY}/links/trial/{trial_id}", headers=admin)).status_code == 404
    assert (await client.put(f"{TOPICS}/{hiv}/links/trial/{NOBODY}", headers=admin)).status_code == 404


# ---------------------------------------------------------------- guides

async def test_admins_list_every_guide(client, admin):
    hiv = await topic("hiv")
    await run("UPDATE topics SET is_published = FALSE WHERE id = $1", hiv)  # admins see its name all the same
    _, doc = await doctor(client)
    await create(client, admin, "old", status="archived")
    await create(client, admin, "draft", status="draft", topic_ids=[hiv])
    await create(client, admin, "live", reviewer_ids=[doc])
    rows = (await client.get(f"{GUIDES}/admin/all", headers=admin)).json()
    assert [(g["slug"], g["status"], g["topic_names"], len(g["reviewer_names"])) for g in rows] == [
        ("live", "published", [], 1), ("draft", "draft", ["HIV"], 0), ("old", "archived", [], 0)]
    detail = (await client.get(f"{GUIDES}/draft", headers=admin)).json()
    assert detail["status"] == "draft" and detail["topic_ids"] == [hiv] and detail["topics"] == []


async def test_finding_reviewers(client, admin):
    _, doc = await doctor(client, "ada@example.com")
    _, other = await doctor(client, "ben@example.com")
    await doctor(client, "new@example.com", verified=False)
    await user(client, "patient@example.com")
    await run("UPDATE users SET display_name = 'Ada Obi' WHERE id = $1", doc)
    await run("UPDATE users SET display_name = 'Ben 100%' WHERE id = $1", other)

    async def found(**params):
        res = await client.get(f"{GUIDES}/admin/reviewers", headers=admin, params=params)
        assert res.status_code == 200, res.text
        return [(r["id"], r["name"], r["role_title"]) for r in res.json()]

    assert [r[1] for r in await found()] == ["Ada Obi", "Ben 100%"]
    assert await found(q="obi") == [(doc, "Ada Obi", "Health worker")]
    assert [r[1] for r in await found(q="%")] == ["Ben 100%"]
    await run("UPDATE users SET status = 'suspended' WHERE id = $1", doc)
    assert await found(q="obi") == []


async def test_a_change_to_an_older_guide_is_refused(client, admin):
    guide = await create(client, admin)
    url = f"{GUIDES}/{guide['id']}"
    first = await client.patch(url, json={"title": "First", "version": guide["updated_at"]}, headers=admin)
    assert first.status_code == 200, first.text
    late = await client.patch(url, json={"title": "Late", "topic_ids": [], "version": guide["updated_at"]}, headers=admin)
    assert late.status_code == 409 and "Someone else" in late.json()["detail"]
    assert (await client.get(f"{GUIDES}/consent")).json()["title"] == "First"
    again = await client.patch(url, json={"title": "Again", "version": first.json()["updated_at"]}, headers=admin)
    assert again.status_code == 200


async def test_hiding_a_guide_is_recorded(client, admin):
    guide = await create(client, admin)
    for status in ("archived", "draft", "published"):
        assert (await client.patch(f"{GUIDES}/{guide['id']}", json={"status": status}, headers=admin)).status_code == 200
    assert await actions(guide["id"]) == ["guide.published", "guide.hidden", "guide.updated", "guide.published"]


async def test_reviewers_are_told_once_their_name_is_public(client, admin):
    _, doc = await doctor(client, "doc@example.com")
    _, second = await doctor(client, "second@example.com")

    async def told(user_id):
        return await run("SELECT COUNT(*) FROM notifications WHERE user_id = $1 AND type = 'verification_update'", user_id)

    guide = await create(client, admin, status="draft", reviewer_ids=[doc])
    url = f"{GUIDES}/{guide['id']}"
    assert await told(doc) == 0
    for change in ({"status": "published"}, {"title": "New title"}, {"reviewer_ids": [doc, second]}):
        assert (await client.patch(url, json=change, headers=admin)).status_code == 200
    assert (await told(doc), await told(second)) == (1, 1)
    message = await run("SELECT message || ' ' || link FROM notifications WHERE user_id = $1 AND type = 'verification_update'", second)
    assert '"New title"' in message and message.endswith("/guides/consent")


async def test_only_admins_use_these(client, admin):
    hiv, trial_id = await topic("hiv"), await trial("A trial")
    patient, _ = await user(client, "patient@example.com")
    security, security_id = await user(client, "security@example.com")
    await run("UPDATE users SET platform_role = 'security' WHERE id = $1", security_id)
    for headers, expected in ((patient, {403}), (security, {403}), ({}, {401, 403})):
        for res in (
            await client.get(f"{TOPICS}/admin/all", headers=headers),
            await client.get(f"{GUIDES}/admin/all", headers=headers),
            await client.get(f"{GUIDES}/admin/reviewers", headers=headers),
            await client.get(f"{TOPICS}/{hiv}/links", headers=headers, params={"block_type": "trial"}),
            await client.put(f"{TOPICS}/{hiv}/links/trial/{trial_id}", headers=headers),
            await client.delete(f"{TOPICS}/{hiv}/links/trial/{trial_id}", headers=headers),
        ):
            assert res.status_code in expected, res.url
