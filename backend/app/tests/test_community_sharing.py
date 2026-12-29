"""Sharing between communities: who shares, who says yes, what the others see of it, and that nothing else gets out."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_community_committees import make_committee
from app.tests.test_community_groups import finish, make_group
from app.tests.test_community_items import (  # noqa: F401  (ida, event_id and resource_id are fixtures)
    MEET, NEW_MEET, event_fields, event_id, get, headers, ida, ids, remove, resource_id, share as add_resource, suggest,
)
from app.tests.test_community_spaces import call, code, make_space, people, show, told  # noqa: F401  (people is a fixture)
from app.tests.test_moderation import BASE, fetch, fetchrow, make_post, make_reply, make_user, notifications_for

SHARES = f"{BASE}/community/shares"
DETAILS = {"description": "A test space", "rules": "", "colour": "blue", "visibility": "listed", "joining": "request"}


@pytest.fixture
async def others(client, people):  # noqa: F811
    """PHCC, another private community, with a moderator and a member who are not in IDA."""
    found = {name: await make_user(client, f"phcc-{name}@example.com", "patient") for name in ("moderator", "member")}
    found["id"] = await make_space("phcc", **{name: found[name] for name in ("moderator", "member")})
    return found


@pytest.fixture
async def post_id(client, people, ida):  # noqa: F811
    """An approved post of a moderator of IDA, with one reply."""
    post = await make_post(client, ida, people["moderator"], title="A note for our members")
    await make_reply(client, ida, post["post_id"], people["member"])
    return post["post_id"]


async def share(client, user, kind, item_id, community="phcc"):
    return await client.post(f"{SHARES}/{kind}/{item_id}", json={"community": community}, headers=headers(user))


async def places(client, user, kind, item_id) -> dict:
    res = await client.get(f"{SHARES}/{kind}/{item_id}", headers=headers(user))
    assert res.status_code == 200, res.text
    return res.json()


async def share_id(client, user, kind, item_id, community="phcc") -> str:
    return next(s["share_id"] for s in (await places(client, user, kind, item_id))["shares"] if s["to_slug"] == community)


async def answer(client, user, share, accept=True):
    return await client.put(f"{SHARES}/{share}", json={"accept": accept}, headers=headers(user))


async def stop(client, user, share):
    return await client.delete(f"{SHARES}/{share}", headers=headers(user))


async def received(client, user, community="phcc") -> dict:
    res = await client.get(SHARES, params={"community": community} if community else {}, headers=headers(user))
    assert res.status_code == 200, res.text
    return {s["title"]: s["status"] for s in res.json()}


async def shared(client, sharer, kind, item_id, others, community="phcc") -> str:
    """Shared, and accepted by the moderator of PHCC."""
    res = await share(client, sharer, kind, item_id, community)
    assert res.status_code == 201 and res.json() == {"status": "pending"}, res.text
    found = await share_id(client, sharer, kind, item_id, community)
    assert (await answer(client, others["moderator"], found)).status_code == 204
    return found


async def post_page(client, user, community_id, post_id):
    return await client.get(f"{BASE}/community/{community_id}/posts/{post_id}", headers=headers(user))


async def posts(client, user, community_id=None) -> list:
    res = await client.get(f"{BASE}/community/{community_id}/posts" if community_id else f"{BASE}/community/feed", headers=headers(user))
    assert res.status_code == 200, res.text
    return [p["post_id"] for p in res.json()["data"]]


async def members_share(slug="ida", on=True) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE communities SET members_can_share = $2 WHERE slug = $1", slug, on)


async def set_role(community_id, user, role) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE community_members SET role = $3 WHERE community_id = $1 AND user_id = $2", community_id, user["id"], role
        )


# ----------------------------------------------------------------------
# From asking to stopping
# ----------------------------------------------------------------------
async def test_an_event_goes_to_another_community(client, people, ida, others, event_id):  # noqa: F811
    admin, member, moderator = people["admin"], others["member"], others["moderator"]
    assert (await share(client, admin, "event", event_id)).json() == {"status": "pending"}

    # Only who decides sees it now
    assert (await get(client, f"/events/{event_id}", member)).status_code == 404
    assert event_id not in await ids(client, "events", member, others["id"])
    page = await get(client, f"/events/{event_id}", moderator)
    assert page.status_code == 200 and page.json()["can_change"] is page.json()["can_share"] is False
    assert await told(moderator) == ["Space ida wants to share an event"]
    assert (await show(client, moderator, "phcc"))["waiting_shares"] == 1
    assert await received(client, moderator) == {"Malaria members briefing": "pending"}

    share_ = await share_id(client, admin, "event", event_id)
    assert (await answer(client, moderator, share_)).status_code == 204
    assert await told(admin) == ["What you shared was accepted"]
    assert await told(people["moderator"]) == ["Your event is shared"]  # who added it
    assert (await show(client, moderator, "phcc"))["waiting_shares"] == 0
    assert await received(client, moderator) == {"Malaria members briefing": "accepted"}

    listed = (await get(client, "/events/", member, community_id=others["id"])).json()["data"]
    assert [(e["event_id"], e["community_slug"], e["community_name"]) for e in listed] == [(event_id, "ida", "Space ida")]
    event = (await get(client, f"/events/{event_id}", member)).json()
    assert event["is_online"] is True and event["virtual_link"] is None and event["can_change"] is event["can_share"] is False
    assert (await client.post(f"{BASE}/events/{event_id}/register", headers=headers(member))).status_code == 200
    assert (await get(client, f"/events/{event_id}", member)).json()["virtual_link"] == MEET
    assert [e["event_id"] for e in (await get(client, "/users/me/events", member)).json()["data"]] == [event_id]

    # They hear about changes, and nobody else sees it
    res = await client.put(f"{BASE}/events/{event_id}", json=event_fields(virtual_link=NEW_MEET), headers=headers(people["moderator"]))
    assert res.json()["people_told"] == 1 and len(await notifications_for(member, "event_update")) == 1
    for user in (None, people["outsider"]):
        assert (await get(client, f"/events/{event_id}", user)).status_code == 404
        assert event_id not in await ids(client, "events", user)
    assert event_id not in await ids(client, "events", member)  # not between those for everyone

    assert (await stop(client, admin, share_)).status_code == 204
    assert (await get(client, f"/events/{event_id}", member)).status_code == 404
    assert await ids(client, "events", member, others["id"]) == []
    assert (await get(client, "/users/me/events", member)).json()["data"] == []
    res = await client.put(f"{BASE}/events/{event_id}", json=event_fields(), headers=headers(people["moderator"]))
    assert res.json()["people_told"] == 0
    assert await ids(client, "events", people["member"], ida) == [event_id]  # it stays where it is


async def test_the_replies_to_a_post_stay_at_home(client, people, ida, others, post_id):  # noqa: F811
    writer, member = people["moderator"], others["member"]
    await members_share()
    await shared(client, writer, "post", post_id, others)
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE forum_posts SET is_pinned = TRUE WHERE post_id = $1", post_id)

    assert await posts(client, member, others["id"]) == [post_id] and post_id in await posts(client, member)
    listed = (await client.get(f"{BASE}/community/{others['id']}/posts", headers=headers(member))).json()["data"][0]
    assert (listed["community_slug"], listed["is_pinned"]) == ("ida", False)  # pinned in IDA, not here
    page = (await post_page(client, member, ida, post_id)).json()
    assert page["post"]["community_name"] == "Space ida" and page["replies"] == []
    assert page["replies_hidden"] is True and page["can_share"] is False
    at_home = (await post_page(client, people["guest"], ida, post_id)).json()
    assert len(at_home["replies"]) == 1 and at_home["replies_hidden"] is False

    replies = f"{BASE}/community/{ida}/posts/{post_id}/replies"
    assert (await client.get(replies, headers=headers(member))).json() == []
    assert (await client.post(replies, json={"content": "May I also say something?"}, headers=headers(member))).status_code == 403
    reply_id = at_home["replies"][0]["comment_id"]
    for target_type, target_id, status in (("comment", reply_id, 404), ("post", post_id, 201)):
        report = {"target_type": target_type, "target_id": target_id, "reason": "spam"}
        assert (await client.post(f"{BASE}/moderation/reports", json=report, headers=headers(member))).status_code == status

    # The rest of IDA is still closed to them
    assert (await client.get(f"{BASE}/community/{ida}/posts", headers=headers(member))).status_code == 404
    for user in (None, people["outsider"]):
        assert post_id not in await posts(client, user) and (await post_page(client, user, ida, post_id)).status_code == 404


async def test_a_resource_comes_without_the_rest(client, people, ida, others, resource_id):  # noqa: F811
    member = others["member"]
    await add_resource(client, people["moderator"], ida, title="Another handbook of the members")
    rating = {"json": {"rating": 4, "review": "Good for our own members"}}
    assert (await client.post(f"{BASE}/resources/{resource_id}/rating", **rating, headers=headers(people["member"]))).status_code == 201
    await shared(client, people["admin"], "resource", resource_id, others)

    assert await ids(client, "resources", member, others["id"]) == [resource_id]
    page = (await get(client, f"/resources/{resource_id}", member)).json()
    assert (page["reviews"], page["related_resources"], page["can_rate"]) == ([], [], False)
    assert (await get(client, f"/resources/{resource_id}/file", member)).status_code == 200
    assert code(await client.post(f"{BASE}/resources/{resource_id}/rating", **rating, headers=headers(member)))[0] == 403
    at_home = (await get(client, f"/resources/{resource_id}", people["member"])).json()
    assert len(at_home["reviews"]) == len(at_home["related_resources"]) == 1


async def test_with_all_of_voche(client, people, ida, others, post_id, event_id, resource_id):  # noqa: F811
    voche, admin = people["voche"], people["admin"]
    await members_share()
    for kind, item_id, sharer in (("post", post_id, people["moderator"]), ("event", event_id, admin), ("resource", resource_id, admin)):
        assert (await share(client, sharer, kind, item_id, None)).json() == {"status": "pending"}
        assert (await get(client, f"/{kind}s/{item_id}")).status_code == 404 or kind == "post"
    assert (await post_page(client, None, ida, post_id)).status_code == 404
    waiting = (await client.get(SHARES, headers=headers(voche))).json()
    assert [(s["kind"], s["from_slug"], s["status"]) for s in waiting] == [(k, "ida", "pending") for k in ("post", "event", "resource")]
    # The admin page counts them, and the notification opens the right list
    queues = (await client.get(f"{BASE}/system/admin/overview", headers=headers(voche))).json()["queues"]
    assert queues["pending_shares"] == 3
    assert "/admin?tab=moderation&view=shares" in {n["link"] for n in await fetch("SELECT link FROM notifications WHERE user_id = $1", voche["id"])}
    for user in (admin, others["moderator"]):  # only the VOCHE Team decides
        assert (await client.get(SHARES, headers=headers(user))).status_code == 403
        assert (await answer(client, user, waiting[0]["share_id"])).status_code == 404
    for one in waiting:
        assert (await answer(client, voche, one["share_id"])).status_code == 204

    for user in (None, people["outsider"]):
        assert post_id in await posts(client, user) and event_id in await ids(client, "events", user)
        assert resource_id in await ids(client, "resources", user)
        page = (await post_page(client, user, ida, post_id)).json()
        assert page["replies"] == [] and page["replies_hidden"] is True
        assert (await get(client, f"/events/{event_id}", user)).json()["virtual_link"] is None
        assert (await get(client, f"/resources/{resource_id}/file", user)).status_code == 200
    # An admin of VOCHE decides for themselves
    another = (await suggest(client, voche, ida, title="Another members briefing")).json()["event_id"]
    assert (await share(client, voche, "event", another, None)).json() == {"status": "accepted"}


# ----------------------------------------------------------------------
# News: the announcements that are for all of VOCHE
# ----------------------------------------------------------------------
async def announce(client, user, community_id, title, text="We meet again next month.") -> str:
    res = await client.post(f"{BASE}/community/{community_id}/posts", headers=headers(user),
                            json={"title": title, "content": text, "post_type": "announcement", "tags": []})
    assert res.status_code == 201, res.text
    return res.json()["data"]["post_id"]


async def news(client, **params) -> list:
    res = await client.get(f"{BASE}/community/news", params=params)  # a visitor
    assert res.status_code == 200, res.text
    return res.json()["data"]


async def test_the_news(client, people, ida, others, post_id):  # noqa: F811
    voche, admin = people["voche"], people["admin"]
    await members_share()
    first = await announce(client, admin, ida, "Our yearly meeting", "Come and meet us. " * 60)
    assert await news(client) == []  # it is only for IDA
    await shared(client, admin, "post", first, others)
    assert await news(client) == []  # and for PHCC
    assert (await share(client, admin, "post", first, None)).json() == {"status": "pending"}
    assert await news(client) == []  # and for everyone, once the VOCHE Team says yes
    assert "waits for your yes before it shows in the news of VOCHE." in (await notifications_for(voche, "community_update"))[-1]["message"]
    waiting = (await client.get(SHARES, headers=headers(voche))).json()
    assert [(s["title"], s["is_announcement"]) for s in waiting] == [("Our yearly meeting", True)]
    assert (await answer(client, voche, waiting[0]["share_id"])).status_code == 204

    # Any other post for everyone is not news
    assert (await share(client, people["moderator"], "post", post_id, None)).status_code == 201
    assert (await answer(client, voche, await share_id(client, people["moderator"], "post", post_id, None))).status_code == 204
    [item] = await news(client)
    assert (item["post_id"], item["title"], item["community_slug"], item["community_name"]) == (
        first, "Our yearly meeting", "ida", "Space ida")
    assert len(item["text"]) == 400 and not {"author_name", "author_id", "user_id"} & set(item)
    assert (await post_page(client, None, ida, first)).status_code == 200  # the whole text

    second = await announce(client, voche, others["id"], "A new report")
    assert (await share(client, voche, "post", second, None)).json() == {"status": "accepted"}
    assert [n["title"] for n in await news(client)] == ["A new report", "Our yearly meeting"]  # the latest first
    assert [n["title"] for n in await news(client, limit=1, page=2)] == ["Our yearly meeting"]
    meta = (await client.get(f"{BASE}/community/news", params={"limit": 1})).json()["meta"]
    assert meta == {"total": 2, "page": 1, "limit": 1, "pages": 2}

    # Taken out, deleted, or its community is hidden
    assert (await answer(client, voche, await share_id(client, voche, "post", second, None), accept=False)).status_code == 204
    assert [n["title"] for n in await news(client)] == ["Our yearly meeting"]
    third = await announce(client, voche, ida, "Soon deleted")
    assert (await share(client, voche, "post", third, None)).json() == {"status": "accepted"}
    assert len(await news(client)) == 2
    assert (await client.delete(f"{BASE}/community/{ida}/posts/{third}", headers=headers(voche))).status_code == 200
    assert [n["title"] for n in await news(client)] == ["Our yearly meeting"]
    res = await call(client, "PUT", "/ida", admin, json={**DETAILS, "name": "Space ida", "visibility": "hidden", "joining": "invite"})
    assert res.status_code == 204, res.text
    assert await news(client) == []


async def test_who_shares_an_announcement(client, people, ida, others, post_id):  # noqa: F811
    """It speaks for the community: its admins share it, whoever wrote it. They can't share the other posts of people."""
    item = await announce(client, people["moderator"], ida, "Written by a moderator")
    for name, why in (("moderator", "Only the admins of Space ida"), ("member", "Only the person who wrote an announcement and the admins")):
        res = await share(client, people[name], "post", item, None)
        assert code(res) == (403, "CANT_SHARE") and why in res.text
        assert (await post_page(client, people[name], ida, item)).json()["can_share"] is False
    assert code(await share(client, people["admin"], "post", post_id, None)) == (403, "CANT_SHARE")
    assert (await post_page(client, people["admin"], ida, item)).json()["can_share"] is True
    assert (await share(client, people["admin"], "post", item, None)).status_code == 201
    share_ = await share_id(client, people["admin"], "post", item, None)
    assert (await answer(client, people["voche"], share_)).status_code == 204
    assert "Your post is shared" in await told(people["moderator"])


