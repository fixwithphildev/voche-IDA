"""Tasks and check-ins (migration 022): who sees them, who says how they are going and who confirms."""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.services.staff_task_service import _next_checkin
from app.tests.test_staff_agreements import TEXT, decide, own_names, signed  # noqa: F401 (fixtures)
from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_verifications import person, sql

SOON, LATER = [(date.today() + timedelta(days=days)).isoformat() for days in (30, 90)]
AGES_AGO = (date.today() - timedelta(days=40)).isoformat()


async def seen(client, who):
    return {t["title"]: t for t in (await call(client, who, "GET", "/tasks"))["tasks"]}


async def people(client, who):
    return {p["staff_id"]: p for p in (await call(client, who, "GET", "/tasks"))["people"]}


async def waiting(client, who):
    return (await call(client, who, "GET", "/me"))["tasks_waiting"]


async def add(client, who, row, title="Call the printer", expect=201, **more):
    return await call(client, who, "POST", "/tasks", {"staff_id": row, "title": title, "due_date": SOON, **more}, expect)


async def say(client, who, task, status, text=None, expect=200):
    return await call(client, who, "POST", f"/tasks/{task['id']}/status", {"status": status, "text": text}, expect)


async def rule(client, who, task, confirm=True, text=None, expect=200):
    return await call(client, who, "POST", f"/tasks/{task['id']}/decision", {"confirm": confirm, "text": text}, expect)


async def approved(client, team):  # noqa: F811
    """writer's agreement, signed by everyone. Gives back writer's tasks."""
    agreement = await signed(client, team)
    await decide(client, team["head"], agreement)
    assert not await seen(client, team["writer"])  # only once HR has approved it
    await decide(client, team["hr"], agreement)
    return await seen(client, team["writer"])


@pytest.fixture
async def colleague(client, team, bodies, policy):  # noqa: F811
    """Works in the same department as writer."""
    who = await staff_login("colleague")
    row = await on_the_list(who, "viewer", bodies["ghfc"])
    await change(client, team["hr"], row, department_id=policy["id"])
    return {**who, "row": row}


# ── From the agreement to a confirmed task ───────────────────────────────────

async def test_deliverables_become_tasks_and_the_lead_confirms_them(client, team, policy):  # noqa: F811
    writer, head = team["writer"], team["head"]
    tasks = await approved(client, team)
    assert list(tasks) == [d["what"] for d in TEXT["deliverables"]]
    brief = tasks["A brief on malaria funding"]
    assert (brief["kind"], brief["status"], brief["details"], brief["due_date"]) == (
        "deliverable", "not_started", "It is on the website", TEXT["deliverables"][0]["target_date"])
    assert brief["shared"] and brief["is_mine"] and brief["can_update"] and not brief["can_edit"] and not brief["can_confirm"]

    await say(client, writer, brief, "in_progress")
    await say(client, writer, brief, "blocked", expect=400)  # has to say by what
    await say(client, writer, brief, "blocked", "I need the figures of 2026")
    assert await waiting(client, head) == 0
    done = await say(client, writer, brief, "done", "It went online today")
    assert done["status"] == "done" and done["done_at"] and done["can_update"]
    await rule(client, writer, brief, expect=403)  # not their own
    assert await waiting(client, head) == 1 and (await seen(client, head))[brief["title"]]["my_turn"]

    await rule(client, head, brief, confirm=False, text="  ", expect=422)
    back = await rule(client, head, brief, confirm=False, text="The link does not work")
    assert back["status"] == "in_progress" and not back["done_at"]
    await rule(client, head, brief, expect=409)  # nothing to confirm now
    await say(client, writer, brief, "done")
    final = await rule(client, head, brief)
    assert final["status"] == "confirmed" and final["confirmed_by_name"] == final["lead_name"] and final["confirmed_at"] and final["done_at"]
    assert [(n["status"], n["text"]) for n in final["notes"]] == [
        ("in_progress", None), ("blocked", "I need the figures of 2026"), ("done", "It went online today"),
        ("in_progress", "The link does not work"), ("done", None), ("confirmed", None)]
    assert all(n["author_name"] for n in final["notes"])

    # That is the end of it, unless it was confirmed too soon
    assert "has confirmed" in (await say(client, writer, brief, "in_progress", expect=409))["detail"]
    await call(client, head, "PATCH", f"/tasks/{brief['id']}", {"due_date": LATER}, 409)
    again = await rule(client, team["hr"], brief, confirm=False, text="It is the old version")
    assert again["status"] == "in_progress" and not again["confirmed_at"] and not again["confirmed_by_name"]


