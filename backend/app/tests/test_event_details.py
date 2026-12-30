"""Speakers, language, places and the last day of an event, who sees who registered, and the slides and recordings that
people also find in Resources."""
import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.services.storage_service import get_private_storage
from app.tests.test_community_items import (  # noqa: F401  (ida is a fixture)
    PDF, VIDEO, decide, event_fields, get, headers, ida, ids, logged, suggest,
)
from app.tests.test_community_sharing import others, shared  # noqa: F401  (others is a fixture)
from app.tests.test_community_spaces import people  # noqa: F401  (a fixture)
from app.tests.test_moderation import BASE, fetch, fetchrow, make_user, notifications_for

pytestmark = pytest.mark.anyio

SLIDES = "https://slides.example.com/malaria"
SPEAKERS = [{"name": "Dr. Ada Bello", "about": "University of Lagos"}, {"name": "Femi Ojo", "about": None}]


def day(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


async def page(client, event_id, user=None) -> dict:
    res = await get(client, f"/events/{event_id}", user)
    assert res.status_code == 200, res.text
    return res.json()


async def add(client, user, community_id=None, days=20, **new) -> str:
    """An approved event. days: it can be over."""
    res = await suggest(client, user, community_id, **new)
    assert res.status_code == 201, res.text
    event_id = res.json()["event_id"]
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE events SET event_date = $2, approval_status = 'approved' WHERE event_id = $1", event_id, date.today() + timedelta(days=days)
        )
    return event_id


async def change(client, event_id, user, **new):
    now = await page(client, event_id, user)
    fields = ("title", "description", "type", "organizer", "event_date", "event_time", "timezone", "location", "virtual_link")
    return await client.put(f"{BASE}/events/{event_id}", json={**{f: now[f] for f in fields}, **new}, headers=headers(user))


async def register(client, event_id, user):
    return await client.post(f"{BASE}/events/{event_id}/register", headers=headers(user))


async def put_slides(client, event_id, user, link=None, file=None, name="slides.pdf"):
    return await client.put(
        f"{BASE}/events/{event_id}/slides", data={"link": link} if link else {}, headers=headers(user),
        files={"file": (name, file, "application/pdf")} if file else None,
    )


async def put_recording(client, event_id, user, link=VIDEO):
    return await client.put(f"{BASE}/events/{event_id}/recording", json={"link": link, "people_agreed": True}, headers=headers(user))


async def in_resources(client, user=None, community_id=None) -> dict:
    """Titles of the resources this person finds, with their type."""
    res = await get(client, "/resources/", user, **({"community_id": community_id} if community_id else {}))
    return {r["title"]: r["type"] for r in res.json()["data"]}


# ----------------------------------------------------------------------
# Speakers, language, places, last day
# ----------------------------------------------------------------------
async def test_the_new_details_are_kept_and_shown(client, people):  # noqa: F811
    res = await suggest(
        client, people["member"], speakers=[{"name": " Dr. Ada Bello ", "about": "University of Lagos"}, {"name": "Femi Ojo", "about": " "}],
        language="FR", max_participants=30, last_day_to_register=day(15),
    )
    assert res.status_code == 201, res.text
    event_id = res.json()["event_id"]
    assert res.json()["speakers"] == SPEAKERS
    waiting = (await get(client, "/events/pending", people["voche"])).json()["data"][0]
    assert (waiting["speakers"], waiting["language"], waiting["max_participants"]) == (SPEAKERS, "fr", 30)
    assert waiting["last_day_to_register"] == day(15)
    assert (await decide(client, "events", event_id, people["voche"])).status_code == 200

    seen = await page(client, event_id)
    assert (seen["speakers"], seen["language"], seen["max_participants"]) == (SPEAKERS, "fr", 30)
    assert seen["last_day_to_register"] == day(15) and seen["slides"] is None
    # Until midnight in Lagos, one hour ahead of UTC
    end = datetime.combine(date.today() + timedelta(days=15), datetime.min.time(), timezone.utc) + timedelta(hours=23)
    assert datetime.fromisoformat(seen["registration_deadline"].replace("Z", "+00:00")) == end
    listed = (await get(client, "/events/")).json()["data"][0]
    assert (listed["language"], listed["max_participants"]) == ("fr", 30)


