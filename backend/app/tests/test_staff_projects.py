"""The projects of the staff (migration 033): who starts, sees, changes and removes them, how they are going, their tasks, and where else they show."""
from datetime import timedelta

import pytest

from app.tests.test_staff_agreements import own_names  # noqa: F401 (fixture)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, counts, day, export, shown  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_emails import MONDAY, lines, morning, outbox  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import last_day, theirs
from app.tests.test_staff_meetings import logged, named, seen  # noqa: F401 (fixture)
from app.tests.test_staff_news import others  # noqa: F401 (fixture)
from app.tests.test_staff_tasks import rule, say
from app.tests.test_verifications import sql

FIELDS = ("title", "details", "department_id", "deadline", "link")


@pytest.fixture
def start(client, bodies):  # noqa: F811
    """A project of GHFC, unless it says something else."""
    async def begin(who, leads, title="Website", expect=201, **more):
        return await call(client, who, "POST", "/projects", {"org_id": bodies["ghfc"], "title": title, "leads": leads, **more}, expect)
    return begin


async def overview(client, who):
    return await call(client, who, "GET", "/projects")


async def titles(client, who):
    return [p["title"] for p in (await overview(client, who))["projects"]]


async def read(client, who, project, expect=200):
    return await call(client, who, "GET", f"/projects/{project['id']}", expect=expect)


async def edit(client, who, project, expect=200, **changes):
    before = {"leads": [p["staff_id"] for p in project["people"] if p["leads"]], "team": [p["staff_id"] for p in project["people"] if not p["leads"]]}
    return await call(client, who, "PUT", f"/projects/{project['id']}", {**{name: project[name] for name in FIELDS}, **before, **changes}, expect)


async def tell(client, who, project, stage="running", health="green", text=None, expect=201):
    return await call(client, who, "POST", f"/projects/{project['id']}/updates", {"stage": stage, "health": health, "text": text}, expect)


async def remove(client, who, project, expect=204):
    await call(client, who, "DELETE", f"/projects/{project['id']}", expect=expect)


async def give(client, who, project, row, title="Draw the pages", due=None, expect=201):
    return await call(client, who, "POST", f"/projects/{project['id']}/tasks", {"staff_id": row, "title": title, "due_date": due or day(7)}, expect)


def may(project):
    return project["can_edit"], project["can_remove"]


# ── Who starts, sees, changes and removes them ───────────────────────────────

async def test_who_starts_one_and_who_sees_it(client, team, bodies, policy, boss, others, start):  # noqa: F811
    rows, stranger = team["rows"], others["stranger"]
    first = await start(team["head"], [rows["reader"]], " Website ", team=[rows["writer"], rows["reader"]], department_id=policy["id"],
                        details="A better site", deadline=day(40), link="https://example.com/folder")
    assert (first["title"], first["body_name"], first["department_name"], first["deadline"], first["author_name"]) == ("Website", "GHFC", "Policy", day(40), "Head Óladóttir")
    assert (first["stage"], first["health"], first["updates"], first["items"], first["tasks"]) == ("planned", "green", [], [], 0)
    assert [(p["full_name"], p["leads"]) for p in first["people"]] == [("Reader Óladóttir", True), ("Writer Óladóttir", False)]
    for who in (team["writer"], others["project"], others["teamlead"], team["hr"], team["it"], boss):  # an editor, leads, and those for all bodies
        await start(who, [rows["reader"]], "Of GHFC")
    for who in (team["reader"], stranger):
        await start(who, [rows["reader"]], expect=403)
    for who in (team["head"], team["writer"]):
        await start(who, [rows["reader"]], expect=403, org_id=None)
        await start(who, [stranger["row"]], expect=403, org_id=bodies["phcc"])
    for who in (team["hr"], team["it"], boss):
        await start(who, [stranger["row"], rows["writer"]], "Of all bodies", org_id=None)

    everyone, ours = ["Of all bodies"] * 3, ["Of GHFC"] * 6
    for who in (team["hr"], team["it"], boss, team["head"], team["writer"], team["reader"], others["project"], others["teamlead"]):
        assert await titles(client, who) == ["Website", *everyone, *ours]  # by deadline. Also those of other departments
    assert await titles(client, stranger) == everyone
    await read(client, stranger, first, expect=404)
    assert (await client.get("/api/v1/staff/projects")).status_code == 401
    await call(client, team["guest"], "GET", "/projects", expect=401)
    # Someone who works on it still sees it when they work for another body now
    await sql("UPDATE staff_access SET org_id = $2 WHERE id = $1", rows["writer"], bodies["phcc"])
    assert await titles(client, team["writer"]) == ["Website", *everyone]


