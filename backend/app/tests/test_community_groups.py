"""Working groups in a community or a committee: who runs them, their end, and who is in their chat."""
from datetime import date, timedelta

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.models.user_model import UserModel
from app.tests.test_chat_files import keys, open_file, sent, stored
from app.tests.test_community_committees import chair, ida, make_committee, slugs  # noqa: F401  (chair and ida are fixtures)
from app.tests.test_community_items import decide, suggest
from app.tests.test_community_spaces import (  # noqa: F401  (people is a fixture)
    call, code, make_space, names, people, show, told,
)
from app.tests.test_moderation import BASE, CLEAN_TEXT, feed_ids, fetch, fetchrow, make_post, make_user

SOON = str(date.today() + timedelta(days=30))
NEW = {"name": "Position paper", "description": "Write the position paper on vaccines.", "due_on": SOON}
GROUP = "ida-position-paper"


async def make_group(client, manager, inside="ida", members=(), **changes) -> str:
    """Its address. members get in as members."""
    res = await call(client, "POST", f"/{inside}/groups", manager, json={**NEW, **changes})
    assert res.status_code == 201, res.text
    slug = res.json()["slug"]
    for user in members:
        await call(client, "POST", f"/{slug}/join", user, json={})
        assert (await call(client, "POST", f"/{slug}/requests/{user['id']}", manager, json={"accept": True})).status_code == 204
    return slug


async def finish(client, user, slug=GROUP, outcome="The paper is published."):
    return await call(client, "POST", f"/{slug}/finish", user, json={"outcome": outcome})


async def settings(client, user, slug=GROUP, **changes):
    body = {"description": NEW["description"], "rules": "", "colour": "blue", "visibility": "listed", "joining": "request",
            "due_on": SOON, **changes}
    return await call(client, "PUT", f"/{slug}", user, json=body)


async def chat_of(client, user, slug=GROUP):
    return (await show(client, user, slug))["chat_id"]


async def chat(client, user, chat_id, method="GET", path="", **kwargs):
    return await client.request(method, f"{BASE}/messaging/chats/{chat_id}{path}", headers=user["headers"], **kwargs)


async def say(client, user, chat_id, body="Who writes the first part?"):
    return await chat(client, user, chat_id, "POST", "/messages", json={"body": body})


async def in_chat(client, user, chat_id) -> set:
    seen = (await chat(client, user, chat_id)).json()
    people = {str(r["user_id"]) for r in await fetch("SELECT user_id FROM chat_members WHERE channel_id = $1", chat_id)}
    assert seen["members"] == [] and seen["member_count"] == len(people)  # the page of the community has who they are
    return people


# ----------------------------------------------------------------------
# Making one
# ----------------------------------------------------------------------
async def test_an_admin_makes_a_group(client, people, ida):  # noqa: F811
    res = await call(client, "POST", "/ida/groups", people["admin"], json=NEW)
    assert res.status_code == 201 and res.json() == {"slug": GROUP, "name": "Position paper", "is_group": True, "is_joint": False}
    space = await show(client, people["admin"], GROUP)
    assert (space["is_group"], space["due_on"], space["finished_at"], space["my_role"]) == (True, SOON, None, "owner")
    assert (space["parent_slug"], space["visibility"], space["joining"]) == ("ida", "listed", "request")
    above = await show(client)
    assert (above["group_count"], above["committee_count"]) == (1, 0)
    assert (await slugs(client))[GROUP] == "ida"  # visitors know that it exists, and have no chat
    assert (await show(client, slug=GROUP))["chat_id"] is None
    assert (await fetchrow("SELECT user_id FROM audit_logs WHERE action = 'community.group_created'"))["user_id"]

    past = str(date.today() - timedelta(days=5))
    assert code(await call(client, "POST", "/ida/groups", people["admin"], json={**NEW, "name": "Late", "due_on": past})) == (400, "DATE_IS_PAST")
    assert code(await call(client, "POST", "/ida/groups", people["admin"], json=NEW)) == (409, "NAME_TAKEN")
    assert (await call(client, "POST", "/ida/groups", people["admin"], json={**NEW, "name": "No date", "due_on": None})).status_code == 201


