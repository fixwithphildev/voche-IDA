"""The chat of a whole community, group chats that members start, quiet chats, and what moderators do about reported messages."""
import io
import json
import zipfile

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.models.user_model import UserModel
from app.services import chat_service
from app.services.connection_manager import ConnectionManager
from app.tests.test_chat_files import keys, sent, stored
from app.tests.test_community_groups import chat, chat_of, finish, in_chat, make_group, say, settings
from app.tests.test_community_moderation import REPORTED, answer, mute, report, reports, sql
from app.tests.test_community_spaces import (  # noqa: F401  (people and ida are fixtures)
    call, code, ida, make_space, people, show, told,
)
from app.tests.test_connections import set_permission
from app.tests.test_moderation import BASE, HARMFUL_TEXT, decide, fetch, fetchrow, make_user, notifications_for, queue

pytestmark = pytest.mark.anyio

CHATS = f"{BASE}/messaging/chats"


async def switch(client, manager, on=True, slug="ida", **changes) -> None:
    res = await settings(client, manager, slug, has_chat=on, **changes)
    assert res.status_code == 204, res.text


async def listed(client, user) -> dict:
    return {c["id"]: c for c in (await client.get(CHATS, headers=user["headers"])).json()}


async def unread(client, user) -> dict:
    return (await client.get(f"{BASE}/messaging/unread", headers=user["headers"])).json()


async def quiet(client, user, chat_id, on=True):
    return await chat(client, user, chat_id, "PUT", "/quiet", json={"quiet": on})


async def connect(user, *others) -> None:
    for other in others:
        await sql("INSERT INTO user_connections (requester_id, addressee_id, status, responded_at) VALUES ($1, $2, 'accepted', NOW())",
                  user["id"], other["id"])


async def start(client, owner, *members, title="Trip to Geneva"):
    return await client.post(f"{CHATS}/group", json={"title": title, "member_ids": [m["id"] for m in members]}, headers=owner["headers"])


async def group_of(client, owner, *members, **changes) -> str:
    await connect(owner, *members)
    res = await start(client, owner, *members, **changes)
    assert res.status_code == 201, res.text
    return res.json()["id"]


async def add(client, user, chat_id, *others):
    return await chat(client, user, chat_id, "POST", "/members", json={"user_ids": [o["id"] for o in others]})


async def leave(client, user, chat_id, who=None):
    return await chat(client, user, chat_id, "DELETE", f"/members/{(who or user)['id']}")


async def roles(chat_id) -> dict:
    return {str(r["user_id"]): r["role"] for r in await fetch("SELECT user_id, role FROM chat_members WHERE channel_id = $1", chat_id)}


@pytest.fixture
def events(monkeypatch) -> list:
    """What goes to open tabs: (ids, event), one for each time it passes through Redis."""
    found = []

    async def capture(items):
        found.extend((list(ids), event) for ids, event in items if ids)

    monkeypatch.setattr(chat_service.live, "publish_many", capture)
    return found


# ----------------------------------------------------------------------
# The chat of a whole community
# ----------------------------------------------------------------------
async def test_only_working_groups_start_with_a_chat(client, people, ida):  # noqa: F811
    owner = people["owner"]
    new = {"description": "What it is for", "visibility": "listed", "joining": "request"}
    committee = (await call(client, "POST", "/ida/committees", owner, json={"name": "Vaccines", **new})).json()["slug"]
    await make_space("phcc", owner=people["outsider"])
    joint = (await call(client, "POST", "/ida/joint", owner, json={"name": "Together", "partners": ["phcc"], **new})).json()["slug"]
    group = await make_group(client, owner)
    for slug, is_on in (("ida", False), (committee, False), (joint, False), (group, True)):
        space = await show(client, owner, slug)
        assert (bool(space["chat_id"]), space["has_chat"]) == (is_on, is_on), slug


