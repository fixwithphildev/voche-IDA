"""In a discussion: following it, reactions, and files. Who can do it, who hears about it, and when files are deleted."""
import json

import pytest

from app.core import cron_manager
from app.db.postgres import PostgresDB
from app.services import post_file_service, storage_service
from app.tests.test_chat_files import SCAN, office
from app.tests.test_community_spaces import call, code, ida, make_space, people, told  # noqa: F401  (ida and people are fixtures)
from app.tests.test_data_export import download
from app.tests.test_moderation import BASE, HARMFUL_TEXT, decide, fetch, fetchrow, make_community, notifications_for, queue

pytestmark = pytest.mark.anyio

NOTES = ("notes.docx", office(), "application/octet-stream")


async def run(sql, *values):
    return await fetch(sql, *values)


async def send(client, method, path, user=None, expect=200, **kwargs):
    res = await client.request(method, f"{BASE}/community/{path}", headers=user["headers"] if user else {}, **kwargs)
    assert res.status_code == expect, res.text
    return res.json() if res.content else None


async def write(client, community_id, writer, text="Who has nets left over?", post_id=None, files=(), expect=201, **more) -> dict:
    """A new post, or a reply to one."""
    path = f"{community_id}/posts" + (f"/{post_id}/replies" if post_id else "")
    body = {"content": text, **more} if post_id else {"title": "Nets in the north", "content": text, **more}
    if files:
        written = await send(client, "POST", f"{path}/with-files", writer, expect, data={"reply" if post_id else "post": json.dumps(body)},
                             files=[("files", file) for file in files])
    else:
        written = await send(client, "POST", path, writer, expect, json=body)
    return written if post_id or expect != 201 else written["data"]


async def page(client, community_id, post_id, user=None, expect=200) -> dict:
    return await send(client, "GET", f"{community_id}/posts/{post_id}", user, expect)


async def follow(client, community_id, post_id, user, following=True, expect=204) -> None:
    await send(client, "PUT", f"{community_id}/posts/{post_id}/follow", user, expect, json={"following": following})


async def heard(user) -> list:
    return [n["message"] for n in await notifications_for(user, "community_reply")]


async def rename(**users) -> None:
    for name, user in users.items():
        await run("UPDATE users SET display_name = $2 WHERE id = $1", user["id"], name.replace("_", " "))


async def publish(client, moderator, item_id, publish=True):
    res = await call(client, "POST", f"/ida/waiting-posts/{item_id}", moderator, json={"publish": publish, "reason": "Not this file"})
    assert res.status_code == 204, res.text


async def open_file(client, community_id, post_id, file, user=None, expect=200):
    return await send(client, "GET", f"{community_id}/posts/{post_id}/files/{file['id']}", user, expect)


async def keys() -> list:
    return [row["file_key"] for row in await fetch("SELECT file_key FROM content_files ORDER BY created_at, id")]


async def stored(key) -> bool:
    return await storage_service.get_private_storage().read(key) is not None


@pytest.fixture
async def post(client, people, ida):  # noqa: F811
    """A post of the moderator, so it is there at once."""
    await rename(Mo=people["moderator"], Mia=people["member"], Ada=people["admin"], Olu=people["owner"])
    return (await write(client, ida, people["moderator"]))["post_id"]