@pytest.mark.parametrize("who, status", [(None, 401), ("outsider", 403), ("guest", 403), ("member", 403), ("moderator", 403)])
async def test_the_others_make_none(client, people, ida, who, status):  # noqa: F811
    res = await call(client, "POST", "/ida/groups", people[who] if who else None, json=NEW)
    assert res.status_code == status
    assert await fetchrow("SELECT 1 FROM communities WHERE is_group") is None


async def test_where_a_group_can_be(client, people, ida, chair):  # noqa: F811
    await make_committee(owner=chair)
    slug = await make_group(client, chair, "vaccines")
    assert slug == "vaccines-position-paper" and (await show(client, chair, "vaccines"))["group_count"] == 1
    space = await show(client, chair, slug)
    assert (space["parent_name"], space["top_name"]) == ("Space vaccines", "Space ida")
    for what in ("groups", "committees"):  # never in another group
        assert code(await call(client, "POST", f"/{slug}/{what}", chair, json={**NEW, "name": "Inside"})) == (400, "IS_A_GROUP")
    assert code(await settings(client, chair, "vaccines", visibility="hidden")) == (409, "HAS_COMMITTEES")
    await make_committee("board", visibility="hidden", joining="invite", owner=chair)
    assert code(await call(client, "POST", "/board/groups", chair, json=NEW)) == (409, "IS_HIDDEN")


# ----------------------------------------------------------------------
# From above: the committee, and the community that the committee is in
# ----------------------------------------------------------------------
async def test_who_looks_after_a_group_in_a_committee(client, people, ida, chair):  # noqa: F811
    committee = await make_committee(owner=chair, member=people["member"])
    slug = await make_group(client, chair, "vaccines", members=[people["outsider"]])
    group_id = await _id(slug)
    post = await make_post(client, group_id, chair, title="Only for the group")
    for who in ("owner", "admin"):  # of IDA
        space = await show(client, people[who], slug)
        assert space["my_role"] is None and space["can_manage"] and space["can_write"] and space["chat_id"] is None
        assert post["post_id"] in await feed_ids(client, people[who])
    for who in ("member", "moderator", "guest"):  # in the committee or in IDA, not in the group
        space = await show(client, people[who], slug)
        assert not (space["can_read"] or space["can_manage"])
        assert post["post_id"] not in await feed_ids(client, people[who])
    assert post["post_id"] in await feed_ids(client, people["outsider"])

    # With nobody in charge the committee hears it, then IDA
    await _nobody_runs(group_id)
    await call(client, "POST", f"/{slug}/join", people["member"], json={})
    assert "New request to join" in await told(chair) and "New request to join" not in await told(people["owner"])
    await _nobody_runs(committee)
    await call(client, "POST", f"/{slug}/join", people["guest"], json={})
    assert "New request to join" in await told(people["owner"]) and await told(people["voche"]) == []


async def test_put_out_of_the_community_is_put_out_everywhere(client, people, ida, chair):  # noqa: F811
    member = people["member"]
    await make_committee(owner=chair, member=member)
    slug = await make_group(client, chair, "vaccines", members=[member])
    hidden = await make_group(client, chair, "vaccines", name="Secret", visibility="hidden")
    await _add(hidden, member)
    chat_id = await chat_of(client, member, slug)
    assert (await call(client, "DELETE", f"/ida/members/{member['id']}", people["admin"])).status_code == 204
    assert (await show(client, member, slug))["my_status"] == "removed"
    assert (await chat(client, member, chat_id)).status_code == 404
    assert (await say(client, member, chat_id)).status_code == 404
    assert (await show(client, member, hidden))["my_role"] == "member"
    logged = await fetchrow("SELECT metadata::text AS text FROM audit_logs WHERE action = 'community.member_removed'")
    assert "Position paper" in logged["text"] and "Secret" not in logged["text"]