async def test_an_admin_switches_the_chat_on_and_off(client, people, ida):  # noqa: F811
    member, guest = people["member"], people["guest"]
    company = await make_user(client, "company@example.com", "industry")
    await sql("INSERT INTO community_members (community_id, user_id) VALUES ($1, $2)", ida, company["id"])
    assert (await settings(client, people["moderator"], "ida", has_chat=True)).status_code == 403
    await switch(client, people["admin"])
    chat_id = await chat_of(client, member, "ida")
    seen = (await chat(client, member, chat_id)).json()
    assert (seen["title"], seen["community"]["is_group"], seen["can_moderate"], seen["can_send"]) == ("Space ida", False, False, True)
    # Its people, without company accounts, and nobody from outside
    assert await in_chat(client, member, chat_id) == {people[n]["id"] for n in ("owner", "admin", "moderator", "member", "guest")}
    for user in (company, people["voche"], people["outsider"]):
        assert await chat_of(client, user, "ida") is None and (await say(client, user, chat_id)).status_code == 404
    assert (await say(client, member, chat_id)).status_code == 201
    refused = await say(client, guest, chat_id)
    assert refused.status_code == 403 and "Guests can read" in refused.text
    assert len((await chat(client, guest, chat_id, path="/messages")).json()["data"]) == 1

    # Off: nobody is in it, and nothing is lost for when it is back
    await switch(client, people["admin"], on=False)
    assert await chat_of(client, member, "ida") is None and await listed(client, member) == {}
    assert (await say(client, member, chat_id)).status_code == 404 and (await unread(client, people["owner"]))["unread"] == 0
    await switch(client, people["admin"])
    assert await chat_of(client, member, "ida") == chat_id
    assert len((await chat(client, guest, chat_id, path="/messages")).json()["data"]) == 1
    assert (await unread(client, people["owner"]))["unread"] == 0  # from before they were in it again


async def test_the_chat_follows_who_joins_and_leaves(client, people, ida):  # noqa: F811
    await switch(client, people["owner"], joining="open")
    chat_id = await chat_of(client, people["member"], "ida")
    assert (await call(client, "POST", "/ida/join", people["outsider"], json={})).status_code == 200
    assert people["outsider"]["id"] in await in_chat(client, people["member"], chat_id)
    assert (await leave(client, people["member"], chat_id)).status_code == 409  # only with the community
    assert (await call(client, "DELETE", "/ida/join", people["member"])).status_code == 204
    assert (await chat(client, people["member"], chat_id)).status_code == 404
    # A working group can do without
    group = await make_group(client, people["owner"], members=[people["guest"]])
    group_chat = await chat_of(client, people["guest"], group)
    await switch(client, people["owner"], on=False, slug=group)
    assert await chat_of(client, people["guest"], group) is None and (await chat(client, people["guest"], group_chat)).status_code == 404


async def test_who_is_in_it_stays_with_the_moderators(client, people, ida):  # noqa: F811
    """Some communities don't show their members. The chat doesn't either, nor does someone's own download."""
    await sql("UPDATE users SET display_name = 'Silent Sam' WHERE id = $1", people["admin"]["id"])
    await switch(client, people["owner"], sections_off=["members"])
    chat_id = await chat_of(client, people["member"], "ida")
    for path in ("", "/messages"):
        assert "Silent Sam" not in (await chat(client, people["member"], chat_id, path=path)).text
    assert (await listed(client, people["member"]))[chat_id]["members"] == []
    res = await client.get(f"{BASE}/users/me/export", headers=people["member"]["headers"])
    text = zipfile.ZipFile(io.BytesIO(res.content)).read("my-data.json").decode()
    assert "Space ida" in text and "Silent Sam" not in text


async def test_moderators_of_the_community_keep_order(client, people, ida):  # noqa: F811
    await switch(client, people["owner"])
    chat_id = await chat_of(client, people["member"], "ida")
    message = (await say(client, people["member"], chat_id)).json()["id"]
    assert (await chat(client, people["guest"], chat_id, "DELETE", f"/messages/{message}")).status_code == 404
    assert (await chat(client, people["moderator"], chat_id, "DELETE", f"/messages/{message}")).status_code == 200
    assert (await mute(client, people["moderator"], people["member"])).status_code == 204
    assert "You are muted in Space ida until" in (await say(client, people["member"], chat_id)).text


