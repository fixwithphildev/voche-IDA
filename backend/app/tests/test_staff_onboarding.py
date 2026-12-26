"""Onboarding checklists (migration 024): who gets one, who ticks what, and what HR and management see of it."""
import json

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.tests.test_staff_agreements import decide, own_names, signed  # noqa: F401 (fixtures)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day, export, shown  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_verifications import person, sql

EVERYONE = {"details": None, "link": None, "org_id": None, "department_id": None, "role": None}


async def add_step(client, who, title, ticked_by="person", days=3, expect=201, **more):
    return await call(client, who, "POST", "/onboarding/steps", {**EVERYONE, "title": title, "ticked_by": ticked_by, "days": days, **more}, expect)


async def seen(client, who):
    return {p["staff_id"]: p for p in (await call(client, who, "GET", "/onboarding"))["people"]}


async def theirs(client, who, row):
    """The checklist by the title of each step."""
    checklist = (await seen(client, who))[row]
    return {**checklist, "steps": {step["title"]: step for step in checklist["steps"]}}


async def tick(client, who, row, step, done=True, expect=200):
    return await call(client, who, "PUT", f"/onboarding/{row}/steps/{step['id']}", {"done": done}, expect)


async def menu(client, who):
    me = await call(client, who, "GET", "/me")
    return me["sees_onboarding"], me["onboarding_open"], me["onboarding_waiting"]


@pytest.fixture
async def steps(client, team):  # noqa: F811
    hr = team["hr"]
    return {
        "slack": await add_step(client, hr, "Join Slack"), "talk": await add_step(client, hr, "First talk", "lead", 7),
        "drive": await add_step(client, hr, "Give access to Drive", "hr", 1),
    }


@pytest.fixture
async def new(client, team, policy, steps):  # noqa: F811
    """writer has just started, in the Policy department that head leads."""
    await change(client, team["hr"], team["rows"]["writer"], start_date=day(0))
    return team["rows"]["writer"]


# ── Who gets a checklist ─────────────────────────────────────────────────────

async def test_it_starts_by_itself_for_those_who_start_around_now(client, team, bodies, policy, steps):  # noqa: F811
    row, hr = team["rows"]["writer"], team["hr"]
    assert await seen(client, hr) == {}  # writer started long ago, nobody else has a start date
    assert await menu(client, team["writer"]) == (False, False, 0)
    await change(client, hr, row, start_date=day(-31))
    assert await seen(client, hr) == {}

    await change(client, hr, row, start_date=day(-30))
    mine = await theirs(client, team["writer"], row)
    assert list(mine["steps"]) == ["Give access to Drive", "Join Slack", "First talk"]  # in the order in which they are due
    assert [s["due_date"] for s in mine["steps"].values()] == [day(-29), day(-27), day(-23)]
    assert mine["status"] == "late" and mine["starts_on"] == day(-30) and mine["is_mine"]

    # Another date moves every step, and the checklist stays
    await change(client, hr, row, start_date=day(10))
    later = await theirs(client, team["writer"], row)
    assert later["steps"]["Join Slack"]["due_date"] == day(13) and later["status"] == "in_progress"
    assert await menu(client, team["writer"]) == (True, True, 0)  # nothing waits before the first day
    # Someone whose access is off is on no list
    await call(client, team["it"], "PATCH", f"/people/{row}", {"is_active": False})
    assert await seen(client, hr) == {}


async def test_without_steps_nobody_has_a_checklist(client, team, policy):  # noqa: F811
    row = team["rows"]["writer"]
    await change(client, team["hr"], row, start_date=day(0))
    assert await seen(client, team["hr"]) == {}
    refused = await call(client, team["hr"], "POST", f"/onboarding/{row}", expect=409)
    assert "no steps" in refused["detail"]


