"""What the moderators of a community do: announcements, reports, warnings and mutes. And guests with a last day."""
import io
import zipfile
from datetime import date, timedelta

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.services.community_space_service import end_guest_time
from app.tests.test_community_groups import GROUP, chat_of, make_group, say
from app.tests.test_community_spaces import (  # noqa: F401  (people and ida are fixtures)
    call, code, ida, make_post_waiting, make_space, names, people, show, told,
)
from app.tests.test_moderation import (
    BASE, CLEAN_TEXT, HARMFUL_TEXT, decide, fetch, fetchrow, make_post, make_reply, make_user, notifications_for, queue,
)

pytestmark = pytest.mark.anyio

NEWS = "New announcement in Space ida"
REPORTED = "Something was reported in Space ida"


async def announce(client, community_id, user, **changes):
    return await client.post(
        f"{BASE}/community/{community_id}/posts", headers=user["headers"],
        json={"title": "Our next meeting", "content": CLEAN_TEXT, "post_type": "announcement", "tags": [], **changes},
    )


async def report(client, user, target_id, target_type="post", reason="spam", description=None):
    res = await client.post(
        f"{BASE}/moderation/reports", headers=user["headers"],
        json={"target_type": target_type, "target_id": target_id, "reason": reason, "description": description},
    )
    assert res.status_code == 201, res.text


async def reports(client, user, slug="ida") -> list:
    res = await call(client, "GET", f"/{slug}/reports", user)
    assert res.status_code == 200, res.text
    return res.json()


async def answer(client, user, item_id, slug="ida", **body):
    return await call(client, "POST", f"/{slug}/reports/{item_id}", user, json={"remove": False, **body})


async def warn(client, moderator, person, reason="Please stay polite", slug="ida"):
    return await call(client, "POST", f"/{slug}/members/{person['id']}/warning", moderator, json={"reason": reason})


async def mute(client, moderator, person, days=7, reason="Please stay polite", slug="ida"):
    return await call(client, "PUT", f"/{slug}/members/{person['id']}/mute", moderator, json={"days": days, "reason": reason})


async def end_mute(client, moderator, person, slug="ida"):
    return await call(client, "DELETE", f"/{slug}/members/{person['id']}/mute", moderator)


async def member(client, moderator, person, slug="ida") -> dict:
    data = (await call(client, "GET", f"/{slug}/members", moderator)).json()["data"]
    return next(m for m in data if m["user_id"] == person["id"])


async def sql(query, *args):
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(query, *args)


@pytest.fixture
async def post_id(client, people, ida):  # noqa: F811
    """A post of a member that everyone in the community can read."""
    waiting = await make_post_waiting(client, ida, people["member"], title="My visit to the clinic")
    await call(client, "POST", f"/ida/waiting-posts/{waiting}", people["owner"], json={"publish": True})
    await sql("DELETE FROM notifications")
    return waiting


# ----------------------------------------------------------------------
# Announcements
# ----------------------------------------------------------------------
async def test_members_hear_about_an_announcement_once(client, people, ida):  # noqa: F811
    res = await announce(client, ida, people["moderator"])
    post = res.json()["data"]["post_id"]
    for name in ("owner", "admin", "member", "guest"):
        assert await told(people[name]) == [NEWS], name
    assert await told(people["moderator"]) == [] and await told(people["outsider"]) == [] and await told(people["voche"]) == []
    note = (await notifications_for(people["member"], "community_update"))[0]
    assert (note["message"], note["link"]) == ("Our next meeting", f"/community/{ida}/posts/{post}")

    address = f"{BASE}/community/{ida}/posts/{post}"
    assert (await client.patch(address, json={"title": "Our next meeting moved"}, headers=people["moderator"]["headers"])).status_code == 200
    assert await told(people["member"]) == [NEWS]


async def test_who_does_not_hear_about_an_announcement(client, people, ida):  # noqa: F811
    await sql("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", people["member"]["id"], people["moderator"]["id"])
    await sql("""UPDATE users SET notification_preferences = '{"notificationTypes": {"community_update": false}}' WHERE id = $1""", people["guest"]["id"])
    text = f"{CLEAN_TEXT} @admin will be there."
    await sql("UPDATE users SET display_name = 'admin' WHERE id = $1", people["admin"]["id"])
    assert (await announce(client, ida, people["moderator"], content=text, mentions=[people["admin"]["id"]])).status_code == 201
    assert await told(people["owner"]) == [NEWS]
    assert await told(people["member"]) == [] and await told(people["guest"]) == []
    assert await told(people["admin"]) == []  # they just heard that they are mentioned
    assert len(await notifications_for(people["admin"], "community_mention")) == 1

    # An ordinary post tells nobody
    await make_post(client, ida, people["owner"], title="Only a discussion")
    assert await told(people["moderator"]) == []


