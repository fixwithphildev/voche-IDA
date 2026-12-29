"""The home page of a member: what is new for them, their calendar, and the private link to it. Nothing of a community
they are not in."""
from datetime import date, timedelta

import pytest

from app.db.postgres import PostgresDB
from app.tests.test_community_items import (  # noqa: F401  (ida, event_id and resource_id are fixtures)
    MEET, event_id, get, headers, ida, remove, resource_id, suggest,
)
from app.tests.test_community_sharing import (  # noqa: F401  (others and post_id are fixtures)
    SHARES, members_share, others, post_id, share, share_id, shared, stop,
)
from app.tests.test_community_spaces import make_space, people  # noqa: F401  (people is a fixture)
from app.tests.test_event_calendar import fields
from app.tests.test_moderation import BASE, make_community, make_post

HOME = f"{BASE}/home"
SOON = (date.today() + timedelta(days=20)).isoformat()


async def run(sql, *values):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.execute(sql, *values)


async def write(client, community_id, user, title) -> str:
    """A published post."""
    post = (await make_post(client, community_id, user, title=title))["post_id"]
    await run("UPDATE forum_posts SET moderation_status = 'approved' WHERE post_id = $1", post)
    return post


async def feed(client, user, **params) -> list:
    res = await get(client, "/home/feed", user, **params)
    assert res.status_code == 200, res.text
    return res.json()["data"]


async def new_for(client, user, **params) -> list:
    return [item["item_id"] for item in await feed(client, user, **params)]


async def calendar(client, user, start=date.today(), days=60) -> dict:
    res = await get(client, "/home/calendar", user, date_from=start.isoformat(), date_to=(start + timedelta(days=days)).isoformat())
    assert res.status_code == 200, res.text
    return {event["event_id"]: event for event in res.json()}


async def new_link(client, user) -> str:
    res = await client.post(f"{HOME}/calendar-link", headers=headers(user))
    assert res.status_code == 201, res.text
    return res.json()["key"]


async def open_link(client, key):
    return await client.get(f"{HOME}/calendar/{key}.ics")


# ----------------------------------------------------------------------
# What is new
# ----------------------------------------------------------------------
async def test_the_feed_has_what_is_new_in_my_communities(client, people, ida, post_id, event_id, resource_id):  # noqa: F811
    for name in ("owner", "member", "guest"):
        assert await new_for(client, people[name]) == [resource_id, event_id, post_id]
    post, event = (await feed(client, people["member"]))[2], (await feed(client, people["member"]))[1]
    assert post["kind"] == "post" and post["title"] == "A note for our members" and post["author_name"]
    assert post["community_slug"] == "ida" and post["community_id"] == ida and not post["is_shared"]
    assert event["kind"] == "event" and event["type"] == "webinar" and event["event_date"] == SOON
    assert event["starts_at"] == f"{SOON}T14:00:00Z"  # three o'clock in Lagos
    assert post["event_date"] is None and post["starts_at"] is None
    assert MEET not in str(await feed(client, people["member"]))

    # Not for others: the VOCHE Team reads IDA, but isn't in it
    for name in ("outsider", "voche"):
        assert await new_for(client, people[name]) == []
    await remove(ida, people["member"])
    assert await new_for(client, people["member"]) == []
    assert (await client.get(f"{HOME}/feed")).status_code == 401


async def test_the_feed_leaves_out_what_is_not_published_or_over(client, people, ida, post_id, event_id, resource_id):  # noqa: F811
    waiting = await make_post(client, ida, people["member"], title="Waits for a yes")
    await suggest(client, people["member"], ida)
    assert waiting["post_id"] not in await new_for(client, people["member"])
    assert len(await new_for(client, people["owner"])) == 3

    await run("UPDATE forum_posts SET is_deleted = TRUE WHERE post_id = $1", post_id)
    await run("UPDATE events SET event_date = CURRENT_DATE - 1 WHERE event_id = $1", event_id)
    assert await new_for(client, people["owner"]) == [resource_id]
    await run("UPDATE events SET event_date = CURRENT_DATE, status = 'cancelled' WHERE event_id = $1", event_id)
    assert await new_for(client, people["owner"]) == [resource_id]
    await run("UPDATE communities SET is_active = FALSE WHERE community_id = $1", ida)
    assert await new_for(client, people["owner"]) == []