async def test_hr_confirms_when_there_is_no_lead(client, team, bodies, policy):  # noqa: F811
    task = await add(client, team["hr"], team["rows"]["reader"])
    await say(client, team["reader"], task, "done")
    assert await waiting(client, team["hr"]) == 1
    # With a lead it waits for them. HR can still do it
    await change(client, team["hr"], team["rows"]["reader"], department_id=policy["id"])
    assert (await waiting(client, team["hr"]), await waiting(client, team["head"])) == (0, 1)
    assert (await rule(client, team["hr"], task))["status"] == "confirmed"


# ── Own and assigned tasks ───────────────────────────────────────────────────

async def test_who_can_add_a_task_for_whom(client, team, colleague):  # noqa: F811
    rows, writer, head = team["rows"], team["writer"], team["head"]
    own = await add(client, writer, rows["writer"], "Tidy the folder", details="  ")
    given = await add(client, head, rows["writer"], "Book the room", details="For 20 people")
    assert (own["kind"], own["details"], own["assigned_by_name"]) == ("own", None, None)
    assert (given["kind"], given["assigned_by_name"]) == ("assigned", given["lead_name"])
    assert (await add(client, team["hr"], rows["writer"], "Read the handbook"))["kind"] == "assigned"
    for who, row in ((writer, rows["head"]), (writer, colleague["row"]), (head, rows["reader"]), (team["it"], rows["writer"])):
        await add(client, who, row, expect=403)
    await add(client, writer, rows["writer"], due_date=AGES_AGO, expect=400)
    await add(client, writer, rows["writer"], title="   ", expect=422)
    # A VOCHE account doesn't prove whose address it is
    admin = await person(client, "namesake", "other", "admin")
    await sql("UPDATE users SET email = $2 WHERE id = $1", admin["id"], writer["email"])
    await add(client, admin, rows["writer"], expect=403)
    assert not await seen(client, admin) and await waiting(client, admin) == 0

    # An own task is finished when the person says so
    await say(client, writer, own, "done")
    await rule(client, head, own, expect=409)
    assert await waiting(client, head) == 0


async def test_who_can_change_and_remove_a_task(client, team, policy):  # noqa: F811
    rows, writer, head = team["rows"], team["writer"], team["head"]
    own, given = await add(client, writer, rows["writer"], "Tidy the folder"), await add(client, head, rows["writer"], "Book the room")
    await call(client, head, "PATCH", f"/tasks/{own['id']}", {"title": "Other"}, 403)
    await call(client, writer, "PATCH", f"/tasks/{given['id']}", {"due_date": LATER}, 403)
    await call(client, writer, "DELETE", f"/tasks/{given['id']}", expect=403)
    changed = await call(client, writer, "PATCH", f"/tasks/{own['id']}", {"title": "Tidy it all", "details": "Twice", "shared": True})
    assert (changed["title"], changed["details"], changed["shared"], changed["due_date"]) == ("Tidy it all", "Twice", True, SOON)
    assert not (await call(client, writer, "PATCH", f"/tasks/{own['id']}", {"details": ""}))["details"]
    await call(client, writer, "PATCH", f"/tasks/{own['id']}", {"due_date": AGES_AGO}, 400)

    # A new date for someone else is written down
    moved = await call(client, head, "PATCH", f"/tasks/{given['id']}", {"due_date": LATER})
    assert moved["due_date"] == LATER and "New due date" in moved["notes"][-1]["text"]
    # Of a deliverable, only the date
    brief = (await approved_for(client, team))["A brief on malaria funding"]
    await call(client, head, "PATCH", f"/tasks/{brief['id']}", {"title": "Something easier"}, 400)
    assert (await call(client, head, "PATCH", f"/tasks/{brief['id']}", {"due_date": LATER}))["due_date"] == LATER

    await call(client, writer, "DELETE", f"/tasks/{own['id']}", expect=204)
    await call(client, head, "DELETE", f"/tasks/{given['id']}", expect=204)
    await call(client, writer, "GET", f"/tasks/{own['id']}", expect=404)
    log = [(r["action"], json.loads(r["metadata"])) for r in await sql(
        "SELECT action, metadata FROM audit_logs WHERE action LIKE 'staff.task%' ORDER BY created_at", fetch="fetch")]
    assert [action for action, _ in log] == ["staff.task_assigned", "staff.task_date_changed", "staff.task_date_changed", "staff.task_removed"]
    assert not any("room" in str(entry) or "malaria" in str(entry) for _, entry in log)  # never what it is about