async def test_an_announcement_the_checks_held_is_told_when_it_is_published(client, people, ida):  # noqa: F811
    held = (await announce(client, ida, people["moderator"], content=HARMFUL_TEXT)).json()["data"]
    assert held["moderation_status"] == "pending" and await told(people["member"]) == []
    waiting = (await queue(client, people["voche"]))[0]
    assert (await decide(client, people["voche"], waiting["report_id"], action="approve_content")).status_code == 200
    assert await told(people["member"]) == [NEWS]


# ----------------------------------------------------------------------
# Reports
# ----------------------------------------------------------------------
async def test_moderators_see_what_was_reported_but_not_by_whom(client, people, ida, post_id):  # noqa: F811
    await report(client, people["guest"], post_id, description="This looks like advertising")
    await report(client, people["admin"], post_id, reason="other")
    assert await told(people["owner"]) == [REPORTED] and await told(people["moderator"]) == [REPORTED]
    assert await told(people["member"]) == [] and await told(people["admin"]) == [REPORTED]  # about the first one
    assert (await notifications_for(people["owner"], "community_update"))[0]["link"] == "/community/ida?tab=manage"

    for name in ("member", "guest", "outsider"):
        assert (await call(client, "GET", "/ida/reports", people[name])).status_code in (403, 404)
        assert (await answer(client, people[name], post_id)).status_code in (403, 404)
    assert (await call(client, "GET", "/ida/reports")).status_code in (401, 403)

    res = await call(client, "GET", "/ida/reports", people["moderator"])
    item = res.json()[0]
    assert (item["post_id"], item["comment_id"], item["reports"], item["title"]) == (post_id, None, 2, "My visit to the clinic")
    assert sorted(item["reasons"]) == ["other", "spam"] and item["notes"] == ["This looks like advertising"]
    assert (item["author_name"], item["author_role"], item["warnings"], item["can_warn"], item["can_mute"]) == ("Test member", "member", 0, True, True)
    assert people["guest"]["id"] not in res.text and people["admin"]["id"] not in res.text
    assert (await show(client, people["moderator"]))["waiting_reports"] == 1
    assert (await show(client, people["member"]))["waiting_reports"] == 0


async def test_keeping_or_removing_what_was_reported(client, people, ida, post_id):  # noqa: F811
    reply = (await make_reply(client, ida, post_id, people["member"]))["comment_id"]
    await report(client, people["admin"], post_id)
    await report(client, people["admin"], reply, "comment")
    listed = {i["comment_id"] or i["post_id"]: i for i in await reports(client, people["moderator"])}
    assert set(listed) == {post_id, reply} and listed[reply]["title"] == "My visit to the clinic"

    assert (await answer(client, people["moderator"], post_id)).status_code == 204  # it stays
    assert code(await answer(client, people["moderator"], post_id)) == (409, "ALREADY_DECIDED")
    assert await notifications_for(people["member"]) == []
    assert (await answer(client, people["moderator"], reply, remove=True)).status_code == 422  # without a reason
    assert (await answer(client, people["moderator"], reply, remove=True, reason="Not about our work")).status_code == 204
    note = (await notifications_for(people["member"]))[-1]
    assert "Not about our work" in note["message"]
    post = (await client.get(f"{BASE}/community/{ida}/posts/{post_id}", headers=people["guest"]["headers"])).json()
    assert post["post"]["replies_count"] == 0 and post["replies"] == []
    assert await reports(client, people["moderator"]) == [] and await queue(client, people["voche"]) == []