async def test_a_message_goes_out_once_however_many_read_it(client, people, ida, events):  # noqa: F811
    await switch(client, people["owner"])
    chat_id = await chat_of(client, people["member"], "ida")
    assert (await quiet(client, people["guest"], chat_id)).status_code == 200
    message = (await say(client, people["member"], chat_id)).json()
    mine, loud, silent = events
    assert mine[0] == [people["member"]["id"]] and mine[1]["message"]["is_mine"]
    assert set(loud[0]) == {people[n]["id"] for n in ("owner", "admin", "moderator")}
    assert silent[0] == [people["guest"]["id"]] and silent[1]["is_quiet"] and "is_quiet" not in loud[1]
    assert not loud[1]["message"]["is_mine"] and loud[1]["message"]["body"] == message["body"]
    events.clear()
    await chat(client, people["member"], chat_id, "DELETE", f"/messages/{message['id']}")
    assert [(len(ids), event["type"]) for ids, event in events] == [(5, "chat_message_deleted")]


async def test_one_live_message_for_many_reaches_each_of_them():
    class Tab:
        def __init__(self):
            self.got = []

        async def send_json(self, message):
            self.got.append(message["n"])

    manager, tabs = ConnectionManager(), {"ada": Tab(), "ben": Tab(), "cy": Tab()}
    for user_id, tab in tabs.items():
        manager.connect(user_id, tab)
    await manager._deliver(json.dumps({"user_ids": ["ada", "ben"], "message": {"n": 1}}))
    await manager._deliver(json.dumps({"user_id": "cy", "message": {"n": 2}}))  # from the version before
    await manager._send_to_all(["cy", "gone"], {"n": 3})
    assert [tab.got for tab in tabs.values()] == [[1], [1], [2, 3]]


# ----------------------------------------------------------------------
# Quiet chats, and emails about unread messages
# ----------------------------------------------------------------------
async def test_a_quiet_chat_is_not_in_the_menu(client, people, ida):  # noqa: F811
    member = people["member"]
    await switch(client, people["owner"])
    chat_id = await chat_of(client, member, "ida")
    await say(client, people["owner"], chat_id)
    assert await unread(client, member) == {"unread": 1, "chats": 1}
    assert (await quiet(client, member, chat_id)).json() == {"unread": 0, "chats": 0}
    seen = (await listed(client, member))[chat_id]
    assert (seen["is_quiet"], seen["unread"]) == (True, 1)  # in the list it still says what is new
    assert (await unread(client, people["admin"]))["unread"] == 1  # only for this person
    assert (await quiet(client, member, chat_id, on=False)).json() == {"unread": 1, "chats": 1}
    assert (await quiet(client, people["outsider"], chat_id)).status_code == 404


async def test_which_chats_emails_are_about(client, people, ida):  # noqa: F811
    from app.services.message_digest import _UNREAD, WAIT_MINUTES

    async def emailed() -> dict:
        await sql("UPDATE chat_members SET joined_at = NOW() - INTERVAL '2 days'")
        await sql("UPDATE direct_messages SET created_at = NOW() - INTERVAL '1 hour'")
        return {str(r["id"]): r["unread"] for r in await fetch(_UNREAD, WAIT_MINUTES)}

    owner, member = people["owner"], people["member"]
    await switch(client, owner)
    await say(client, owner, await chat_of(client, member, "ida"))
    assert await emailed() == {}  # a whole community: too many people write there
    group_chat = await chat_of(client, member, await make_group(client, owner, members=[member]))
    await say(client, owner, group_chat)
    friends = await group_of(client, owner, member, people["outsider"])
    await say(client, owner, friends)
    assert await emailed() == {member["id"]: 2, people["outsider"]["id"]: 1}
    await quiet(client, member, group_chat)
    await quiet(client, people["outsider"], friends)
    assert await emailed() == {member["id"]: 1}


