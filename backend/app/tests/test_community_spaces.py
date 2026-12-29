"""Communities with a space of their own: who reads, who enters, who runs them, and that nothing private gets out."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_moderation import (
    BASE, CLEAN_TEXT, HARMFUL_TEXT, feed_ids, fetch, fetchrow, make_community, make_post, make_reply, make_user,
    notifications_for, queue,
)

SPACES = f"{BASE}/community/spaces"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40


async def make_space(slug="ida", visibility="listed", joining="request", **people) -> str:
    """people: a role for each user, as owner=ada. Returns the community's id."""
    async with PostgresDB.get_pool().acquire() as conn:
        community_id = str(await conn.fetchval(
            """
            INSERT INTO communities (slug, name, description, type, visibility, joining)
            VALUES ($1, $2, 'A test space', 'general', $3, $4) RETURNING community_id
            """,
            slug, f"Space {slug}", visibility, joining,
        ))
        for role, user in people.items():
            await conn.execute(
                "INSERT INTO community_members (community_id, user_id, role) VALUES ($1, $2, $3)", community_id, user["id"], role
            )
    return community_id


async def call(client, method, path, user=None, **kwargs):
    return await client.request(method, f"{SPACES}{path}", headers=user["headers"] if user else {}, **kwargs)


async def show(client, user=None, slug="ida", **params) -> dict:
    res = await call(client, "GET", f"/{slug}", user, params=params)
    assert res.status_code == 200, res.text
    return res.json()


async def names(client, user, slug="ida", **params) -> dict:
    res = await call(client, "GET", f"/{slug}/members", user, params=params)
    assert res.status_code == 200, res.text
    return {m["display_name"]: m["role"] for m in res.json()["data"]}


async def told(user) -> list:
    return [n["title"] for n in await notifications_for(user, "community_update")]


def code(res) -> tuple:
    detail = res.json().get("detail")
    return res.status_code, detail.get("error", detail).get("code") if isinstance(detail, dict) else None


@pytest.fixture
async def people(client, setup_test_db):
    return {
        name: await make_user(client, f"{name}@example.com", "admin" if name == "voche" else "patient")
        for name in ("owner", "admin", "moderator", "member", "guest", "outsider", "voche")
    }


@pytest.fixture
async def ida(people):
    return await make_space(**{role: people[role] for role in ("owner", "admin", "moderator", "member", "guest")})


