"""News for the staff (migration 026): who posts for whom, who reads it, what is new, and the welcome posts."""
import pytest

from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import logged
from app.tests.test_verifications import person, sql


async def news(client, who):
    return await call(client, who, "GET", "/news")


async def titles(client, who):
    return [post["title"] for post in (await news(client, who))["posts"]]


async def post(client, who, title="The office is closed", expect=201, **more):
    return await call(client, who, "POST", "/news", {"title": title, "text": "From Monday", **more}, expect)


async def unread(client, who):
    return (await call(client, who, "GET", "/me"))["news_unread"]


async def places(client, who):
    return [(a["body_name"], a["department_name"]) for a in (await news(client, who))["audiences"]]


@pytest.fixture
async def others(client, team, bodies, policy):  # noqa: F811
    """A viewer of the other body, one who leads GHFC's empty Finance department, and a lead without a department."""
    found = {}
    for name, role, org in (("stranger", "viewer", "phcc"), ("teamlead", "viewer", "ghfc"), ("project", "lead", "ghfc")):
        found[name] = await staff_login(name)
        found[name]["row"] = await on_the_list(found[name], role, bodies[org])
    finance = await call(client, team["hr"], "POST", "/departments", {
        "org_id": bodies["ghfc"], "name": "Finance", "lead_id": found["teamlead"]["row"]}, 201)
    return {**found, "finance": finance["id"]}


# ── Who posts, and who reads ─────────────────────────────────────────────────

async def test_who_can_post_for_whom(client, team, bodies, policy, boss, others):  # noqa: F811
    everyone, ghfc, phcc = (None, None), ("GHFC", None), ("PHCC", None)
    departments = [("GHFC", "Finance"), ("GHFC", "Policy")]
    for who in (team["hr"], team["it"], boss):
        assert await places(client, who) == [everyone, ghfc, *departments, phcc]
    for who in (team["head"], team["writer"]):  # an admin and an editor
        assert await places(client, who) == [ghfc, *departments]
    assert await places(client, others["teamlead"]) == [ghfc, ("GHFC", "Finance")]
    assert await places(client, others["project"]) == [ghfc]
    assert await places(client, team["reader"]) == await places(client, others["stranger"]) == []

    here = {"org_id": bodies["ghfc"]}
    await post(client, team["reader"], expect=403, **here)
    await post(client, others["teamlead"], expect=403)  # not for everyone
    await post(client, others["teamlead"], expect=403, department_id=policy["id"], **here)
    await post(client, others["teamlead"], department_id=others["finance"], **here)
    await post(client, team["hr"], expect=403, org_id=bodies["phcc"], department_id=policy["id"])  # not a department of PHCC
    await post(client, team["hr"], expect=403, org_id=bodies["clinic"])  # not one of the main bodies
    await post(client, team["hr"], expect=403, department_id=policy["id"])
    assert (await client.get("/api/v1/staff/news")).status_code == 401
    await call(client, team["guest"], "GET", "/news", expect=401)


