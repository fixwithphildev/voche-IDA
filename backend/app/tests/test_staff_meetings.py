"""The meeting notes of the staff (migration 032): who reads, writes and changes them, the days of a meeting on the calendar, and action items that become tasks."""
import pytest

from app.tests.test_staff_agreements import own_names  # noqa: F401 (fixture)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_calendar import MEETING
from app.tests.test_staff_calendar import add as plan
from app.tests.test_staff_calendar import edit as replan
from app.tests.test_staff_calendar import remove as unplan
from app.tests.test_staff_dashboard import boss, counts, day, export, shown  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import last_day, theirs
from app.tests.test_staff_leaving import logged as log
from app.tests.test_staff_news import others  # noqa: F401 (fixture)
from app.tests.test_staff_tasks import people as task_people
from app.tests.test_staff_tasks import rule, say
from app.tests.test_staff_tasks import seen as by_title
from app.tests.test_verifications import sql

TEXTS = ("link", "agenda", "minutes", "decisions", "guests")


@pytest.fixture
async def named(boss, others):  # noqa: F811
    """boss and the others by their own names too."""
    for name, who in (("Boss", boss), *((name.title(), who) for name, who in others.items() if name != "finance")):
        await sql("UPDATE staff_access SET full_name = $2 WHERE id = $1", who["row"], f"{name} Óladóttir")


async def logged(action):
    return [{name: value for name, value in about.items() if name != "staff_login"} for _, about in await log(action)]


async def seen(client, who):
    return list((await by_title(client, who)).values())


async def overview(client, who, search=""):
    return await call(client, who, "GET", f"/meetings{f'?search={search}' if search else ''}")


async def titles(client, who, search=""):
    return [m["title"] for m in (await overview(client, who, search))["meetings"]]


async def write(client, who, title="Team meeting", expect=201, **more):
    return await call(client, who, "POST", "/meetings", {"title": title, "held_on": day(0), **more}, expect)


async def read(client, who, notes, expect=200):
    return await call(client, who, "GET", f"/meetings/{notes['id']}", expect=expect)


async def edit(client, who, notes, expect=200, **changes):
    before = {name: notes[name] for name in ("title", "held_on", "version", *TEXTS)}
    return await call(client, who, "PUT", f"/meetings/{notes['id']}", {**before, "people": [p["staff_id"] for p in notes["people"]], **changes}, expect)


async def remove(client, who, notes, expect=204):
    await call(client, who, "DELETE", f"/meetings/{notes['id']}", expect=expect)


async def give(client, who, notes, row, title="Book the room", due=None, expect=201):
    return await call(client, who, "POST", f"/meetings/{notes['id']}/items", {"staff_id": row, "title": title, "due_date": due or day(7)}, expect)


async def readers(client, who, org_id=None, department_id=None, expect=200):
    where = "&".join(f"{name}={value}" for name, value in (("org_id", org_id), ("department_id", department_id)) if value)
    found = await call(client, who, "GET", f"/meetings/people?{where}", expect=expect)
    return [p["full_name"].split()[0] for p in found] if expect == 200 else None


async def on_calendar(client, who, on):
    return next(e for e in (await call(client, who, "GET", f"/calendar?first={on}&last={on}"))["entries"] if e["day"] == on)


# ── Who writes, reads and changes them ───────────────────────────────────────

