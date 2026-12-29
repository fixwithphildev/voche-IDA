"""Mentioning someone with @ in a discussion: whom you can mention, who hears about it and when, and what stays after."""
import pytest

from app.db.postgres import PostgresDB
from app.models.user_model import UserModel
from app.tests.test_community_spaces import call, code, ida, make_space, people  # noqa: F401  (ida and people are fixtures)
from app.tests.test_moderation import BASE, HARMFUL_TEXT, decide, fetch, make_community, make_user, notifications_for, queue

pytestmark = pytest.mark.anyio


async def run(sql, *values):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.execute(sql, *values)


async def rename(**users) -> None:
    for name, user in users.items():
        await run("UPDATE users SET display_name = $2 WHERE id = $1", user["id"], name.replace("_", " "))


async def suggested(client, community_id, user, expect=200, **params) -> list:
    res = await client.get(f"{BASE}/community/{community_id}/people-to-mention", headers=user["headers"], params=params)
    assert res.status_code == expect, res.text
    return [p["display_name"] for p in res.json()] if expect == 200 else []


async def write(client, community_id, writer, text, *mentioned, post_id=None, expect=201) -> dict:
    """A new post, or a reply to one."""
    body = {"content": text, "mentions": [user["id"] for user in mentioned]}
    where = f"{BASE}/community/{community_id}/posts"
    res = await client.post(f"{where}/{post_id}/replies" if post_id else where, headers=writer["headers"],
                            json=body if post_id else {**body, "title": "Nets in the north"})
    assert res.status_code == expect, res.text
    return res.json() if post_id or expect != 201 else res.json()["data"]


async def mentions(user) -> list:
    return [(n["title"], n["message"], n["link"]) for n in await notifications_for(user, "community_mention")]


async def test_whom_you_can_mention(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"], Grace_Ada=people["guest"], Ben=people["moderator"], Me=people["member"],
                 Zoe=people["admin"])
    assert await suggested(client, ida, people["member"]) == ["Ada Obi", "Ben", "Grace Ada", "Zoe"]  # not myself
    assert await suggested(client, ida, people["member"], search="ada") == ["Ada Obi", "Grace Ada"]
    assert await suggested(client, ida, people["member"], search="100%_") == []
    # Who already wrote in the discussion comes first
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    assert (await suggested(client, ida, people["member"], post_id=post["post_id"]))[0] == "Ben"

    # Only for the people who can write there
    await suggested(client, ida, people["guest"], expect=403)
    await suggested(client, ida, people["outsider"], expect=404)
    await suggested(client, ida, people["outsider"], expect=404, post_id=post["post_id"])
    assert (await client.get(f"{BASE}/community/{ida}/people-to-mention")).status_code == 401

    # Not someone I blocked, or whose account is closed
    await run("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", people["member"]["id"], people["owner"]["id"])
    await run("UPDATE users SET status = 'suspended' WHERE id = $1", people["guest"]["id"])
    assert await suggested(client, ida, people["member"], search="ada") == []


async def test_in_an_open_forum_only_who_wrote_in_the_discussion(client, people):  # noqa: F811
    forum = await make_community()
    await rename(Writer=people["owner"], Replier=people["admin"], Held=people["guest"])
    post = await write(client, forum, people["owner"], "Who has nets left over in the north?")
    await run("UPDATE forum_posts SET moderation_status = 'approved' WHERE post_id = $1", post["post_id"])
    await write(client, forum, people["admin"], "We have some.", post_id=post["post_id"])
    held = await write(client, forum, people["guest"], HARMFUL_TEXT, post_id=post["post_id"])
    assert held["moderation_status"] == "pending"
    assert await suggested(client, forum, people["member"]) == []
    assert await suggested(client, forum, people["member"], post_id=post["post_id"]) == ["Replier", "Writer"]
    await write(client, forum, people["member"], "Thanks @Replier and @Moderator", people["admin"], people["moderator"], post_id=post["post_id"])
    assert len(await mentions(people["admin"])) == 1 and await mentions(people["moderator"]) == []