async def test_hr_starts_and_removes_one(client, team, policy, steps, boss):  # noqa: F811
    rows, hr = team["rows"], team["hr"]
    for who in (team["it"], team["head"], team["writer"], boss):
        await call(client, who, "POST", f"/onboarding/{rows['writer']}", expect=403)
        await call(client, who, "DELETE", f"/onboarding/{rows['writer']}", expect=403)
        assert (await call(client, who, "GET", "/onboarding"))["without"] == []
    assert len((await call(client, hr, "GET", "/onboarding"))["without"]) == 6

    started = await call(client, hr, "POST", f"/onboarding/{rows['writer']}", expect=201)
    assert started["starts_on"] == day(0) and started["status"] == "in_progress"  # not from the start date months ago
    assert rows["writer"] not in {p["staff_id"] for p in (await call(client, hr, "GET", "/onboarding"))["without"]}
    slack = next(s for s in started["steps"] if s["title"] == "Join Slack")
    await tick(client, team["writer"], rows["writer"], slack)

    await change(client, hr, rows["writer"], start_date=day(0))
    await call(client, hr, "DELETE", f"/onboarding/{rows['writer']}", expect=204)
    assert await seen(client, hr) == {} and await menu(client, team["writer"]) == (False, False, 0)  # and it doesn't come back by itself
    await tick(client, team["writer"], rows["writer"], slack, expect=404)
    again = await call(client, hr, "POST", f"/onboarding/{rows['writer']}", expect=201)
    assert [s["title"] for s in again["steps"] if s["done_at"]] == ["Join Slack"]
    await call(client, hr, "POST", f"/onboarding/{rows['writer']}", expect=201)  # twice changes nothing

    logged = await sql("SELECT action FROM audit_logs WHERE action IN ('staff.onboarding_started', 'staff.onboarding_removed') ORDER BY created_at", fetch="fetch")
    assert [r["action"] for r in logged] == ["staff.onboarding_started", "staff.onboarding_removed", "staff.onboarding_started"]


async def test_only_the_steps_that_fit(client, team, bodies, policy, steps):  # noqa: F811
    hr, rows = team["hr"], team["rows"]
    await add_step(client, hr, "For GHFC", org_id=bodies["ghfc"])
    await add_step(client, hr, "For PHCC", org_id=bodies["phcc"])
    await add_step(client, hr, "For Policy", org_id=bodies["ghfc"], department_id=policy["id"])
    await add_step(client, hr, "For viewers", role="viewer")
    everyone = {"Give access to Drive", "Join Slack", "First talk"}

    for name in ("writer", "reader"):
        await change(client, hr, rows[name], start_date=day(0))
    assert set((await theirs(client, hr, rows["writer"]))["steps"]) == everyone | {"For GHFC", "For Policy"}
    assert set((await theirs(client, hr, rows["reader"]))["steps"]) == everyone | {"For GHFC", "For viewers"}
    # Another department or role: other steps, and what is ticked stays
    policy_step = (await theirs(client, hr, rows["writer"]))["steps"]["For Policy"]
    await change(client, hr, rows["writer"], department_id=None)
    assert "For Policy" not in (await theirs(client, hr, rows["writer"]))["steps"]
    await change(client, hr, rows["writer"], department_id=policy["id"])
    await tick(client, team["writer"], rows["writer"], policy_step)
    await change(client, hr, rows["writer"], department_id=None)
    assert "For Policy" in (await theirs(client, hr, rows["writer"]))["steps"]


# ── Ticking ──────────────────────────────────────────────────────────────────

async def test_who_sees_it_and_who_ticks_what(client, team, bodies, steps, new, boss):  # noqa: F811
    writer, head, hr = team["writer"], team["head"], team["hr"]
    namesake = await person(client, "namesake", "other", "admin")  # a VOCHE admin with the writer's address
    await sql("UPDATE users SET email = $2 WHERE id = $1", namesake["id"], writer["email"])
    for who in (team["it"], team["reader"], namesake):
        assert new not in await seen(client, who)
        await tick(client, who, new, steps["slack"], expect=404)
    may = {name: {title for title, step in (await theirs(client, who, new))["steps"].items() if step["can_tick"]}
           for name, who in (("writer", writer), ("head", head), ("hr", hr), ("boss", boss))}
    assert may == {"writer": {"Join Slack"}, "head": {"First talk"}, "hr": {"Join Slack", "First talk", "Give access to Drive"}, "boss": set()}
    assert [await menu(client, who) for who in (writer, head, hr, boss, team["it"], team["reader"])] == [
        (True, True, 1), (True, False, 1), (True, False, 1), (True, False, 0), (True, False, 0), (False, False, 0)]

    for who, step in ((writer, "talk"), (writer, "drive"), (head, "slack"), (head, "drive"), (boss, "slack")):
        await tick(client, who, new, steps[step], expect=403)
    await tick(client, writer, new, steps["slack"])
    await tick(client, head, new, steps["talk"])
    halfway = await theirs(client, writer, new)
    assert halfway["steps"]["First talk"]["done_by_name"].startswith("Head") and halfway["status"] == "in_progress"
    await tick(client, writer, new, steps["talk"], done=False, expect=403)  # not theirs to undo
    done = await tick(client, hr, new, steps["drive"])
    assert done["status"] == "finished" and done["finished_at"]
    assert await menu(client, writer) == (True, False, 0)

    # Ticked too soon
    back = await tick(client, hr, new, steps["drive"], done=False)
    assert back["status"] == "in_progress" and not back["finished_at"]