async def approved_for(client, team):  # noqa: F811
    agreement = await signed(client, team)
    for who in ("head", "hr"):
        await decide(client, team[who], agreement)
    return await seen(client, team["writer"])


# ── Who sees what ────────────────────────────────────────────────────────────

async def test_the_team_sees_what_is_shared(client, team, bodies, policy, colleague):  # noqa: F811
    rows, writer = team["rows"], team["writer"]
    deliverables = set(await approved(client, team))
    private = await add(client, writer, rows["writer"], "Tidy the folder")
    shared = await add(client, writer, rows["writer"], "Plan the visit", shared=True)
    given = await add(client, team["head"], rows["writer"], "Talk about your hours")
    everything = deliverables | {"Tidy the folder", "Plan the visit", "Talk about your hours"}
    for who in (writer, team["head"], team["hr"]):
        assert set(await seen(client, who)) == everything
    assert set(await seen(client, colleague)) == deliverables | {"Plan the visit"}
    assert not await seen(client, team["reader"]) and not await seen(client, team["it"])

    # The same lead makes a team too, also from another department
    await change(client, team["hr"], rows["reader"], reports_to=rows["head"])
    assert set(await seen(client, team["reader"])) == deliverables | {"Plan the visit"}

    # Colleagues read and comment. Nothing else, and nothing about what isn't shared
    said = await call(client, colleague, "POST", f"/tasks/{shared['id']}/comments", {"text": "I can help"}, 201)
    assert said["notes"][-1]["text"] == "I can help" and said["comments"] == 1
    assert not (said["can_update"] or said["can_edit"] or said["can_confirm"] or said["is_mine"] or said["is_lead"])
    await say(client, colleague, shared, "done", expect=403)
    await rule(client, colleague, shared, expect=403)
    await call(client, colleague, "PATCH", f"/tasks/{shared['id']}", {"title": "x"}, 403)
    await call(client, colleague, "DELETE", f"/tasks/{shared['id']}", expect=403)
    for hidden in (private, given):
        for method, path, body in (("GET", "", None), ("PATCH", "", {"title": "x"}), ("DELETE", "", None), ("POST", "/comments", {"text": "x"}),
                                   ("POST", "/status", {"status": "done"}), ("POST", "/decision", {"confirm": True})):
            await call(client, colleague, method, f"/tasks/{hidden['id']}{path}", body, 404)
    assert (await client.get(f"{STAFF}/tasks")).status_code == 401
    # When someone checked in is not for colleagues either
    assert set(await people(client, colleague)) == {colleague["row"]}
    assert set(await people(client, team["head"])) == {rows["head"], rows["writer"], rows["reader"], colleague["row"]}
    assert set(await people(client, team["hr"])) == {str(r["id"]) for r in await sql("SELECT id FROM staff_access", fetch="fetch")}

    # Someone who no longer works here: their tasks are gone from every list
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", rows["writer"])
    assert not await seen(client, colleague) and not await seen(client, team["hr"])


# ── Late tasks and check-ins ─────────────────────────────────────────────────

async def test_late_tasks_wait_for_the_person(client, team, policy):  # noqa: F811
    task = await add(client, team["writer"], team["rows"]["writer"])
    assert await waiting(client, team["writer"]) == 0
    await sql("UPDATE staff_tasks SET due_date = $1", date.today() - timedelta(days=2))
    assert (await seen(client, team["head"]))[task["title"]]["overdue"] and await waiting(client, team["writer"]) == 1
    await say(client, team["writer"], task, "done")
    assert not (await seen(client, team["head"]))[task["title"]]["overdue"] and await waiting(client, team["writer"]) == 0