# ----------------------------------------------------------------------
# Reports, and the automatic check
# ----------------------------------------------------------------------
async def test_moderators_decide_about_a_reported_message(client, people, ida):  # noqa: F811
    await switch(client, people["owner"])
    chat_id = await chat_of(client, people["member"], "ida")
    message = (await say(client, people["member"], chat_id, "Buy my tea, it is very cheap.")).json()["id"]
    await report(client, people["guest"], message, "message", description="Only advertising")
    assert await told(people["moderator"]) == [REPORTED] and await told(people["member"]) == []
    assert (await notifications_for(people["moderator"], "community_update"))[0]["message"] == "A message in its chat"
    assert (await show(client, people["moderator"]))["waiting_reports"] == 1

    res = await call(client, "GET", "/ida/reports", people["moderator"])
    item, = res.json()
    assert (item["message_id"], item["post_id"], item["comment_id"], item["title"], item["chat_id"]) == (message, None, None, None, chat_id)
    assert (item["content"], item["notes"], item["author_name"]) == ("Buy my tea, it is very cheap.", ["Only advertising"], "Test member")
    assert people["guest"]["id"] not in res.text
    assert (await answer(client, people["member"], message)).status_code == 403
    res = await answer(client, people["moderator"], message, remove=True, person="mute", days=7, reason="No advertising here")
    assert res.status_code == 204, res.text
    seen, = (await chat(client, people["guest"], chat_id, path="/messages")).json()["data"]
    assert seen["is_deleted"] and seen["body"] is None
    titles = {n["title"] for n in await notifications_for(people["member"])}
    assert titles == {"Your message was removed", "You are muted in Space ida"}
    assert await reports(client, people["moderator"]) == [] and (await say(client, people["member"], chat_id)).status_code == 403


async def test_reported_files_and_who_opens_them(client, people, ida):  # noqa: F811
    """An admin of the community above decides too, without being in the chat: they see the message, not its files."""
    group = await make_group(client, people["owner"], members=[people["member"]])
    chat_id = await chat_of(client, people["member"], group)
    message = await sent(client, people["member"], chat_id, body="My notes")
    await report(client, people["owner"], message["id"], "message")
    item, = await reports(client, people["admin"], group)
    assert item["chat_id"] is None and [f["file_name"] for f in item["files"]] == [f["file_name"] for f in message["files"]]
    assert (await reports(client, people["owner"], group))[0]["chat_id"] == chat_id
    assert await reports(client, people["admin"]) == []  # it is not from the chat of the community itself
    key, = await keys()
    assert (await answer(client, people["admin"], message["id"], group, remove=True, reason="Not for here")).status_code == 204
    assert not await stored(key)


async def test_what_the_moderators_do_not_get(client, people, ida):  # noqa: F811
    await switch(client, people["owner"])
    chat_id = await chat_of(client, people["member"], "ida")
    urgent = (await say(client, people["member"], chat_id, "I can't go on any more.")).json()["id"]
    await report(client, people["guest"], urgent, "message", reason="self_harm")
    assert await reports(client, people["moderator"]) == [] and REPORTED not in await told(people["moderator"])
    assert code(await answer(client, people["moderator"], urgent)) == (409, "ALREADY_DECIDED")
    # A private chat is between its people and the VOCHE Team
    private = await group_of(client, people["owner"], people["member"])
    message = (await say(client, people["owner"], private, "Buy my tea.")).json()["id"]
    await report(client, people["member"], message, "message")
    assert await reports(client, people["moderator"]) == [] and REPORTED not in await told(people["moderator"])
    assert {i["target_id"] for i in await queue(client, people["voche"])} == {urgent, message}


async def test_the_automatic_check_reads_only_the_chats_of_communities(client, people, ida):  # noqa: F811
    owner, member = people["owner"], people["member"]
    private = await group_of(client, owner, member)
    assert (await say(client, member, private, HARMFUL_TEXT)).status_code == 201
    assert await queue(client, people["voche"]) == []
    await switch(client, owner)
    chat_id = await chat_of(client, member, "ida")
    await say(client, member, chat_id)
    assert await queue(client, people["voche"]) == []
    message = (await say(client, member, chat_id, HARMFUL_TEXT)).json()
    assert message["body"] == HARMFUL_TEXT  # it hides nothing
    assert len((await chat(client, owner, chat_id, path="/messages")).json()["data"]) == 2
    item, = await queue(client, people["voche"])
    assert (item["target_type"], item["target_id"], item["source"]) == ("message", message["id"], "auto_filter")
    assert await reports(client, people["moderator"]) == []
    res = await decide(client, people["voche"], item["report_id"], action="delete_content", reason="This is dangerous")
    assert res.status_code == 200 and (await chat(client, owner, chat_id, path="/messages")).json()["data"][1]["is_deleted"]


async def test_a_failed_check_never_stops_a_message(client, people, ida, monkeypatch):  # noqa: F811
    async def broken(*_):
        raise RuntimeError("The check is not there")

    monkeypatch.setattr("app.services.moderation_service.flag_text", broken)
    await switch(client, people["owner"])
    assert (await say(client, people["member"], await chat_of(client, people["member"], "ida"))).status_code == 201