async def test_a_hidden_group_is_a_secret(client, people, ida, chair):  # noqa: F811
    await make_committee(owner=chair, admin=people["outsider"])
    slug = await make_group(client, chair, "vaccines", visibility="hidden")
    await make_post(client, await _id(slug), chair)
    for user in (None, people["owner"], people["admin"], people["outsider"]):
        assert slug not in await slugs(client, user) and (await show(client, user, "vaccines"))["group_count"] == 0
        assert (await call(client, "GET", f"/{slug}", user)).status_code == 404
    for path in ("finish", "close"):
        assert (await call(client, "POST", f"/{slug}/{path}", people["owner"], json={})).status_code == 404
    assert (await show(client, chair, "vaccines"))["group_count"] == 1

    # Something waits in it: the committee can't be closed, and its name doesn't get out
    event = (await suggest(client, chair, await _id(slug))).json()["event_id"]
    waits = await fetchrow("SELECT approval_status FROM events WHERE event_id = $1", event)
    if waits["approval_status"] != "pending":
        async with PostgresDB.get_pool().acquire() as conn:
            await conn.execute("UPDATE events SET approval_status = 'pending' WHERE event_id = $1", event)
    res = await call(client, "POST", "/vaccines/close", people["owner"])
    assert code(res) == (409, "SOMETHING_WAITS") and "Position" not in res.text


# ----------------------------------------------------------------------
# Finished, and closed
# ----------------------------------------------------------------------
async def test_finishing_a_group(client, people, ida):  # noqa: F811
    member = people["member"]
    await make_group(client, people["owner"], members=[member])
    group_id, chat_id = await _id(GROUP), await chat_of(client, member)
    post = await make_post(client, group_id, people["owner"])
    event = (await suggest(client, member, group_id)).json()["event_id"]
    assert code(await finish(client, member)) == (403, "ADMINS_ONLY")
    assert code(await finish(client, people["owner"])) == (409, "SOMETHING_WAITS")
    assert (await decide(client, "events", event, people["owner"])).status_code == 200
    assert (await finish(client, people["owner"])).status_code == 204
    assert code(await finish(client, people["owner"])) == (409, "ALREADY_FINISHED")
    assert "Position paper is finished" in await told(member)

    # What came out of it is for everyone who sees the group; the rest stays for its members
    seen = await show(client, slug=GROUP)
    assert seen["outcome"] == "The paper is published." and seen["finished_at"] and not seen["can_read"]
    assert post["post_id"] in await feed_ids(client, member)

    # Nobody writes in it any more, whatever their role
    for user in (member, people["owner"], people["admin"], people["voche"]):
        assert not (await show(client, user, GROUP))["can_write"]
        res = await client.post(f"{BASE}/community/{group_id}/posts", headers=user["headers"], json={
            "title": "One more thing", "content": CLEAN_TEXT, "post_type": "discussion", "tags": []})
        assert res.status_code == 403 and "finished" in res.text
        res = await suggest(client, user, group_id)
        assert res.status_code == 403 and "finished" in res.text
    res = await client.post(f"{BASE}/community/{group_id}/posts/{post['post_id']}/replies", headers=member["headers"], json={"content": CLEAN_TEXT})
    assert res.status_code == 403
    for user in (member, people["owner"]):
        assert (await say(client, user, chat_id)).status_code == 403
        assert "finished" in (await chat(client, user, chat_id)).json()["send_refusal"]
    assert code(await call(client, "POST", f"/{GROUP}/join", people["outsider"], json={})) == (409, "FINISHED")

    # It can go on
    assert (await call(client, "DELETE", f"/{GROUP}/finish", member)).status_code == 403
    assert (await call(client, "DELETE", f"/{GROUP}/finish", people["admin"])).status_code == 204
    assert code(await call(client, "DELETE", f"/{GROUP}/finish", people["admin"])) == (409, "NOT_FINISHED")
    seen = await show(client, member, GROUP)
    assert seen["can_write"] and seen["outcome"] is None
    assert (await say(client, member, chat_id)).status_code == 201
    assert code(await finish(client, people["owner"], "ida")) == (400, "NOT_A_GROUP")


