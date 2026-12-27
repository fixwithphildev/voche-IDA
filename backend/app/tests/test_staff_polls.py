"""Short polls for the staff (migration 035): who asks, who is asked, and what anyone finds out about who answered what."""
from datetime import timedelta
from pathlib import Path

import pytest

from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_emails import TODAY, lines, morning, outbox  # noqa: F401 (fixture)
from app.tests.test_staff_leaving import logged
from app.tests.test_verifications import person, sql

QUESTIONS = [
    {"kind": "rating", "question": "How was your month?"},
    {"kind": "choice", "question": "Which day for the retreat?", "choices": ["Monday", "Friday"]},
    {"kind": "text", "question": "What would help you?"},
]


@pytest.fixture
async def everyone(client, team, bodies, policy, boss):  # noqa: F811
    """GHFC has five people: head, writer, reader, and two more. Only writer is in the Policy department."""
    more = {}
    for name in ("four", "five"):
        more[name] = await staff_login(name)
        await on_the_list(more[name], "viewer", bodies["ghfc"])
    more["stranger"] = await staff_login("stranger")
    await on_the_list(more["stranger"], "viewer", bodies["phcc"])
    await sql("UPDATE staff_access SET full_name = INITCAP(SPLIT_PART(email, '.', 1)) || ' Óladóttir'")
    return {**{name: team[name] for name in ("it", "hr", "head", "writer", "reader", "guest")}, "boss": boss, **more, "ghfc": bodies["ghfc"]}


async def ask(client, who, expect=201, **values):
    return await call(client, who, "POST", "/polls", {
        "title": "How are we doing?", "anonymous": False, "closes_on": day(7), "questions": QUESTIONS, **values}, expect)


async def seen(client, who):
    return (await call(client, who, "GET", "/polls"))["polls"]


async def answer(client, who, poll, *answers, expect=204):
    return await call(client, who, "POST", f"/polls/{poll['id']}/answers", {"answers": list(answers)}, expect)


async def results(client, who, poll, expect=200):
    return await call(client, who, "GET", f"/polls/{poll['id']}/results", expect=expect)


async def close(client, who, poll, expect=200):
    return await call(client, who, "POST", f"/polls/{poll['id']}/close", expect=expect)


# ── Asking ───────────────────────────────────────────────────────────────────

async def test_who_asks_and_who_is_asked(client, everyone, policy, bodies):  # noqa: F811
    for name in ("it", "head", "writer", "reader"):
        await ask(client, everyone[name], 403)
        assert (await call(client, everyone[name], "GET", "/polls")) == {"polls": [], "can_make": False, "audiences": []}
    await call(client, everyone["guest"], "GET", "/polls", expect=401)

    body = await ask(client, everyone["hr"], title="GHFC", org_id=everyone["ghfc"], closes_on=day(3))
    await ask(client, everyone["boss"], title="Policy", org_id=everyone["ghfc"], department_id=policy["id"], closes_on=day(2))
    await ask(client, everyone["hr"], title="All")
    assert (body["body_name"], body["author_name"], body["people_asked"], body["people_answered"]) == ("GHFC", "Hr Óladóttir", 5, 0)
    # HR and management see every poll, and answer the ones that ask them. The IT department only sees its own
    for name, titles, mine in (("hr", ["All", "Policy", "GHFC"], 1), ("boss", ["All", "Policy", "GHFC"], 1), ("it", ["All"], 1), ("stranger", ["All"], 1),
                               ("reader", ["GHFC", "All"], 2), ("writer", ["Policy", "GHFC", "All"], 3), ("head", ["GHFC", "All"], 2)):
        polls = await seen(client, everyone[name])
        assert [p["title"] for p in polls] == titles, name
        assert sum(p["my_turn"] for p in polls) == (await call(client, everyone[name], "GET", "/me"))["polls_waiting"] == mine, name
        if name not in ("hr", "boss"):
            assert {(p["people_asked"], p["people_answered"]) for p in polls} == {(None, None)}
    own_account = await person(client, "vocheadmin", "other", "admin")  # not on the staff list, so nobody asks them
    assert await seen(client, own_account) == []

    await ask(client, everyone["hr"], 400, closes_on=day(-1))
    await ask(client, everyone["hr"], 404, org_id=bodies["clinic"])  # not one of the main bodies
    await ask(client, everyone["hr"], 422, questions=[])
    for choices in ([], ["Yes"], ["Yes", " yes "]):
        await ask(client, everyone["hr"], 422, questions=[{"kind": "choice", "question": "Okay?", "choices": choices}])
    empty = await call(client, everyone["hr"], "POST", "/departments", {"org_id": everyone["ghfc"], "name": "Empty"}, 201)
    await ask(client, everyone["hr"], 400, org_id=everyone["ghfc"], department_id=empty["id"])