async def test_the_feed_has_what_is_for_everyone(client, people, ida, post_id):  # noqa: F811
    forum = await make_community()
    open_post = await write(client, forum, people["outsider"], "An open question")
    open_event = (await suggest(client, people["voche"])).json()["event_id"]
    portal = await make_space("portal", visibility="public", joining="open", owner=people["owner"])
    elsewhere = await write(client, portal, people["owner"], "A public community that I am not in")

    assert await new_for(client, people["member"]) == [open_event, open_post, post_id]
    assert await new_for(client, people["member"], only_mine=True) == [post_id]
    assert await new_for(client, people["outsider"]) == [open_event, open_post]
    assert elsewhere in await new_for(client, people["owner"])
    everyone = {item["item_id"]: item for item in await feed(client, people["outsider"])}
    assert everyone[open_event]["community_id"] is None and everyone[open_post]["community_slug"] is None
    assert not any(item["is_shared"] for item in everyone.values())


async def test_the_feed_has_what_was_shared(client, people, ida, others, post_id, event_id):  # noqa: F811
    member = others["member"]
    await members_share()
    old = "UPDATE {} SET created_at = NOW() - INTERVAL '30 days' WHERE {} = $1"
    await run(old.format("forum_posts", "post_id"), post_id)
    await share(client, people["moderator"], "post", post_id)
    assert await new_for(client, member) == []  # still waits for a yes
    at = await share_id(client, people["moderator"], "post", post_id)
    await client.put(f"{SHARES}/{at}", json={"accept": True}, headers=headers(others["moderator"]))
    recent = await write(client, others["id"], others["moderator"], "From PHCC itself")
    await run("UPDATE forum_posts SET created_at = NOW() - INTERVAL '5 days' WHERE post_id = $1", recent)

    # New for them since the day it was shared, however old it is
    assert await new_for(client, member, only_mine=True) == [post_id, recent]
    item = (await feed(client, member))[0]
    assert item["is_shared"] and item["community_name"] == "Space ida"
    assert (await feed(client, people["member"]))[-1]["item_id"] == post_id  # in IDA it is as old as it is
    await stop(client, people["moderator"], at)
    assert await new_for(client, member) == [recent]

    # With all of VOCHE
    assert (await client.post(f"{SHARES}/event/{event_id}", json={"community": None}, headers=headers(people["voche"]))).status_code == 201
    assert await new_for(client, people["outsider"]) == [event_id]
    assert await new_for(client, people["outsider"], only_mine=True) == []


async def test_the_feed_comes_in_pages(client, people, ida):  # noqa: F811
    written = [await write(client, ida, people["owner"], f"Post number {n}") for n in range(5)]
    pages = [(await get(client, "/home/feed", people["guest"], page=page, limit=2)).json() for page in (1, 2, 3)]
    assert [item["item_id"] for page in pages for item in page["data"]] == written[::-1]
    assert [page["has_more"] for page in pages] == [True, True, False]


# ----------------------------------------------------------------------
# The calendar
# ----------------------------------------------------------------------
async def test_the_calendar_has_my_communities_and_what_is_for_everyone(client, people, ida, others, event_id):  # noqa: F811
    for_all = (await suggest(client, people["voche"], title="For all of VOCHE")).json()["event_id"]
    phcc = (await suggest(client, others["moderator"], others["id"], title="For PHCC only")).json()["event_id"]
    portal = await make_space("portal", visibility="public", joining="open", owner=people["owner"])
    public = (await suggest(client, people["owner"], portal, title="Of a public community")).json()["event_id"]

    mine = await calendar(client, people["member"])
    assert set(mine) == {event_id, for_all}
    assert mine[event_id]["in_my_communities"] and not mine[for_all]["in_my_communities"]
    assert mine[event_id]["starts_at"] and mine[event_id]["community_name"] == "Space ida"
    assert set(await calendar(client, people["outsider"])) == set(await calendar(client, people["voche"])) == {for_all}
    assert set(await calendar(client, people["owner"])) == {event_id, for_all, public}
    assert MEET not in str(mine)

    await members_share()
    await shared(client, people["moderator"], "event", event_id, others)
    theirs = await calendar(client, others["member"])
    assert set(theirs) == {event_id, for_all, phcc} and theirs[event_id]["in_my_communities"]

    await client.post(f"{BASE}/events/{event_id}/register", headers=headers(people["member"]))
    assert (await calendar(client, people["member"]))[event_id]["registration_status"] == "registered"
    assert await calendar(client, people["member"], days=5) == {}
    assert (await client.get(f"{HOME}/calendar")).status_code in (401, 422)
    for start, end in (("2027-03-02", "2027-03-01"), ("2027-01-01", "2029-01-01")):
        assert (await get(client, "/home/calendar", people["member"], date_from=start, date_to=end)).status_code == 422