async def test_hr_ticks_for_the_lead_when_there_is_none(client, team, policy, steps):  # noqa: F811
    row = team["rows"]["reader"]  # in no department
    await change(client, team["hr"], row, start_date=day(0))
    assert (await menu(client, team["hr"]))[2] == 2 and (await menu(client, team["head"]))[2] == 0
    other = await staff_login("other")
    await on_the_list(other, "hr")
    # In a department the steps for HR wait for its HR contact, and the other HR people can tick them too
    await change(client, team["hr"], row, department_id=policy["id"])
    assert (await menu(client, team["hr"]))[2] == 1 and (await menu(client, other))[2] == 0
    assert (await theirs(client, other, row))["steps"]["Give access to Drive"]["can_tick"]


async def test_voche_ticks_what_it_sees_itself(client, team, policy):  # noqa: F811
    writer, hr, row = team["writer"], team["hr"], team["rows"]["writer"]
    for title, ticked_by in (("Password", "signed_in"), ("Details", "details"), ("Agreement", "agreement")):
        await add_step(client, hr, title, ticked_by, 30)
    await change(client, hr, row, start_date=day(0))

    async def ticked():
        return [title for title, step in (await theirs(client, writer, row))["steps"].items() if step["done_at"]]

    assert await ticked() == []
    assert await menu(client, writer) == (True, True, 1)  # the details. The agreement has a number on its own tab
    agreement = (await theirs(client, writer, row))["steps"]["Agreement"]
    refused = await tick(client, writer, row, agreement, expect=403)
    assert "by itself" in refused["detail"]

    await sql("UPDATE staff_logins SET password_hash = 'x' WHERE email = $1", writer["email"])
    assert await ticked() == ["Password"]
    await change(client, writer, row, location="Basel", working_days="Mon to Wed")
    assert await ticked() == ["Password"]  # the skills are missing
    await change(client, writer, row, skills=["Policy"])
    assert await ticked() == ["Details", "Password"]
    sent = await signed(client, team)
    await decide(client, team["head"], sent)
    assert len(await ticked()) == 2
    await decide(client, hr, sent)
    finished = await theirs(client, writer, row)
    assert finished["status"] == "finished" and all(step["done_by_name"] is None for step in finished["steps"].values())
    await tick(client, hr, row, finished["steps"]["Password"], done=False, expect=403)
    # A new code later doesn't open it again
    await sql("UPDATE staff_logins SET password_hash = NULL WHERE email = $1", writer["email"])
    assert (await theirs(client, writer, row))["status"] == "finished"


async def test_hr_ticks_an_agreement_that_was_signed_elsewhere(client, team, policy):  # noqa: F811
    row = team["rows"]["writer"]
    step = await add_step(client, team["hr"], "Agreement", "agreement", 30)
    await change(client, team["hr"], row, start_date=day(0))
    done = await tick(client, team["hr"], row, step)
    assert done["status"] == "finished" and done["steps"][0]["can_untick"]


async def test_management_has_no_agreement_step(client, team, boss):  # noqa: F811
    await add_step(client, team["hr"], "Agreement", "agreement", 30)
    await add_step(client, team["hr"], "Join Slack")
    await change(client, team["hr"], boss["row"], start_date=day(0))
    assert set((await theirs(client, boss, boss["row"]))["steps"]) == {"Join Slack"}


# ── The steps ────────────────────────────────────────────────────────────────