async def test_a_check_in_goes_through_every_open_task(client, team, policy):  # noqa: F811
    writer, row = team["writer"], team["rows"]["writer"]
    await call(client, writer, "POST", "/tasks/checkin", {"tasks": []}, 409)
    me = (await people(client, writer))[row]
    assert not me["checkin_due"] and not me["next_checkin_on"]  # nothing to do, nothing to check

    first, second, finished = [await add(client, writer, row, title) for title in ("One", "Two", "Three")]
    await say(client, writer, finished, "done")
    assert not (await people(client, writer))[row]["checkin_due"] and await waiting(client, writer) == 0
    await sql("UPDATE staff_tasks SET created_at = NOW() - INTERVAL '15 days'")
    assert (await people(client, team["head"]))[row]["checkin_due"]
    assert (await waiting(client, writer), await waiting(client, team["head"])) == (1, 0)

    one = {"id": first["id"], "status": "in_progress", "text": "Half way"}
    for some in ([one], [one, {"id": finished["id"], "status": "done"}]):
        await call(client, writer, "POST", "/tasks/checkin", {"tasks": some}, 409)
    await call(client, writer, "POST", "/tasks/checkin", {"tasks": [one, {"id": second["id"], "status": "blocked"}]}, 400)
    assert (await seen(client, writer))["One"]["status"] == "not_started"  # all or nothing

    after = await call(client, writer, "POST", "/tasks/checkin", {"tasks": [one, {"id": second["id"], "status": "not_started"}]})
    me = next(p for p in after["people"] if p["is_mine"])
    assert me["last_checkin_at"] and not me["checkin_due"] and await waiting(client, writer) == 0
    assert me["next_checkin_on"] == (datetime.now(timezone.utc).date() + timedelta(days=14)).isoformat()
    assert {t["title"]: (t["status"], t["comments"]) for t in after["tasks"]} == {"One": ("in_progress", 1), "Two": ("not_started", 0), "Three": ("done", 0)}


async def test_hr_chooses_how_often_a_body_checks_in(client, team, bodies, policy):  # noqa: F811
    path = f"/bodies/{bodies['ghfc']}/checkins"
    for name in ("head", "writer", "reader"):
        await call(client, team[name], "PUT", path, {"every": "month"}, 403)
    await call(client, team["hr"], "PUT", path, {"every": "week"}, 422)
    assert (await call(client, team["hr"], "PUT", path, {"every": "month"}))["checkin_every"] == "month"
    assert (await people(client, team["writer"]))[team["rows"]["writer"]]["checkin_every"] == "month"
    assert await sql("SELECT COUNT(*) FROM audit_logs WHERE action = 'staff.checkins_changed'", fetch="fetchval") == 1


@pytest.mark.parametrize("every, last, opened, due", [
    ("two_weeks", None, (2026, 12, 20), date(2027, 1, 3)),
    ("two_weeks", (2026, 12, 25), (2026, 11, 1), date(2027, 1, 8)),
    ("two_weeks", (2026, 11, 1), (2026, 12, 25), date(2027, 1, 8)),  # had nothing to do in between
    ("month", (2026, 12, 1), (2026, 10, 5), date(2027, 1, 1)),
    ("month", None, (2027, 1, 31), date(2027, 2, 1)),
    ("month", None, None, None),
])
def test_when_the_next_check_in_is(every, last, opened, due):
    at = lambda day: datetime(*day, 12, tzinfo=timezone.utc) if day else None  # noqa: E731
    assert _next_checkin({"checkin_every": every, "last_checkin_at": at(last), "open_since": at(opened)}) == due


async def test_the_migration_brings_earlier_agreements_along(client, team, policy):  # noqa: F811
    before = await approved(client, team)
    await sql("DELETE FROM staff_tasks")
    migration = (Path(__file__).parents[1] / "db/migrations/022_staff_tasks.sql").read_text(encoding="utf-8")
    for _ in range(2):  # and running it twice changes nothing
        await sql(migration)
        after = await seen(client, team["writer"])
        assert {t: (v["details"], v["due_date"], v["status"], v["shared"]) for t, v in after.items()} == {
            t: (v["details"], v["due_date"], v["status"], v["shared"]) for t, v in before.items()}