async def test_what_is_refused(client, people):  # noqa: F811
    for new in (
        {"last_day_to_register": day(21)}, {"last_day_to_register": day(-1)}, {"max_participants": 0},
        {"speakers": [{"name": "A"}]}, {"speakers": [{"name": "Dr. Ada Bello"}] * 21}, {"language": "x"},
    ):
        assert (await suggest(client, people["member"], **new)).status_code == 422, new


async def test_an_unknown_time_zone_doesnt_break_the_last_day(client, people):  # noqa: F811
    event_id = await add(client, people["voche"], timezone="Mars/Base", last_day_to_register=day(3))
    assert (await page(client, event_id))["last_day_to_register"] == day(3)


async def test_correcting_them(client, people):  # noqa: F811
    event_id = await add(client, people["voche"], speakers=SPEAKERS, language="fr", max_participants=30, last_day_to_register=day(15))
    # Without the new fields they stay, and the last day moves along with the event
    assert (await change(client, event_id, people["voche"], event_date=day(27))).json()["changed"] == ["event_date"]
    seen = await page(client, event_id)
    assert (seen["speakers"], seen["language"], seen["max_participants"]) == (SPEAKERS, "fr", 30)
    assert seen["last_day_to_register"] == day(22)

    res = await change(
        client, event_id, people["voche"], speakers=SPEAKERS[:1], language=None, max_participants=None, last_day_to_register=day(25)
    )
    assert sorted(res.json()["changed"]) == ["language", "last_day_to_register", "max_participants", "speakers"]
    seen = await page(client, event_id)
    assert (seen["speakers"], seen["language"], seen["max_participants"]) == (SPEAKERS[:1], None, None)
    assert seen["last_day_to_register"] == day(25)

    # Sent as it was, with another date: it stays on that day
    await change(client, event_id, people["voche"], event_date=day(28), last_day_to_register=day(25))
    assert (await page(client, event_id))["last_day_to_register"] == day(25)
    await change(client, event_id, people["voche"], last_day_to_register=None)
    assert (await page(client, event_id))["registration_deadline"] is None
    assert (await change(client, event_id, people["voche"], last_day_to_register=day(29))).status_code == 422


async def test_there_cant_be_fewer_places_than_people(client, people):  # noqa: F811
    event_id = await add(client, people["voche"])
    for who in ("member", "guest"):
        assert (await register(client, event_id, people[who])).status_code in (200, 201)
    res = await change(client, event_id, people["voche"], max_participants=1)
    assert res.status_code == 409 and "2 people" in res.text
    assert (await change(client, event_id, people["voche"], max_participants=2)).status_code == 200
    res = await register(client, event_id, people["outsider"])
    assert res.status_code == 409 and "full" in res.text


async def test_two_people_cant_take_the_last_place(client, people):  # noqa: F811
    event_id = await add(client, people["voche"], max_participants=1)
    answers = await asyncio.gather(*(register(client, event_id, people[who]) for who in ("member", "guest", "outsider", "owner")))
    assert sorted(a.status_code < 300 for a in answers) == [False, False, False, True]
    assert (await page(client, event_id))["participants"] == 1


# ----------------------------------------------------------------------
# Who registered
# ----------------------------------------------------------------------
async def test_only_those_who_run_an_event_see_who_registered(client, people, ida):  # noqa: F811
    event_id = await add(client, people["member"], ida)
    for who in ("member", "guest", "admin"):
        await register(client, event_id, people[who])
    await client.delete(f"{BASE}/events/{event_id}/register", headers=headers(people["guest"]))

    address = f"/events/{event_id}/registrations"
    for who in ("moderator", "admin", "owner", "voche"):
        res = await get(client, address, people[who])
        assert res.status_code == 200, who
        assert {p["user_id"] for p in res.json()["data"]} == {people["member"]["id"], people["admin"]["id"]}
        assert all(p["name"] for p in res.json()["data"]) and "@" not in res.text
    # Not even whoever suggested it
    for who, status in (("member", 403), ("guest", 403), ("outsider", 404)):
        assert (await get(client, address, people[who])).status_code == status, who
    assert (await get(client, address)).status_code == 401