# ----------------------------------------------------------------------
# What gets out
# ----------------------------------------------------------------------
@pytest.mark.parametrize("visibility", ["listed", "hidden"])
async def test_nothing_private_gets_out(client, people, visibility):
    community_id = await make_space(
        visibility=visibility, joining="invite", owner=people["owner"], member=people["member"], guest=people["guest"]
    )
    post = await make_post(client, community_id, people["owner"], title="For the members only")
    reply = await make_reply(client, community_id, post["post_id"], people["member"])
    url = f"{BASE}/community/{community_id}"
    one_post = f"{url}/posts/{post['post_id']}"
    forum = await make_community()  # an open forum: its address doesn't open another community's post either

    for user in (None, people["outsider"]):
        headers = user["headers"] if user else {}
        for address in (url, f"{url}/posts", one_post, f"{one_post}/replies", f"{BASE}/community/{forum}/posts/{post['post_id']}"):
            res = await client.get(address, headers=headers)
            assert res.status_code == 404 and "members only" not in res.text.lower(), address
        assert post["post_id"] not in await feed_ids(client, user)
        for category in (community_id, "Space ida"):
            res = await client.get(f"{BASE}/community/feed", params={"category": category}, headers=headers)
            assert res.json()["data"] == []
        assert "Space ida" not in (await client.get(f"{BASE}/community/")).text
        listed = (await call(client, "GET", "", user)).json()
        assert [s["slug"] for s in listed] == (["ida"] if visibility == "listed" else [])

    outsider = people["outsider"]["headers"]
    for method, address, body in (
        ("POST", f"{url}/posts", {"title": "Let me in please", "content": CLEAN_TEXT, "post_type": "discussion", "tags": []}),
        ("POST", f"{one_post}/replies", {"content": "Hello there everyone"}),
        ("POST", f"{one_post}/like", None),
        ("POST", f"{url}/replies/{reply['comment_id']}/like", None),
        ("PATCH", one_post, {"title": "Changed by an outsider"}),
        ("DELETE", one_post, None),
        ("DELETE", f"{url}/replies/{reply['comment_id']}", None),
    ):
        res = await client.request(method, address, json=body, headers=outsider)
        assert res.status_code in (403, 404), (method, address, res.text)
        assert "members only" not in res.text.lower()
    assert (await fetchrow("SELECT likes_count, title FROM forum_posts"))["title"] == "For the members only"
    assert await fetch("SELECT 1 FROM post_likes UNION ALL SELECT 1 FROM comment_likes") == []

    res = await call(client, "GET", "/ida", people["outsider"])
    assert res.status_code == (200 if visibility == "listed" else 404)
    for path in ("/ida/members", "/ida/requests", "/ida/waiting-posts"):
        assert (await call(client, "GET", path)).status_code == 401
        assert (await call(client, "GET", path, people["outsider"])).status_code == (403 if visibility == "listed" else 404)

    # Its members, also a guest, and the VOCHE Team read it
    for who in ("owner", "member", "guest", "voche"):
        assert (await client.get(one_post, headers=people[who]["headers"])).status_code == 200, who
    assert post["post_id"] in await feed_ids(client, people["guest"])
    assert post["post_id"] not in await feed_ids(client, people["voche"])  # their feed is about their own communities


async def test_the_invitation_link_is_only_for_its_admins(client, people, ida):
    link = (await call(client, "POST", "/ida/invite", people["admin"])).json()
    for who in ("moderator", "member", "guest", "outsider", None):
        user = people[who] if who else None
        assert link["token"] not in (await call(client, "GET", "/ida", user)).text
        assert link["token"] not in (await call(client, "GET", "", user)).text
        assert (await call(client, "GET", "/ida/requests", user)).status_code in (401, 403)
    assert (await call(client, "GET", "/ida/requests", people["owner"])).json()["invite"] == link
    logged = await fetch("SELECT metadata FROM audit_logs WHERE action = 'community.invite_created'")
    assert len(logged) == 1 and link["token"] not in str(logged[0]["metadata"])


async def test_a_public_space_is_read_by_everyone_but_only_members_write(client, people):
    community_id = await make_space(visibility="public", joining="open", owner=people["owner"], guest=people["guest"])
    post = await make_post(client, community_id, people["owner"])
    assert (await client.get(f"{BASE}/community/{community_id}/posts/{post['post_id']}")).json()["post"]["community_slug"] == "ida"
    assert (await feed_ids(client))[post["post_id"]]["community_slug"] == "ida"
    for who in ("outsider", "guest"):
        res = await client.post(f"{BASE}/community/{community_id}/posts/{post['post_id']}/replies",
                                json={"content": "Hello there everyone"}, headers=people[who]["headers"])
        assert code(res) == (403, "MEMBERS_ONLY")
    assert code(await call(client, "GET", "/ida/members", people["outsider"])) == (403, "MEMBERS_ONLY")
    assert (await call(client, "POST", "/ida/join", people["outsider"], json={})).json() == {"status": "active"}
    await make_reply(client, community_id, post["post_id"], people["outsider"])