# ----------------------------------------------------------------------
# Following
# ----------------------------------------------------------------------
async def test_who_writes_in_it_hears_about_replies(client, people, ida, post):  # noqa: F811
    first = await write(client, ida, people["member"], "We have some.", post)
    assert await heard(people["moderator"]) == ["Mia replied to your post \"Nets in the north\"."]
    assert await heard(people["member"]) == []  # not about their own
    [note] = await notifications_for(people["moderator"], "community_reply")
    assert note["link"] == f"/community/{ida}/posts/{post}#reply-{first['comment_id']}"

    await write(client, ida, people["admin"], "So do we.", post)
    assert await heard(people["member"]) == ["Ada replied in \"Nets in the north\"."]
    # One unread notification for a discussion: it opens the first new reply
    assert await heard(people["moderator"]) == ["2 new replies to your post \"Nets in the north\"."]
    assert (await notifications_for(people["moderator"], "community_reply"))[0]["link"].endswith(first["comment_id"])
    await write(client, ida, people["admin"], "And the south?", post)
    assert await heard(people["moderator"]) == ["3 new replies to your post \"Nets in the north\"."]

    # Once it is read, the next reply is a new one. Also when it was deleted
    await run("UPDATE notifications SET read = TRUE WHERE user_id = $1", people["moderator"]["id"])
    await run("DELETE FROM notifications WHERE user_id = $1", people["member"]["id"])
    await write(client, ida, people["admin"], "Anyone?", post)
    assert (await heard(people["moderator"]))[-1] == "Ada replied to your post \"Nets in the north\"."
    assert len(await heard(people["moderator"])) == 2
    assert await heard(people["member"]) == ["Ada replied in \"Nets in the north\"."]


async def test_following_and_stopping(client, people, ida, post):  # noqa: F811
    guest, moderator = people["guest"], people["moderator"]
    assert (await page(client, ida, post, guest))["following"] is False
    assert (await page(client, ida, post, moderator))["following"] is True  # who wrote it
    await follow(client, ida, post, guest)
    await follow(client, ida, post, guest)
    await follow(client, ida, post, moderator, False)
    assert (await page(client, ida, post, guest))["following"] is True
    await write(client, ida, people["member"], "We have some.", post)
    assert len(await heard(guest)) == 1 and await heard(moderator) == []

    # Someone who stopped doesn't follow it again by writing in it
    await write(client, ida, moderator, "Thank you.", post)
    assert (await page(client, ida, post, moderator))["following"] is False
    await write(client, ida, people["member"], "You're welcome.", post)
    assert await heard(moderator) == []
    await follow(client, ida, post, moderator)
    await write(client, ida, people["member"], "Are they there?", post)
    assert len(await heard(moderator)) == 1

    # A list of what you follow
    other = await write(client, ida, people["admin"], "Another discussion altogether")
    async def followed(user):
        return {p["post_id"] for p in (await send(client, "GET", "feed", user, params={"following": True}))["data"]}
    assert await followed(guest) == {post} and await followed(people["admin"]) == {other["post_id"]}
    assert await followed(None) == set()


async def test_who_can_follow(client, people, ida, post):  # noqa: F811
    await follow(client, ida, post, people["outsider"], expect=404)
    await follow(client, ida, post, None, expect=401)
    forum = await make_community()
    in_forum = (await write(client, forum, people["owner"]))["post_id"]
    assert (await page(client, forum, in_forum))["following"] is None
    await follow(client, forum, in_forum, people["outsider"])
    # Shared with everyone: they can read the post, but the replies aren't there
    await run("INSERT INTO community_shares (post_id, shared_from, status) VALUES ($1, $2, 'accepted')", post, ida)
    assert (await page(client, ida, post, people["outsider"]))["following"] is None
    await follow(client, ida, post, people["outsider"], expect=403)


async def test_who_hears_nothing(client, people, ida, post):  # noqa: F811
    for user in ("guest", "admin", "owner"):
        await follow(client, ida, post, people[user])
    await run("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", people["guest"]["id"], people["member"]["id"])
    await run("DELETE FROM community_members WHERE user_id = $1", people["admin"]["id"])
    res = await client.patch(f"{BASE}/users/me/preferences/notifications", headers=people["owner"]["headers"],
                             json={"notificationTypes": {"community_reply": False}})
    assert res.status_code == 200, res.text
    # Mentioned in it: they hear that, and not twice
    await write(client, ida, people["member"], "We have some, @Mo", post, mentions=[people["moderator"]["id"]])
    for user in ("guest", "admin", "owner", "moderator"):
        assert await heard(people[user]) == [], user
    assert len(await notifications_for(people["moderator"], "community_mention")) == 1