async def test_who_writes_the_steps(client, team, bodies, policy, steps, boss):  # noqa: F811
    slack = {**EVERYONE, "title": "Join Slack", "ticked_by": "person", "days": 3}
    assert len(await call(client, boss, "GET", "/onboarding/steps")) == 3
    for who in (team["head"], team["writer"], team["reader"], boss):
        if who is not boss:
            await call(client, who, "GET", "/onboarding/steps", expect=403)
        await call(client, who, "POST", "/onboarding/steps", slack, 403)
        await call(client, who, "PUT", f"/onboarding/steps/{steps['slack']['id']}", slack, 403)
        await call(client, who, "DELETE", f"/onboarding/steps/{steps['slack']['id']}", expect=403)

    changed = await call(client, team["it"], "PUT", f"/onboarding/steps/{steps['slack']['id']}", {
        **slack, "title": " Join Slack today ", "details": " ", "link": "https://slack.com", "org_id": bodies["ghfc"], "department_id": policy["id"]})
    assert (changed["title"], changed["details"], changed["body_name"], changed["department_name"]) == ("Join Slack today", None, "GHFC", "Policy")
    for wrong, expect in (
        ({"title": "  "}, 422), ({"link": "slack.com"}, 422), ({"days": -1}, 422), ({"days": 366}, 422), ({"ticked_by": "anyone"}, 422),
        ({"role": "guest"}, 422), ({"department_id": policy["id"]}, 422), ({"org_id": bodies["phcc"], "department_id": policy["id"]}, 400),
        ({"org_id": bodies["clinic"]}, 404),
    ):
        await call(client, team["hr"], "POST", "/onboarding/steps", {**slack, **wrong}, expect)

    logged = await sql("SELECT metadata FROM audit_logs WHERE action = 'staff.onboarding_step_changed'", fetch="fetch")
    assert len(logged) == 1 and json.loads(logged[0]["metadata"])["step"] == "Join Slack today"


async def test_new_steps_reach_those_who_are_still_busy(client, team, policy, steps, new):  # noqa: F811
    hr, writer, reader = team["hr"], team["writer"], team["rows"]["reader"]
    await change(client, hr, reader, start_date=day(0))
    for step in steps.values():
        await tick(client, hr, reader, step)
    await tick(client, writer, new, steps["slack"])
    await add_step(client, hr, "Read the handbook", days=14)
    assert "Read the handbook" in (await theirs(client, hr, new))["steps"]
    finished = await theirs(client, hr, reader)
    assert finished["status"] == "finished" and len(finished["steps"]) == 3

    # A step that is removed stays with those who ticked it
    for name in ("slack", "talk"):
        await call(client, hr, "DELETE", f"/onboarding/steps/{steps[name]['id']}", expect=204)
    await call(client, hr, "DELETE", f"/onboarding/steps/{steps['slack']['id']}", expect=404)
    assert set((await theirs(client, hr, new))["steps"]) == {"Give access to Drive", "Join Slack", "Read the handbook"}
    assert len((await theirs(client, hr, reader))["steps"]) == 3
    # The last open steps go: then it is finished
    left = {s["title"]: s for s in await call(client, hr, "GET", "/onboarding/steps")}
    await tick(client, hr, new, left["Give access to Drive"])
    await call(client, hr, "DELETE", f"/onboarding/steps/{left['Read the handbook']['id']}", expect=204)
    assert (await theirs(client, writer, new))["status"] == "finished"


async def test_the_first_steps_come_once(client, team):  # noqa: F811
    """A new database gets them from the migration, and running it again adds nothing."""
    migration = (MIGRATIONS_DIR / "024_staff_onboarding.sql").read_text(encoding="utf-8")
    for _ in range(2):
        await sql(migration)
        found = await call(client, team["hr"], "GET", "/onboarding/steps")
        assert len(found) == 7 and {step["ticked_by"] for step in found} == {"person", "lead", "signed_in", "details", "agreement"}


# ── On the dashboard ─────────────────────────────────────────────────────────

async def test_the_dashboard_counts_it(client, team, policy, steps, new, boss):  # noqa: F811
    async def now(row=new):
        entry = await shown(client, boss, row)
        return entry["onboarding_status"], entry["onboarding_done"], entry["onboarding_steps"], entry["onboarding_next"]

    assert await now(team["rows"]["reader"]) == (None, 0, 0, None)
    assert await now() == ("in_progress", 0, 3, "Give access to Drive")
    await tick(client, team["hr"], new, steps["drive"])
    await change(client, team["hr"], new, start_date=day(-10))
    assert await now() == ("late", 1, 3, "Join Slack")
    row = next(p for p in await export(client, boss, "what=people") if p["Email"] == team["writer"]["email"])
    assert (row["Onboarding"], row["Onboarding steps done"], row["Onboarding steps"]) == ("Late", "1", "3")
    for name in ("slack", "talk"):
        await tick(client, team["hr"], new, steps[name])
    assert await now() == ("finished", 3, 3, None)