# ----------------------------------------------------------------------
# Who may do what
# ----------------------------------------------------------------------
async def test_who_can_share(client, people, ida, others, event_id, post_id):  # noqa: F811
    async def allowed(name, kind, item_id) -> bool:
        res = await share(client, people[name], kind, item_id, "phcc")
        if res.status_code == 201:
            assert (await stop(client, people[name], await share_id(client, people[name], kind, item_id))).status_code == 204
        else:
            assert code(res) == (404, "NOT_FOUND") if name == "outsider" else (403, "CANT_SHARE"), res.text
        return res.status_code == 201

    names = ("owner", "admin", "moderator", "member", "guest", "outsider", "voche")
    # Its admins. The others only when an admin allowed it, and then only what is theirs, or what they moderate
    assert [n for n in names if await allowed(n, "event", event_id)] == ["owner", "admin", "voche"]
    assert [n for n in names if await allowed(n, "post", post_id)] == []  # written by a moderator
    await members_share()
    assert [n for n in names if await allowed(n, "event", event_id)] == ["owner", "admin", "moderator", "voche"]
    assert [n for n in names if await allowed(n, "post", post_id)] == ["moderator"]
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET created_by = $2 WHERE event_id = $1", event_id, people["member"]["id"])
    assert await allowed("member", "event", event_id)

    # The page only shows the button to them
    for name, sees in (("owner", True), ("member", True), ("guest", False)):
        assert (await get(client, f"/events/{event_id}", people[name])).json()["can_share"] is sees
    assert (await places(client, people["guest"], "event", event_id))["why_not"].startswith("Only the person who added this event")
    assert (await client.get(f"{SHARES}/event/{event_id}", headers=headers(people["outsider"]))).status_code == 404
    assert (await share(client, None, "event", event_id)).status_code == 401