async def test_the_places_someone_can_choose(client, team, bodies, boss, others):  # noqa: F811
    async def places(who):
        return [p["body_name"] for p in (await overview(client, who))["places"]]
    assert await places(team["hr"]) == await places(boss) == [None, "GHFC", "PHCC"]
    for who in (team["head"], team["writer"], others["project"], others["teamlead"]):
        assert await places(who) == ["GHFC"]
    assert await places(team["reader"]) == await places(others["stranger"]) == []


async def test_who_changes_and_who_removes_it(client, team, bodies, policy, boss, others, start):  # noqa: F811
    rows, reader = team["rows"], team["reader"]
    website = await start(team["writer"], [rows["reader"]], team=[rows["it"]])
    assert may(await read(client, reader, website)) == (True, False)  # a viewer who leads it. It doesn't disappear by itself
    for who in (team["head"], team["writer"], others["project"], others["teamlead"], team["hr"], team["it"], boss):
        assert may(await read(client, who, website)) == (True, True)
    changed = await edit(client, reader, website, title="New website", department_id=policy["id"], team=[rows["writer"]])
    assert (changed["title"], changed["department_name"], [p["full_name"].split()[0] for p in changed["people"]]) == ("New website", "Policy", ["Reader", "Writer"])
    assert changed["edited_at"] and changed["updates"] == []
    await remove(client, reader, website, expect=403)

    other = await start(team["hr"], [rows["writer"]], "Of all", org_id=None, team=[rows["reader"]])
    assert may(await read(client, reader, other)) == (False, False)  # works on it, but doesn't lead it
    assert may(await read(client, team["head"], other)) == (False, False)  # not for all bodies
    assert may(await read(client, team["writer"], other)) == (True, False)
    for who in (reader, team["head"]):
        await edit(client, who, other, expect=403, title="Mine now")
        await tell(client, who, other, expect=403)
        await give(client, who, other, rows["writer"], expect=403)
        await remove(client, who, other, expect=403)
    await edit(client, others["stranger"], website, expect=404)

    await sql("UPDATE staff_access SET role = 'viewer' WHERE id = $1", rows["writer"])
    assert may(await read(client, team["writer"], website)) == (True, True)  # they started it
    await remove(client, team["writer"], website)
    await read(client, team["head"], website, expect=404)
    assert await logged("staff.project_added") == [{"project": "Website", "body": "GHFC"}, {"project": "Of all", "body": "All bodies"}]
    assert await logged("staff.project_changed") == [{"project": "New website", "body": "GHFC"}]
    assert await logged("staff.project_removed") == [{"project": "New website", "body": "GHFC"}]


async def test_who_can_work_on_it(client, team, bodies, boss, others, named, start):  # noqa: F811
    async def choices(who, query="", expect=200):
        found = await call(client, who, "GET", f"/projects/people?{query}", expect=expect)
        return {p["full_name"].split()[0]: (p["works_there"], p["is_me"]) for p in found} if expect == 200 else None
    rows, ghfc = team["rows"], f"org_id={bodies['ghfc']}"
    found = await choices(team["writer"], ghfc)
    assert (found["Reader"], found["Writer"], found["Hr"]) == ((True, False), (True, True), (False, False)) and len(found) == 8
    assert len(await choices(team["hr"])) == 9  # everyone
    await choices(team["reader"], ghfc, expect=403)
    await choices(team["writer"], expect=403)

    await start(team["head"], [others["stranger"]["row"]], expect=400)
    website = await start(team["head"], [rows["reader"]], team=[rows["writer"]])
    assert await choices(team["reader"], f"project_id={website['id']}") == {**found, "Writer": (True, False), "Reader": (True, True)}  # its lead chooses too
    await choices(others["stranger"], f"project_id={website['id']}", expect=404)
    await edit(client, team["reader"], website, expect=400, team=[others["stranger"]["row"]])
    # Someone who works for another body now can stay. Those who have left don't count any more
    await sql("UPDATE staff_access SET org_id = $2 WHERE id = $1", rows["writer"], bodies["phcc"])
    assert len((await edit(client, team["head"], website, title="Still both"))["people"]) == 2
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", rows["reader"])
    left = await read(client, team["head"], website)
    assert [(p["full_name"], p["leads"]) for p in left["people"]] == [("Writer Óladóttir", False)]