async def test_a_held_reply_is_told_once_it_is_approved(client, people, ida, post):  # noqa: F811
    held = await write(client, ida, people["member"], HARMFUL_TEXT, post)
    assert held["moderation_status"] == "pending" and await heard(people["moderator"]) == []
    [report] = [item for item in await queue(client, people["voche"]) if item["target_id"] == held["comment_id"]]
    assert (await decide(client, people["voche"], report["report_id"], action="approve_content")).status_code == 200
    assert await heard(people["moderator"]) == ["Mia replied to your post \"Nets in the north\"."]
    # Taken back and published again: they know it already
    await run("UPDATE comments SET moderation_status = 'pending' WHERE comment_id = $1", held["comment_id"])
    await run("UPDATE content_reports SET status = 'pending' WHERE report_id = $1", report["report_id"])
    assert (await decide(client, people["voche"], report["report_id"], action="approve_content")).status_code == 200
    assert len(await heard(people["moderator"])) == 1


# ----------------------------------------------------------------------
# Reactions
# ----------------------------------------------------------------------
async def test_reactions(client, people, ida, post):  # noqa: F811
    async def react(user, reaction=None, expect=200, item=f"posts/{post}"):
        body = {"json": {"reaction": reaction}} if reaction else {}
        return (await send(client, "POST", f"{ida}/{item}/like", user, expect, **body)).get("data")

    assert await react(people["member"]) == {"post_id": post, "likes_count": 1, "reactions": {"like": 1}, "my_reaction": "like"}
    result = await react(people["guest"], "thanks")
    assert (result["likes_count"], result["reactions"], result["my_reaction"]) == (2, {"like": 1, "thanks": 1}, "thanks")
    # Another one takes its place, and the same one again changes nothing
    result = await react(people["member"], "helpful")
    assert (result["likes_count"], result["reactions"]) == (2, {"helpful": 1, "thanks": 1})
    assert (await react(people["member"], "helpful"))["likes_count"] == 2
    await react(people["member"], "angry", expect=422)
    await react(people["outsider"], "like", expect=404)
    await react(None, "like", expect=401)
    assert [n["message"] for n in await notifications_for(people["moderator"], "community_like")] == [
        "Mia liked your post.", f"{(await fetchrow('SELECT display_name FROM users WHERE id = $1', people['guest']['id']))['display_name']} thanked you for your post.",
    ]

    shown = (await page(client, ida, post, people["member"]))["post"]
    assert (shown["likes_count"], shown["reactions"], shown["my_reaction"]) == (2, {"helpful": 1, "thanks": 1}, "helpful")
    [listed] = (await send(client, "GET", f"{ida}/posts", people["guest"]))["data"]
    assert (listed["likes_count"], listed["reactions"], listed["my_reaction"]) == (2, {"helpful": 1, "thanks": 1}, "thanks")

    back = (await send(client, "POST", f"{ida}/posts/{post}/unlike", people["member"]))["data"]
    assert (back["likes_count"], back["reactions"], back["my_reaction"]) == (1, {"thanks": 1}, None)
    await send(client, "POST", f"{ida}/posts/{post}/unlike", people["member"], 404)

    reply = await write(client, ida, people["member"], "We have some.", post)
    await react(people["moderator"], "support", item=f"replies/{reply['comment_id']}")
    [shown] = (await page(client, ida, post, people["moderator"]))["replies"]
    assert (shown["likes_count"], shown["reactions"], shown["my_reaction"]) == (1, {"support": 1}, "support")
    [note] = await notifications_for(people["member"], "community_like")
    assert note["message"] == "Mo supports you after reading your reply." and note["link"].endswith(f"#reply-{reply['comment_id']}")


async def test_nothing_to_react_to_before_it_is_published(client, people, ida):  # noqa: F811
    waiting = await write(client, ida, people["member"])
    await send(client, "POST", f"{ida}/posts/{waiting['post_id']}/like", people["moderator"], 404)


