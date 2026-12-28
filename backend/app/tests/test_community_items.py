"""Events and resources of one community: who sees them, who adds them, who approves them, and that nothing gets out."""
import io
import zipfile
from datetime import date, timedelta

import pytest

from app.services.ai_service import find_context
from app.db.postgres import PostgresDB
from app.tests.test_community_spaces import SETTINGS, call, code, make_space, people, show, told  # noqa: F401 (people is a fixture)
from app.tests.test_moderation import BASE, fetch, fetchrow, notifications_for

PDF = b"%PDF-1.4\n% test document\n" + b"0" * 200
MEET = "https://meet.example.com/ida-members"
NEW_MEET = "https://meet.example.com/moved"
VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def headers(user) -> dict:
    return user["headers"] if user else {}


def event_fields(**new) -> dict:
    return {
        "title": "Malaria members briefing", "description": "The members talk about the new malaria guidelines.",
        "type": "webinar", "organizer": "IDA", "event_date": (date.today() + timedelta(days=20)).isoformat(),
        "event_time": "15:00:00", "timezone": "Africa/Lagos", "virtual_link": MEET, **new,
    }


async def suggest(client, user, community_id=None, **new):
    return await client.post(f"{BASE}/events/", json=event_fields(community_id=community_id, **new), headers=headers(user))


async def share(client, user, community_id=None, file=True, **new):
    form = {
        "title": "Malaria members handbook", "description": "A handbook about malaria that only the members of IDA get.",
        "type": "document", "category": "Education", "language": "en", **new,
    }
    if community_id:
        form["community_id"] = community_id
    return await client.post(
        f"{BASE}/resources/submit", data=form, headers=headers(user),
        files={"file": ("handbook.pdf", PDF, "application/pdf")} if file else None,
    )


async def get(client, path, user=None, **params):
    return await client.get(f"{BASE}{path}", params=params, headers=headers(user))


async def ids(client, what, user=None, community_id=None) -> list:
    res = await get(client, f"/{what}/", user, **({"community_id": community_id} if community_id else {}))
    assert res.status_code == 200, res.text
    return [item[f"{what[:-1]}_id"] for item in res.json()["data"]]


async def decide(client, what, item_id, user, decision="approve", reason=None):
    return await client.patch(
        f"{BASE}/{what}/{item_id}/approval", json={"decision": decision, "reason": reason}, headers=headers(user)
    )


async def remove(community_id, user) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE community_members SET status = 'removed' WHERE community_id = $1 AND user_id = $2", community_id, user["id"]
        )


async def logged(item_id, user) -> list:
    """What the audit log says this person did with it."""
    rows = await fetch(
        "SELECT action, metadata::text AS about FROM audit_logs WHERE target_id = $1 AND user_id = $2 ORDER BY created_at",
        item_id, user["id"],
    )
    assert all("Infectious Disease" in row["about"] or "community" in row["about"] for row in rows)
    return [row["action"] for row in rows]


@pytest.fixture
async def ida(people):  # noqa: F811
    return await make_space(**{role: people[role] for role in ("owner", "admin", "moderator", "member", "guest")})


@pytest.fixture
async def event_id(client, people, ida):  # noqa: F811
    res = await suggest(client, people["moderator"], ida)
    assert res.status_code == 201, res.text
    assert res.json()["approval_status"] == "approved"
    return res.json()["event_id"]


@pytest.fixture
async def resource_id(client, people, ida):  # noqa: F811
    res = await share(client, people["moderator"], ida)
    assert res.status_code == 201, res.text
    assert res.json()["approval_status"] == "approved"
    return res.json()["resource_id"]