async def test_what_only_the_voche_team_decides(client, people, ida, post_id):  # noqa: F811
    for reason in ("self_harm", "side_effect"):
        other = await make_post(client, ida, people["owner"], title=f"About {reason}")
        await report(client, people["guest"], other["post_id"], reason=reason)
        assert code(await answer(client, people["moderator"], other["post_id"])) == (409, "ALREADY_DECIDED")
    held = await make_post_waiting(client, ida, people["member"], content=HARMFUL_TEXT)
    assert code(await answer(client, people["moderator"], held)) == (409, "ALREADY_DECIDED")
    assert await reports(client, people["moderator"]) == [] and REPORTED not in await told(people["moderator"])

    # Nobody decides about what they wrote themselves, and the VOCHE Team can be first
    own = (await make_post(client, ida, people["moderator"], title="By a moderator"))["post_id"]
    await report(client, people["guest"], own)
    assert await reports(client, people["moderator"]) == [] and REPORTED not in await told(people["moderator"])
    assert code(await answer(client, people["moderator"], own)) == (409, "ALREADY_DECIDED")
    assert [i["post_id"] for i in await reports(client, people["owner"])] == [own]
    row = await fetchrow("SELECT report_id FROM content_reports WHERE target_id = $1", own)
    assert (await decide(client, people["voche"], str(row["report_id"]), action="approve_content")).status_code == 200
    assert await reports(client, people["owner"]) == []


async def test_reports_stay_in_their_community(client, people, ida, post_id):  # noqa: F811
    await make_space("phcc", owner=people["outsider"])
    await report(client, people["guest"], post_id)
    assert await reports(client, people["outsider"], "phcc") == []
    assert code(await answer(client, people["outsider"], post_id, "phcc")) == (409, "ALREADY_DECIDED")
    assert await told(people["outsider"]) == []


async def test_a_post_out_of_sight_after_many_reports(client, people, ida, post_id):  # noqa: F811
    for name in ("owner", "admin", "guest"):
        await report(client, people[name], post_id)
    address = f"{BASE}/community/{ida}/posts/{post_id}"
    assert (await client.get(address, headers=people["guest"]["headers"])).status_code == 404
    assert (await client.get(address, headers=people["moderator"]["headers"])).status_code == 200  # to decide about it
    assert [i["is_out_of_sight"] for i in await reports(client, people["moderator"])] == [True]
    assert (await answer(client, people["moderator"], post_id)).status_code == 204
    assert (await client.get(address, headers=people["guest"]["headers"])).status_code == 200


async def test_removing_with_a_warning_or_a_mute(client, people, ida, post_id):  # noqa: F811
    await report(client, people["guest"], post_id)
    assert (await answer(client, people["moderator"], post_id, remove=True, person="mute", reason="Advertising")).status_code == 422  # for how long?
    assert (await answer(client, people["moderator"], post_id, remove=True, person="mute", days=7, reason="Advertising")).status_code == 204
    titles = [n["title"] for n in await notifications_for(people["member"])]
    assert titles[-1] == "You are muted in Space ida" and len(titles) == 2
    assert (await member(client, people["moderator"], people["member"]))["muted_until"]

    # An admin's post: a moderator can remove it, but not warn who wrote it
    theirs = (await make_post(client, ida, people["admin"], title="By an admin"))["post_id"]
    await report(client, people["guest"], theirs)
    item = (await reports(client, people["moderator"]))[0]
    assert (item["can_warn"], item["can_mute"]) == (False, False)
    assert code(await answer(client, people["moderator"], theirs, remove=True, person="warn", reason="No")) == (422, None)
    res = await answer(client, people["moderator"], theirs, remove=True, person="warn", reason="Not here")
    assert code(res) == (403, "OWNERS_ONLY") and len(await reports(client, people["moderator"])) == 1  # nothing was decided


# ----------------------------------------------------------------------
# Warning and muting
# ----------------------------------------------------------------------
async def test_who_may_warn_and_mute_whom(client, people, ida):  # noqa: F811
    allowed = {
        "moderator": ["member"], "admin": ["member", "moderator"], "owner": ["member", "moderator", "admin"],
        "voche": ["member", "moderator", "admin", "owner"], "member": [], "guest": [], "outsider": [],
    }
    for who, whom in allowed.items():
        for other in ("member", "moderator", "admin", "owner"):
            res = await mute(client, people[who], people[other])
            assert (res.status_code == 204) == (other in whom), (who, other, res.text)
            res = await warn(client, people[who], people[other])
            assert (res.status_code == 204) == (other in whom), (who, other, res.text)
            await sql("UPDATE community_members SET muted_until = NULL")
    assert code(await mute(client, people["moderator"], people["guest"])) == (409, "GUESTS_READ")
    assert code(await warn(client, people["owner"], people["owner"])) == (400, "YOURSELF")
    assert code(await warn(client, people["owner"], people["outsider"])) == (404, "NOT_FOUND")
    assert (await mute(client, people["owner"], people["member"], days=365)).status_code == 422
    assert (await warn(client, people["owner"], people["member"], reason="  ")).status_code == 422