async def test_what_the_form_accepts(client, team, bodies, policy, start):  # noqa: F811
    lead = [team["rows"]["reader"]]
    for wrong in ({"title": " "}, {"deadline": "1999-01-01"}, {"link": "javascript:alert(1)"}, {"details": "x" * 5001}, {"stage": "lost"}):
        await start(team["head"], lead, **{"title": "Website", "expect": 422, **wrong})
    await start(team["head"], [], expect=422)  # someone has to lead it
    clinic = await call(client, team["hr"], "POST", "/departments", {"org_id": bodies["phcc"], "name": "Clinics"}, 201)
    await start(team["head"], lead, expect=400, department_id=clinic["id"])
    await start(team["hr"], lead, expect=400, department_id=policy["id"], org_id=None)
    assert (await start(team["head"], lead, details="", link=""))["details"] is None
    assert (await start(team["head"], lead, stage="running"))["stage"] == "running"


# ── How it is going ──────────────────────────────────────────────────────────

async def test_the_lead_says_how_it_is_going(client, team, boss, start):  # noqa: F811
    lead = team["reader"]
    website = await start(team["head"], [team["rows"]["reader"]])
    assert (await tell(client, lead, website))["stage"] == "running"  # on track: nothing to explain
    for health in ("amber", "red"):
        assert "what is wrong" in str(await tell(client, lead, website, health=health, text=" ", expect=400))
    for stage in ("on_hold", "stopped"):
        assert "why" in str(await tell(client, lead, website, stage, expect=400))
    await tell(client, lead, website, health="purple", expect=422)
    red = await tell(client, lead, website, health="red", text="The designer left. We need someone for two weeks")
    assert (red["health"], red["update_text"], red["updated_by_name"]) == ("red", "The designer left. We need someone for two weeks", "Reader Óladóttir")
    row = next(p for p in (await overview(client, boss))["projects"])
    assert (row["health"], row["update_text"]) == ("red", "The designer left. We need someone for two weeks")
    await tell(client, team["head"], website, "on_hold", "amber", "Until January")
    await tell(client, lead, website, "on_hold", "green")  # it was on hold already
    done = await tell(client, lead, website, "finished", "red", "It is live")
    assert (done["stage"], done["health"], done["update_text"]) == ("finished", "green", "It is live")  # the colour says nothing any more
    assert [(u["stage"], u["health"], u["author_name"].split()[0]) for u in done["updates"]] == [
        ("finished", "green", "Reader"), ("on_hold", "green", "Reader"), ("on_hold", "amber", "Head"), ("running", "red", "Reader"), ("running", "green", "Reader")]
    log = await logged("staff.project_updated")
    assert log[1] == {"project": "Website", "body": "GHFC", "stage": "running", "health": "red"} and len(log) == 5


async def test_a_new_deadline_is_in_the_story(client, team, start):  # noqa: F811
    lead = team["reader"]
    website = await start(team["head"], [team["rows"]["reader"]], deadline="2027-03-01")
    await tell(client, lead, website, text="We have begun")
    moved = await edit(client, lead, website, deadline="2027-04-15")
    assert (moved["updates"][0]["text"], moved["updates"][0]["stage"], moved["updates"][0]["health"]) == ("New deadline: 15 Apr 2027 (it was 01 Mar 2027)", None, None)
    assert moved["update_text"] == "We have begun"  # that is not how it is going
    assert (await edit(client, lead, moved, deadline=None))["updates"][0]["text"] == "No deadline any more (it was 15 Apr 2027)"
    assert (await edit(client, lead, moved, deadline="2027-05-01"))["updates"][0]["text"] == "New deadline: 01 May 2027"


async def test_when_it_waits_for_its_leads(client, team, start):  # noqa: F811
    lead, row = team["reader"], team["rows"]["reader"]

    async def state(project):
        found = await read(client, lead, project)
        assert (await call(client, lead, "GET", "/me"))["projects_waiting"] == found["waiting"]
        return found["passed"], found["quiet"], found["waiting"]
    website = await start(team["head"], [row], team=[team["rows"]["writer"]], deadline=day(1), stage="running")
    assert await state(website) == (False, False, False)
    await sql("UPDATE staff_projects SET deadline = CURRENT_DATE - 2 WHERE id = $1", website["id"])
    assert await state(website) == (True, False, True)
    assert not (await read(client, team["writer"], website))["waiting"]  # works on it, but doesn't lead it
    assert (await call(client, team["writer"], "GET", "/me"))["projects_waiting"] == 0
    await edit(client, lead, website, deadline=day(20))
    assert await state(website) == (False, False, False)

    await sql("UPDATE staff_projects SET created_at = NOW() - INTERVAL '40 days' WHERE id = $1", website["id"])
    assert await state(website) == (False, True, True)  # a new deadline is not an update
    await tell(client, lead, website)
    assert await state(website) == (False, False, False)
    await sql("UPDATE staff_project_updates SET created_at = NOW() - INTERVAL '40 days'")
    assert await state(website) == (False, True, True)
    await sql("UPDATE staff_projects SET stage = 'on_hold' WHERE id = $1", website["id"])
    assert await state(website) == (False, False, False)  # nothing happens, and everyone knows it
    await sql("UPDATE staff_projects SET stage = 'finished', deadline = CURRENT_DATE - 2 WHERE id = $1", website["id"])
    assert await state(website) == (False, False, False)