async def test_what_can_be_shared(client, people, ida, others, event_id):  # noqa: F811
    admin = people["admin"]
    waiting = (await suggest(client, people["member"], ida)).json()["event_id"]
    assert code(await share(client, admin, "event", waiting)) == (403, "CANT_SHARE")
    for_everyone = (await suggest(client, people["voche"])).json()["event_id"]
    assert code(await share(client, admin, "event", for_everyone)) == (400, "FOR_EVERYONE")
    pending = (await suggest(client, people["outsider"])).json()["event_id"]
    assert code(await share(client, admin, "event", pending)) == (404, "NOT_FOUND")
    assert code(await share(client, admin, "event", ida)) == (404, "NOT_FOUND")

    assert (await share(client, admin, "event", event_id)).status_code == 201
    assert code(await share(client, admin, "event", event_id)) == (409, "ALREADY_SHARED")
    assert (await client.post(f"{BASE}/events/{event_id}/cancel", json={}, headers=headers(admin))).status_code == 200
    assert await received(client, others["moderator"]) == {}  # nothing to decide about any more
    share_ = await share_id(client, admin, "event", event_id)
    assert code(await answer(client, others["moderator"], share_)) == (409, "NOT_PUBLISHED")
    assert (await stop(client, admin, share_)).status_code == 204
    assert code(await share(client, admin, "event", event_id)) == (403, "CANT_SHARE")