# ----------------------------------------------------------------------
# Files
# ----------------------------------------------------------------------
async def test_a_post_with_files(client, people, ida):  # noqa: F811
    written = await write(client, ida, people["member"], files=(SCAN, NOTES))
    post_id, (scan, notes) = written["post_id"], written["files"]
    assert written["moderation_status"] == "pending" and (scan["file_name"], notes["file_name"]) == ("scan.pdf", "notes.docx")
    assert "file_key" not in scan
    [waiting] = (await call(client, "GET", "/ida/waiting-posts", people["moderator"])).json()
    assert waiting["comment_id"] is None and [f["file_name"] for f in waiting["files"]] == ["scan.pdf", "notes.docx"]
    for user in ("member", "moderator", "voche"):
        await open_file(client, ida, post_id, scan, people[user])
    for user in (people["guest"], people["outsider"], None):
        await open_file(client, ida, post_id, scan, user, 404)

    await publish(client, people["moderator"], post_id)
    link = await open_file(client, ida, post_id, notes, people["guest"])
    assert link["file_name"] == "notes.docx" and "word" in link["content_type"]
    assert (await client.get(link["url"])).content == NOTES[1]
    await open_file(client, ida, post_id, scan, people["outsider"], 404)
    assert [f["file_name"] for f in (await page(client, ida, post_id, people["guest"]))["post"]["files"]] == ["scan.pdf", "notes.docx"]
    assert [p["files_count"] for p in (await send(client, "GET", f"{ida}/posts", people["guest"]))["data"]] == [2]
    # The address of another post doesn't open it
    other = (await write(client, ida, people["moderator"]))["post_id"]
    await open_file(client, ida, other, scan, people["guest"], 404)


async def test_everyone_opens_files_in_a_public_community(client, people):  # noqa: F811
    space = await make_space("open", visibility="public", moderator=people["moderator"])
    written = await write(client, space, people["moderator"], files=(SCAN,))
    assert written["moderation_status"] == "approved"
    await open_file(client, space, written["post_id"], written["files"][0])


async def test_a_reply_with_files_is_approved_first(client, people, ida, post):  # noqa: F811
    reply = await write(client, ida, people["member"], "The list is here.", post, files=(SCAN,))
    assert reply["moderation_status"] == "pending" and await heard(people["moderator"]) == []
    assert (await told(people["moderator"]))[-1] == "New reply in Space ida"
    assert (await fetchrow("SELECT replies_count FROM forum_posts WHERE post_id = $1", post))["replies_count"] == 0
    [waiting] = (await call(client, "GET", "/ida/waiting-posts", people["moderator"])).json()
    assert (waiting["comment_id"], waiting["post_id"], waiting["content"], len(waiting["files"])) == (reply["comment_id"], post, "The list is here.", 1)
    await open_file(client, ida, post, reply["files"][0], people["moderator"])
    await open_file(client, ida, post, reply["files"][0], people["guest"], 404)
    assert (await page(client, ida, post, people["guest"]))["replies"] == []

    res = await call(client, "POST", f"/ida/waiting-posts/{reply['comment_id']}", people["member"], json={"publish": True})
    assert code(res) == (403, "MODERATORS_ONLY")
    await publish(client, people["moderator"], reply["comment_id"])
    await open_file(client, ida, post, reply["files"][0], people["guest"])
    [shown] = (await page(client, ida, post, people["guest"]))["replies"]
    assert [f["file_name"] for f in shown["files"]] == ["scan.pdf"]
    assert (await fetchrow("SELECT replies_count FROM forum_posts WHERE post_id = $1", post))["replies_count"] == 1
    assert await heard(people["moderator"]) == ["Mia replied to your post \"Nets in the north\"."]
    # Shared with everyone: the post, not the replies and their files
    await run("INSERT INTO community_shares (post_id, shared_from, status) VALUES ($1, $2, 'accepted')", post, ida)
    await open_file(client, ida, post, reply["files"][0], people["outsider"], 404)

    # A moderator's own is there at once, and so is one without files
    assert (await write(client, ida, people["moderator"], "Thank you.", post, files=(SCAN,)))["moderation_status"] == "approved"
    assert (await write(client, ida, people["member"], "Good luck.", post))["moderation_status"] == "approved"