# ----------------------------------------------------------------------
# What gets out
# ----------------------------------------------------------------------
@pytest.mark.parametrize("visibility", ["listed", "hidden"])
async def test_nothing_private_gets_out(client, people, ida, event_id, resource_id, visibility):  # noqa: F811
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE communities SET visibility = $2, joining = 'invite' WHERE community_id = $1", ida, visibility)
    for user in (None, people["outsider"]):
        for what, item_id in (("events", event_id), ("resources", resource_id)):
            assert item_id not in await ids(client, what, user)
            assert (await get(client, f"/{what}/", user, community_id=ida)).status_code == 404
            res = await get(client, f"/{what}/{item_id}", user)
            assert res.status_code == 404 and "Malaria" not in res.text
        for path in ("file", "download"):
            assert (await get(client, f"/resources/{resource_id}/{path}", user)).status_code == 404
        for key in ({}, {"key": "guess"}):
            assert (await get(client, f"/events/{event_id}/calendar.ics", user, **key)).status_code == 404

    outsider = headers(people["outsider"])
    rating = {"json": {"rating": 5}, "headers": outsider}
    progress = {"json": {"progress": 50}, "headers": outsider}
    assert (await client.post(f"{BASE}/events/{event_id}/register", headers=outsider)).status_code == 404
    assert (await client.post(f"{BASE}/resources/{resource_id}/rating", **rating)).status_code == 404
    assert (await client.patch(f"{BASE}/resources/{resource_id}/progress", **progress)).status_code == 404
    for target_type, target_id in (("event", event_id), ("resource", resource_id)):
        report = {"target_type": target_type, "target_id": target_id, "reason": "spam"}
        assert (await client.post(f"{BASE}/moderation/reports", json=report, headers=outsider)).status_code == 404
        assert (await client.post(f"{BASE}/moderation/reports", json=report, headers=headers(people["guest"]))).status_code == 201


async def test_a_private_one_answers_like_one_that_does_not_exist(client, people, event_id, resource_id):  # noqa: F811
    nothing = "00000000-0000-0000-0000-000000000000"
    outsider = people["outsider"]
    for what, item_id in (("events", event_id), ("resources", resource_id)):
        answers = [await decide(client, what, i, outsider) for i in (item_id, nothing)]
        assert answers[0].status_code == answers[1].status_code == 404 and answers[0].json() == answers[1].json()
    for method, path, body in (("PUT", "", event_fields()), ("POST", "/cancel", {}),
                               ("PUT", "/recording", {"link": VIDEO, "people_agreed": True}), ("DELETE", "/recording", None)):
        answers = [await client.request(method, f"{BASE}/events/{i}{path}", json=body, headers=headers(outsider))
                   for i in (event_id, nothing)]
        assert answers[0].status_code == answers[1].status_code == 404 and answers[0].json() == answers[1].json(), path


async def test_the_people_of_the_community_see_them(client, people, ida, event_id, resource_id):  # noqa: F811
    for name in ("owner", "moderator", "member", "guest", "voche"):
        user = people[name]
        assert await ids(client, "events", user, ida) == [event_id]
        assert await ids(client, "resources", user, ida) == [resource_id]
        # in their own place only, not between those for everyone
        assert event_id not in await ids(client, "events", user) and resource_id not in await ids(client, "resources", user)

        event = (await get(client, f"/events/{event_id}", user)).json()
        assert (event["community_slug"], event["community_name"]) == ("ida", "Space ida")
        runs_it = name not in ("member", "guest")
        assert event["can_change"] is runs_it and event["is_online"] is True
        assert event["virtual_link"] == (MEET if runs_it else None)
        resource = (await get(client, f"/resources/{resource_id}", user)).json()
        assert resource["community_slug"] == "ida" and resource["can_rate"] is (name != "guest")
        assert (await get(client, f"/resources/{resource_id}/file", user)).status_code == 200


async def test_those_for_everyone_are_still_for_everyone(client, people, ida):  # noqa: F811
    voche = people["voche"]
    event_id = (await suggest(client, voche)).json()["event_id"]
    resource_id = (await share(client, voche)).json()["resource_id"]
    for user in (None, people["member"]):
        assert await ids(client, "events", user) == [event_id] and await ids(client, "resources", user) == [resource_id]
        event = (await get(client, f"/events/{event_id}", user)).json()
        assert event["community_slug"] is None and event["calendar_key"] is None and event["can_change"] is False
        assert (await get(client, f"/resources/{resource_id}", user)).json()["can_rate"] is True
        assert (await get(client, f"/events/{event_id}/calendar.ics", user)).status_code == 200
    # running a community gives nothing outside it
    owner = people["owner"]
    assert code(await decide(client, "events", event_id, owner)) == (403, "MODERATORS_ONLY")
    assert (await client.post(f"{BASE}/events/{event_id}/cancel", json={}, headers=headers(owner))).status_code == 403
    assert (await get(client, "/events/pending", owner)).status_code == 403
    assert await ids(client, "events", owner, ida) == []