# ----------------------------------------------------------------------
# Joining and leaving
# ----------------------------------------------------------------------
async def test_asking_to_join(client, people, ida):
    outsider = people["outsider"]
    assert (await call(client, "POST", "/ida/join", json={})).status_code == 401
    res = await call(client, "POST", "/ida/join", outsider, json={"note": "  I work at a member organisation  "})
    assert res.json() == {"status": "requested"}
    assert (await show(client, outsider))["my_status"] == "requested" and not (await show(client, outsider))["can_read"]
    await call(client, "POST", "/ida/join", outsider, json={"note": "Again"})  # asks again: the admins are not told twice
    for who in ("owner", "admin"):
        assert await told(people[who]) == ["New request to join"]
    for who in ("moderator", "member", "voche"):
        assert await told(people[who]) == []

    waiting = (await call(client, "GET", "/ida/requests", people["admin"])).json()["requests"]
    assert [(w["note"], w["user_id"]) for w in waiting] == [("Again", outsider["id"])]
    assert "patient" not in str(waiting) and "example.com" not in str(waiting)
    assert (await show(client, people["admin"]))["waiting_requests"] == 1
    assert (await show(client, people["moderator"]))["waiting_requests"] == 0

    accept = f"/ida/requests/{outsider['id']}"
    assert code(await call(client, "POST", accept, people["moderator"], json={"accept": True})) == (403, "ADMINS_ONLY")
    assert (await call(client, "POST", accept, people["admin"], json={"accept": True})).status_code == 204
    assert code(await call(client, "POST", accept, people["admin"], json={"accept": True})) == (404, "NOT_FOUND")
    assert (await show(client, outsider))["my_role"] == "member"
    assert await told(outsider) == ["Welcome to Space ida"]
    assert code(await call(client, "POST", "/ida/join", outsider, json={})) == (409, "ALREADY_MEMBER")


async def test_declined_or_taken_back(client, people, ida):
    outsider = people["outsider"]
    await call(client, "POST", "/ida/join", outsider, json={})
    assert (await call(client, "DELETE", "/ida/join", outsider)).status_code == 204
    assert code(await call(client, "DELETE", "/ida/join", outsider)) == (404, "NOT_FOUND")
    await call(client, "POST", "/ida/join", outsider, json={})
    await call(client, "POST", f"/ida/requests/{outsider['id']}", people["owner"], json={"accept": False})
    assert await told(outsider) == ["Your request to join"]
    assert (await show(client, outsider))["my_status"] is None


async def test_a_hidden_space_opens_with_its_link(client, people):
    await make_space("board", "hidden", "invite", owner=people["owner"])
    outsider = people["outsider"]
    old = (await call(client, "POST", "/board/invite", people["owner"])).json()["token"]
    token = (await call(client, "POST", "/board/invite", people["owner"])).json()["token"]
    for wrong in (None, "wrong", "é", old):
        params = {"invite": wrong} if wrong else {}
        assert (await call(client, "GET", "/board", outsider, params=params)).status_code == 404
        assert (await call(client, "POST", "/board/join", outsider, json=params)).status_code == 404
    seen = await show(client, outsider, "board", invite=token)
    assert seen["invited"] and not seen["can_read"]
    assert (await call(client, "POST", "/board/join", outsider, json={"invite": token})).json() == {"status": "active"}

    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE communities SET invite_expires_at = NOW() - INTERVAL '1 minute'")
    assert (await call(client, "GET", "/board", people["member"], params={"invite": token})).status_code == 404
    assert (await call(client, "GET", "/board/requests", people["owner"])).json()["invite"] is None


async def test_an_invite_only_space_that_is_listed(client, people):
    await make_space(joining="invite", owner=people["owner"])
    assert code(await call(client, "POST", "/ida/join", people["outsider"], json={})) == (403, "INVITE_ONLY")
    token = (await call(client, "POST", "/ida/invite", people["owner"])).json()["token"]
    assert (await call(client, "DELETE", "/ida/invite", people["owner"])).status_code == 204
    assert code(await call(client, "POST", "/ida/join", people["outsider"], json={"invite": token})) == (403, "INVITE_ONLY")


async def test_an_unchecked_company_does_not_enter(client, people):
    await make_space(visibility="public", joining="open", owner=people["owner"])
    company = await make_user(client, "company@example.com", "industry")
    assert (await call(client, "POST", "/ida/join", company, json={})).status_code == 403
    assert list((await names(client, people["owner"]))) == ["Test owner"]