async def test_closing_a_committee_takes_its_groups_along(client, people, ida, chair):  # noqa: F811
    await make_committee(owner=chair)
    earlier = await make_group(client, chair, "vaccines", name="Closed before")
    slug = await make_group(client, chair, "vaccines", members=[people["member"]])
    chat_id = await chat_of(client, people["member"], slug)
    await say(client, chair, chat_id)
    assert (await call(client, "POST", f"/{earlier}/close", chair)).status_code == 204
    assert (await call(client, "POST", "/vaccines/close", people["admin"])).status_code == 204
    for user in (chair, people["member"], people["admin"], people["voche"]):
        assert (await call(client, "GET", f"/{slug}", user)).status_code == 404
        assert (await chat(client, user, chat_id)).status_code == 404
    assert "Position paper is closed" in await told(people["member"])

    # And brings them back, but not the one that was closed before
    closed = (await call(client, "GET", "/ida/closed-committees", people["admin"])).json()
    assert closed == [{"slug": "vaccines", "name": "Space vaccines", "is_group": False, "is_joint": False}]
    assert (await call(client, "POST", "/ida/closed-committees/vaccines", people["admin"])).status_code == 204
    messages = (await chat(client, people["member"], chat_id, path="/messages")).json()["data"]
    assert [m["body"] for m in messages] == ["Who writes the first part?"]
    assert "Position paper is open again" in await told(people["member"])
    assert "Closed before is open again" not in await told(chair)
    assert (await call(client, "GET", f"/{earlier}", chair)).status_code == 404
    assert (await call(client, "GET", "/vaccines/closed-committees", chair)).json() == [
        {"slug": earlier, "name": "Closed before", "is_group": True, "is_joint": False}]
    logged = await fetch("SELECT action FROM audit_logs WHERE action LIKE 'community.%closed' ORDER BY created_at")
    assert [r["action"] for r in logged] == ["community.group_closed", "community.committee_closed"]


async def test_the_target_date(client, people, ida):  # noqa: F811
    await make_group(client, people["owner"])
    later, past = str(date.today() + timedelta(days=60)), str(date.today() - timedelta(days=9))
    assert (await settings(client, people["owner"], due_on=later, name="Paper on vaccines")).status_code == 204
    seen = await show(client, people["owner"], GROUP)
    assert (seen["due_on"], seen["name"]) == (later, "Paper on vaccines")
    assert (await chat(client, people["owner"], seen["chat_id"])).json()["title"] == "Paper on vaccines"
    assert code(await settings(client, people["owner"], due_on=past)) == (400, "DATE_IS_PAST")

    # A date that passed by itself doesn't stand in the way of another change
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE communities SET due_on = $1 WHERE is_group", date.fromisoformat(past))
    assert (await settings(client, people["owner"], due_on=past, description="Another goal for it.")).status_code == 204
    assert (await settings(client, people["owner"], due_on=None)).status_code == 204
    assert (await show(client, people["owner"], GROUP))["due_on"] is None
    # A community has none
    assert (await settings(client, people["owner"], "ida")).status_code == 204
    assert (await show(client, people["owner"]))["due_on"] is None