# ----------------------------------------------------------------------
# The private link
# ----------------------------------------------------------------------
async def test_the_link_opens_the_calendar_without_a_sign_in(client, people, ida, event_id):  # noqa: F811
    member = people["member"]
    assert (await get(client, "/home/calendar-link", member)).json() is None
    key = await new_link(client, member)
    assert (await get(client, "/home/calendar-link", member)).json()["key"] == key

    res = await open_link(client, key)
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/calendar")
    assert res.headers["cache-control"] == "private, no-cache"
    file = fields(res.text)
    assert file["SUMMARY"] == "Malaria members briefing" and file["UID"] == f"{event_id}@voche.org" and file["X-WR-CALNAME"] == "VOCHE"
    assert file["DTSTART"].endswith("T140000Z")  # three o'clock in Lagos
    assert MEET not in res.text

    # What changes on VOCHE changes there too
    await run("UPDATE events SET status = 'cancelled', title = 'Moved' WHERE event_id = $1", event_id)
    file = fields((await open_link(client, key)).text)
    assert file["SUMMARY"] == "Cancelled: Moved" and file["STATUS"] == "CANCELLED"
    await remove(ida, member)
    assert "Moved" not in (await open_link(client, key)).text


async def test_events_of_the_last_month_stay_and_older_ones_go(client, people, ida, event_id):  # noqa: F811
    key = await new_link(client, people["member"])
    for days, stays in ((29, True), (31, False)):
        await run("UPDATE events SET event_date = CURRENT_DATE - $2::int WHERE event_id = $1", event_id, days)
        assert (str(event_id) in (await open_link(client, key)).text) is stays


async def test_an_event_without_a_known_hour_takes_the_day(client, people, ida, event_id):  # noqa: F811
    await run("UPDATE events SET timezone = 'Lagos, I think', event_date = '2027-02-28' WHERE event_id = $1", event_id)
    file = fields((await open_link(client, await new_link(client, people["member"]))).text)
    assert file["DTSTART;VALUE=DATE"] == "20270228" and file["DTEND;VALUE=DATE"] == "20270301"


async def test_only_the_newest_link_works_and_only_while_the_account_does(client, people, ida, event_id):  # noqa: F811
    member = people["member"]
    old = await new_link(client, member)
    key = await new_link(client, member)
    assert key != old and (await open_link(client, old)).status_code == 404
    assert (await open_link(client, key)).status_code == 200

    # Neither a guess, nor a part of it, nor what the database says
    link_id = key[:32]
    for guess in ("x", link_id, link_id + "0" * 32, key[:-1], key.upper(), f"{key}0", "a" * 100):
        assert (await open_link(client, guess)).status_code == 404, guess

    for status in ("suspended", "deleted"):
        await run("UPDATE users SET status = $2 WHERE id = $1", member["id"], status)
        assert (await open_link(client, key)).status_code == 404, status
    await run("UPDATE users SET status = 'active' WHERE id = $1", member["id"])
    assert (await open_link(client, key)).status_code == 200

    assert (await client.delete(f"{HOME}/calendar-link", headers=headers(people["owner"]))).status_code == 204
    assert (await open_link(client, key)).status_code == 200  # that was someone else's
    assert (await client.delete(f"{HOME}/calendar-link", headers=headers(member))).status_code == 204
    assert (await open_link(client, key)).status_code == 404
    assert (await client.post(f"{HOME}/calendar-link")).status_code == 401