async def test_someone_put_out_only_comes_back_through_an_admin(client, people):
    community_id = await make_space(visibility="public", joining="open", owner=people["owner"], member=people["member"])
    member = people["member"]
    post = await make_post_waiting(client, community_id, member)
    token = (await call(client, "POST", "/ida/invite", people["owner"])).json()["token"]
    assert (await call(client, "DELETE", f"/ida/members/{member['id']}", people["owner"])).status_code == 204
    assert await told(member) == ["You are no longer in Space ida"]
    res = await client.patch(f"{BASE}/community/{community_id}/posts/{post}", json={"title": "Changed after that"}, headers=member["headers"])
    assert code(res) == (403, "MEMBERS_ONLY")
    for _ in range(2):  # asking twice doesn't open the door
        assert (await call(client, "POST", "/ida/join", member, json={"invite": token})).json() == {"status": "requested"}
    # Taking the request back, or a no from an admin, doesn't open the door either
    await call(client, "DELETE", "/ida/join", member)
    assert (await call(client, "POST", "/ida/join", member, json={"invite": token})).json() == {"status": "requested"}
    request = f"/ida/requests/{member['id']}"
    await call(client, "POST", request, people["owner"], json={"accept": False})
    assert (await call(client, "POST", "/ida/join", member, json={"invite": token})).json() == {"status": "requested"}
    # Once an admin says yes, it is forgotten
    await call(client, "POST", request, people["owner"], json={"accept": True})
    await call(client, "DELETE", "/ida/join", member)
    assert (await call(client, "POST", "/ida/join", member, json={})).json() == {"status": "active"}


async def test_who_left_hears_nothing_more(client, people, ida):
    post = await make_post(client, ida, people["moderator"])
    assert (await call(client, "DELETE", "/ida/join", people["moderator"])).status_code == 204
    await make_reply(client, ida, post["post_id"], people["member"])
    await client.post(f"{BASE}/community/{ida}/posts/{post['post_id']}/like", headers=people["member"]["headers"])
    assert await notifications_for(people["moderator"], "community_reply") == []
    assert await notifications_for(people["moderator"], "community_like") == []


# ----------------------------------------------------------------------
# Running a community
# ----------------------------------------------------------------------
async def test_the_members_list(client, people, ida):
    assert list(await names(client, people["guest"])) == ["Test owner", "Test admin", "Test moderator", "Test member", "Test guest"]
    assert list(await names(client, people["guest"], search="MEMB")) == ["Test member"]
    assert await names(client, people["guest"], search="%") == {}
    res = await call(client, "GET", "/ida/members", people["member"], params={"limit": 2, "page": 3})
    assert res.json()["meta"] == {"total": 5, "page": 3, "limit": 2, "pages": 3} and len(res.json()["data"]) == 1
    assert "example.com" not in res.text and "patient" not in res.text
    assert (await show(client))["member_count"] == 5


async def test_who_may_change_whom(client, people, ida):
    async def role(manager, member, new):
        return code(await call(client, "PATCH", f"/ida/members/{people[member]['id']}", people[manager], json={"role": new}))

    for who in ("moderator", "member", "guest", "outsider"):
        assert await role(who, "guest", "member") == (403, "ADMINS_ONLY")
    assert await role("admin", "outsider", "member") == (404, "NOT_FOUND")
    assert (await call(client, "PATCH", f"/ida/members/{people['guest']['id']}", people["admin"], json={"role": "king"})).status_code == 422
    # An admin looks after guests, members and moderators, not after other admins
    for member, new in (("member", "admin"), ("owner", "member"), ("admin", "owner"), ("admin", "member")):
        assert await role("admin", member, new) == (403, "OWNERS_ONLY")
    assert code(await call(client, "DELETE", f"/ida/members/{people['owner']['id']}", people["admin"])) == (403, "OWNERS_ONLY")
    res = await call(client, "PATCH", f"/ida/members/{people['guest']['id']}", people["admin"], json={"role": "moderator"})
    assert res.status_code == 204 and await told(people["guest"]) == ["Your role changed"]
    # There is always an owner
    assert await role("owner", "owner", "admin") == (409, "LAST_OWNER")
    assert code(await call(client, "DELETE", "/ida/join", people["owner"])) == (409, "LAST_OWNER")
    assert code(await call(client, "DELETE", f"/ida/members/{people['owner']['id']}", people["owner"])) == (400, "YOURSELF")
    assert (await call(client, "PATCH", f"/ida/members/{people['admin']['id']}", people["owner"], json={"role": "owner"})).status_code == 204
    assert (await call(client, "DELETE", "/ida/join", people["owner"])).status_code == 204

    logged = await fetch("SELECT action, metadata::text AS details FROM audit_logs WHERE action LIKE 'community.%' ORDER BY created_at")
    assert [r["action"] for r in logged] == ["community.role_changed"] * 2
    assert '"before": "guest"' in logged[0]["details"] and '"Space ida"' in logged[0]["details"]


