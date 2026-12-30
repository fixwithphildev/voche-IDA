"""Committees inside a community: who makes them, who may do what from above, and that a hidden one stays a secret."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_community_items import decide, get, suggest
from app.tests.test_community_spaces import (  # noqa: F401  (people is a fixture)
    call, code, make_space, names, people, show, told,
)
from app.tests.test_moderation import BASE, CLEAN_TEXT, feed_ids, fetch, fetchrow, make_post, notifications_for

NEW = {"name": "Vaccines Committee", "description": "Everything about vaccines."}


async def make_committee(slug="vaccines", parent="ida", visibility="listed", joining="request", **people) -> str:
    community_id = await make_space(slug, visibility, joining, **people)
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE communities SET parent_id = (SELECT community_id FROM communities WHERE slug = $1) WHERE slug = $2", parent, slug
        )
    return community_id


async def slugs(client, user=None) -> dict:
    return {s["slug"]: s["parent_slug"] for s in (await call(client, "GET", "", user)).json()}


async def settings(client, user, slug="vaccines", **changes):
    body = {"description": "Vaccines.", "rules": "", "colour": "blue", "visibility": "listed", "joining": "request", **changes}
    return await call(client, "PUT", f"/{slug}", user, json=body)


@pytest.fixture
async def ida(people):  # noqa: F811
    return await make_space(**{role: people[role] for role in ("owner", "admin", "moderator", "member", "guest")})


@pytest.fixture
async def chair(client, setup_test_db):
    from app.tests.test_moderation import make_user
    return await make_user(client, "chair@example.com", "patient")


# ----------------------------------------------------------------------
# Making one
# ----------------------------------------------------------------------
async def test_an_admin_makes_a_committee(client, people, ida):  # noqa: F811
    res = await call(client, "POST", "/ida/committees", people["admin"], json=NEW)
    assert res.status_code == 201 and res.json() == {"slug": "ida-vaccines-committee", "name": "Vaccines Committee", "is_group": False, "is_joint": False}

    space = await show(client, people["admin"], "ida-vaccines-committee")
    assert (space["my_role"], space["parent_slug"], space["parent_name"]) == ("owner", "ida", "Space ida")
    assert (space["visibility"], space["joining"], space["member_count"]) == ("listed", "request", 1)
    assert (await show(client))["committee_count"] == 1
    assert await slugs(client) == {"ida": None, "ida-vaccines-committee": "ida"}  # visitors know that it exists
    logged = await fetchrow("SELECT * FROM audit_logs WHERE action = 'community.committee_created'")
    assert str(logged["user_id"]) == people["admin"]["id"]

    # The same name again, a committee in a committee, and a name without any Latin letters
    assert code(await call(client, "POST", "/ida/committees", people["owner"], json={**NEW, "name": "VACCINES committee"})) == (409, "NAME_TAKEN")
    assert code(await call(client, "POST", "/ida-vaccines-committee/committees", people["owner"], json=NEW)) == (400, "IS_A_COMMITTEE")
    for expected in ("ida-space", "ida-space-"):
        name = "لجنة اللقاحات" if expected == "ida-space" else "اللقاحات"
        res = await call(client, "POST", "/ida/committees", people["voche"], json={**NEW, "name": name})
        assert res.status_code == 201 and res.json()["slug"].startswith(expected)


@pytest.mark.parametrize("who, status", [(None, 401), ("outsider", 403), ("guest", 403), ("member", 403), ("moderator", 403)])
async def test_the_others_make_none(client, people, ida, who, status):  # noqa: F811
    res = await call(client, "POST", "/ida/committees", people[who] if who else None, json=NEW)
    assert res.status_code == status
    assert await fetchrow("SELECT 1 FROM communities WHERE parent_id IS NOT NULL") is None


async def test_two_communities_can_use_the_same_name(client, people, ida):  # noqa: F811
    await make_space("ghfc", owner=people["owner"])
    for slug in ("ida", "ghfc"):
        assert (await call(client, "POST", f"/{slug}/committees", people["owner"], json=NEW)).status_code == 201


async def test_a_hidden_community_has_no_committees(client, people, ida):  # noqa: F811
    """Whoever sees the committee would learn that the community exists."""
    await make_space("secret", "hidden", "invite", owner=people["owner"])
    assert code(await call(client, "POST", "/secret/committees", people["owner"], json=NEW)) == (409, "IS_HIDDEN")
    await make_committee()
    assert code(await settings(client, people["owner"], "ida", visibility="hidden")) == (409, "HAS_COMMITTEES")


# ----------------------------------------------------------------------
# From above
# ----------------------------------------------------------------------
async def test_the_admins_of_the_community_run_its_committees(client, people, ida, chair):  # noqa: F811
    community_id = await make_committee()
    post = await make_post(client, community_id, people["admin"], title="Only for the committee")
    for who in ("owner", "admin"):
        space = await show(client, people[who], "vaccines")
        assert space["my_role"] is None
        assert all(space[key] for key in ("can_read", "can_write", "can_moderate", "can_manage", "can_name_admins"))
        assert post["post_id"] in await feed_ids(client, people[who])
    # Being in the community is not enough
    for who in ("moderator", "member", "guest", "outsider"):
        space = await show(client, people[who], "vaccines")
        assert not any(space[key] for key in ("can_read", "can_write", "can_moderate", "can_manage"))
        assert post["post_id"] not in await feed_ids(client, people[who])
        assert (await client.get(f"{BASE}/community/{community_id}/posts/{post['post_id']}", headers=people[who]["headers"])).status_code == 404
        assert code(await call(client, "GET", "/vaccines/members", people[who])) == (403, "MEMBERS_ONLY")

    # Someone from outside the community asks: with nobody in charge, the admins of the community hear it
    assert (await call(client, "POST", "/vaccines/join", chair, json={})).json() == {"status": "requested"}
    assert "New request to join" in await told(people["owner"]) and "New request to join" in await told(people["admin"])
    assert await told(people["voche"]) == []
    assert (await call(client, "POST", f"/vaccines/requests/{chair['id']}", people["admin"], json={"accept": True})).status_code == 204
    assert (await call(client, "PATCH", f"/vaccines/members/{chair['id']}", people["admin"], json={"role": "owner"})).status_code == 204
    assert await names(client, people["admin"], "vaccines") == {"Test chair": "owner"}

    # The chair has no say in the community itself, and from now on hears about requests instead of its admins
    assert not (await show(client, chair))["can_read"]
    assert code(await settings(client, chair, "ida")) == (403, "ADMINS_ONLY")
    before = len(await told(people["admin"]))
    await call(client, "POST", "/vaccines/join", people["member"], json={})
    assert "New request to join" in await told(chair) and len(await told(people["admin"])) == before

    # From above also the last owner can be changed or put out; the owner alone can't leave it without one
    assert code(await call(client, "DELETE", "/vaccines/join", chair)) == (409, "LAST_OWNER")
    assert (await call(client, "DELETE", f"/vaccines/members/{chair['id']}", people["admin"])).status_code == 204


async def test_what_members_send_in_reaches_who_is_in_charge(client, people, ida, chair):  # noqa: F811
    community_id = await make_committee(member=people["member"])
    event = (await suggest(client, people["member"], community_id)).json()["event_id"]
    assert "New event in Space vaccines" in await told(people["admin"]) and await told(people["voche"]) == []
    assert (await get(client, "/events/", people["outsider"], community_id=community_id)).status_code == 404
    assert (await decide(client, "events", event, people["moderator"])).status_code == 404  # a moderator of the community is nobody here
    assert (await decide(client, "events", event, people["admin"])).status_code == 200


async def test_a_committee_can_be_more_open_than_its_community(client, people, ida):  # noqa: F811
    """A patient joins the public forum of one committee without being in IDA."""
    community_id = await make_committee(visibility="public", joining="open")
    post = await make_post(client, community_id, people["owner"])
    assert post["post_id"] in await feed_ids(client, None)
    assert (await call(client, "POST", "/vaccines/join", people["outsider"], json={})).json() == {"status": "active"}
    assert (await show(client, people["outsider"], "vaccines"))["can_write"]
    assert not (await show(client, people["outsider"]))["can_read"]


async def test_put_out_of_the_community_is_put_out_of_its_committees(client, people, ida):  # noqa: F811
    member = people["member"]
    await make_committee("open-one", visibility="public", joining="open")
    await make_committee("vaccines", owner=people["owner"], member=member)
    await make_committee("board", visibility="hidden", joining="invite", owner=member)
    assert (await call(client, "DELETE", f"/ida/members/{member['id']}", people["admin"])).status_code == 204

    assert (await show(client, member, "vaccines"))["my_status"] == "removed"
    assert (await show(client, member, "board"))["my_role"] == "owner"  # the admins of IDA have no say there
    logged = await fetchrow("SELECT metadata::text AS text FROM audit_logs WHERE action = 'community.member_removed'")
    assert "Space vaccines" in logged["text"] and "Space board" not in logged["text"]
    notice = [n for n in await notifications_for(member, "community_update") if "no longer" in n["title"]]
    assert "also from Space vaccines." in notice[0]["message"]

    # Also an open committee that they were never in: they ask, and an admin decides
    assert (await show(client, member, "open-one"))["my_status"] == "removed"
    assert (await call(client, "POST", "/open-one/join", member, json={})).json() == {"status": "requested"}
    assert (await call(client, "POST", f"/open-one/requests/{member['id']}", people["admin"], json={"accept": True})).status_code == 204
    assert (await show(client, member, "open-one"))["my_role"] == "member"


async def test_leaving_the_community_keeps_the_committee(client, people, ida):  # noqa: F811
    await make_committee(owner=people["owner"], member=people["member"])
    assert (await call(client, "DELETE", "/ida/join", people["member"])).status_code == 204
    assert (await show(client, people["member"], "vaccines"))["my_role"] == "member"


# ----------------------------------------------------------------------
# A hidden one
# ----------------------------------------------------------------------
async def test_a_hidden_committee_is_a_secret_also_for_the_admins(client, people, ida, chair):  # noqa: F811
    community_id = await make_committee("board", visibility="hidden", joining="invite", owner=chair)
    post = await make_post(client, community_id, chair, title="Only for the board")
    event = (await suggest(client, chair, community_id)).json()["event_id"]
    for user in (None, *(people[who] for who in ("owner", "admin", "moderator", "member", "outsider"))):
        assert "board" not in await slugs(client, user) and (await show(client, user))["committee_count"] == 0
        assert code(await call(client, "GET", "/board", user))[0] == 404
        assert post["post_id"] not in await feed_ids(client, user)
        headers = user["headers"] if user else {}
        for address in (f"/community/{community_id}/posts/{post['post_id']}", f"/events/{event}"):
            assert (await client.get(f"{BASE}{address}", headers=headers)).status_code == 404
    for method, address, body in (
        ("GET", "/board/members", None), ("POST", "/board/close", None), ("POST", "/board/invite", None),
        ("POST", "/board/join", {}), ("GET", "/board/requests", None),
    ):
        assert (await call(client, method, address, people["owner"], json=body)).status_code == 404, address

    # Its name can be used again without a hint that it exists
    assert (await call(client, "POST", "/ida/committees", people["owner"], json={**NEW, "name": "Space board"})).status_code == 201
    # Its own people and the VOCHE Team see it, also in the list of the community
    for user in (chair, people["voche"]):
        assert (await slugs(client, user))["board"] == "ida" and (await show(client, user, "board"))["can_read"]

    # A post that waits there is no news for the admins of IDA, but for the VOCHE Team when nobody is in charge
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE community_members SET role = 'member' WHERE community_id = $1", community_id)
    await make_post(client, community_id, chair, title="Waiting in the board")
    assert not any("board" in title for title in await told(people["owner"]) + await told(people["admin"]))


async def test_hiding_a_committee_needs_an_owner(client, people, ida, chair):  # noqa: F811
    community_id = await make_committee(member=chair)
    assert code(await settings(client, people["owner"], visibility="hidden")) == (409, "NO_OWNER")
    await call(client, "PATCH", f"/vaccines/members/{chair['id']}", people["owner"], json={"role": "owner"})
    assert (await settings(client, people["owner"], visibility="hidden")).status_code == 204
    assert (await call(client, "GET", "/vaccines", people["owner"])).status_code == 404
    assert (await show(client, chair, "vaccines"))["joining"] == "invite"
    assert (await fetchrow("SELECT joining FROM communities WHERE community_id = $1", community_id))["joining"] == "invite"


# ----------------------------------------------------------------------
# Name, closing and opening again
# ----------------------------------------------------------------------
async def test_only_a_committee_changes_its_name(client, people, ida, chair):  # noqa: F811
    await make_committee(admin=chair)
    await make_committee("one-health")
    assert (await settings(client, chair, name="Vaccines and Prevention")).status_code == 204
    assert (await show(client, chair, "vaccines"))["name"] == "Vaccines and Prevention"  # the address stays
    assert code(await settings(client, chair, name="space ONE-health")) == (409, "NAME_TAKEN")
    assert (await settings(client, chair)).status_code == 204  # without a name nothing happens to it
    assert (await settings(client, chair, name="Vaccines and Prevention")).status_code == 204
    assert code(await settings(client, people["owner"], "ida", name="Another name")) == (400, "NAME_IS_FIXED")
    assert (await settings(client, people["owner"], "ida", name="Space ida")).status_code == 204


async def test_closing_and_opening_again(client, people, ida, chair):  # noqa: F811
    community_id = await make_committee(owner=chair, admin=people["guest"], member=people["member"], moderator=people["moderator"])
    post = await make_post(client, community_id, chair)
    event = (await suggest(client, people["member"], community_id)).json()["event_id"]
    for who, expected in (("outsider", (403, "ADMINS_ONLY")), ("member", (403, "ADMINS_ONLY")), ("guest", (403, "OWNERS_ONLY")),
                          ("admin", (409, "SOMETHING_WAITS"))):
        assert code(await call(client, "POST", "/vaccines/close", people[who])) == expected
    assert (await decide(client, "events", event, chair)).status_code == 200
    assert code(await call(client, "POST", "/ida/close", people["owner"])) == (403, "VOCHE_ADMINS_ONLY")
    assert (await call(client, "POST", "/vaccines/close", people["admin"])).status_code == 204

    for user in (None, chair, people["member"], people["admin"], people["voche"]):
        headers = user["headers"] if user else {}
        assert "vaccines" not in await slugs(client, user) and (await show(client, user))["committee_count"] == 0
        assert (await call(client, "GET", "/vaccines", user)).status_code == 404
        assert post["post_id"] not in await feed_ids(client, user)
        for address in (f"/community/{community_id}/posts/{post['post_id']}", f"/events/{event}"):
            assert (await client.get(f"{BASE}{address}", headers=headers)).status_code == 404
    res = await client.post(f"{BASE}/community/{community_id}/posts", headers=chair["headers"], json={
        "title": "Still here today", "content": CLEAN_TEXT, "post_type": "discussion", "tags": []})
    assert res.status_code == 404
    assert "Space vaccines is closed" in await told(chair) and "Space vaccines is closed" not in await told(people["admin"])

    assert (await call(client, "GET", "/ida/closed-committees", people["moderator"])).status_code == 403
    assert (await call(client, "POST", "/ida/closed-committees/vaccines", people["moderator"])).status_code == 403
    closed = (await call(client, "GET", "/ida/closed-committees", people["owner"])).json()
    assert closed == [{"slug": "vaccines", "name": "Space vaccines", "is_group": False, "is_joint": False}]
    assert (await call(client, "POST", "/ida/closed-committees/vaccines", people["owner"])).status_code == 204
    assert (await call(client, "POST", "/ida/closed-committees/vaccines", people["owner"])).status_code == 404
    assert (await show(client, people["member"], "vaccines"))["my_role"] == "member"
    assert "Space vaccines is open again" in await told(chair) and "Space vaccines is open again" not in await told(people["admin"])
    assert post["post_id"] in await feed_ids(client, people["member"])
    logged = await fetch("SELECT action FROM audit_logs WHERE action LIKE 'community.committee%' ORDER BY created_at")
    assert [r["action"] for r in logged] == ["community.committee_closed", "community.committee_reopened"]


async def test_a_closed_hidden_committee_stays_a_secret(client, people, ida, chair):  # noqa: F811
    await make_committee("board", visibility="hidden", joining="invite", owner=chair)
    assert (await call(client, "POST", "/board/close", chair)).status_code == 204
    assert (await call(client, "GET", "/ida/closed-committees", people["owner"])).json() == []
    assert (await call(client, "POST", "/ida/closed-committees/board", people["owner"])).status_code == 404
    assert [c["slug"] for c in (await call(client, "GET", "/ida/closed-committees", people["voche"])).json()] == ["board"]
    assert (await call(client, "POST", "/ida/closed-committees/board", people["voche"])).status_code == 204


# ----------------------------------------------------------------------
# IDA's own
# ----------------------------------------------------------------------
async def test_the_committees_of_ida(client, people):  # noqa: F811
    """The migration adds them, and running it again changes nothing."""
    first, sql = ((MIGRATIONS_DIR / name).read_text(encoding="utf-8") for name in ("041_community_spaces.sql", "043_committees.sql"))
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(first)
        await conn.execute(sql)
        await conn.execute("UPDATE communities SET name = 'Another name' WHERE slug = 'ida-one-health'")
        await conn.execute(first)
        await conn.execute(sql)
    found = {s["slug"]: s for s in (await call(client, "GET", "", people["voche"])).json()}
    committees = [s for s in found.values() if s["parent_slug"] == "ida"]
    assert len(found) == 6 + 13 and len(committees) == 13
    assert [s["slug"] for s in committees if s["visibility"] == "hidden"] == ["ida-board"]
    assert found["ida-one-health"]["name"] == "Another name"
    assert found["ida-hiv-aids-stis"]["description"] == "The HIV/AIDS & STIs Committee of the Infectious Disease Alliance."
    assert "ida-board" not in await slugs(client) and len(await slugs(client)) == 6 + 12