async def test_with_whom(client, people, ida, others, event_id):  # noqa: F811
    admin = people["admin"]
    await make_space("secret", "hidden", "invite", member=admin)
    for slug in ("secret", "nothing"):  # also not for its own members
        assert code(await share(client, admin, "event", event_id, slug)) == (404, "NOT_FOUND")
    assert code(await share(client, admin, "event", event_id, "ida")) == (400, "SAME_COMMUNITY")

    # A committee: the admins above it say yes for themselves
    await make_committee(member=people["outsider"])
    assert (await share(client, admin, "event", event_id, "vaccines")).json() == {"status": "accepted"}
    assert (await get(client, f"/events/{event_id}", people["outsider"])).status_code == 200
    group = await make_group(client, admin)
    assert (await finish(client, admin, group)).status_code == 204
    assert code(await share(client, admin, "event", event_id, group)) == (409, "FINISHED")

    # A public one: everyone can read it
    await make_space("open", "public", moderator=others["moderator"])
    await shared(client, admin, "event", event_id, others, "open")
    assert (await get(client, f"/events/{event_id}")).status_code == 200
    assert event_id not in await ids(client, "events")  # but it is only listed there


async def test_who_decides(client, people, ida, others, event_id):  # noqa: F811
    admin, moderator = people["admin"], others["moderator"]
    await share(client, admin, "event", event_id)
    share_ = await share_id(client, admin, "event", event_id)
    for user in (admin, people["outsider"], others["member"]):
        assert code(await answer(client, user, share_)) == (404, "NOT_FOUND")
        assert (await client.get(SHARES, params={"community": "phcc"}, headers=headers(user))).status_code == 403
    assert (await answer(client, moderator, share_, accept=False)).status_code == 204
    assert await told(admin) == ["What you shared was not accepted"]
    assert (await get(client, f"/events/{event_id}", moderator)).status_code == 404
    assert await received(client, moderator) == {}
    assert code(await answer(client, moderator, share_)) == (409, "ALREADY_DECIDED")

    # Asking again and again doesn't help: only a moderator of IDA can take the answer away
    assert code(await share(client, admin, "event", event_id)) == (409, "ALREADY_SHARED")
    await set_role(ida, admin, "member")
    assert code(await stop(client, admin, share_)) == (404, "NOT_FOUND")
    assert (await stop(client, people["owner"], share_)).status_code == 204
    again = await shared(client, people["owner"], "event", event_id, others)

    # What was accepted can go out again
    assert (await answer(client, moderator, again, accept=False)).status_code == 204
    assert "No longer shared" in await told(people["owner"])
    assert (await get(client, f"/events/{event_id}", others["member"])).status_code == 404