async def test_in_the_open_forum_the_voche_team_approves_it(client, people):  # noqa: F811
    forum = await make_community()
    in_forum = (await write(client, forum, people["owner"]))["post_id"]
    await run("UPDATE communities SET moderation_level = 'pre_moderated' WHERE community_id = $1", forum)
    reply = await write(client, forum, people["member"], "The list is here.", in_forum, files=(SCAN,))
    note = (await notifications_for(people["voche"]))[-1]
    assert note["title"] == "New reply to review" and note["message"] == "A reply with files in \"Nets in the north\" is waiting for approval."
    [item] = [i for i in await queue(client, people["voche"], source="approval") if i["target_id"] == reply["comment_id"]]
    assert item["target_type"] == "comment" and [f["file_name"] for f in item["files"]] == ["scan.pdf"]
    opened = f"{BASE}/moderation/reports/{item['report_id']}/files/{reply['files'][0]['id']}"
    assert (await client.get(opened, headers=people["voche"]["headers"])).status_code == 200
    assert (await client.get(opened, headers=people["member"]["headers"])).status_code == 403
    assert (await decide(client, people["voche"], item["report_id"], action="approve_content")).status_code == 200
    await open_file(client, forum, in_forum, reply["files"][0])  # a visitor
    assert (await client.get(opened, headers=people["voche"]["headers"])).status_code == 404  # decided


async def test_refused_and_deleted_files_are_gone(client, people, ida, post):  # noqa: F811
    refused = await write(client, ida, people["member"], "The list is here.", post, files=(SCAN,))
    await publish(client, people["moderator"], refused["comment_id"], publish=False)
    assert await keys() == []
    # Taken back before it was approved: nobody has to read it any more
    taken_back = await write(client, ida, people["member"], "The list is here.", post, files=(SCAN,))
    await send(client, "DELETE", f"{ida}/replies/{taken_back['comment_id']}", people["member"])
    assert await keys() == [] and (await call(client, "GET", "/ida/waiting-posts", people["moderator"])).json() == []
    assert await queue(client, people["voche"]) == []

    mine = await write(client, ida, people["moderator"], "With a file", files=(SCAN,))
    await write(client, ida, people["admin"], "Mine too", mine["post_id"], files=(SCAN,))
    await write(client, ida, people["member"], "This waits", mine["post_id"], files=(SCAN,))
    before = await keys()
    assert len(before) == 3 and await stored(before[0])
    await send(client, "DELETE", f"{ida}/posts/{mine['post_id']}", people["moderator"])
    assert await keys() == [] and not any([await stored(key) for key in before])
    assert await queue(client, people["voche"]) == []
    await open_file(client, ida, mine["post_id"], mine["files"][0], people["moderator"], 404)


async def test_a_reported_file_stays_until_it_is_decided(client, people, ida):  # noqa: F811
    mine = await write(client, ida, people["moderator"], "With a file", files=(SCAN,))
    res = await client.post(f"{BASE}/moderation/reports", headers=people["member"]["headers"],
                            json={"target_type": "post", "target_id": mine["post_id"], "reason": "inappropriate_content"})
    assert res.status_code == 201, res.text
    await send(client, "DELETE", f"{ida}/posts/{mine['post_id']}", people["moderator"])
    [key] = await keys()
    await open_file(client, ida, mine["post_id"], mine["files"][0], people["voche"], 404)
    [item] = await queue(client, people["voche"])
    link = await client.get(f"{BASE}/moderation/reports/{item['report_id']}/files/{mine['files'][0]['id']}", headers=people["voche"]["headers"])
    assert link.status_code == 200, link.text
    # Only the files of what was reported
    other = await write(client, ida, people["moderator"], "With another file", files=(SCAN,))
    res = await client.get(f"{BASE}/moderation/reports/{item['report_id']}/files/{other['files'][0]['id']}", headers=people["voche"]["headers"])
    assert res.status_code == 404
    assert (await decide(client, people["voche"], item["report_id"], action="approve_content")).status_code == 200
    assert not await stored(key) and len(await keys()) == 1