async def test_the_moderators_of_a_community_dont_see_it_for_all_of_voche(client, people, ida):  # noqa: F811
    event_id = await add(client, people["member"])
    assert (await get(client, f"/events/{event_id}/registrations", people["owner"])).status_code == 403


# ----------------------------------------------------------------------
# Slides
# ----------------------------------------------------------------------
async def test_slides_are_on_the_event_and_in_resources(client, people, ida):  # noqa: F811
    event_id = await add(client, people["member"], ida, days=-1, language="fr")
    for who in ("member", "guest"):
        async with PostgresDB.get_pool().acquire() as conn:
            await conn.execute("INSERT INTO event_registrations (event_id, user_id) VALUES ($1, $2)", event_id, people[who]["id"])
    for who, status in (("member", 403), ("guest", 403), ("outsider", 404), (None, 401)):
        assert (await put_slides(client, event_id, people[who] if who else None, file=PDF)).status_code == status, who
    assert (await page(client, event_id, people["member"]))["slides"] is None

    res = await put_slides(client, event_id, people["moderator"], file=PDF)
    assert res.status_code == 200 and res.json()["people_told"] == 2, res.text
    slides = (await page(client, event_id, people["guest"]))["slides"]
    assert slides == {"resource_id": res.json()["resource_id"], "url": None, "has_file": True, "file_size": len(PDF)}
    assert [n["title"] for n in await notifications_for(people["member"], "event_update")] == ["The slides are ready"]

    found = (await get(client, f"/resources/{slides['resource_id']}", people["guest"])).json()
    assert found["title"] == "Slides: Malaria members briefing" and found["category"] == "Events"
    assert (found["event_id"], found["event_part"], found["language"], found["type"]) == (event_id, "slides", "fr", "document")
    assert await in_resources(client, people["guest"], ida) == {"Slides: Malaria members briefing": "document"}
    assert (await get(client, f"/resources/{slides['resource_id']}/file", people["guest"])).status_code == 200
    for user in (None, people["outsider"]):  # they stay in the community, like the event
        assert await in_resources(client, user) == {}
        for path in ("", "/file", "/download"):
            assert (await get(client, f"/resources/{slides['resource_id']}{path}", user)).status_code == 404

    # A link instead of the file. Nobody is told again, and the old file is gone
    old = (await fetchrow("SELECT file_key FROM resources"))["file_key"]
    again = await put_slides(client, event_id, people["owner"], link=SLIDES)
    assert again.json() == {"resource_id": slides["resource_id"], "people_told": 0}
    slides = (await page(client, event_id, people["guest"]))["slides"]
    assert (slides["url"], slides["has_file"]) == (SLIDES, False)
    assert await get_private_storage().read(old) is None

    gone = await client.delete(f"{BASE}/events/{event_id}/slides", headers=headers(people["moderator"]))
    assert gone.status_code == 204 and await fetch("SELECT 1 FROM resources") == []
    assert (await client.delete(f"{BASE}/events/{event_id}/slides", headers=headers(people["moderator"]))).status_code == 404
    assert (await put_slides(client, event_id, people["moderator"], link=SLIDES)).json()["people_told"] == 0
    assert await logged(event_id, people["moderator"]) == ["event.slides_added", "event.slides_removed", "event.slides_added"]
    assert await logged(event_id, people["owner"]) == ["event.slides_changed"]