# ── Its tasks ────────────────────────────────────────────────────────────────

async def test_a_task_of_a_project_is_a_task_of_the_person(client, team, boss, policy, others, start):  # noqa: F811
    rows, lead = team["rows"], team["reader"]
    website = await start(team["head"], [rows["reader"]], team=[rows["writer"], others["teamlead"]["row"]])
    website = await give(client, lead, website, rows["writer"], " Draw the pages ")
    item = website["items"][0]
    assert (item["title"], item["full_name"], item["due_date"], item["status"], item["is_mine"], item["can_open"]) == (
        "Draw the pages", "Writer Óladóttir", day(7), "not_started", False, True)
    task = (await seen(client, team["writer"]))[0]
    assert (task["id"], task["kind"], task["project_id"], task["project_title"], task["assigned_by_name"]) == (item["id"], "project", website["id"], "Website", "Reader Óladóttir")
    assert task["can_update"] and not task["can_edit"] and not task["shared"]

    # Those who work on it open and comment it, but it isn't on their own list
    path = f"/tasks/{item['id']}"
    for who in (lead, others["teamlead"]):
        assert await seen(client, who) == []
        assert not (await call(client, who, "GET", path))["can_edit"]
        await call(client, who, "POST", f"{path}/comments", {"text": "Looks good"}, 201)
        await say(client, who, item, "done", expect=403)
    # The others of the body only see what it is, and how far
    assert not (await read(client, others["project"], website))["items"][0]["can_open"]
    await call(client, others["project"], "GET", path, expect=404)

    done = await say(client, team["writer"], task, "done")
    assert done["finished"] and not done["can_confirm"]
    await rule(client, team["head"], task, expect=409)  # nobody confirms it
    found = await read(client, lead, website)
    assert (found["tasks"], found["tasks_done"], found["items"][0]["status"]) == (1, 1, "done")
    assert counts(await shown(client, boss, rows["writer"])) == [0, 0, 0, 0, 1]
    assert await logged("staff.task_assigned") == [{"body": "GHFC"}]


async def test_giving_changing_and_removing_its_tasks(client, team, start):  # noqa: F811
    rows, lead = team["rows"], team["reader"]
    website = await start(team["head"], [rows["reader"]], team=[rows["writer"]])
    await give(client, lead, website, rows["head"], expect=400)  # doesn't work on it
    await give(client, lead, website, rows["writer"], due=day(-3), expect=400)
    await give(client, lead, website, rows["writer"], title=" ", expect=422)
    await give(client, team["writer"], website, rows["writer"], expect=201)  # an editor of the body
    item = (await read(client, lead, website))["items"][0]
    path = f"/projects/{website['id']}/tasks/{item['id']}"
    changed = await call(client, lead, "PUT", path, {"title": "Draw them again", "due_date": day(9)})
    assert (changed["items"][0]["title"], changed["items"][0]["due_date"]) == ("Draw them again", day(9))
    assert (await call(client, team["writer"], "GET", f"/tasks/{item['id']}"))["notes"][0]["text"].startswith("New due date")
    other = await start(team["head"], [rows["reader"]], "Other")
    assert "This task is not there" in str(await call(client, lead, "DELETE", f"/projects/{other['id']}/tasks/{item['id']}", expect=404))
    await say(client, team["writer"], item, "done")
    await call(client, lead, "DELETE", path, expect=409)
    await say(client, team["writer"], item, "in_progress")
    assert (await call(client, lead, "DELETE", path))["items"] == []
    assert await logged("staff.task_removed") == [{"body": "GHFC", "kind": "project"}]

    kept = (await give(client, lead, website, rows["writer"], "Stays"))["items"][0]
    await tell(client, lead, website, "finished")
    await give(client, lead, website, rows["writer"], expect=409)  # it is over
    await remove(client, team["head"], website)
    task = (await seen(client, team["writer"]))[0]
    assert (task["id"], task["kind"], task["project_id"], task["project_title"]) == (kept["id"], "project", None, None)
    await call(client, lead, "GET", f"/tasks/{kept['id']}", expect=404)
    assert (await say(client, team["writer"], task, "done"))["finished"]