async def test_a_deleted_account(client, people, ida, post):  # noqa: F811
    await write(client, ida, people["moderator"], "With a file", files=(SCAN,))
    await write(client, ida, people["admin"], "Mine too", post, files=(SCAN,))
    theirs, others = await keys()
    await run("UPDATE users SET deletion_scheduled_at = NOW() - INTERVAL '1 day' WHERE id = $1", people["moderator"]["id"])
    await cron_manager.purge_deleted_accounts()
    assert not await stored(theirs) and await keys() == [others]
    # They wrote it, but nobody is there any more to hear about it
    await write(client, ida, people["member"], "Are they there?", post)
    assert await heard(people["moderator"]) == [] and len(await heard(people["admin"])) == 1


async def test_what_can_be_added(client, people, ida, post, monkeypatch):  # noqa: F811
    member = people["member"]
    for bad in (("page.html", b"<html></html>", "application/pdf"), ("macro.docx", office("word/document.xml", "word/vbaProject.bin"), "x/y")):
        await write(client, ida, member, files=(bad,), expect=400)
    await write(client, ida, member, files=(SCAN,) * 4, expect=400)
    await write(client, ida, member, files=(("big.pdf", b"%PDF-1.4" + b"0" * 5 * 1024 * 1024, "application/pdf"),), expect=400)
    await write(client, ida, member, "short", files=(SCAN,), expect=422)  # the text has the same rules as without files
    await write(client, ida, people["guest"], files=(SCAN,), expect=403)
    await write(client, ida, people["outsider"], "Hello", post, files=(SCAN,), expect=404)
    assert await keys() == []
    monkeypatch.setattr(post_file_service, "MAX_FILES_PER_DAY", 3)
    await write(client, ida, member, files=(SCAN, SCAN))
    await write(client, ida, member, "One more", post, files=(SCAN,))
    await write(client, ida, member, "And one", post, files=(SCAN,), expect=429)
    await write(client, ida, people["admin"], "Mine", post, files=(SCAN,))


async def test_nothing_is_kept_when_the_post_fails(client, people, ida, monkeypatch):  # noqa: F811
    saved, storage = [], storage_service.get_private_storage()
    keep = storage.save

    async def save(key, *args):
        saved.append(key)
        return await keep(key, *args)

    async def fail(*args, **kwargs):
        raise OSError("The database is gone")

    monkeypatch.setattr(type(storage), "save", lambda self, *args: save(*args))
    monkeypatch.setattr("app.models.community_model.CommunityModel.create_post", fail)
    with pytest.raises(OSError):
        await write(client, ida, people["member"], files=(SCAN,))
    assert len(saved) == 1 and not await stored(saved[0])


async def test_the_data_download_has_them(client, people, ida, post):  # noqa: F811
    await write(client, ida, people["admin"], "The list is here.", post, files=(SCAN,))
    await send(client, "POST", f"{ida}/posts/{post}/like", people["admin"], json={"reaction": "helpful"})
    data = (await download(client, people["admin"]))[0]["data"]
    assert data["Replies"][0]["files"] == ["scan.pdf"]
    assert data["Your reactions to posts and replies"] == [{"what": "Post", "post": "Nets in the north", "reaction": "helpful"}]
    assert [(f["post"], f["following"]) for f in data["Discussions you follow or stopped following"]] == [("Nets in the north", True)]


async def test_the_migration_can_run_again(client, people, ida, post):  # noqa: F811
    held = await write(client, ida, people["member"], HARMFUL_TEXT, post)
    await write(client, ida, people["admin"], "The list is here.", post, files=(SCAN,))
    await send(client, "POST", f"{ida}/posts/{post}/like", people["admin"], json={"reaction": "helpful"})
    with open("app/db/migrations/050_discussion_follow_reactions_files.sql", encoding="utf-8") as f:
        async with PostgresDB.get_pool().acquire() as conn:
            await conn.execute(f.read())
    assert (await fetchrow("SELECT reaction FROM post_likes"))["reaction"] == "helpful" and len(await keys()) == 1
    assert (await fetchrow("SELECT followers_told_at FROM comments WHERE comment_id = $1", held["comment_id"]))["followers_told_at"] is None