# ----------------------------------------------------------------------
# Group chats that members start
# ----------------------------------------------------------------------
async def test_a_group_chat_with_my_connections(client, people):  # noqa: F811
    owner, member, guest = people["owner"], people["member"], people["guest"]
    assert (await start(client, owner, member)).status_code == 422  # not connected
    chat_id = await group_of(client, owner, member, guest)
    seen = (await chat(client, member, chat_id)).json()
    assert (seen["channel_type"], seen["title"], seen["member_count"], seen["my_role"]) == ("member_group", "Trip to Geneva", 3, "member")
    assert seen["request"] is None and seen["community"] is None and seen["can_send"] and not seen["can_moderate"]
    note, = await notifications_for(member, "connection_update")
    assert note["title"] == "Test owner added you to a group chat"
    assert note["message"].startswith('"Trip to Geneva"') and note["link"] == f"/messages?chat={chat_id}"
    assert await notifications_for(owner, "connection_update") == []
    assert (await say(client, member, chat_id)).status_code == 201
    assert (await unread(client, guest))["unread"] == 1
    for user in (people["outsider"], people["voche"]):
        assert (await chat(client, user, chat_id)).status_code == 404

    for body in ({"member_ids": [member["id"]]}, {"title": "  ", "member_ids": [member["id"]]}, {"title": "Alone", "member_ids": []},
                 {"title": "Alone", "member_ids": [owner["id"]]}):
        assert (await client.post(f"{CHATS}/group", json=body, headers=owner["headers"])).status_code == 422, body


async def test_who_adds_people_and_who_can_be_added(client, people):  # noqa: F811
    owner, member, admin, outsider = (people[n] for n in ("owner", "member", "admin", "outsider"))
    chat_id = await group_of(client, owner, member)
    await connect(member, outsider)
    assert (await add(client, member, chat_id, outsider)).status_code == 404  # only the person who runs it
    refused = await add(client, owner, chat_id, outsider)
    assert refused.status_code == 422 and refused.json()["detail"] == chat_service.NOT_CONNECTED
    await connect(owner, outsider, admin)

    # Someone who takes no new messages, and a block between two others: the same words, that don't tell which
    await set_permission(client, admin, "nobody")
    assert (await add(client, owner, chat_id, admin)).json()["detail"] == chat_service.NOT_CONNECTED
    await sql("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", member["id"], outsider["id"])
    assert (await add(client, owner, chat_id, outsider)).json()["detail"] == chat_service.NOT_CONNECTED
    assert (await start(client, owner, member, outsider)).status_code == 422
    await sql("DELETE FROM user_blocks")
    res = await add(client, owner, chat_id, outsider, member)
    assert res.status_code == 200 and res.json()["member_count"] == 3
    # Two who are in it already block each other: others can still be added
    await sql("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", member["id"], outsider["id"])
    await connect(owner, people["guest"])
    assert (await add(client, owner, chat_id, people["guest"])).json()["member_count"] == 4
    assert len(await notifications_for(outsider, "connection_update")) == 1
    assert len(await notifications_for(member, "connection_update")) == 1  # was in it already


async def test_how_many_people_and_chats(client, people, monkeypatch):  # noqa: F811
    owner = people["owner"]
    monkeypatch.setattr(chat_service, "MAX_GROUP", 3)
    chat_id = await group_of(client, owner, people["member"], people["guest"])
    await connect(owner, people["admin"])
    res = await add(client, owner, chat_id, people["admin"])
    assert res.status_code == 422 and "at most 3 people" in res.text
    monkeypatch.setattr(chat_service, "MAX_NEW_CHATS_PER_DAY", 1)
    assert (await start(client, owner, people["member"])).status_code == 429