async def test_a_community_without_moderators(client, people, ida, event_id):  # noqa: F811
    await make_space("empty")
    await share(client, people["admin"], "event", event_id, "empty")
    assert "Space ida wants to share an event" in await told(people["voche"])
    assert await received(client, people["voche"], "empty") == {"Malaria members briefing": "pending"}


async def test_who_can_stop(client, people, ida, others, event_id, post_id):  # noqa: F811
    await members_share()
    writer = people["moderator"]
    share_ = await shared(client, writer, "post", post_id, others)
    for user in (people["member"], people["outsider"], others["moderator"], others["member"]):
        assert code(await stop(client, user, share_)) == (404, "NOT_FOUND")
    # Also when they may no longer share, or left the community
    await members_share(on=False)
    await set_role(ida, writer, "member")
    page = (await post_page(client, writer, ida, post_id)).json()
    assert page["can_share"] is True
    shares = await places(client, writer, "post", post_id)
    assert shares["why_not"] == "Only the admins of Space ida can share something outside it"
    assert [(s["to_name"], s["status"], s["can_stop"]) for s in shares["shares"]] == [("Space phcc", "accepted", True)]
    assert await places(client, people["member"], "post", post_id) == {
        "why_not": "Only the person who wrote a post can share it", "shares": []}
    await remove(ida, writer)
    assert (await stop(client, writer, share_)).status_code == 204
    assert await posts(client, others["member"], others["id"]) == []