async def test_a_reply_tells_the_people_in_it(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"], Ben=people["moderator"], Me_Too=people["member"])
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    where = f"/community/{ida}/posts/{post['post_id']}"
    reply = await write(client, ida, people["member"], "@Ada Obi knows, @Ben. Not @Guest", people["owner"], people["moderator"],
                        people["guest"], people["outsider"], people["member"], post_id=post["post_id"])
    news = ("Me Too mentioned you", "In \"Nets in the north\", Space ida.", f"{where}#reply-{reply['comment_id']}")
    assert await mentions(people["owner"]) == [news] and await mentions(people["moderator"]) == [news]
    # Ben wrote the post: one notification is enough
    assert await notifications_for(people["moderator"], "community_reply") == []
    # The name must be in the text, and nobody outside the community hears anything
    for name in ("guest", "outsider", "member"):
        assert await mentions(people[name]) == []

    # The page shows whose names they are. An address of someone isn't in it
    page = (await client.get(f"{BASE}{where}", headers=people["guest"]["headers"])).json()
    assert sorted(page["replies"][0]["mentions"]) == ["Ada Obi", "Ben"] and page["post"]["mentions"] == []

    # A change tells only who is new in it
    change = {"content": "@Ada Obi and @Guest know", "mentions": [people["guest"]["id"], people["owner"]["id"]]}
    await rename(Guest=people["guest"])
    res = await client.patch(f"{BASE}/community/{ida}/replies/{reply['comment_id']}", headers=people["member"]["headers"], json=change)
    assert res.status_code == 200, res.text
    assert len(await mentions(people["owner"])) == 1 and len(await mentions(people["guest"])) == 1
    replies = (await client.get(f"{BASE}{where}/replies", headers=people["guest"]["headers"])).json()
    assert sorted(replies[0]["mentions"]) == ["Ada Obi", "Guest"]


async def test_a_post_tells_them_once_it_is_published(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"], Me=people["member"])
    post = await write(client, ida, people["member"], "Can you help, @Ada Obi?", people["owner"])
    assert post["moderation_status"] == "pending" and await mentions(people["owner"]) == []
    res = await call(client, "POST", f"/ida/waiting-posts/{post['post_id']}", people["moderator"], json={"publish": True})
    assert res.status_code == 204
    assert [title for title, _, _ in await mentions(people["owner"])] == ["Me mentioned you"]

    refused = await write(client, ida, people["member"], "Buy this now, @Ada Obi!", people["owner"])
    await call(client, "POST", f"/ida/waiting-posts/{refused['post_id']}", people["moderator"], json={"publish": False, "reason": "An advert"})
    assert len(await mentions(people["owner"])) == 1

    # A change is approved again. It doesn't tell anyone twice
    one_post = f"{BASE}/community/{ida}/posts/{post['post_id']}"
    res = await client.patch(one_post, headers=people["member"]["headers"], json={"content": "Can you help today, @Ada Obi?"})
    assert res.status_code == 200 and res.json()["data"]["moderation_status"] == "pending"
    await call(client, "POST", f"/ida/waiting-posts/{post['post_id']}", people["moderator"], json={"publish": True})
    assert len(await mentions(people["owner"])) == 1


async def test_a_held_reply_tells_them_once_it_is_approved(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"])
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    held = await write(client, ida, people["member"], f"@Ada Obi {HARMFUL_TEXT}", people["owner"], post_id=post["post_id"])
    assert held["moderation_status"] == "pending" and await mentions(people["owner"]) == []
    [report] = [item for item in await queue(client, people["voche"]) if item["target_id"] == held["comment_id"]]
    res = await decide(client, people["voche"], report["report_id"], action="approve_content")
    assert res.status_code == 200, res.text
    assert len(await mentions(people["owner"])) == 1


async def test_who_blocked_the_writer_hears_nothing(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"])
    await run("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", people["owner"]["id"], people["member"]["id"])
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    # The writer can't tell: they are still in the list, and in the text
    assert await suggested(client, ida, people["member"], search="ada") == ["Ada Obi"]
    await write(client, ida, people["member"], "Can you help, @Ada Obi?", people["owner"], post_id=post["post_id"])
    page = (await client.get(f"{BASE}/community/{ida}/posts/{post['post_id']}", headers=people["member"]["headers"])).json()
    assert page["replies"][0]["mentions"] == ["Ada Obi"]
    assert await mentions(people["owner"]) == []


async def test_a_company_does_not_reach_patients_with_it(client, people, ida):  # noqa: F811
    company = await make_user(client, "company@example.com", "industry")
    doctor = await make_user(client, "doctor@example.com", "healthcare_professional")
    for user in (company, doctor):
        await run("INSERT INTO community_members (community_id, user_id) VALUES ($1, $2)", ida, user["id"])
    await rename(Company=company, Doctor=doctor, Patient=people["member"])
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    await write(client, ida, company, "@Patient and @Doctor", people["member"], doctor, post_id=post["post_id"])
    await write(client, ida, people["member"], "@Company", company, post_id=post["post_id"])
    assert await mentions(people["member"]) == [] and await mentions(company) == []
    assert len(await mentions(doctor)) == 1


async def test_people_can_switch_it_off(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"])
    res = await client.patch(f"{BASE}/users/me/preferences/notifications", headers=people["owner"]["headers"],
                           json={"notificationTypes": {"community_mention": False}})
    assert res.status_code == 200, res.text
    post = await write(client, ida, people["owner"], "Who has nets left over in the north?")
    await write(client, ida, people["member"], "Can you help, @Ada Obi?", people["owner"], post_id=post["post_id"])
    assert await mentions(people["owner"]) == []
    # It is still an answer to their post
    assert len(await notifications_for(people["owner"], "community_reply")) == 1


async def test_at_most_ten(client, people, ida):  # noqa: F811
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    await write(client, ida, people["member"], "Everyone!", *[people["owner"]] * 11, post_id=post["post_id"], expect=422)
    many = [await make_user(client, f"person{i}@example.com") for i in range(12)]
    for i, user in enumerate(many):
        await run("INSERT INTO community_members (community_id, user_id) VALUES ($1, $2)", ida, user["id"])
        await run("UPDATE users SET display_name = $2 WHERE id = $1", user["id"], f"Person {i:02}")
    text = " ".join(f"@Person {i:02}" for i in range(12))
    reply = await write(client, ida, people["member"], text, *many[:8], post_id=post["post_id"])
    # Not more by changing the text again and again
    await client.patch(f"{BASE}/community/{ida}/replies/{reply['comment_id']}", headers=people["member"]["headers"],
                       json={"content": text, "mentions": [user["id"] for user in many[4:]]})
    assert sum([len(await mentions(user)) for user in many]) == 10


async def test_a_deleted_account_leaves_no_name_behind(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["owner"])
    post = await write(client, ida, people["moderator"], "Ask @Ada Obi about it, she knows", people["owner"])
    await write(client, ida, people["member"], "Thanks @Ada Obi!", people["owner"], post_id=post["post_id"])
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(people["owner"]["id"])
    page = (await client.get(f"{BASE}/community/{ida}/posts/{post['post_id']}", headers=people["member"]["headers"])).json()
    assert page["post"]["content"] == "Ask @Deleted User about it, she knows" and page["replies"][0]["content"] == "Thanks @Deleted User!"
    assert "Ada" not in str(page) and await fetch("SELECT 1 FROM content_mentions") == []


async def test_names_that_begin_the_same(client, people, ida):  # noqa: F811
    await rename(Ada=people["owner"], Ada_Obi=people["admin"], Adam=people["guest"])
    everyone = [people[name] for name in ("owner", "admin", "guest")]
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    await write(client, ida, people["member"], "@Ada Obi and @Adams, not (@Adam)!", *everyone, post_id=post["post_id"])
    assert [len(await mentions(user)) for user in everyone] == [0, 1, 1]
    await write(client, ida, people["member"], "@Ada, and @Ada Obi", *everyone, post_id=post["post_id"])
    assert [len(await mentions(user)) for user in everyone] == [1, 2, 1]
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(people["owner"]["id"])
    replies = await fetch("SELECT content FROM comments ORDER BY created_at")
    assert [r["content"] for r in replies] == ["@Ada Obi and @Adams, not (@Adam)!", "@Deleted User, and @Ada Obi"]


async def test_who_left_the_community_is_not_told(client, people, ida):  # noqa: F811
    await rename(Ada_Obi=people["admin"])
    post = await write(client, ida, people["member"], "Can you help, @Ada Obi?", people["admin"])
    await run("DELETE FROM community_members WHERE community_id = $1 AND user_id = $2", ida, people["admin"]["id"])
    await call(client, "POST", f"/ida/waiting-posts/{post['post_id']}", people["moderator"], json={"publish": True})
    assert await mentions(people["admin"]) == []