async def test_a_company_and_a_patient_are_never_in_one_together(client, people):  # noqa: F811
    doctor = await make_user(client, "doctor@example.com", "healthcare_professional")
    company = await make_user(client, "company@example.com", "industry")
    patient = people["member"]
    await connect(doctor, company, patient)
    res = await start(client, doctor, company, patient)
    assert res.status_code == 422 and res.json()["detail"] == chat_service.NOT_TOGETHER
    chat_id = (await start(client, doctor, patient)).json()["id"]
    assert (await add(client, doctor, chat_id, company)).json()["detail"] == chat_service.NOT_TOGETHER
    assert (await start(client, company, doctor)).status_code == 403  # the company isn't verified yet

    # Someone's account became one of a company later: these two can't write any more, the doctor can
    await sql("UPDATE users SET user_type = 'industry' WHERE id = $1", people["guest"]["id"])
    await sql("INSERT INTO chat_members (channel_id, user_id) VALUES ($1, $2)", chat_id, people["guest"]["id"])
    refused = await say(client, patient, chat_id)
    assert refused.status_code == 403 and "Companies and patients" in refused.text
    assert (await say(client, doctor, chat_id)).status_code == 201


async def test_a_new_name(client, people, ida):  # noqa: F811
    chat_id = await group_of(client, people["owner"], people["member"])
    assert (await chat(client, people["member"], chat_id, "PATCH", json={"title": "Mine"})).status_code == 404
    assert (await chat(client, people["owner"], chat_id, "PATCH", json={"title": "  "})).status_code == 422
    res = await chat(client, people["owner"], chat_id, "PATCH", json={"title": " Trip to Bern "})
    assert res.status_code == 200 and res.json()["title"] == "Trip to Bern"
    await switch(client, people["owner"])  # that one is called like its community
    of_ida = await chat_of(client, people["owner"], "ida")
    assert (await chat(client, people["owner"], of_ida, "PATCH", json={"title": "Mine"})).status_code == 404


async def test_leaving_and_who_runs_it_then(client, people):  # noqa: F811
    owner, member, guest = people["owner"], people["member"], people["guest"]
    chat_id = await group_of(client, owner, member, guest)
    await sql("UPDATE chat_members SET joined_at = joined_at + INTERVAL '1 hour' WHERE user_id = $1", member["id"])
    assert (await leave(client, member, chat_id, guest)).status_code == 403
    assert (await leave(client, owner, chat_id)).status_code == 204
    assert await roles(chat_id) == {member["id"]: "member", guest["id"]: "owner"}  # who has been in it longest
    assert (await chat(client, owner, chat_id)).status_code == 404
    assert (await leave(client, guest, chat_id, member)).status_code == 204
    file = await sent(client, guest, chat_id)
    key, = await keys()
    assert file and (await leave(client, guest, chat_id)).status_code == 204
    assert await fetchrow("SELECT 1 FROM chat_channels WHERE id = $1", chat_id) is None and not await stored(key)


async def test_an_empty_chat_stays_while_a_report_is_open(client, people):  # noqa: F811
    owner, member = people["owner"], people["member"]
    chat_id = await group_of(client, owner, member)
    message = await sent(client, owner, chat_id, body="Buy my tea")
    await report(client, member, message["id"], "message")
    for user in (member, owner):
        assert (await leave(client, user, chat_id)).status_code == 204
    item, = await queue(client, people["voche"])
    assert "Buy my tea" in item["reported_content"] and len(item["files"]) == 1


async def test_a_deleted_account_passes_the_chat_on(client, people):  # noqa: F811
    owner, member, guest = people["owner"], people["member"], people["guest"]
    chat_id = await group_of(client, owner, member, guest)
    await sql("UPDATE chat_members SET joined_at = joined_at + INTERVAL '1 hour' WHERE user_id = $1", guest["id"])
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(owner["id"])
    assert await roles(chat_id) == {member["id"]: "owner", guest["id"]: "member"}


# ----------------------------------------------------------------------
# The database change
# ----------------------------------------------------------------------
async def test_the_migration_leaves_what_admins_chose(client, people, ida):  # noqa: F811
    await make_space("phcc", owner=people["outsider"])
    group = await make_group(client, people["owner"])
    await finish(client, people["owner"], group)
    migration = (MIGRATIONS_DIR / "055_community_chats.sql").read_text(encoding="utf-8")

    async def on() -> dict:
        return {r["slug"]: r["has_chat"] for r in await fetch("SELECT slug, has_chat FROM communities")}

    await switch(client, people["owner"])
    await sql(migration)
    assert await on() == {"ida": True, "phcc": False, group: True}

    # As it was before: nobody is suddenly in a chat
    await sql("ALTER TABLE communities DROP COLUMN has_chat")
    await sql(migration)
    assert await on() == {"ida": False, "phcc": False, group: True}
