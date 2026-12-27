"""The board room (migration 034): who is on the board, who gets in, and who keeps the papers."""
from pathlib import Path

import pytest

from app.tests.test_staff_area import add as add_person
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss  # noqa: F401 (fixture)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_emails import lines, morning, outbox  # noqa: F401 (fixture)
from app.tests.test_staff_leaving import logged
from app.tests.test_verifications import person, sql

PAPER = {"kind": "paper", "title": "Budget 2027", "dated": "2027-01-12", "link": "https://drive.example.com/budget"}
RESOLUTION = {"kind": "resolution", "title": "New office", "dated": "2027-01-12", "text": "We rent the office in Geneva.", "outcome": "proposed"}


@pytest.fixture
async def board(client, team, bodies, boss):  # noqa: F811
    """boss keeps the papers, reader and a chair from outside read them."""
    chair = await staff_login("chair")
    chair["row"] = await on_the_list(chair, "viewer", bodies["phcc"])
    for row, place in ((boss["row"], "keeps"), (team["rows"]["reader"], "reads"), (chair["row"], "reads")):
        await put(client, team["it"], row, place)
    await sql("UPDATE staff_access SET full_name = INITCAP(SPLIT_PART(email, '.', 1)) || ' Óladóttir'")
    return {"keeper": boss, "member": team["reader"], "chair": chair}


async def put(client, who, row, place, expect=200):
    return await call(client, who, "PATCH", f"/people/{row}", {"board": place}, expect)


async def room(client, who, expect=200):
    return await call(client, who, "GET", "/board", expect=expect)


async def add(client, who, expect=201, **values):
    return await call(client, who, "POST", "/board", {**PAPER, **values}, expect)


async def me(client, who):
    return await call(client, who, "GET", "/me")


async def test_only_the_board_gets_in(client, team, bodies, board):  # noqa: F811
    item = await add(client, board["keeper"])
    own_account = await person(client, "vocheadmin", "other", "admin")
    for who in (team["it"], team["hr"], team["head"], team["writer"], own_account):
        await room(client, who, 403)
        await add(client, who, 403)
        await call(client, who, "PUT", f"/board/{item['id']}", PAPER, 403)
        await call(client, who, "DELETE", f"/board/{item['id']}", expect=403)
        await call(client, who, "PUT", "/board/seen", {"as_of": item["created_at"]}, 403)
        seen = await me(client, who)
        assert (seen["board"], seen["board_new"]) == ("no", 0)
    await call(client, team["guest"], "GET", "/board", expect=401)

    for who, edits in ((board["keeper"], True), (board["member"], False), (board["chair"], False)):
        seen = await room(client, who)
        assert seen["can_edit"] is edits and [i["title"] for i in seen["items"]] == ["Budget 2027"]
        assert [(m["full_name"], m["keeps"]) for m in seen["members"]] == [
            ("Boss Óladóttir", True), ("Chair Óladóttir", False), ("Reader Óladóttir", False)]
        assert [m["is_me"] for m in seen["members"]].count(True) == 1
    for who in (board["member"], board["chair"]):
        await add(client, who, 403)
        await call(client, who, "PUT", f"/board/{item['id']}", PAPER, 403)
        await call(client, who, "DELETE", f"/board/{item['id']}", expect=403)


async def test_the_it_department_says_who_is_on_it(client, team, bodies, board):  # noqa: F811
    rows = team["rows"]
    for who in (team["hr"], board["keeper"], team["head"]):
        await put(client, who, rows["writer"], "reads", 403)
    await put(client, team["it"], rows["it"], "keeps", 400)  # not themselves
    await room(client, team["it"], 403)

    # Leaving the board, and losing the access, work at once
    await put(client, team["it"], rows["reader"], "no")
    await room(client, board["member"], 403)
    await call(client, team["it"], "PATCH", f"/people/{board['chair']['row']}", {"is_active": False})
    assert (await client.get("/api/v1/staff/board", headers=board["chair"]["headers"])).status_code in (401, 403)
    assert [m["full_name"] for m in (await room(client, board["keeper"]))["members"]] == ["Boss Óladóttir"]
    assert (await logged("staff.board_changed"))[-1] == (rows["reader"], {
        "body": "GHFC", "from": "reads", "to": "no", "staff_login": team["it"]["login"]})

    # Someone who works for two bodies is there once, with the most they may do
    second = await on_the_list(board["keeper"], "viewer", bodies["ghfc"])
    await sql("UPDATE staff_access SET full_name = 'Boss Óladóttir' WHERE id = $1", second)
    await put(client, team["it"], second, "reads")
    seen = await room(client, board["keeper"])
    assert seen["can_edit"] and [(m["full_name"], m["keeps"]) for m in seen["members"]] == [("Boss Óladóttir", True)]


