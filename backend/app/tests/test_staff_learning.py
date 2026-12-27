"""What the staff learn (migration 036): goals from the agreement, courses, and the records of what they have finished."""
from pathlib import Path

import pytest

from app.tests.test_staff_agreements import TEXT, decide, own_names, signed  # noqa: F401 (fixture)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import logged
from app.tests.test_staff_links import add as add_link
from app.tests.test_staff_links import links
from app.tests.test_verifications import person, sql


async def learning(client, who):
    return await call(client, who, "GET", "/learning")


async def mine(client, who):
    return next(p for p in (await learning(client, who))["people"] if p["is_mine"])


async def finish(client, who, expect=201, **values):
    return await call(client, who, "POST", "/learning", {"finished_on": day(-3), **values}, expect)


@pytest.fixture
async def approved(client, team, policy):  # noqa: F811
    """writer's agreement, signed by head and approved by HR."""
    agreement = await decide(client, team["head"], await signed(client, team))
    return await decide(client, team["hr"], agreement)


async def test_goals_come_from_the_approved_agreement(client, team, policy):  # noqa: F811
    agreement = await signed(client, team)
    assert (await mine(client, team["writer"]))["goals"] == []
    await finish(client, team["writer"], 404, agreement_id=agreement["id"], goal=0)
    agreement = await decide(client, team["hr"], await decide(client, team["head"], agreement))

    goals = (await mine(client, team["writer"]))["goals"]
    assert [(g["goal"], g["type"], g["number"], g["finished_on"]) for g in goals] == [
        (g["goal"], g["type"], number, None) for number, g in enumerate(TEXT["learning_goals"])]
    after = await finish(client, team["writer"], agreement_id=agreement["id"], goal=0, text="With a colleague", link="https://drive.example.com/c")
    me = after["people"][0]
    assert me["goals"][0]["finished_on"] == day(-3)
    [record] = me["records"]
    assert (record["title"], record["goal"], record["text"], record["link"]) == (
        TEXT["learning_goals"][0]["goal"], 0, "With a colleague", "https://drive.example.com/c")
    await finish(client, team["writer"], 409, agreement_id=agreement["id"], goal=0)  # once
    await finish(client, team["writer"], 404, agreement_id=agreement["id"], goal=2)
    await finish(client, team["head"], 404, agreement_id=agreement["id"], goal=0)  # not theirs

    # No goal is reached any more once the record is gone
    await call(client, team["writer"], "DELETE", f"/learning/{record['id']}", expect=204)
    assert (await mine(client, team["writer"]))["goals"][0]["finished_on"] is None


async def test_courses(client, team, bodies, policy, boss):  # noqa: F811
    everyone = await add_link(client, team["hr"], "Data protection", kind="course")
    here = await add_link(client, team["head"], "Policy writing", kind="course", org_id=bodies["ghfc"])
    await add_link(client, team["hr"], "Not a course")
    stranger = await staff_login("stranger")
    await on_the_list(stranger, "viewer", bodies["phcc"])
    assert [c["title"] for c in (await learning(client, team["writer"]))["courses"]] == ["Data protection", "Policy writing"]
    assert [c["title"] for c in (await learning(client, stranger))["courses"]] == ["Data protection"]
    assert len((await links(client, team["writer"]))["links"]) == 3  # they are with the other links too

    await finish(client, stranger, 404, course_id=here["id"])
    await finish(client, team["writer"], course_id=everyone["id"], finished_on=day(-400))
    after = await finish(client, team["writer"], course_id=everyone["id"])  # some courses come back every year
    assert [(r["title"], r["finished_on"]) for r in after["people"][0]["records"]] == [("Data protection", day(-3)), ("Data protection", day(-400))]
    # The record stays when the course is taken off the list
    await call(client, team["hr"], "DELETE", f"/links/{everyone['id']}", expect=204)
    records = (await mine(client, team["writer"]))["records"]
    assert [(r["title"], r["course_id"]) for r in records] == [("Data protection", None)] * 2


async def test_a_training_of_their_own(client, team, policy):  # noqa: F811
    writer = team["writer"]
    [record] = (await finish(client, writer, title="Grant writing"))["people"][0]["records"]
    await finish(client, writer, 400, title="Not yet", finished_on=day(3))
    await finish(client, writer, 422)  # what?
    await finish(client, writer, 422, title="Two things", course_id=record["id"])
    await finish(client, writer, 422, goal=0)
    await finish(client, writer, 422, title="Grant writing", link="certificate.pdf")

    path, values = f"/learning/{record['id']}", {"title": "Grant writing 2", "finished_on": day(-1), "text": "", "link": "https://drive.example.com/c"}
    after = (await call(client, writer, "PUT", path, values))["people"][0]["records"][0]
    assert (after["title"], after["finished_on"], after["text"], after["link"]) == ("Grant writing 2", day(-1), None, "https://drive.example.com/c")
    await call(client, writer, "PUT", path, {**values, "finished_on": day(3)}, 400)
    for who in (team["head"], team["hr"], team["reader"]):  # only the person themselves
        await call(client, who, "PUT", path, values, 404)
        await call(client, who, "DELETE", path, expect=404)
    await call(client, writer, "DELETE", path, expect=204)
    assert [meta["kind"] for _, meta in await logged("staff.learning_added") + await logged("staff.learning_changed")
            + await logged("staff.learning_removed")] == ["training"] * 3


async def test_who_sees_whose(client, team, policy, boss, approved):  # noqa: F811
    await finish(client, team["writer"], title="Grant writing")
    rows = team["rows"]
    for who, sees in ((team["writer"], {rows["writer"]}), (team["head"], {rows["head"], rows["writer"]}), (team["reader"], {rows["reader"]}),
                      (team["it"], {rows["it"]}), (team["hr"], {*rows.values(), boss["row"]}), (boss, {*rows.values(), boss["row"]})):
        people = (await learning(client, who))["people"]
        assert {p["staff_id"] for p in people} == sees and people[0]["is_mine"]
        if rows["writer"] in sees:
            writer = next(p for p in people if p["staff_id"] == rows["writer"])
            assert (len(writer["goals"]), len(writer["records"]), writer["department_name"]) == (len(TEXT["learning_goals"]), 1, "Policy")
    # An admin with their own account isn't on the staff list, so has no record to keep
    own_account = await person(client, "vocheadmin", "other", "admin")
    assert (await learning(client, own_account)) == {"people": [], "courses": [], "can_record": False}
    await finish(client, own_account, 403, title="Something")
    await call(client, team["guest"], "GET", "/learning", expect=401)


async def test_the_migration_can_run_twice(client, team, policy):  # noqa: F811
    await add_link(client, team["hr"], "Data protection", kind="course")
    await finish(client, team["writer"], title="Grant writing")
    await sql((Path(__file__).parents[1] / "db" / "migrations" / "036_staff_learning.sql").read_text(encoding="utf-8"))
    assert len((await mine(client, team["writer"]))["records"]) == 1