async def test_someone_who_is_muted_reads_but_does_not_write(client, people, ida, post_id):  # noqa: F811
    writer = people["member"]
    assert (await mute(client, people["moderator"], writer, reason="Please stay polite")).status_code == 204
    note = (await notifications_for(writer))[-1]
    assert note["title"] == "You are muted in Space ida" and "Please stay polite" in note["message"]

    space = await show(client, writer)
    assert space["muted_until"] and space["can_read"] and not space["can_write"]
    posts = f"{BASE}/community/{ida}/posts"
    assert (await client.get(f"{posts}/{post_id}", headers=writer["headers"])).status_code == 200
    for method, address, body in (
        ("POST", posts, {"title": "Another post", "content": CLEAN_TEXT, "post_type": "discussion", "tags": []}),
        ("POST", f"{posts}/{post_id}/replies", {"content": "A reply that should not appear"}),
        ("PATCH", f"{posts}/{post_id}", {"title": "Another title"}),
    ):
        res = await client.request(method, address, json=body, headers=writer["headers"])
        assert code(res) == (403, "MEMBERS_ONLY") and "muted in this community until" in res.json()["detail"]["error"]["message"]

    # Leaving and coming back doesn't end it
    await call(client, "DELETE", "/ida/join", writer)
    await sql("UPDATE communities SET joining = 'open' WHERE slug = 'ida'")
    assert (await call(client, "POST", "/ida/join", writer, json={})).json()["status"] == "active"
    assert not (await show(client, writer))["can_write"]

    assert (await end_mute(client, people["moderator"], writer)).status_code == 204
    assert code(await end_mute(client, people["moderator"], writer)) == (409, "NOT_MUTED")
    assert (await notifications_for(writer))[-1]["title"] == "You can write again in Space ida"
    assert (await show(client, writer))["can_write"]

    await mute(client, people["moderator"], writer, days=1)
    await sql("UPDATE community_members SET muted_until = NOW() - INTERVAL '1 minute' WHERE user_id = $1", writer["id"])
    space = await show(client, writer)
    assert space["can_write"] and space["muted_until"] is None


async def test_only_moderators_see_warnings_and_mutes(client, people, ida):  # noqa: F811
    await warn(client, people["moderator"], people["member"])
    await warn(client, people["admin"], people["member"])
    await mute(client, people["moderator"], people["member"])
    seen = await member(client, people["moderator"], people["member"])
    assert seen["warnings"] == 2 and seen["muted_until"]
    seen = await member(client, people["guest"], people["member"])
    assert (seen["warnings"], seen["muted_until"], seen["guest_until"]) == (0, None, None)

    # Only in this community, and on record
    other = await make_space("phcc", owner=people["owner"], member=people["member"])
    assert (await member(client, people["owner"], people["member"], "phcc"))["warnings"] == 0
    assert (await show(client, people["member"], "phcc"))["can_write"]
    assert other
    actions = await fetch("SELECT action_type, duration_hours, community_id FROM moderation_actions ORDER BY created_at")
    assert [(a["action_type"], a["duration_hours"], str(a["community_id"])) for a in actions] == [
        ("warn_user", None, ida), ("warn_user", None, ida), ("mute_user", 168, ida)]
    logged = await fetch("SELECT action FROM audit_logs WHERE action LIKE 'community.member_%' ORDER BY created_at")
    assert [r["action"] for r in logged] == ["community.member_warned", "community.member_warned", "community.member_muted"]


async def test_muted_in_the_chat_of_a_working_group(client, people, ida):  # noqa: F811
    slug = await make_group(client, people["owner"], members=[people["member"]])
    assert slug == GROUP
    chat_id = await chat_of(client, people["member"])
    assert (await say(client, people["member"], chat_id)).status_code == 201
    assert (await mute(client, people["owner"], people["member"], slug=GROUP)).status_code == 204
    refused = await say(client, people["member"], chat_id)
    assert refused.status_code == 403 and "muted in this working group until" in refused.text
    assert (await say(client, people["owner"], chat_id)).status_code == 201


# ----------------------------------------------------------------------
# Guests with a last day
# ----------------------------------------------------------------------
async def last_day(client, manager, person, day, role="guest"):
    return await call(client, "PATCH", f"/ida/members/{person['id']}", manager, json={"role": role, "guest_until": day and str(day)})