async def test_hr_makes_no_codes_for_the_board(client, team, bodies, board):  # noqa: F811
    """With a code HR could sign in as a member, and read the papers."""
    rows = team["rows"]
    people = {p["id"]: p for p in await call(client, team["hr"], "GET", "/people")}
    assert (people[rows["reader"]]["board"], people[rows["reader"]]["can_make_code"]) == ("reads", False)
    assert (people[rows["writer"]]["board"], people[rows["writer"]]["can_make_code"]) == ("no", True)
    await call(client, team["hr"], "POST", f"/people/{rows['reader']}/code", expect=403)
    assert (await call(client, team["it"], "POST", f"/people/{rows['reader']}/code"))["code"]
    # Who is on the board is not for the other colleagues
    assert {p["board"] for p in await call(client, team["writer"], "GET", "/people")} == {None}

    # On the board from the start, also someone who already has a password: then with a new code
    added = await add_person(client, team, bodies, board="reads")
    assert (added["board"], bool(added["code"])) == ("reads", True)
    await sql("UPDATE staff_logins SET password_hash = 'chosen' WHERE email = $1", team["writer"]["email"])
    assert (await add_person(client, team, bodies, email=team["writer"]["email"], org_id=bodies["phcc"], board="reads"))["code"]


async def test_keeping_the_papers(client, board):
    keeper = board["keeper"]
    paper = await add(client, keeper)
    assert (paper["outcome"], paper["author_name"], paper["edited_at"], paper["is_new"]) == (None, "Boss Óladóttir", None, False)
    await add(client, keeper, 400, link=None)  # neither a text nor a link
    await add(client, keeper, 422, link="drive.example.com")
    await add(client, keeper, 422, title=" ")
    assert (await add(client, keeper, kind="minutes", text="All agreed.", dated="2027-02-01", outcome="adopted"))["outcome"] is None

    without = {**RESOLUTION, "outcome": None}
    await call(client, keeper, "POST", "/board", without, 400)
    resolution = await call(client, keeper, "POST", "/board", RESOLUTION, 201)
    after = await call(client, keeper, "PUT", f"/board/{resolution['id']}", {**RESOLUTION, "outcome": "adopted"})
    assert (after["outcome"], after["kind"], bool(after["edited_at"])) == ("adopted", "resolution", True)
    same = await call(client, keeper, "PUT", f"/board/{paper['id']}", PAPER)
    assert same["edited_at"] is None  # nothing changed

    assert [i["title"] for i in (await room(client, keeper))["items"]] == ["Budget 2027", "New office", "Budget 2027"]  # the last day first
    await call(client, keeper, "DELETE", f"/board/{paper['id']}", expect=204)
    await call(client, keeper, "PUT", f"/board/{paper['id']}", PAPER, 404)
    # The audit log is for others than the board: it doesn't say what it was about
    entries = await logged("staff.board_item_added") + await logged("staff.board_item_changed") + await logged("staff.board_item_removed")
    assert [meta["kind"] for _, meta in entries] == ["paper", "minutes", "resolution", "resolution", "paper"]
    assert all(set(meta) == {"kind", "staff_login"} for _, meta in entries)


async def test_what_is_new(client, team, bodies, board, outbox):  # noqa: F811
    item = await add(client, board["keeper"])
    assert (await me(client, board["keeper"]))["board_new"] == 0  # their own
    assert (await me(client, board["member"]))["board_new"] == 1
    emails = await morning(outbox)
    assert lines(emails["reader"]) == ["There is a new paper in the board room."]  # not what it is about
    assert not {"boss", "writer", "hr", "it"} & set(emails)

    seen = await room(client, board["member"])
    assert seen["items"][0]["is_new"]
    await call(client, board["member"], "PUT", "/board/seen", {"as_of": seen["as_of"]}, 204)
    assert (await me(client, board["member"]))["board_new"] == 0
    await add(client, board["keeper"], title="Later")
    assert [(i["title"], i["is_new"]) for i in (await room(client, board["member"]))["items"]] == [("Later", True), ("Budget 2027", False)]
    # Whoever joins the board later has nothing to catch up on that was there before their login
    late = await staff_login("late")
    await put(client, team["it"], await on_the_list(late, "viewer", bodies["phcc"]), "reads")
    assert (await me(client, late))["board_new"] == 0
    assert item["id"] in {i["id"] for i in (await room(client, late))["items"]}


async def test_the_migration_can_run_twice(client, team, board):  # noqa: F811
    await add(client, board["keeper"])
    script = (Path(__file__).parents[1] / "db" / "migrations" / "034_staff_board.sql").read_text(encoding="utf-8")
    await sql(script)
    seen = await room(client, board["member"])
    assert len(seen["items"]) == 1 and len(seen["members"]) == 3