async def test_who_writes_for_whom_and_who_reads(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc = {"org_id": bodies["ghfc"]}
    first = await write(client, team["reader"], "Of a viewer", agenda=" Budget\nHiring ", minutes="", guests="Dr Moss", link="https://example.com/slides", **ghfc)
    assert (first["body_name"], first["department_name"], first["author_name"], first["can_edit"]) == ("GHFC", None, "Reader Óladóttir", True)
    assert (first["agenda"], first["minutes"], first["guests"], first["version"], first["calendar_id"]) == ("Budget\nHiring", None, "Dr Moss", 1, None)
    await write(client, team["writer"], "Of Policy", department_id=policy["id"], **ghfc)
    for who, department in ((team["reader"], policy["id"]), (others["stranger"], None), (others["teamlead"], policy["id"])):
        await write(client, who, expect=403, department_id=department, **ghfc)
    for who in (team["reader"], team["head"], others["project"]):
        await write(client, who, expect=403)  # for everyone
    await write(client, team["hr"], expect=403, org_id=bodies["clinic"])  # not one of the main bodies
    for who in (team["hr"], team["it"], boss):
        await write(client, who, "For everyone")

    everyone = ["For everyone"] * 3
    for who in (team["hr"], team["it"], boss, team["head"], team["writer"]):
        assert sorted(await titles(client, who)) == [*everyone, "Of Policy", "Of a viewer"]
    for who in (team["reader"], others["project"], others["teamlead"]):
        assert sorted(await titles(client, who)) == [*everyone, "Of a viewer"]
    assert await titles(client, others["stranger"]) == everyone
    await read(client, others["stranger"], first, expect=404)
    assert (await client.get("/api/v1/staff/meetings")).status_code == 401
    await call(client, team["guest"], "GET", "/meetings", expect=401)


async def test_the_places_someone_can_choose(client, team, bodies, policy, boss, others):  # noqa: F811
    async def places(who):
        return [(p["body_name"], p["department_name"]) for p in (await overview(client, who))["places"]]
    news = (await call(client, team["hr"], "GET", "/news"))["audiences"]
    assert (await overview(client, team["hr"]))["places"] == (await overview(client, boss))["places"] == news
    assert await places(team["reader"]) == [("GHFC", None)]
    assert await places(team["writer"]) == [("GHFC", None), ("GHFC", "Finance"), ("GHFC", "Policy")]
    assert await places(others["teamlead"]) == [("GHFC", None), ("GHFC", "Finance")]
    await change(client, team["hr"], team["rows"]["reader"], department_id=policy["id"])
    assert await places(team["reader"]) == [("GHFC", None), ("GHFC", "Policy")]


async def test_who_changes_and_removes_them(client, team, bodies, policy, boss, others, named):  # noqa: F811
    notes = await write(client, team["writer"], org_id=bodies["ghfc"])
    assert not (await read(client, team["reader"], notes))["can_edit"]
    await edit(client, team["reader"], notes, expect=403, title="Mine now")
    await remove(client, team["reader"], notes, expect=403)
    await give(client, team["reader"], notes, team["rows"]["head"], expect=403)
    await edit(client, others["stranger"], notes, expect=404)
    for who in (team["head"], team["writer"], others["project"], others["teamlead"], team["hr"], team["it"], boss):
        notes = await edit(client, who, notes, title=f"Changed {notes['version']} times")
    assert notes["version"] == 8 and notes["edited_at"] and notes["edited_by_name"] == "Boss Óladóttir"
    theirs = await write(client, team["reader"], org_id=bodies["ghfc"])
    await edit(client, team["reader"], theirs, minutes="Corrected")
    await remove(client, team["reader"], theirs)
    await remove(client, team["head"], notes)
    await read(client, team["head"], notes, expect=404)
    of_policy = await write(client, team["writer"], org_id=bodies["ghfc"], department_id=policy["id"])
    await edit(client, others["project"], of_policy, expect=404)  # leads, but not this department
    assert (await logged("staff.meeting_added"))[-1] == {"body": "GHFC", "department": "Policy"}
    assert (await logged("staff.meeting_removed")) == [{"body": "GHFC"}] * 2 and len(await logged("staff.meeting_changed")) == 8


async def test_two_people_do_not_overwrite_each_other(client, team, bodies):  # noqa: F811
    notes = await write(client, team["writer"], org_id=bodies["ghfc"])
    await edit(client, team["head"], notes, minutes="From the head")
    refused = await edit(client, team["writer"], notes, expect=409, minutes="From the writer")
    assert "Head Óladóttir has changed these notes" in str(refused)
    assert (await read(client, team["writer"], notes))["minutes"] == "From the head"


async def test_what_the_form_accepts(client, team, bodies):  # noqa: F811
    here = {"org_id": bodies["ghfc"]}
    for wrong in ({"title": "  "}, {"held_on": "1999-01-01"}, {"link": "javascript:alert(1)"}, {"minutes": "x" * 20001}, {"people": ["nobody"]}):
        await write(client, team["writer"], expect=422, **{"title": "Team meeting", **here, **wrong})
    long = await write(client, team["writer"], minutes="x" * 20000, **here)
    assert len(long["minutes"]) == 20000


# ── Who was there ────────────────────────────────────────────────────────────

async def test_who_can_be_there(client, team, bodies, policy, boss, others, named):  # noqa: F811
    ghfc, rows = bodies["ghfc"], team["rows"]
    everywhere = ["Boss", "Hr", "It"]  # they read all of them
    assert sorted(await readers(client, team["reader"], ghfc)) == sorted([*everywhere, "Head", "Writer", "Reader", "Teamlead", "Project"])
    assert sorted(await readers(client, team["writer"], ghfc, policy["id"])) == sorted([*everywhere, "Head", "Writer"])
    assert sorted(await readers(client, team["head"], ghfc, others["finance"])) == sorted([*everywhere, "Head", "Writer", "Teamlead"])
    assert "Stranger" in await readers(client, team["hr"])
    found = await call(client, team["writer"], "GET", f"/meetings/people?org_id={ghfc}&department_id={policy['id']}")
    assert [(p["full_name"].split()[0], p["works_there"], p["is_me"]) for p in found] == [
        ("Writer", True, True), ("Boss", False, False), ("Head", False, False), ("Hr", False, False), ("It", False, False)]
    assert all(p["works_there"] for p in await call(client, team["hr"], "GET", "/meetings/people"))
    await readers(client, team["reader"], expect=403)
    await readers(client, team["reader"], bodies["phcc"], expect=403)

    notes = await write(client, team["writer"], org_id=ghfc, people=[rows["reader"], rows["head"], rows["reader"]])
    assert [p["full_name"] for p in notes["people"]] == ["Head Óladóttir", "Reader Óladóttir"]
    await write(client, team["writer"], expect=400, org_id=ghfc, people=[others["stranger"]["row"]])
    await edit(client, team["writer"], notes, expect=400, people=[others["stranger"]["row"]])
    # Those who have left were still there
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", rows["reader"])
    assert len((await edit(client, team["writer"], notes, minutes="All fine"))["people"]) == 2
    await write(client, team["writer"], expect=400, org_id=ghfc, people=[rows["reader"]])


async def test_someone_with_two_places_is_there_once(client, team, bodies):  # noqa: F811
    await on_the_list(team["reader"], "viewer", bodies["phcc"])
    await sql("UPDATE staff_access SET full_name = 'Reader Óladóttir' WHERE email = $1", team["reader"]["email"])
    assert (await readers(client, team["hr"])).count("Reader") == 1
    assert (await readers(client, team["reader"], bodies["phcc"])).count("Reader") == 1
    notes = await write(client, team["reader"], org_id=bodies["phcc"])
    assert notes["author_name"] == "Reader Óladóttir" and notes["body_name"] == "PHCC"


# ── Meetings on the calendar ─────────────────────────────────────────────────

async def test_each_day_of_a_meeting_has_its_notes(client, team, bodies, policy, others):  # noqa: F811
    weekly = await plan(client, team["head"], "Weekly", starts_on="2027-01-12", repeats="week", org_id=bodies["ghfc"], **MEETING)
    found = await on_calendar(client, team["reader"], "2027-01-19")
    assert (found["notes_id"], found["can_write_notes"]) == (None, True)
    start = {"calendar_id": weekly["id"], "held_on": "2027-01-19"}
    notes = await write(client, team["reader"], "Weekly", **start, org_id=bodies["phcc"])
    assert (notes["org_id"], notes["calendar_id"], notes["held_on"]) == (bodies["ghfc"], weekly["id"], "2027-01-19")  # for those of the calendar
    found = await on_calendar(client, team["head"], "2027-01-19")
    assert (found["notes_id"], found["can_write_notes"]) == (notes["id"], False)
    assert (await on_calendar(client, team["head"], "2027-01-26"))["notes_id"] is None

    refused = await write(client, team["head"], "Weekly", expect=409, **start)
    assert "Someone else has started" in str(refused)
    await write(client, team["head"], "Weekly", **{**start, "held_on": "2027-01-26"})
    await write(client, team["head"], expect=404, **{**start, "held_on": "2027-01-20"})  # not on this day
    await write(client, others["stranger"], expect=404, **start)
    closed = await plan(client, team["hr"], "Closed", starts_on="2027-01-14")
    await write(client, team["hr"], expect=404, calendar_id=closed["id"], held_on="2027-01-14")  # not a meeting
    everyone = await plan(client, team["hr"], "All of us", starts_on="2027-01-13", **MEETING)
    assert not (await on_calendar(client, team["head"], "2027-01-13"))["can_write_notes"]
    await write(client, team["head"], expect=403, calendar_id=everyone["id"], held_on="2027-01-13")
    await write(client, team["hr"], calendar_id=everyone["id"], held_on="2027-01-13")


async def test_when_the_calendar_changes(client, team, bodies):  # noqa: F811
    who, here = team["head"], {"org_id": bodies["ghfc"]}
    once = await plan(client, who, "Kick-off", starts_on="2027-01-12", **here, **MEETING)
    notes = await write(client, who, "Kick-off", calendar_id=once["id"], held_on="2027-01-12", agenda="Hello")
    await edit(client, who, notes, expect=400, held_on="2027-01-13")  # that is done on the calendar
    await replan(client, who, once, starts_on="2027-01-14", ends_on=None)
    assert (await read(client, who, notes))["held_on"] == "2027-01-14"
    assert (await on_calendar(client, who, "2027-01-14"))["notes_id"] == notes["id"]
    await unplan(client, who, once)
    left = await read(client, who, notes)
    assert (left["calendar_id"], left["agenda"]) == (None, "Hello")
    assert (await edit(client, who, left, held_on="2027-01-15"))["held_on"] == "2027-01-15"

    weekly = await plan(client, who, "Weekly", starts_on="2027-02-02", repeats="week", **here, **MEETING)
    second = await write(client, who, "Weekly", calendar_id=weekly["id"], held_on="2027-02-09")
    await unplan(client, who, weekly, day="2027-02-09")
    moved = await edit(client, who, await read(client, who, second), held_on="2027-02-11")  # that day is off the calendar
    assert (moved["held_on"], moved["calendar_id"]) == ("2027-02-11", None)


# ── Action items ─────────────────────────────────────────────────────────────

async def test_an_action_item_is_a_task_of_the_person(client, team, bodies, policy, boss, others):  # noqa: F811
    rows = team["rows"]
    notes = await write(client, team["reader"], "Planning", org_id=bodies["ghfc"])
    notes = await give(client, team["reader"], notes, rows["writer"], " Send the figures ")  # a viewer writes down what an editor will do
    item = notes["items"][0]
    assert (item["title"], item["full_name"], item["status"], item["due_date"], item["is_mine"], item["can_open"]) == (
        "Send the figures", "Writer Óladóttir", "not_started", day(7), False, False)
    assert (await task_people(client, team["writer"]))[rows["writer"]]["next_checkin_on"]  # they have an open task now
    task = (await seen(client, team["writer"]))[0]
    assert (task["id"], task["kind"], task["meeting_id"], task["meeting_title"], task["meeting_on"], task["assigned_by_name"]) == (
        item["id"], "meeting", notes["id"], "Planning", day(0), "Reader Óladóttir")
    assert task["can_update"] and not task["can_edit"] and not task["shared"]
    assert (await read(client, team["writer"], notes))["items"][0]["can_open"]
    assert (await read(client, team["head"], notes))["items"][0]["can_open"]  # their lead
    assert await seen(client, team["reader"]) == []  # the notes say enough
    await call(client, team["reader"], "GET", f"/tasks/{item['id']}", expect=404)

    await say(client, team["writer"], task, "blocked", "The old file is missing")
    blocked = await read(client, team["reader"], notes)
    assert blocked["items"][0]["status"] == "blocked" and "old file" not in str(blocked)
    done = await say(client, team["writer"], task, "done")
    assert done["finished"] and not done["can_confirm"]
    await rule(client, team["head"], task, expect=409)  # nobody confirms it
    lead_sees = next(t for t in await seen(client, team["head"]) if t["id"] == item["id"])
    assert lead_sees["finished"] and not lead_sees["my_turn"] and not lead_sees["can_confirm"]
    assert (await read(client, team["reader"], notes))["items"][0]["done_at"]
    assert await logged("staff.task_assigned") == [{"body": "GHFC"}]


async def test_who_can_get_an_action_item(client, team, bodies, policy, others):  # noqa: F811
    notes = await write(client, team["writer"], org_id=bodies["ghfc"], department_id=policy["id"])
    for row in (team["rows"]["reader"], others["stranger"]["row"]):
        await give(client, team["writer"], notes, row, expect=400)  # they can't read these notes
    await give(client, team["writer"], notes, team["rows"]["head"], due=day(-3), expect=400)
    await give(client, team["writer"], notes, team["rows"]["head"], title=" ", expect=422)
    mine = await give(client, team["writer"], notes, team["rows"]["writer"])
    assert mine["items"][0]["is_mine"] and mine["items"][0]["can_open"] and await logged("staff.task_assigned") == []


async def test_changing_and_removing_an_action_item(client, team, bodies, policy):  # noqa: F811
    writer, rows = team["reader"], team["rows"]
    notes = await write(client, writer, org_id=bodies["ghfc"])
    item = (await give(client, writer, notes, rows["writer"]))["items"][0]
    path = f"/meetings/{notes['id']}/items/{item['id']}"
    changed = await call(client, writer, "PUT", path, {"title": "Book a bigger room", "due_date": day(9)})
    assert (changed["items"][0]["title"], changed["items"][0]["due_date"]) == ("Book a bigger room", day(9))
    told = (await call(client, team["writer"], "GET", f"/tasks/{item['id']}"))["notes"]
    assert [n["author_name"] for n in told] == ["Reader Óladóttir"] and told[0]["text"].startswith("New due date")
    await call(client, writer, "PUT", path, {"title": "Book it", "due_date": day(-3)}, expect=400)
    await sql("UPDATE staff_tasks SET due_date = CURRENT_DATE - 5 WHERE id = $1", item["id"])
    late = await call(client, writer, "PUT", path, {"title": "Book it", "due_date": day(-5)})  # the day stays as it was
    assert late["items"][0]["overdue"]
    await call(client, team["writer"], "PUT", path.replace(notes["id"], item["id"]), {"title": "x", "due_date": day(9)}, expect=404)
    other = await write(client, writer, org_id=bodies["ghfc"])
    await call(client, writer, "DELETE", f"/meetings/{other['id']}/items/{item['id']}", expect=404)  # of another meeting
    # Their lead can change it too, like every task
    await call(client, team["head"], "PATCH", f"/tasks/{item['id']}", {"due_date": day(12)})
    await say(client, team["writer"], item, "done")
    await call(client, writer, "PUT", path, {"title": "Too late", "due_date": day(12)}, expect=409)
    await call(client, writer, "DELETE", path, expect=409)
    await say(client, team["writer"], item, "in_progress")
    assert (await call(client, writer, "DELETE", path))["items"] == []
    assert await logged("staff.task_removed") == [{"body": "GHFC", "kind": "meeting"}]


async def test_action_items_stay_when_the_notes_go(client, team, bodies):  # noqa: F811
    notes = await write(client, team["reader"], org_id=bodies["ghfc"])
    await give(client, team["reader"], notes, team["rows"]["writer"])
    await remove(client, team["reader"], notes)
    task = (await seen(client, team["writer"]))[0]
    assert (task["kind"], task["meeting_id"], task["meeting_title"]) == ("meeting", None, None)
    assert (await say(client, team["writer"], task, "done"))["finished"]


async def test_what_is_still_open(client, team, bodies, policy, others):  # noqa: F811
    here, who, rows = {"org_id": bodies["ghfc"]}, team["head"], team["rows"]
    weekly = await plan(client, who, "Weekly", starts_on="2027-01-12", repeats="week", **here, **MEETING)
    first, second = [await write(client, who, "Weekly", calendar_id=weekly["id"], held_on=on) for on in ("2027-01-12", "2027-01-19")]
    await give(client, who, first, rows["writer"], "Later", day(9))
    await give(client, who, first, rows["reader"], "Sooner", day(2))
    of_policy = await write(client, who, "Policy", department_id=policy["id"], **here)
    await give(client, who, of_policy, rows["writer"], "Only for Policy", day(5))

    now = await read(client, team["reader"], second)
    assert now["items"] == [] and [(i["title"], i["meeting_on"]) for i in now["earlier_items"]] == [("Sooner", "2027-01-12"), ("Later", "2027-01-12")]
    assert (await read(client, who, first))["earlier_items"] == []
    assert [i["title"] for i in (await overview(client, who))["items"]] == ["Sooner", "Only for Policy", "Later"]
    assert [i["title"] for i in (await overview(client, team["reader"]))["items"]] == ["Sooner", "Later"]
    assert (await overview(client, others["stranger"]))["items"] == []
    await say(client, team["reader"], (await seen(client, team["reader"]))[0], "done")
    assert [i["title"] for i in (await read(client, who, second))["earlier_items"]] == ["Later"]
    assert {m["held_on"]: m["open_items"] for m in (await overview(client, who))["meetings"]} == {"2027-01-19": 0, "2027-01-12": 1, day(0): 1}
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", rows["writer"])
    assert (await read(client, who, first))["items"][0]["has_left"]


# ── Finding them again ───────────────────────────────────────────────────────

async def test_searching(client, team, bodies, policy, monkeypatch):  # noqa: F811
    here, who, rows = {"org_id": bodies["ghfc"]}, team["head"], team["rows"]
    malaria = await write(client, who, "Malaria", held_on="2026-11-02", minutes="We need 50% more nets", people=[rows["reader"]], **here)
    await write(client, who, "Budget", held_on="2026-12-01", decisions="Hire a nurse", guests="Dr Moss", **here)
    await write(client, who, "Secret", held_on="2026-12-02", minutes="More nets", department_id=policy["id"], **here)
    await give(client, who, malaria, rows["reader"], "Ask the printer")
    for words, found in (("NETS", ["Secret", "Malaria"]), ("50%25", ["Malaria"]), ("%25", ["Malaria"]), ("nurse", ["Budget"]), ("moss", ["Budget"]), ("printer", ["Malaria"]),
                         ("reader", ["Malaria"]), ("_", []), ("%20", ["Secret", "Budget", "Malaria"])):
        assert await titles(client, who, words) == found, words
    assert await titles(client, team["reader"], "nets") == ["Malaria"]
    monkeypatch.setattr("app.services.staff_meeting_service.MOST", 2)
    newest = await overview(client, who)
    assert [m["title"] for m in newest["meetings"]] == ["Secret", "Budget"] and newest["more"] and not (await overview(client, who, "nets"))["more"]
    assert [(m["title"], m["has_minutes"]) for m in newest["meetings"]] == [("Secret", True), ("Budget", True)]


# ── Where else action items count ────────────────────────────────────────────

async def test_on_the_dashboard_and_when_someone_leaves(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    notes = await write(client, team["head"], org_id=bodies["ghfc"])
    for title in ("One", "Two"):
        await give(client, team["head"], notes, rows["writer"], title)
    assert counts(await shown(client, team["hr"], rows["writer"])) == [2, 0, 0, 0, 0]
    one = next(t for t in await seen(client, team["writer"]) if t["title"] == "One")
    await say(client, team["writer"], one, "done")
    assert counts(await shown(client, team["hr"], rows["writer"])) == [1, 0, 0, 0, 1]  # nothing to confirm
    listed = {row["Task"]: (row["From"], row["Status"]) for row in await export(client, team["hr"], "what=tasks")}
    assert listed == {"One": ("Meeting", "Finished"), "Two": ("Meeting", "Not started")}
    await last_day(client, team["hr"], rows["writer"], day(10))
    assert [(t["title"], t["kind"]) for t in (await theirs(client, team["hr"], rows["writer"]))["open_tasks"]] == [("Two", "meeting")]