async def test_an_anonymous_poll_needs_enough_people(client, everyone, policy):  # noqa: F811
    res = await ask(client, everyone["hr"], 400, anonymous=True, org_id=everyone["ghfc"], department_id=policy["id"])
    assert "Only 1 person works there" in str(res)
    await ask(client, everyone["hr"], anonymous=True, org_id=everyone["ghfc"])


# ── Answering ────────────────────────────────────────────────────────────────

async def test_answering_once(client, everyone, team):  # noqa: F811
    poll = await ask(client, everyone["hr"], org_id=everyone["ghfc"])
    for wrong in ((4,), (0, 0, None), (6, 0, None), (4, 2, None), (4, -1, None), (None, 0, None), (4, None, None), ("4", 0, None), (4, 0, 7), (4, 0, None, None)):
        await answer(client, everyone["reader"], poll, *wrong, expect=400)
    await answer(client, everyone["reader"], poll, True, 0, None, expect=422)
    await answer(client, everyone["stranger"], poll, 4, 0, None, expect=404)
    await answer(client, everyone["hr"], poll, 4, 0, None, expect=403)  # sees it, but isn't asked

    await answer(client, everyone["reader"], poll, 4, 0, " ")
    await answer(client, everyone["reader"], poll, 1, 1, None, expect=409)
    [after] = await seen(client, everyone["reader"])
    assert (after["answered"], after["my_turn"]) == (True, False)
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", team["rows"]["reader"])
    [poll_now] = await seen(client, everyone["hr"])
    assert (poll_now["people_asked"], poll_now["people_answered"]) == (4, 1)


async def test_a_closed_poll(client, everyone):
    poll = await ask(client, everyone["hr"], org_id=everyone["ghfc"])
    for name in ("it", "head", "reader"):
        await close(client, everyone[name], poll, 403)
    assert (await close(client, everyone["boss"], poll))["closed"]
    assert await seen(client, everyone["reader"]) == []
    await answer(client, everyone["reader"], poll, 4, 0, None, expect=404)
    await close(client, everyone["hr"], poll)  # again: nothing happens
    assert len(await logged("staff.poll_closed")) == 1

    over = await ask(client, everyone["hr"])
    await sql("UPDATE staff_polls SET closes_on = $2 WHERE id = $1", over["id"], TODAY)
    await answer(client, everyone["hr"], over, 4, 0, None)  # on the last day it is still open
    await sql("UPDATE staff_polls SET closes_on = $2 WHERE id = $1", over["id"], TODAY - timedelta(days=1))
    await answer(client, everyone["boss"], over, 4, 0, None, expect=409)
    await answer(client, everyone["reader"], over, 4, 0, None, expect=404)
    assert (await call(client, everyone["boss"], "GET", "/me"))["polls_waiting"] == 0


# ── The results ──────────────────────────────────────────────────────────────

async def test_with_names(client, everyone):
    poll = await ask(client, everyone["hr"], org_id=everyone["ghfc"])
    await answer(client, everyone["reader"], poll, 5, 1, "More time")
    await answer(client, everyone["writer"], poll, 4, 1, None)
    for name in ("it", "head", "reader"):
        await results(client, everyone[name], poll, 403)
    for name in ("hr", "boss"):
        found = await results(client, everyone[name], poll)
        rating, choice, text = found["questions"]
        assert found["hidden"] is None and rating["average"] == 4.5
        assert [c["count"] for c in rating["counts"]] == [0, 0, 0, 1, 1]
        assert [(c["count"], c["names"]) for c in choice["counts"]] == [(0, []), (2, ["Reader Óladóttir", "Writer Óladóttir"])]
        assert (text["answered"], text["texts"]) == (1, [{"text": "More time", "full_name": "Reader Óladóttir"}])