async def test_which_slides_are_refused(client, people):  # noqa: F811
    team = people["voche"]
    later = await add(client, team, days=3)
    assert (await put_slides(client, later, team, link=SLIDES)).status_code == 409
    over = await add(client, team, days=0)
    for link in ("http://slides.example.com/x", "javascript:alert(1)", "https://voche.org@evil.example.com/x"):
        assert (await put_slides(client, over, team, link=link)).status_code == 422, link
    assert (await put_slides(client, over, team)).status_code == 422
    assert (await put_slides(client, over, team, link=SLIDES, file=PDF)).status_code == 422
    assert (await put_slides(client, over, team, file=b"PK\x03\x04 a presentation", name="slides.pptx")).status_code == 400
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET status = 'cancelled' WHERE event_id = $1", over)
    assert (await put_slides(client, over, team, link=SLIDES)).status_code == 409
    assert await fetch("SELECT 1 FROM resources") == []


# ----------------------------------------------------------------------
# Recordings in Resources
# ----------------------------------------------------------------------
async def test_a_recording_is_also_a_resource(client, people):  # noqa: F811
    team = people["voche"]
    event_id = await add(client, team, days=-1)
    assert (await put_recording(client, event_id, team)).status_code == 200
    assert await in_resources(client) == {"Recording: Malaria members briefing": "video"}
    row = await fetchrow("SELECT resource_id, url, author, approval_status, event_part FROM resources")
    assert (row["url"], row["author"], row["approval_status"], row["event_part"]) == (VIDEO, "IDA", "approved", "recording")
    assert (await get(client, f"/resources/{row['resource_id']}")).json()["event_id"] == event_id

    # It follows the event, also a new link
    await put_recording(client, event_id, team, "https://vimeo.com/1")
    assert (await fetchrow("SELECT url FROM resources"))["url"] == "https://vimeo.com/1"
    assert (await change(client, event_id, team, title="Malaria for everyone", organizer="PHCC")).status_code == 200
    row = await fetchrow("SELECT title, author FROM resources")
    assert (row["title"], row["author"]) == ("Recording: Malaria for everyone", "PHCC")

    await client.delete(f"{BASE}/events/{event_id}/recording", headers=headers(team))
    assert await in_resources(client) == {}


async def test_an_event_added_with_a_recording(client, people):  # noqa: F811
    res = await suggest(client, people["voche"], event_date=day(-5), recording_link=VIDEO, people_agreed=True)
    assert res.status_code == 201, res.text
    assert await in_resources(client) == {"Recording: Malaria members briefing": "video"}


async def test_whoever_gets_a_shared_event_can_open_its_materials(client, people, ida, others):  # noqa: F811
    event_id = await add(client, people["moderator"], ida)
    await shared(client, people["admin"], "event", event_id, others)
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET event_date = CURRENT_DATE - 1 WHERE event_id = $1", event_id)
    resource_id = (await put_slides(client, event_id, people["moderator"], file=PDF)).json()["resource_id"]
    for path in ("", "/file"):
        assert (await get(client, f"/resources/{resource_id}{path}", others["member"])).status_code == 200, path
        assert (await get(client, f"/resources/{resource_id}{path}", people["outsider"])).status_code == 404, path


async def test_the_recordings_that_were_there_before(client, people, ida):  # noqa: F811
    """What migration 053 does with them, also when it runs twice."""
    team = people["voche"]
    old, in_ida, cancelled = [await add(client, team, community, days=-1) for community in (None, ida, None)]
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET recording_link = $1, recording_added_by = $2, recording_added_at = NOW()", VIDEO, team["id"])
        await conn.execute("UPDATE events SET status = 'cancelled' WHERE event_id = $1", cancelled)
        for _ in range(2):
            await conn.execute((MIGRATIONS_DIR / "053_event_and_resource_details.sql").read_text(encoding="utf-8"))
    rows = await fetch("SELECT event_id::text, community_id::text, url, event_part FROM resources")
    assert sorted((r["event_id"], r["community_id"]) for r in rows) == sorted([(old, None), (in_ida, ida)])
    assert {(r["url"], r["event_part"]) for r in rows} == {(VIDEO, "recording")}
    assert await in_resources(client) == {"Recording: Malaria members briefing": "video"}