async def test_a_public_community_shows_them_to_everyone(client, people):  # noqa: F811
    space = await make_space("trials", "public", "open", moderator=people["moderator"])
    event_id = (await suggest(client, people["moderator"], space)).json()["event_id"]
    resource_id = (await share(client, people["moderator"], space)).json()["resource_id"]
    for user in (None, people["outsider"]):
        assert await ids(client, "events", user, space) == [event_id]
        assert await ids(client, "resources", user, space) == [resource_id]
        assert (await get(client, f"/events/{event_id}", user)).status_code == 200
        assert (await get(client, f"/resources/{resource_id}", user)).json()["can_rate"] is False
        assert event_id not in await ids(client, "events", user)
    rating = await client.post(f"{BASE}/resources/{resource_id}/rating", json={"rating": 1}, headers=headers(people["outsider"]))
    assert code(rating) == (403, "MEMBERS_ONLY")
    assert code(await suggest(client, people["outsider"], space)) == (403, "MEMBERS_ONLY")


async def test_related_resources_come_from_the_same_place(client, people, ida, resource_id):  # noqa: F811
    for_all = (await share(client, people["voche"], title="A handbook for everyone")).json()["resource_id"]
    second = (await share(client, people["moderator"], ida, title="A second handbook")).json()["resource_id"]
    page = (await get(client, f"/resources/{for_all}", people["member"])).text
    assert resource_id not in page and second not in page
    page = (await get(client, f"/resources/{resource_id}", people["member"])).text
    assert second in page and for_all not in page


async def test_the_assistant_only_knows_what_everyone_can_read(client, people, ida, resource_id):  # noqa: F811
    for_all = (await share(client, people["voche"], title="Malaria for everyone")).json()["resource_id"]
    async with PostgresDB.get_pool().acquire() as conn:
        assert "Malaria for everyone" in str(await find_context(conn, "malaria handbook"))
        assert "Malaria members handbook" not in str(await find_context(conn, "malaria handbook"))
        await conn.execute("UPDATE resources SET approval_status = 'pending' WHERE resource_id = $1", for_all)
        assert "Malaria for everyone" not in str(await find_context(conn, "malaria handbook"))


# ----------------------------------------------------------------------
# Adding and approving
# ----------------------------------------------------------------------
async def test_who_can_add_something(client, people, ida):  # noqa: F811
    for add in (suggest, share):
        assert (await add(client, None, ida)).status_code == 401
        assert (await add(client, people["outsider"], ida)).status_code == 404
        assert code(await add(client, people["guest"], ida)) == (403, "MEMBERS_ONLY")
        for name, status in (("member", "pending"), ("moderator", "approved"), ("admin", "approved"), ("owner", "approved")):
            res = await add(client, people[name], ida)
            assert (res.status_code, res.json()["approval_status"]) == (201, status), res.text
            what = "event" if add is suggest else "resource"
            assert await logged(res.json()[f"{what}_id"], people[name]) == ([f"{what}.published"] if status == "approved" else [])
    # a member may share here, without the rules for the hub of all of VOCHE
    assert (await share(client, people["member"])).status_code == 403


async def test_an_open_forum_has_no_events(client, people):  # noqa: F811
    async with PostgresDB.get_pool().acquire() as conn:
        forum = str(await conn.fetchval(
            "INSERT INTO communities (name, description, type) VALUES ('Forum', 'Open', 'general') RETURNING community_id"
        ))
    assert (await suggest(client, people["member"], forum)).status_code == 404
    assert (await get(client, "/events/", None, community_id=forum)).status_code == 404