# ----------------------------------------------------------------------
# The chat
# ----------------------------------------------------------------------
async def test_the_chat_follows_the_group(client, people, ida):  # noqa: F811
    owner, member, other = people["owner"], people["member"], people["outsider"]
    await make_group(client, owner, members=[member])
    chat_id = await chat_of(client, member)
    assert (await say(client, member, chat_id)).status_code == 201
    seen = (await chat(client, owner, chat_id)).json()
    assert (seen["channel_type"], seen["title"], seen["unread"]) == ("community_chat", "Position paper", 1)
    assert seen["community"] == {"slug": GROUP, "name": "Position paper", "is_group": True} and seen["can_moderate"] and seen["can_send"]
    assert chat_id in [c["id"] for c in (await client.get(f"{BASE}/messaging/chats", headers=member["headers"])).json()]

    # Only its members: not those above it, nor the VOCHE Team, nor someone who only asked
    await call(client, "POST", f"/{GROUP}/join", other, json={})
    for user in (people["admin"], people["voche"], other):
        assert await chat_of(client, user) is None
        for path in ("", "/messages"):
            assert (await chat(client, user, chat_id, path=path)).status_code == 404
        assert (await say(client, user, chat_id)).status_code == 404
    assert (await call(client, "POST", f"/{GROUP}/requests/{other['id']}", owner, json={"accept": True})).status_code == 204
    assert await in_chat(client, owner, chat_id) == {owner["id"], member["id"], other["id"]}

    # An admin from above joins to read it
    assert (await call(client, "POST", f"/{GROUP}/join", people["admin"], json={})).json() == {"status": "active"}
    assert (await say(client, people["admin"], chat_id)).status_code == 201

    # A guest reads
    await call(client, "PATCH", f"/{GROUP}/members/{other['id']}", owner, json={"role": "guest"})
    assert (await chat(client, other, chat_id, path="/messages")).status_code == 200
    assert (await say(client, other, chat_id)).status_code == 403

    # The chat has no members of its own: people leave it with the group
    for user, target in ((member, member), (owner, member)):
        assert (await chat(client, user, chat_id, "DELETE", f"/members/{target['id']}")).status_code == 409
    assert (await chat(client, owner, chat_id, "POST", "/members", json={"user_ids": [people["guest"]["id"]]})).status_code == 404
    assert (await call(client, "DELETE", f"/{GROUP}/join", member)).status_code == 204
    assert (await call(client, "DELETE", f"/{GROUP}/members/{other['id']}", owner)).status_code == 204
    assert await in_chat(client, owner, chat_id) == {owner["id"], people["admin"]["id"]}
    assert (await chat(client, member, chat_id, path="/messages")).status_code == 404


async def test_moderators_delete_a_message(client, people, ida):  # noqa: F811
    owner, member, other = people["owner"], people["member"], people["outsider"]
    await make_group(client, owner, members=[member, other])
    chat_id = await chat_of(client, member)
    message = (await say(client, member, chat_id)).json()["id"]
    path = f"/messages/{message}"
    assert (await chat(client, other, chat_id, "DELETE", path)).status_code == 404
    assert (await chat(client, people["admin"], chat_id, "DELETE", path)).status_code == 404  # from above, not in the chat
    assert (await call(client, "PATCH", f"/{GROUP}/members/{other['id']}", owner, json={"role": "moderator"})).status_code == 204
    res = await chat(client, other, chat_id, "DELETE", path)
    assert res.status_code == 200 and res.json()["is_deleted"] and res.json()["body"] is None
    logged = await fetchrow("SELECT user_id, metadata::text AS text FROM audit_logs WHERE action = 'community.chat_message_deleted'")
    assert str(logged["user_id"]) == other["id"] and member["id"] in logged["text"] and "first part" not in logged["text"]
    # Taking back your own is no news
    mine = (await say(client, member, chat_id)).json()["id"]
    assert (await chat(client, member, chat_id, "DELETE", f"/messages/{mine}")).status_code == 200
    assert len(await fetch("SELECT 1 FROM audit_logs WHERE action = 'community.chat_message_deleted'")) == 1