async def test_a_changed_post_waits_again(client, people, ida, others):  # noqa: F811
    member = people["member"]
    await members_share()
    post = await make_post(client, ida, member, title="Written by a member")
    assert code(await share(client, member, "post", post["post_id"])) == (403, "CANT_SHARE")  # not approved yet
    decision = await call(client, "POST", f"/ida/waiting-posts/{post['post_id']}", people["moderator"], json={"publish": True})
    assert decision.status_code == 204, decision.text
    await shared(client, member, "post", post["post_id"], others)
    res = await client.patch(
        f"{BASE}/community/{ida}/posts/{post['post_id']}", json={"content": "I wrote something else here."}, headers=headers(member)
    )
    assert res.status_code == 200, res.text
    assert await posts(client, others["member"], others["id"]) == []
    assert (await post_page(client, others["member"], ida, post["post_id"])).status_code == 404


# ----------------------------------------------------------------------
# Hidden, closed, finished
# ----------------------------------------------------------------------
async def test_hiding_a_community_ends_what_it_shares(client, people, ida, others, event_id):  # noqa: F811
    owner = people["owner"]
    await shared(client, people["admin"], "event", event_id, others)
    await make_space("ghfc", owner=owner)
    await share(client, people["admin"], "event", event_id, "ghfc")
    hidden = {**DETAILS, "visibility": "hidden", "joining": "invite"}
    assert (await call(client, "PUT", "/ghfc", owner, json=hidden)).status_code == 204
    assert [s["to_slug"] for s in (await places(client, owner, "event", event_id))["shares"]] == ["phcc"]
    assert (await call(client, "PUT", "/ida", owner, json=hidden)).status_code == 204
    assert await fetch("SELECT 1 FROM community_shares") == []
    assert (await get(client, f"/events/{event_id}", others["member"])).status_code == 404
    assert code(await share(client, owner, "event", event_id)) == (403, "CANT_SHARE")
    logged = await fetch("SELECT metadata::text AS about FROM audit_logs WHERE action = 'community.settings_changed'")
    assert all('"shares_ended": 1' in row["about"] for row in logged) and len(logged) == 2


