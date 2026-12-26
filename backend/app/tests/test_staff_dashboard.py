"""The Management role (migration 023) and the dashboard: who sees it, and what it counts."""
import csv
import io
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app.tests.test_staff_agreements import decide, own_names, signed  # noqa: F401 (fixtures)
from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import CONTRACT, call, change, entries, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_tasks import add, approved, people, rule, say, seen, waiting
from app.tests.test_verifications import person, sql


def day(days):
    return (datetime.now(timezone.utc).date() + timedelta(days=days)).isoformat()


@pytest.fixture
async def boss(team):  # noqa: F811
    """The executive director."""
    who = await staff_login("boss")
    return {**who, "row": await on_the_list(who, "management")}


async def shown(client, who, row):
    return next(p for p in (await call(client, who, "GET", "/dashboard"))["people"] if p["staff_id"] == row)


async def start(client, who, row):
    return await call(client, who, "POST", "/agreements", {"staff_id": row}, 201)


def counts(entry):
    return [entry[name] for name in ("on_track", "blocked", "late", "to_confirm", "confirmed")]


async def export(client, who, query, expect=200):
    res = await client.get(f"{STAFF}/dashboard/export?{query}", headers=who["headers"])
    assert res.status_code == expect, res.text
    return list(csv.DictReader(io.StringIO(res.text.lstrip("\ufeff")))) if expect == 200 else res


# ── Management looks, and changes nothing ────────────────────────────────────

async def test_management_sees_everything_hr_sees_and_changes_nothing(client, team, bodies, policy, boss):  # noqa: F811
    rows, writer = team["rows"], team["writer"]
    me = await call(client, boss, "GET", "/me")
    assert me["management"] and me["sees_records"] and me["sees_all_bodies"] and len(me["bodies"]) == 2
    assert not any(me[name] for name in ("superadmin", "hr", "can_manage_people", "can_make_codes", "can_manage_departments", "can_set_checkins"))
    assert not any(b["can_edit"] for b in me["bodies"])

    for who in ("it", "hr"):  # as before
        mine = await call(client, team[who], "GET", "/me")
        assert mine["can_make_codes"] and mine["can_manage_departments"] and mine["can_set_checkins"] and not mine["management"]

    entry = (await entries(client, boss))[rows["writer"]]
    assert entry["contract"] == CONTRACT and entry["email"] == writer["email"]
    assert not any(entry[name] for name in ("can_edit_about", "can_edit_place", "can_edit_contract"))
    await change(client, boss, rows["writer"], 403, end_date=day(5))
    await change(client, boss, rows["writer"], 403, job_title="Something else")
    assert await change(client, boss, boss["row"], location="Geneva")  # about themselves, like everyone

    await call(client, boss, "PATCH", f"/bodies/{bodies['ghfc']}", {"description": "Mine now"}, 403)
    await call(client, boss, "PUT", f"/bodies/{bodies['ghfc']}/checkins", {"every": "month"}, 403)
    await call(client, boss, "POST", "/departments", {"org_id": bodies["ghfc"], "name": "New"}, 403)
    await call(client, boss, "PATCH", f"/departments/{policy['id']}", {"name": "New"}, 403)
    await call(client, boss, "DELETE", f"/departments/{policy['id']}", expect=403)
    await call(client, boss, "POST", "/people", {"full_name": "A B", "email": "ab.ida@example.com", "role": "hr"}, 403)
    await call(client, boss, "PATCH", f"/people/{rows['reader']}", {"role": "admin"}, 403)
    await call(client, boss, "POST", f"/people/{rows['reader']}/code", expect=403)


async def test_management_reads_agreements_but_not_drafts(client, team, policy, boss):  # noqa: F811
    draft = await start(client, team["writer"], team["rows"]["writer"])
    await call(client, boss, "GET", f"/agreements/{draft['id']}", expect=403)
    agreement = await signed(client, team)
    read = await call(client, boss, "GET", f"/agreements/{agreement['id']}")
    assert read["summary"] and read["step"] is None and not read["my_turn"]
    for answer in ({"approve": True, "signature": "Test Person"}, {"approve": False, "comment": "Change it"}):
        await call(client, boss, "POST", f"/agreements/{agreement['id']}/decision", {**answer, "round": read["round"]}, 409)
    assert (await call(client, boss, "GET", "/me"))["agreements_waiting"] == 0