@pytest.mark.parametrize("what, add", [("events", suggest), ("resources", share)])
async def test_the_moderators_decide(client, people, ida, what, add):  # noqa: F811
    member, moderator = people["member"], people["moderator"]
    item_id = (await add(client, member, ida)).json()[f"{what[:-1]}_id"]
    assert await told(moderator) == [f"New {what[:-1]} in Space ida"]
    assert (await fetchrow("SELECT COUNT(*) AS n FROM notifications WHERE user_id = $1", people["voche"]["id"]))["n"] == 0
    assert (await show(client, moderator))["waiting_items"] == 1
    assert (await show(client, member))["waiting_items"] == 0

    # until then only for whoever added it and those who decide
    assert await ids(client, what, member, ida) == []
    for name, status in (("member", 200), ("moderator", 200), ("voche", 200), ("guest", 404), ("outsider", 404)):
        assert (await get(client, f"/{what}/{item_id}", people[name])).status_code == status, name
    for name, status in (("member", 403), ("guest", 403), ("outsider", 404)):
        assert (await get(client, f"/{what}/pending", people[name], community_id=ida)).status_code == status
        assert (await decide(client, what, item_id, people[name])).status_code == status

    waiting = (await get(client, f"/{what}/pending", moderator, community_id=ida)).json()["data"]
    assert [w[f"{what[:-1]}_id"] for w in waiting] == [item_id]
    assert member["email"] not in str(waiting)  # the VOCHE Team sees it, moderators don't
    assert member["email"] in (await get(client, f"/{what}/pending", people["voche"])).text

    assert (await decide(client, what, item_id, moderator)).status_code == 200
    assert await ids(client, what, member, ida) == [item_id]
    note = (await notifications_for(member, f"{what[:-1]}_update"))[0]
    assert "Space ida" in note["message"] and note["link"] == f"/{what}/{item_id}"
    log = await fetch("SELECT action, metadata::text AS about FROM audit_logs WHERE target_id = $1", item_id)
    assert log[0]["action"] == f"{what[:-1]}.approved" and "Space ida" in log[0]["about"]

    second = (await add(client, member, ida)).json()[f"{what[:-1]}_id"]
    assert (await decide(client, what, second, moderator, "reject", "We have this already")).status_code == 200
    assert await ids(client, what, member, ida) == [item_id]
    links = {n["link"] for n in await notifications_for(member, f"{what[:-1]}_update")}
    assert f"/community/ida?tab={what}" in links


async def test_moderators_only_decide_in_their_own_community(client, people, ida):  # noqa: F811
    other = await make_space("phcc", owner=people["outsider"], member=people["member"])
    event_id = (await suggest(client, people["member"], other)).json()["event_id"]
    assert (await decide(client, "events", event_id, people["moderator"])).status_code == 404
    waiting = (await get(client, "/events/pending", people["moderator"], community_id=ida)).json()
    assert waiting["data"] == [] and waiting["meta"]["total"] == 0
    assert (await decide(client, "events", event_id, people["outsider"])).status_code == 200


async def test_the_team_decides_when_nobody_moderates(client, people):  # noqa: F811
    space = await make_space("phcc", member=people["member"])
    await suggest(client, people["member"], space)
    note = (await notifications_for(people["voche"], "event_update"))[0]
    assert "in Space phcc" in note["message"] and note["link"].startswith("/admin")


# ----------------------------------------------------------------------
# After it was published
# ----------------------------------------------------------------------
async def test_moderators_change_and_cancel_their_events(client, people, event_id):  # noqa: F811
    member, moderator = people["member"], people["moderator"]
    url = f"{BASE}/events/{event_id}"
    assert (await client.post(f"{url}/register", headers=headers(member))).status_code == 200
    assert (await get(client, f"/events/{event_id}", member)).json()["virtual_link"] == MEET

    for user, status in ((member, 403), (people["guest"], 403)):
        assert (await client.put(url, json=event_fields(title="Another title"), headers=headers(user))).status_code == status
        assert (await client.post(f"{url}/cancel", json={}, headers=headers(user))).status_code == status
    res = await client.put(url, json=event_fields(virtual_link=NEW_MEET), headers=headers(moderator))
    assert res.status_code == 200 and res.json() == {"changed": ["virtual_link"], "people_told": 1}
    assert (await client.post(f"{url}/cancel", json={"reason": "No room"}, headers=headers(moderator))).status_code == 200
    assert (await logged(event_id, moderator))[-2:] == ["event.changed", "event.cancelled"]

    # Not those for all of VOCHE
    general = (await suggest(client, people["voche"])).json()["event_id"]
    url = f"{BASE}/events/{general}"
    assert (await client.put(url, json=event_fields(title="Another title"), headers=headers(moderator))).status_code == 403
    assert (await client.post(f"{url}/cancel", json={}, headers=headers(moderator))).status_code == 403