# ── Where else they show ─────────────────────────────────────────────────────

async def test_the_deadline_is_in_the_calendar_of_those_who_work_on_it(client, team, start):  # noqa: F811
    async def on_mine(who):
        entries = (await call(client, who, "GET", f"/calendar?first={day(0)}&last={day(30)}"))["entries"]
        return [(e["title"], e["day"], e["id"]) for e in entries if e["kind"] == "project"]
    website = await start(team["head"], [team["rows"]["reader"]], team=[team["rows"]["writer"]], deadline=day(10))
    await start(team["head"], [team["rows"]["reader"]], "Next year", deadline=day(60))
    await start(team["head"], [team["rows"]["reader"]], "Some day")
    for who in (team["reader"], team["writer"]):
        assert await on_mine(who) == [("Website", day(10), website["id"])]
    assert await on_mine(team["head"]) == []
    await tell(client, team["reader"], website, "stopped", text="No money")
    assert await on_mine(team["reader"]) == []


async def test_the_reminders_in_the_morning_email(client, team, outbox, start):  # noqa: F811
    """Two weeks before, again when it is close, when it has passed, and when nobody has said anything for a month."""
    deadline = MONDAY + timedelta(days=21)
    website = await start(team["head"], [team["rows"]["reader"]], team=[team["rows"]["writer"]], deadline=deadline.isoformat(), stage="running")

    async def on(when):
        emails = await morning(outbox, when)
        assert set(emails) <= {"reader"}  # its lead, not the others who work on it
        return lines(emails["reader"]) if emails else []
    assert await on(MONDAY) == []
    [line] = await on(MONDAY + timedelta(days=7))
    assert line.startswith("The deadline of the project “Website” is on Monday ")
    assert await on(MONDAY + timedelta(days=8)) == []  # they know
    [line] = await on(deadline - timedelta(days=3))
    assert line.startswith("The deadline of the project “Website” is on Monday ")
    [line] = await on(deadline + timedelta(days=1))
    assert line.startswith("The deadline of the project “Website” was ") and line.endswith("Say that it is finished, or choose a new one.")
    await edit(client, team["reader"], website, deadline=None)
    await sql("UPDATE staff_projects SET created_at = NOW() - INTERVAL '40 days' WHERE id = $1", website["id"])
    [line] = await on(deadline + timedelta(days=2))
    assert line.startswith("The last update of the project “Website” was ") and line.endswith("Say how it is going now.")
    await tell(client, team["reader"], website)
    assert await on(deadline + timedelta(days=3)) == []


async def test_the_projects_as_a_file(client, team, bodies, boss, others, start):  # noqa: F811
    rows = team["rows"]
    website = await start(team["head"], [rows["reader"], rows["writer"]], "=Website", deadline=day(5), details="A better site")
    await tell(client, team["reader"], website, health="amber", text="A bit late")
    await tell(client, team["head"], await start(team["head"], [rows["reader"]], "Done"), "finished")
    await start(boss, [others["stranger"]["row"]], "Of all", org_id=None)
    found = {row["Project"]: row for row in await export(client, boss, "what=projects")}
    assert set(found) == {"'=Website", "Done", "Of all"}  # not a formula
    first = found["'=Website"]
    assert (first["Body"], first["Leads"], first["Stage"], first["How it goes"], first["Deadline"], first["Deadline has passed"], first["Last update"]) == (
        "GHFC", "Reader Óladóttir, Writer Óladóttir", "Running", "Amber: needs attention", day(5), "No", "A bit late")
    assert (found["Done"]["Stage"], found["Done"]["How it goes"], found["Of all"]["Body"], found["Of all"]["Stage"]) == ("Finished", "", "All bodies", "Not started")
    assert len(await export(client, boss, f"what=projects&org_id={bodies['ghfc']}")) == 2
    await export(client, team["head"], "what=projects", expect=403)


async def test_a_lead_who_leaves(client, team, start):  # noqa: F811
    """HR hears which projects need someone else, until someone else leads them too."""
    hr, row = team["hr"], team["rows"]["reader"]
    website = await start(team["head"], [row])
    await tell(client, hr, await start(team["head"], [row], "Over"), "finished")
    await start(team["head"], [row, team["rows"]["writer"]], "Has another")
    await last_day(client, hr, row, day(3))
    assert (await theirs(client, hr, row))["steps"]["successor"]["details"] == "Someone else is needed for the project Website."
    await edit(client, hr, website, leads=[row, team["rows"]["head"]])
    assert "successor" not in (await theirs(client, hr, row))["steps"]