async def test_management_follows_up_with_a_comment(client, team, boss):  # noqa: F811
    task = await add(client, team["hr"], team["rows"]["reader"])
    await say(client, team["reader"], task, "done")
    there = (await seen(client, boss))[task["title"]]
    assert not any(there[name] for name in ("is_mine", "is_lead", "my_turn", "can_update", "can_confirm", "can_reopen", "can_edit"))
    assert team["rows"]["reader"] in await people(client, boss) and await waiting(client, boss) == 0
    noted = await call(client, boss, "POST", f"/tasks/{task['id']}/comments", {"text": "Thank you, when will it be online?"}, 201)
    assert noted["notes"][-1]["text"].startswith("Thank you") and noted["status"] == "done"

    await rule(client, boss, task, expect=403)
    await rule(client, boss, task, confirm=False, text="No", expect=403)
    await say(client, boss, task, "in_progress", expect=403)
    await call(client, boss, "PATCH", f"/tasks/{task['id']}", {"title": "Other"}, 403)
    await call(client, boss, "DELETE", f"/tasks/{task['id']}", expect=403)
    await add(client, boss, team["rows"]["reader"], expect=403)
    await add(client, boss, boss["row"], title="My own")


async def test_management_can_be_someones_lead(client, team, boss):  # noqa: F811
    """The executive director leads the department heads. For them it is a lead like any other."""
    await change(client, team["hr"], team["rows"]["head"], reports_to=boss["row"])
    task = await add(client, boss, team["rows"]["head"])
    await say(client, team["head"], task, "done")
    assert await waiting(client, boss) == 1
    assert (await rule(client, boss, task))["status"] == "confirmed"


async def test_only_it_gives_the_management_role(client, team, bodies, boss):  # noqa: F811
    new = {"full_name": "Ada Obi", "email": "ada.ida@example.com", "role": "management"}
    await call(client, team["hr"], "POST", "/people", new, 403)
    await call(client, team["it"], "POST", "/people", {**new, "org_id": bodies["ghfc"]}, 422)
    added = await call(client, team["it"], "POST", "/people", new, 201)
    assert added["code"] and added["org_id"] is None
    await call(client, team["it"], "PATCH", f"/people/{team['rows']['reader']}", {"role": "management"}, 400)
    await call(client, team["hr"], "POST", f"/people/{added['id']}/code", expect=403)  # or HR could sign in as them
    assert (await call(client, team["it"], "POST", f"/people/{added['id']}/code"))["code"]


# ── The dashboard ────────────────────────────────────────────────────────────

async def test_who_opens_the_dashboard(client, team, boss):  # noqa: F811
    voche_admin = await person(client, "vocheadmin", "other", "admin")
    for who in (team["it"], team["head"], team["writer"], team["reader"], voche_admin):
        assert not (await call(client, who, "GET", "/me"))["sees_records"]
        await call(client, who, "GET", "/dashboard", expect=403)
        await export(client, who, "what=people", 403)
    await call(client, team["guest"], "GET", "/dashboard", expect=401)
    for who in (team["hr"], boss):
        assert len((await call(client, who, "GET", "/dashboard"))["people"]) == 6


async def test_it_counts_each_task_once(client, team, policy, boss):  # noqa: F811
    writer, head, row = team["writer"], team["head"], team["rows"]["writer"]
    assert counts(await shown(client, boss, row)) == [0, 0, 0, 0, 0]
    await add(client, writer, row, title="My own")  # doesn't count
    tasks = {name: await add(client, head, row, title=name) for name in ("fine", "stuck", "late", "stuck and late", "done", "confirmed")}
    await say(client, writer, tasks["fine"], "in_progress")
    for name in ("stuck", "stuck and late"):
        await say(client, writer, tasks[name], "blocked", "Waiting for the printer")
    for name in ("done", "confirmed"):
        await say(client, writer, tasks[name], "done")
    await rule(client, head, tasks["confirmed"])
    await sql("UPDATE staff_tasks SET due_date = CURRENT_DATE - 5 WHERE title LIKE '%late' OR title = 'done'")
    entry = await shown(client, boss, row)
    assert counts(entry) == [1, 1, 2, 1, 1]
    assert (entry["department_name"], entry["lead_name"], entry["body_name"]) == ("Policy", "Head Óladóttir", "GHFC")
    assert counts(await shown(client, boss, team["rows"]["reader"])) == [0, 0, 0, 0, 0]


async def test_where_people_are_with_their_agreement(client, team, policy, boss):  # noqa: F811
    writer, row, rows = team["writer"], team["rows"]["writer"], team["rows"]

    async def now(row=row):
        entry = await shown(client, boss, row)
        return entry["agreement_status"], entry["agreement_stuck"]

    assert await now() == ("not_started", False)
    assert await now(boss["row"]) == (None, False)  # management doesn't need one
    await sql("UPDATE staff_access SET created_at = NOW() - INTERVAL '20 days'")
    await change(client, team["hr"], row, start_date=day(-3), end_date=None)
    assert await now() == ("not_started", False)  # started three days ago
    assert await now(rows["reader"]) == ("not_started", True)

    agreement = await signed(client, team)
    assert await now() == ("waiting_for_lead", False)
    await sql("UPDATE staff_agreements SET updated_at = NOW() - INTERVAL '15 days'")
    entry = await shown(client, boss, row)
    assert (entry["agreement_status"], entry["agreement_stuck"], entry["agreement_since"]) == ("waiting_for_lead", True, day(-15))

    await decide(client, team["head"], agreement)
    assert await now() == ("waiting_for_hr", False)
    await decide(client, team["hr"], agreement)
    await sql("UPDATE staff_agreements SET updated_at = NOW() - INTERVAL '40 days'")
    assert await now() == ("approved", False)
    # New goals: the approved agreement holds until these are signed
    await start(client, writer, row)
    assert await now() == ("approved", False)