async def test_a_guest_with_a_last_day(client, people, ida, post_id):  # noqa: F811
    guest, soon = people["guest"], date.today() + timedelta(days=14)
    assert code(await last_day(client, people["moderator"], guest, soon)) == (403, "ADMINS_ONLY")
    assert code(await last_day(client, people["admin"], guest, date.today() - timedelta(days=2))) == (400, "DATE_IS_PAST")
    assert (await last_day(client, people["admin"], guest, soon)).status_code == 204
    assert (await show(client, guest))["guest_until"] == str(soon)
    assert (await member(client, people["moderator"], guest))["guest_until"] == str(soon)
    note = (await notifications_for(guest, "community_update"))[-1]
    assert note["title"] == "Your time as a guest changed" and str(soon.year) in note["message"]

    await sql("UPDATE community_members SET guest_until = CURRENT_DATE - 1 WHERE user_id = $1", guest["id"])
    address = f"{BASE}/community/{ida}/posts/{post_id}"
    assert (await client.get(address, headers=guest["headers"])).status_code == 404  # at once, before anything ran
    space = await show(client, guest)
    assert (space["my_role"], space["can_read"]) == (None, False)
    async with PostgresDB.get_pool().acquire() as conn:
        assert (await end_guest_time(conn), await end_guest_time(conn)) == (1, 0)
    assert "guest" not in await names(client, people["owner"])
    assert (await told(guest))[-1] == "Your time as a guest of Space ida is over"


async def test_only_guests_have_a_last_day(client, people, ida):  # noqa: F811
    soon = date.today() + timedelta(days=14)
    assert (await last_day(client, people["admin"], people["member"], soon)).status_code == 204  # now a guest
    assert (await last_day(client, people["admin"], people["member"], soon, role="member")).status_code == 204
    row = await fetchrow("SELECT role, guest_until FROM community_members WHERE user_id = $1", people["member"]["id"])
    assert tuple(row) == ("member", None)
    assert (await last_day(client, people["admin"], people["guest"], soon)).status_code == 204
    assert (await last_day(client, people["admin"], people["guest"], None)).status_code == 204  # no end any more
    assert (await show(client, people["guest"]))["guest_until"] is None


# ----------------------------------------------------------------------
# Correcting one's own text
# ----------------------------------------------------------------------
async def test_others_see_that_a_text_was_changed(client, people, ida, post_id):  # noqa: F811
    address = f"{BASE}/community/{ida}/posts"
    own = (await make_post(client, ida, people["voche"], title="From the VOCHE Team"))["post_id"]
    reply = (await make_reply(client, ida, own, people["owner"]))["comment_id"]

    async def edited():
        body = (await client.get(f"{address}/{own}", headers=people["guest"]["headers"])).json()
        return bool(body["post"]["edited_at"]), bool(body["replies"][0]["edited_at"])

    assert await edited() == (False, False)
    # What the team corrects for someone else is in the activity log. "Changed" is only about the person who wrote it
    res = await client.patch(f"{BASE}/community/{ida}/replies/{reply}", json={"content": "Corrected by the team"}, headers=people["voche"]["headers"])
    assert res.status_code == 200 and await edited() == (False, False)
    assert (await client.patch(f"{address}/{own}", json={"title": "From the whole team"}, headers=people["voche"]["headers"])).status_code == 200
    res = await client.patch(f"{BASE}/community/{ida}/replies/{reply}", json={"content": "Corrected by myself"}, headers=people["owner"]["headers"])
    assert res.json()["edited_at"] and await edited() == (True, True)


# ----------------------------------------------------------------------
# The database change, and the download of someone's data
# ----------------------------------------------------------------------
async def test_the_migration_can_run_again_and_tells_nobody_about_old_announcements(client, people, ida):  # noqa: F811
    await announce(client, ida, people["moderator"])
    await sql("UPDATE forum_posts SET members_told_at = NULL")
    await sql((MIGRATIONS_DIR / "054_community_moderation.sql").read_text(encoding="utf-8"))
    assert (await fetchrow("SELECT members_told_at FROM forum_posts"))["members_told_at"]


async def test_the_download_has_what_moderators_decided(client, people, ida):  # noqa: F811
    await mute(client, people["moderator"], people["member"], reason="Please stay polite")
    res = await client.get(f"{BASE}/users/me/export", headers=people["member"]["headers"])
    text = zipfile.ZipFile(io.BytesIO(res.content)).read("my-data.json").decode()
    assert "Please stay polite" in text and "Space ida" in text and people["moderator"]["id"] not in text