async def test_closing_and_finishing(client, people, ida, others, event_id):  # noqa: F811
    admin = people["admin"]
    committee = await make_committee(moderator=people["moderator"], member=people["outsider"])
    in_committee = (await suggest(client, people["moderator"], committee, title="Vaccines briefing")).json()["event_id"]
    await shared(client, admin, "event", in_committee, others)
    group = await make_group(client, admin)
    await members_share()

    # What waits is decided first
    assert (await share(client, people["moderator"], "event", event_id, group)).json() == {"status": "pending"}
    assert code(await finish(client, admin, group)) == (409, "SOMETHING_WAITS")
    waiting = await share_id(client, people["moderator"], "event", event_id, group)
    assert (await answer(client, admin, waiting)).status_code == 204
    assert (await finish(client, admin, group)).status_code == 204

    # A closed one shares nothing until it is open again
    assert (await call(client, "POST", "/vaccines/close", admin)).status_code == 204
    assert (await get(client, f"/events/{in_committee}", others["member"])).status_code == 404
    assert await ids(client, "events", others["member"], others["id"]) == [] and await received(client, others["moderator"]) == {}
    assert (await call(client, "POST", "/ida/closed-committees/vaccines", admin)).status_code == 204
    assert await ids(client, "events", others["member"], others["id"]) == [in_committee]


async def test_the_switch(client, people, ida):  # noqa: F811
    assert (await show(client, people["admin"]))["members_can_share"] is False
    assert (await call(client, "PUT", "/ida", people["admin"], json={**DETAILS, "members_can_share": True})).status_code == 204
    assert (await show(client, people["admin"]))["members_can_share"] is True
    assert (await call(client, "PUT", "/ida", people["admin"], json=DETAILS)).status_code == 204  # not named: as it was
    assert (await show(client, people["admin"]))["members_can_share"] is True
    assert (await call(client, "PUT", "/ida", people["moderator"], json=DETAILS)).status_code == 403


async def test_the_records(client, people, ida, others, event_id):  # noqa: F811
    share_ = await shared(client, people["admin"], "event", event_id, others)
    await answer(client, others["moderator"], share_, accept=False)
    await stop(client, people["admin"], share_)
    assert (await share(client, people["voche"], "event", event_id)).json() == {"status": "accepted"}
    rows = await fetch("SELECT action, metadata::text AS about FROM audit_logs WHERE action LIKE 'community.share%' ORDER BY created_at")
    assert [row["action"].split(".")[1] for row in rows] == ["share_asked", "share_accepted", "share_taken_out", "share_stopped", "shared"]
    assert all("Malaria members briefing" in row["about"] and "Space phcc" in row["about"] for row in rows)

    async with PostgresDB.get_pool().acquire() as conn:  # what the event leaves behind when it is deleted: nothing
        await conn.execute("DELETE FROM events WHERE event_id = $1", event_id)
    assert await fetch("SELECT 1 FROM community_shares") == []


async def test_the_migration_can_run_again(client, people, ida, others, event_id):  # noqa: F811
    await shared(client, people["admin"], "event", event_id, others)
    await members_share()
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute((MIGRATIONS_DIR / "045_community_shares.sql").read_text(encoding="utf-8"))
    assert (await fetchrow("SELECT status FROM community_shares"))["status"] == "accepted"
    assert (await show(client, people["admin"]))["members_can_share"] is True