async def test_files_in_the_chat(client, people, ida):  # noqa: F811
    owner, member = people["owner"], people["member"]
    await make_group(client, owner, members=[member])
    chat_id = await chat_of(client, member)
    message = await sent(client, member, chat_id)
    key, = await keys()
    # Not someone who looks after the community above it, and not someone who left
    assert (await open_file(client, people["admin"], chat_id, message["files"][0]["id"])).status_code == 404
    assert (await open_file(client, owner, chat_id, message["files"][0]["id"])).status_code == 200
    assert (await chat(client, owner, chat_id, "DELETE", f"/messages/{message['id']}")).status_code == 200
    assert not await stored(key)
    second = await sent(client, owner, chat_id)
    assert (await call(client, "DELETE", f"/{GROUP}/join", member)).status_code == 204
    assert (await open_file(client, member, chat_id, second["files"][0]["id"])).status_code == 404


async def test_companies_are_not_in_the_chat(client, people, ida):  # noqa: F811
    """They may only write to patients and caregivers about a Request that the VOCHE Team approved."""
    company = await make_user(client, "company@example.com", "industry")
    await make_group(client, people["owner"], members=[people["member"]])
    await _add(GROUP, company)
    chat_id = await chat_of(client, people["member"])
    await call(client, "POST", f"/{GROUP}/join", people["outsider"], json={})
    await call(client, "POST", f"/{GROUP}/requests/{people['outsider']['id']}", people["owner"], json={"accept": True})
    assert company["id"] not in await in_chat(client, people["owner"], chat_id)
    assert await chat_of(client, company) is None and (await say(client, company, chat_id)).status_code == 404
    assert (await show(client, company, GROUP))["can_write"]  # its discussions, which a moderator approves


async def test_reporting_a_message_of_the_chat(client, people, ida):  # noqa: F811
    await make_group(client, people["owner"], members=[people["member"]])
    chat_id = await chat_of(client, people["member"])
    message = (await say(client, people["owner"], chat_id, "Buy this miracle cure from me.")).json()["id"]
    body = {"target_type": "message", "target_id": message, "reason": "spam"}
    url = f"{BASE}/moderation/reports"
    assert (await client.post(url, json=body, headers=people["outsider"]["headers"])).status_code == 404
    assert (await client.post(url, json=body, headers=people["member"]["headers"])).status_code == 201


async def test_a_deleted_account_leaves_the_chat(client, people, ida):  # noqa: F811
    await make_group(client, people["owner"], members=[people["member"]])
    chat_id = await chat_of(client, people["member"])
    await say(client, people["member"], chat_id)
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(people["member"]["id"])
    assert await in_chat(client, people["owner"], chat_id) == {people["owner"]["id"]}
    assert len((await chat(client, people["owner"], chat_id, path="/messages")).json()["data"]) == 1


async def test_people_of_one_group_can_write_to_each_other(client, people, ida):  # noqa: F811
    """The usual setting: messages from connections and from people in the same organisation or working group."""
    async def start(user, other):
        return (await client.post(f"{BASE}/messaging/chats/direct", json={"user_id": other["id"]}, headers=user["headers"])).status_code

    member, other = people["member"], people["outsider"]
    assert await start(member, other) == 403
    await make_group(client, people["owner"], members=[member, other])
    assert await start(member, other) == 200
    assert await start(member, people["guest"]) == 403  # only both in IDA


async def test_the_migration_can_run_again(client, people, ida):  # noqa: F811
    await make_group(client, people["owner"])
    sql = (MIGRATIONS_DIR / "044_working_groups.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(sql)
        await conn.execute(sql)
    assert (await show(client, people["owner"], GROUP))["is_group"]


async def _id(slug) -> str:
    return str((await fetchrow("SELECT community_id FROM communities WHERE slug = $1", slug))["community_id"])


async def _add(slug, user) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("INSERT INTO community_members (community_id, user_id) VALUES ($1, $2)", await _id(slug), user["id"])


async def _nobody_runs(community_id) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE community_members SET role = 'member' WHERE community_id = $1", community_id)