async def test_without_names(client, everyone):
    poll = await ask(client, everyone["hr"], anonymous=True, org_id=everyone["ghfc"])
    asked = [everyone[name] for name in ("head", "writer", "reader", "four", "five")]
    for number, who in enumerate(asked, start=1):
        await answer(client, who, poll, number, number % 2, f"{9 - number} from me")
    # Nothing until it is closed, not even for HR
    found = await results(client, everyone["hr"], poll)
    assert (found["hidden"], found["questions"], found["poll"]["people_answered"]) == ("open", [], 5)
    await close(client, everyone["hr"], poll)
    found = await results(client, everyone["hr"], poll)
    assert found["hidden"] is None and "Óladóttir" not in str(found["questions"])
    assert [c["count"] for c in found["questions"][0]["counts"]] == [1] * 5
    assert [t["text"][0] for t in found["questions"][2]["texts"]] == ["4", "5", "6", "7", "8"]  # not in the order they came
    # What is kept says who has answered, and what was answered, but not which is whose. And no time
    kept = await sql("SELECT * FROM staff_poll_answers", fetch="fetch")
    assert {row["staff_id"] for row in kept} == {None} and set(kept[0].keys()) == {"id", "poll_id", "staff_id", "answers"}
    people = await sql("SELECT * FROM staff_poll_people", fetch="fetch")
    assert len(people) == 5 and set(people[0].keys()) == {"poll_id", "staff_id"}
    log = await sql("SELECT action FROM audit_logs WHERE action LIKE 'staff.poll%' ORDER BY created_at", fetch="fetch")
    assert [row["action"] for row in log] == ["staff.poll_started", "staff.poll_closed"]  # nobody's answer


async def test_too_few_answers_stay_hidden(client, everyone):
    poll = await ask(client, everyone["hr"], anonymous=True, org_id=everyone["ghfc"])
    for name in ("head", "writer", "reader", "four"):
        await answer(client, everyone[name], poll, 3, 0, "Hm")
    await close(client, everyone["hr"], poll)
    found = await results(client, everyone["hr"], poll)
    assert (found["hidden"], found["questions"]) == ("few", []) and "Hm" not in str(found)


async def test_removing_one(client, everyone):
    poll = await ask(client, everyone["hr"])
    await answer(client, everyone["reader"], poll, 3, 0, "Hm")
    for name in ("it", "head"):
        await call(client, everyone[name], "DELETE", f"/polls/{poll['id']}", expect=403)
    await call(client, everyone["boss"], "DELETE", f"/polls/{poll['id']}", expect=204)
    for table in ("staff_poll_answers", "staff_poll_people"):
        assert await sql(f"SELECT COUNT(*) FROM {table}", fetch="fetchval") == 0
    await results(client, everyone["hr"], poll, 404)
    assert (await logged("staff.poll_removed"))[0][1]["body"] == "Everyone"


async def test_the_morning_email(client, everyone, outbox):  # noqa: F811
    poll = await ask(client, everyone["hr"], closes_on=day(30))
    await answer(client, everyone["reader"], poll, 3, 0, None)
    emails = await morning(outbox)
    assert "reader" not in emails and "writer" in emails
    [line] = lines(emails["writer"])
    assert line.startswith("A short poll asks for your answers: “How are we doing?”. The last day is ")
    await sql("DELETE FROM staff_emails")
    await call(client, everyone["writer"], "PUT", "/emails", {"how_often": "daily", "topics": ["tasks", "calendar", "news"]})
    assert "writer" not in await morning(outbox)


async def test_the_migration_can_run_twice(client, everyone):
    await ask(client, everyone["hr"])
    await sql((Path(__file__).parents[1] / "db" / "migrations" / "035_staff_polls.sql").read_text(encoding="utf-8"))
    assert len(await seen(client, everyone["hr"])) == 1