async def test_the_voche_admins_can_help(client, people):
    """A new community has no owner yet: a VOCHE admin chooses the first one."""
    await make_space()
    voche = people["voche"]
    await call(client, "POST", "/ida/join", people["member"], json={})
    assert await told(voche) == ["New request to join"]
    assert (await call(client, "POST", f"/ida/requests/{people['member']['id']}", voche, json={"accept": True})).status_code == 204
    assert (await call(client, "PATCH", f"/ida/members/{people['member']['id']}", voche, json={"role": "owner"})).status_code == 204
    seen = await show(client, people["member"])
    assert seen["can_manage"] and seen["can_name_admins"]
    # They come in without asking, and can make themselves the owner
    await make_space("board", "hidden", "invite")
    assert (await call(client, "POST", "/board/join", voche, json={})).json() == {"status": "active"}
    assert (await call(client, "PATCH", f"/board/members/{voche['id']}", voche, json={"role": "owner"})).status_code == 204
    assert (await show(client, voche, "board"))["my_role"] == "owner"
    # Security reads and moderates, but doesn't run communities
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE users SET platform_role = 'security' WHERE id = $1", voche["id"])
    seen = await show(client, voche)
    assert (seen["can_read"], seen["can_moderate"], seen["can_manage"], seen["can_write"]) == (True, True, False, False)


SETTINGS = {"description": "The home of IDA", "rules": "Be kind", "colour": "teal", "visibility": "listed", "joining": "open"}


async def test_settings(client, people, ida):
    assert code(await call(client, "PUT", "/ida", people["moderator"], json=SETTINGS)) == (403, "ADMINS_ONLY")
    assert (await call(client, "PUT", "/ida", people["admin"], json=SETTINGS)).status_code == 204
    seen = await show(client)
    assert {key: seen[key] for key in SETTINGS} == SETTINGS
    # A hidden community is always invite only
    assert (await call(client, "PUT", "/ida", people["admin"], json={**SETTINGS, "visibility": "hidden"})).status_code == 204
    assert (await call(client, "GET", "/ida")).status_code == 404
    seen = await show(client, people["member"])
    assert (seen["visibility"], seen["joining"]) == ("hidden", "invite")
    # What was written for the members only never becomes public
    await make_post(client, ida, people["owner"])
    assert code(await call(client, "PUT", "/ida", people["owner"], json={**SETTINGS, "visibility": "public"})) == (409, "HAS_POSTS")
    for wrong in ({"colour": "pink"}, {"visibility": "secret"}, {"description": "  "}):
        assert (await call(client, "PUT", "/ida", people["owner"], json={**SETTINGS, **wrong})).status_code == 422
    details = [r["d"] for r in await fetch("SELECT metadata::text AS d FROM audit_logs WHERE action = 'community.settings_changed' ORDER BY created_at")]
    assert len(details) == 2 and '"after": "hidden"' in details[1]