async def test_whoever_left_hears_and_sees_nothing_more(client, people, ida, event_id):  # noqa: F811
    member, moderator = people["member"], people["moderator"]
    own = (await suggest(client, member, ida, title="Suggested by the member")).json()["event_id"]
    await decide(client, "events", own, moderator)
    for i in (event_id, own):
        assert (await client.post(f"{BASE}/events/{i}/register", headers=headers(member))).status_code == 200
    assert len((await get(client, "/users/me/events", member)).json()["data"]) == 2
    assert MEET in (await get(client, "/events/my-suggestions", member)).text
    before = len(await notifications_for(member, "event_update"))

    await remove(ida, member)
    for i in (event_id, own):
        res = await client.put(f"{BASE}/events/{i}", json=event_fields(virtual_link=NEW_MEET), headers=headers(moderator))
        assert res.json()["people_told"] == 0
        assert (await get(client, f"/events/{i}", member)).status_code == 404
    assert len(await notifications_for(member, "event_update")) == before
    for path in ("/users/me/events", "/events/my-suggestions"):
        res = await get(client, path, member)
        assert res.json()["data"] == [] and res.json()["meta"]["total"] == 0


async def test_the_data_download_has_no_link_to_a_community_someone_left(client, people, ida):  # noqa: F811
    from app.services.data_export_service import SECTIONS
    member = people["member"]
    await suggest(client, member, ida)
    query = next(s.query for s in SECTIONS if s.title == "Events you sent in")
    assert (await fetchrow(query, member["id"]))["link"] == MEET
    await remove(ida, member)
    row = await fetchrow(query, member["id"])
    assert row["link"] is None and row["title"] == "Malaria members briefing"  # what they wrote stays theirs


async def test_moderators_add_the_recording(client, people, ida):  # noqa: F811
    past = {"event_date": (date.today() - timedelta(days=3)).isoformat(), "recording_link": VIDEO, "people_agreed": True}
    assert (await suggest(client, people["member"], ida, **past)).status_code == 403
    event_id = (await suggest(client, people["moderator"], ida, **past)).json()["event_id"]
    url = f"{BASE}/events/{event_id}/recording"
    assert (await client.delete(url, headers=headers(people["member"]))).status_code == 403
    assert (await client.delete(url, headers=headers(people["moderator"]))).status_code == 204
    body = {"link": VIDEO, "people_agreed": True}
    assert (await client.put(url, json=body, headers=headers(people["member"]))).status_code == 403
    assert (await client.put(url, json=body, headers=headers(people["moderator"]))).status_code == 200
    assert await logged(event_id, people["moderator"]) == ["event.published", "event.recording_removed", "event.recording_added"]


async def test_the_calendar_file_opens_with_its_key(client, people, ida, event_id):  # noqa: F811
    key = (await get(client, f"/events/{event_id}", people["guest"])).json()["calendar_key"]
    res = await get(client, f"/events/{event_id}/calendar.ics", key=key)  # a phone, without a sign-in
    assert res.status_code == 200 and "Malaria members briefing" in res.text and MEET not in res.text
    other = (await suggest(client, people["moderator"], ida)).json()["event_id"]
    assert (await get(client, f"/events/{other}/calendar.ics", key=key)).status_code == 404


async def test_what_was_shared_with_the_members_never_becomes_public(client, people, ida, event_id):  # noqa: F811
    assert await fetch("SELECT 1 FROM forum_posts WHERE community_id = $1", ida) == []
    res = await call(client, "PUT", "/ida", people["owner"], json={**SETTINGS, "visibility": "public"})
    assert code(res) == (409, "HAS_POSTS")
    async with PostgresDB.get_pool().acquire() as conn:
        with pytest.raises(Exception, match="violates foreign key"):
            await conn.execute("DELETE FROM communities WHERE community_id = $1", ida)