async def test_who_reads_it(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc = bodies["ghfc"]
    await post(client, team["hr"], "All")
    await post(client, boss, "GHFC", org_id=ghfc)
    await post(client, team["it"], "PHCC", org_id=bodies["phcc"])
    await post(client, team["head"], "Policy", org_id=ghfc, department_id=policy["id"])
    await post(client, others["teamlead"], "Finance", org_id=ghfc, department_id=others["finance"])

    for who in (team["hr"], team["it"], boss):
        assert await titles(client, who) == ["Finance", "Policy", "PHCC", "GHFC", "All"]
    assert await titles(client, team["head"]) == ["Finance", "Policy", "GHFC", "All"]  # can post there too
    assert await titles(client, others["teamlead"]) == ["Finance", "GHFC", "All"]
    assert await titles(client, team["reader"]) == ["GHFC", "All"]
    assert await titles(client, others["stranger"]) == ["PHCC", "All"]
    # Someone who works in the department
    await change(client, team["hr"], team["rows"]["reader"], department_id=policy["id"])
    assert await titles(client, team["reader"]) == ["Policy", "GHFC", "All"]


async def test_who_wrote_it(client, team, bodies, boss):  # noqa: F811
    await change(client, team["hr"], team["rows"]["hr"], job_title="Head of HR")
    await sql("UPDATE staff_access SET full_name = 'Hana Weiss' WHERE id = $1", team["rows"]["hr"])
    added = await post(client, team["hr"], "  Hello  ", link="https://example.com/more", org_id=bodies["ghfc"], pinned=True)
    assert (added["title"], added["author_name"], added["author_title"], added["body_name"], added["link"]) == (
        "Hello", "Hana Weiss", "Head of HR", "GHFC", "https://example.com/more")
    assert added["pinned"] and added["can_edit"] and not added["is_new"] and not added["welcome"]

    admin = await person(client, "chief", "other", "admin")  # with their own VOCHE account
    assert (await post(client, admin, "From IT"))["author_name"] is None
    assert await unread(client, admin) == 0
    # Their own body comes first for those who work for two
    second = await on_the_list(team["head"], "admin", bodies["phcc"])
    await change(client, team["hr"], second, job_title="Adviser")
    assert (await post(client, team["head"], org_id=bodies["phcc"]))["author_title"] == "Adviser"
    assert (await post(client, team["head"], org_id=bodies["ghfc"]))["author_title"] is None


@pytest.mark.parametrize("wrong", [{"title": " "}, {"text": ""}, {"title": "a" * 201}, {"text": "a" * 5001}, {"link": "javascript:alert(1)"}])
async def test_a_post_needs_words(client, team, wrong):  # noqa: F811
    await post(client, team["hr"], expect=422, **{"title": "Hello", **wrong})


# ── What is new ──────────────────────────────────────────────────────────────

async def test_what_is_new(client, team, bodies):  # noqa: F811
    hr, reader = team["hr"], team["reader"]
    await post(client, hr, "One")
    assert (await unread(client, reader), await unread(client, hr)) == (1, 0)  # not what I wrote myself
    list_ = await news(client, reader)
    assert [p["is_new"] for p in list_["posts"]] == [True]
    await post(client, hr, "Two")  # after they opened the list
    await call(client, reader, "PUT", "/news/seen", {"as_of": list_["as_of"]}, 204)
    assert await unread(client, reader) == 1
    assert {p["title"]: p["is_new"] for p in (await news(client, reader))["posts"]} == {"One": False, "Two": True}

    await call(client, reader, "PUT", "/news/seen", {"as_of": "2099-01-01T00:00:00Z"}, 204)  # never the future
    assert await unread(client, reader) == 0
    await call(client, reader, "PUT", "/news/seen", {"as_of": list_["as_of"]}, 204)  # never back
    assert await unread(client, reader) == 0
    await call(client, reader, "PUT", "/news/seen", {"as_of": "2026-12-01T00:00:00"}, 422)
    await post(client, hr, "Three")
    assert await unread(client, reader) == 1
    await post(client, hr, "Elsewhere", org_id=bodies["phcc"])
    assert await unread(client, reader) == 1
    # What was there before they got a login isn't new
    await sql("UPDATE staff_news SET created_at = created_at - INTERVAL '1 day'")
    late = await staff_login("late")
    await on_the_list(late, "viewer", bodies["ghfc"])
    assert await unread(client, late) == 0 and len(await titles(client, late)) == 3


async def test_a_year_later(client, team):  # noqa: F811
    for title in ("Old", "Pinned"):
        await post(client, team["hr"], title, pinned=title == "Pinned")
    await post(client, team["hr"], "New")
    assert await titles(client, team["reader"]) == ["Pinned", "New", "Old"]
    await sql("UPDATE staff_news SET created_at = NOW() - INTERVAL '366 days' WHERE title <> 'New'")
    assert await titles(client, team["reader"]) == ["Pinned", "New"]


# ── Changing and removing ────────────────────────────────────────────────────

async def test_who_changes_and_removes_it(client, team, bodies, boss, others):  # noqa: F811
    path = f"/news/{(await post(client, team['writer'], org_id=bodies['ghfc']))['id']}"
    changed = await call(client, team["writer"], "PATCH", path, {"text": "From Tuesday"})
    assert changed["text"] == "From Tuesday" and changed["title"] == "The office is closed" and changed["edited_at"]
    for wrong in ({"title": ""}, {"text": None}):
        await call(client, team["writer"], "PATCH", path, wrong, 400)

    for who in (team["head"], team["hr"], boss):  # nobody changes someone else's words
        await call(client, who, "PATCH", path, {"text": "Never"}, 403)
    for who in (team["head"], boss, team["reader"]):
        await call(client, who, "PATCH", path, {"pinned": True}, 403)
        await call(client, who, "DELETE", path, expect=403)
    await call(client, others["stranger"], "DELETE", path, expect=404)
    edited_at = changed["edited_at"]
    pinned = await call(client, team["it"], "PATCH", path, {"pinned": True})
    assert pinned["pinned"] and pinned["edited_at"] == edited_at  # pinning doesn't change what it says

    await call(client, team["hr"], "DELETE", path, expect=204)
    assert await titles(client, team["writer"]) == []
    await call(client, team["hr"], "DELETE", path, expect=404)
    assert [entry[1] for action in ("posted", "changed", "removed") for entry in await logged(f"staff.news_{action}")] == [
        {"body": "GHFC", "staff_login": who["login"]} for who in (team["writer"], team["writer"], team["it"], team["hr"])]


# ── Welcome ──────────────────────────────────────────────────────────────────

async def test_who_starts_is_welcomed(client, team, bodies, policy, others):  # noqa: F811
    row, hr, reader = team["rows"]["writer"], team["hr"], team["reader"]
    assert await titles(client, reader) == []  # writer has been here for longer
    await change(client, hr, row, start_date=day(1))
    assert await titles(client, reader) == [] and await unread(client, reader) == 0
    await change(client, hr, row, start_date=day(0))
    assert await unread(client, reader) == 1 and await unread(client, team["writer"]) == 0  # it is about them
    welcome = (await news(client, reader))["posts"][0]
    assert welcome["welcome"] and welcome["title"] == "Welcome, Test Person!" and welcome["author_name"] is None
    assert welcome["text"] == "Test Person has joined us as Policy Officer in the Policy department. Say hello!"
    assert not (welcome["can_edit"] or welcome["can_pin"] or welcome["can_remove"])
    assert await titles(client, others["stranger"]) == []  # only their own body
    assert len(await titles(client, reader)) == 1  # once

    # What changes on the staff list changes here too
    await change(client, hr, row, job_title=None)
    assert (await news(client, reader))["posts"][0]["text"] == "Test Person has joined us in the Policy department. Say hello!"
    await change(client, hr, row, start_date=day(3))
    assert await titles(client, reader) == []
    await change(client, hr, row, start_date=day(-13))
    assert len(await titles(client, reader)) == 1
    await call(client, team["it"], "PATCH", f"/people/{row}", {"is_active": False})
    assert await titles(client, reader) == []


async def test_who_has_been_here_for_two_weeks_is_not_new(client, team, policy):  # noqa: F811
    await change(client, team["hr"], team["rows"]["reader"], start_date=day(-15))
    assert await titles(client, team["reader"]) == []
    await change(client, team["hr"], team["rows"]["it"], start_date=day(-14))
    assert len(await titles(client, team["reader"])) == 1  # works for all bodies, so everyone welcomes them


async def test_changing_and_removing_a_welcome(client, team, policy, boss):  # noqa: F811
    row, hr, writer = team["rows"]["writer"], team["hr"], team["writer"]
    await change(client, hr, row, start_date=day(0))
    path = f"/news/{(await news(client, writer))['posts'][0]['id']}"
    changed = await call(client, writer, "PATCH", path, {"text": "Hi, I am new!"})
    assert changed["text"] == "Hi, I am new!" and changed["can_remove"] and not changed["can_pin"]
    assert (await call(client, hr, "PATCH", path, {"text": ""}))["text"].startswith("Test Person has joined us as")
    await call(client, hr, "PATCH", path, {"title": "Hello"}, 400)
    await call(client, hr, "PATCH", path, {"pinned": True}, 403)
    for who in (team["head"], boss, team["it"]):
        await call(client, who, "PATCH", path, {"text": "Never"}, 403)

    await call(client, writer, "PATCH", path, {"text": "Hi, I am new!"})
    await call(client, writer, "DELETE", path, expect=204)
    assert await titles(client, team["reader"]) == [] and await titles(client, team["reader"]) == []  # it doesn't come back
    assert await sql("SELECT text FROM staff_news", fetch="fetchval") is None
    assert (await logged("staff.news_removed"))[0][1] == {"body": "GHFC", "welcome": True, "staff_login": writer["login"]}