@pytest.mark.parametrize("picture", ["logo", "banner"])
async def test_the_logo_and_the_banner(client, people, ida, picture):
    def file(data=PNG):
        return {"files": {"file": ("picture.png", data, "image/png")}}

    path = f"/ida/{picture}"
    assert (await call(client, "PUT", path, people["moderator"], **file())).status_code == 403
    assert (await call(client, "PUT", path, people["admin"], **file(b"<svg>not a picture</svg>"))).status_code == 400
    assert (await call(client, "PUT", path, people["admin"], **file())).status_code == 204
    space = await show(client)
    first = space[picture]
    assert space[{"logo": "banner", "banner": "logo"}[picture]] is None
    assert (await client.get(first)).content == PNG
    assert (await call(client, "PUT", path, people["admin"], **file())).status_code == 204
    assert (await client.get(first)).status_code == 404  # the old file is gone
    assert (await call(client, "DELETE", path, people["moderator"])).status_code == 403
    assert (await call(client, "DELETE", path, people["admin"])).status_code == 204
    assert (await show(client))[picture] is None
    logged = await fetch("SELECT action FROM audit_logs WHERE action LIKE 'community.%ed' ORDER BY created_at")
    assert [r["action"] for r in logged] == [f"community.{picture}_{what}" for what in ("changed", "changed", "removed")]


# ----------------------------------------------------------------------
# Posts
# ----------------------------------------------------------------------
async def make_post_waiting(client, community_id, user, title="Waiting to be read", **changes) -> str:
    post = await make_post(client, community_id, user, title=title, **changes)
    assert post["moderation_status"] == "pending"
    return post["post_id"]


async def test_its_moderators_approve_posts(client, people, ida):
    member, moderator = people["member"], people["moderator"]
    post_id = await make_post_waiting(client, ida, member)
    one_post = f"{BASE}/community/{ida}/posts/{post_id}"
    for who in ("owner", "admin", "moderator"):
        assert await told(people[who]) == ["New post in Space ida"]
    assert await notifications_for(people["voche"]) == []  # the community has moderators of its own...
    assert [i["target_id"] for i in await queue(client, people["voche"])] == [post_id]  # ...but the team can step in
    assert (await client.get(one_post, headers=moderator["headers"])).status_code == 200
    assert (await client.get(one_post, headers=people["guest"]["headers"])).status_code == 404

    waiting = (await call(client, "GET", "/ida/waiting-posts", moderator)).json()
    assert [(w["post_id"], w["was_edited"]) for w in waiting] == [(post_id, False)]
    assert (await show(client, moderator))["waiting_posts"] == 1
    decision = f"/ida/waiting-posts/{post_id}"
    assert code(await call(client, "POST", decision, member, json={"publish": True})) == (403, "MODERATORS_ONLY")
    assert (await call(client, "POST", decision, moderator, json={"publish": True})).status_code == 204
    assert code(await call(client, "POST", decision, moderator, json={"publish": True})) == (409, "ALREADY_DECIDED")
    assert (await client.get(one_post, headers=people["guest"]["headers"])).status_code == 200
    assert [n["title"] for n in await notifications_for(member)] == ["Your post is now visible"]

    refused = await make_post_waiting(client, ida, member, title="Another one to read")
    await call(client, "POST", f"/ida/waiting-posts/{refused}", moderator, json={"publish": False, "reason": "Not about our work"})
    note = (await notifications_for(member))[-1]
    assert note["title"] == "Your post was not published" and "Not about our work" in note["message"]


async def test_what_the_checks_flag_is_for_the_voche_team(client, people, ida):
    post_id = await make_post_waiting(client, ida, people["member"], content=HARMFUL_TEXT)
    assert (await call(client, "GET", "/ida/waiting-posts", people["moderator"])).json() == []
    res = await call(client, "POST", f"/ida/waiting-posts/{post_id}", people["moderator"], json={"publish": True})
    assert code(res) == (409, "ALREADY_DECIDED")