async def test_who_joins_and_leaves(client, team, bodies, policy, boss):  # noqa: F811
    hr, row = team["hr"], team["rows"]["writer"]
    for start_on, end_on, joining, leaving in (
        (day(31), None, None, None), (day(30), None, "soon", None), (day(0), day(30), "new", "soon"), (day(-30), day(31), "new", None),
        (day(-31), day(0), None, "soon"), (day(-90), day(-1), None, "ended"), (None, None, None, None),
    ):
        await change(client, hr, row, start_date=start_on, end_date=end_on)
        entry = await shown(client, boss, row)
        assert (entry["joining"], entry["leaving"]) == (joining, leaving), (start_on, end_on)

    async def left():
        return [(p["staff_id"], p["left_on"]) for p in (await call(client, boss, "GET", "/dashboard"))["left"]]

    assert await left() == []
    await change(client, hr, row, start_date=day(-90), end_date=day(-10))
    for who in (row, team["rows"]["reader"]):
        await call(client, team["it"], "PATCH", f"/people/{who}", {"is_active": False})
    assert await left() == [(team["rows"]["reader"], day(0)), (row, day(-10))]  # not writer's later switch, their contract had ended
    assert row not in {p["staff_id"] for p in (await call(client, boss, "GET", "/dashboard"))["people"]}
    await sql("UPDATE staff_access SET updated_at = NOW() - INTERVAL '31 days' WHERE id = $1", team["rows"]["reader"])
    assert await left() == [(row, day(-10))]


async def test_who_has_not_checked_in(client, team, policy, boss):  # noqa: F811
    row = team["rows"]["writer"]
    assert (await shown(client, boss, row))["next_checkin_on"] is None
    await add(client, team["head"], row)
    entry = await shown(client, boss, row)
    assert (entry["next_checkin_on"], entry["checkin_due"]) == (day(14), False)
    await sql("UPDATE staff_tasks SET created_at = NOW() - INTERVAL '16 days'")
    entry = await shown(client, boss, row)
    assert (entry["next_checkin_on"], entry["checkin_due"], entry["last_checkin_at"]) == (day(-2), True, None)


async def test_the_files(client, team, bodies, policy, boss):  # noqa: F811
    row = team["rows"]["writer"]
    other = await on_the_list(await staff_login("other"), "viewer", bodies["phcc"])
    await add(client, team["head"], row, title="=SUM(A1)", details="Zürich, then Genève")
    await add(client, team["writer"], row, title="My own")
    await add(client, team["hr"], other, title="Elsewhere")

    everyone = await export(client, boss, "what=people")
    assert len(everyone) == 7
    writer = next(p for p in everyone if p["Email"] == team["writer"]["email"])
    assert (writer["Contract"], writer["Start date"], writer["Agreement"], writer["Tasks on track"], writer["Check-in is late"]) == (
        "Volunteer", CONTRACT["start_date"], "Not started", "1", "No")
    ghfc = await export(client, boss, f"what=people&org_id={bodies['ghfc']}")
    assert {p["Body"] for p in ghfc} == {"GHFC"} and len(ghfc) == 3

    tasks = await export(client, team["hr"], "what=tasks")
    assert {t["Task"] for t in tasks} == {"'=SUM(A1)", "Elsewhere"}  # never what people wrote for themselves, and no formulas
    mine = await export(client, boss, f"what=tasks&org_id={bodies['ghfc']}")
    assert [(t["Task"], t["Details"], t["From"], t["Status"], t["Late"]) for t in mine] == [("'=SUM(A1)", "Zürich, then Genève", "Lead or HR", "Not started", "No")]
    await export(client, boss, "what=contracts", 422)

    logged = await sql("SELECT metadata FROM audit_logs WHERE action = 'staff.dashboard_exported' ORDER BY created_at", fetch="fetch")
    found = [json.loads(r["metadata"]) if isinstance(r["metadata"], str) else r["metadata"] for r in logged]
    assert [(m["what"], m["body"], m["rows"]) for m in found] == [
        ("people", "All bodies", 7), ("people", "GHFC", 3), ("tasks", "All bodies", 2), ("tasks", "GHFC", 1)]
    assert all(m["staff_login"] for m in found)