async def test_a_moderator_only_decides_in_their_own_community(client, people, ida):
    other = await make_space("phcc", owner=people["outsider"], member=people["member"])
    post_id = await make_post_waiting(client, other, people["member"])
    res = await call(client, "POST", f"/ida/waiting-posts/{post_id}", people["moderator"], json={"publish": True})
    assert code(res) == (409, "ALREADY_DECIDED")
    assert code(await call(client, "PUT", f"/ida/posts/{post_id}/pin", people["moderator"], json={"pinned": True})) == (404, "NOT_FOUND")
    res = await client.delete(f"{BASE}/community/{ida}/posts/{post_id}", headers=people["moderator"]["headers"])
    assert res.status_code == 403  # also not through their own community's address


async def test_a_space_without_moderators_asks_the_voche_team(client, people):
    community_id = await make_space(member=people["member"])
    await make_post_waiting(client, community_id, people["member"])
    assert [n["title"] for n in await notifications_for(people["voche"])] == ["New post to review"]


async def test_announcements_pins_and_deleting(client, people, ida):
    announcement = {"title": "Our next meeting", "content": CLEAN_TEXT, "post_type": "announcement", "tags": []}
    posts = f"{BASE}/community/{ida}/posts"
    assert code(await client.post(posts, json=announcement, headers=people["member"]["headers"])) == (403, "MODERATORS_ONLY")
    first = (await client.post(posts, json=announcement, headers=people["moderator"]["headers"])).json()["data"]
    assert first["moderation_status"] == "approved"
    second = await make_post(client, ida, people["owner"], title="A newer discussion")

    async def order():
        res = await client.get(posts, headers=people["guest"]["headers"])
        return [(p["title"], p["is_pinned"]) for p in res.json()["data"]]

    assert await order() == [("A newer discussion", False), ("Our next meeting", False)]
    pin = f"/ida/posts/{first['post_id']}/pin"
    assert code(await call(client, "PUT", pin, people["member"], json={"pinned": True})) == (403, "MODERATORS_ONLY")
    assert (await call(client, "PUT", pin, people["moderator"], json={"pinned": True})).status_code == 204
    assert await order() == [("Our next meeting", True), ("A newer discussion", False)]

    # A moderator's own correction stays published, and they can delete what others wrote
    res = await client.patch(f"{posts}/{first['post_id']}", json={"title": "Our next meeting moved"}, headers=people["moderator"]["headers"])
    assert res.json()["data"]["moderation_status"] == "approved"
    reply = await make_reply(client, ida, second["post_id"], people["member"])
    for address in (f"{posts}/{second['post_id']}", f"{BASE}/community/{ida}/replies/{reply['comment_id']}"):
        assert (await client.delete(address, headers=people["guest"]["headers"])).status_code == 403
        assert (await client.delete(address, headers=people["moderator"]["headers"])).status_code == 200
    logged = await fetch("SELECT action FROM audit_logs WHERE action LIKE 'moderation.%deleted' ORDER BY created_at")
    assert [r["action"] for r in logged] == ["moderation.post_deleted", "moderation.comment_deleted"]


# ----------------------------------------------------------------------
# The rest
# ----------------------------------------------------------------------
async def test_the_founding_communities(client, people):
    """The migration adds them, and running it again changes nothing."""
    sql = (MIGRATIONS_DIR / "041_community_spaces.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(sql)
        await conn.execute("UPDATE communities SET description = 'Written by its admins' WHERE slug = 'ida'")
        await conn.execute(sql)
    found = {s["slug"]: s for s in (await call(client, "GET", "")).json()}
    assert set(found) == {"ida", "phcc", "ghfc", "clinical-trials", "global-left", "global-infectious-disease"}
    assert found["ida"]["description"] == "Written by its admins"
    assert {s for s in found if found[s]["visibility"] == "public"} == {"clinical-trials"}


async def test_deleting_an_account_leaves_every_community(client, people, ida):
    from app.models.user_model import UserModel
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(people["member"]["id"])
    assert "Test member" not in await names(client, people["owner"]) and (await show(client))["member_count"] == 4
