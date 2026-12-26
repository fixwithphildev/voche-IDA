"""The fundraising list of the staff (migration 031): who sees, adds and changes a call, its deadlines, and the team's old sheet. Every call here is invented."""
from datetime import date, timedelta
from pathlib import Path

from app.services import staff_import_lists as lists
from app.tests.test_staff_agreements import own_names  # noqa: F401 (fixture)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_emails import MONDAY, TODAY, TUESDAY, choose, lines, morning, outbox  # noqa: F401 (fixtures)
from app.tests.test_staff_import import bring_in, check, counts, row
from app.tests.test_staff_leaving import logged
from app.tests.test_staff_news import others  # noqa: F401 (fixture)
from app.tests.test_verifications import person, sql

EMPTY = {name: None for name in ("call_ref", "deadline", "second_deadline", "budget", "coordinator", "partners", "work_packages", "link", "proposal_link", "notes")}


async def overview(client, who):
    return await call(client, who, "GET", "/fundraising")


async def titles(client, who):
    return [c["title"] for c in (await overview(client, who))["calls"]]


async def add(client, who, org_id, title="Better clinics", expect=201, **more):
    return await call(client, who, "POST", "/fundraising", {"org_id": org_id, "stage": "available", "funder": "Sample Fund", "title": title, **more}, expect)


async def edit(client, who, before, expect=200, **changes):
    values = {name: before[name] for name in ("funder", "title", *EMPTY)}
    return await call(client, who, "PUT", f"/fundraising/{before['id']}", {**values, "people": [p["staff_id"] for p in before["people"]], **changes}, expect)


async def to_stage(client, who, before, stage, expect=200):
    return await call(client, who, "PUT", f"/fundraising/{before['id']}/stage", {"stage": stage}, expect)


async def remove(client, who, found, expect=204):
    await call(client, who, "DELETE", f"/fundraising/{found['id']}", expect=expect)


# ── Who sees, adds and changes ───────────────────────────────────────────────

async def test_everyone_in_a_body_sees_and_adds_its_calls(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc, phcc = bodies["ghfc"], bodies["phcc"]
    first = await add(client, team["reader"], ghfc, "Of a viewer", people=[team["rows"]["reader"]], deadline=day(30), budget=" 2 million ", notes="")
    assert (first["is_mine"], first["can_edit"], first["passed"], first["body_name"], first["author_name"]) == (True, True, False, "GHFC", "Reader Óladóttir")
    assert first["budget"] == "2 million" and first["notes"] is None and first["next_deadline"] == first["deadline"] == day(30)
    assert [p["full_name"] for p in first["people"]] == ["Reader Óladóttir"] and set(first["people"][0]) == {"staff_id", "full_name"}
    await add(client, others["stranger"], phcc, "Of the other body")
    await add(client, team["reader"], phcc, expect=404)  # not theirs
    await add(client, team["hr"], bodies["clinic"], expect=404)  # not one of the main bodies
    for who in (team["hr"], team["it"], boss):
        await add(client, who, phcc, "From above")
        assert len((await overview(client, who))["calls"]) == await sql("SELECT COUNT(*) FROM staff_funding_calls", fetch="fetchval")
    for who in (team["reader"], team["writer"], team["head"], others["project"]):
        assert await titles(client, who) == ["Of a viewer"]
    assert len(await titles(client, others["stranger"])) == 4
    assert (await client.get("/api/v1/staff/fundraising")).status_code == 401
    await call(client, team["guest"], "GET", "/fundraising", expect=401)


async def test_who_changes_a_call(client, team, bodies, boss, others):  # noqa: F811
    ghfc = bodies["ghfc"]
    theirs = await add(client, team["writer"], ghfc)
    assert next(c["can_edit"] for c in (await overview(client, team["reader"]))["calls"]) is False
    await edit(client, team["reader"], theirs, expect=403, title="Mine now")
    await to_stage(client, team["reader"], theirs, "writing", expect=403)
    await remove(client, team["reader"], theirs, expect=403)
    await edit(client, others["stranger"], theirs, expect=404)
    for who in (team["head"], team["writer"], others["project"], team["hr"], team["it"], boss):
        await edit(client, who, theirs, title="Changed")

    with_reader = await edit(client, team["head"], theirs, people=[team["rows"]["reader"]])
    assert with_reader["is_mine"] is False and with_reader["edited_at"]
    assert (await edit(client, team["reader"], with_reader, title="Focal point"))["is_mine"] is True
    assert (await to_stage(client, team["reader"], with_reader, "in_consortium"))["stage"] == "in_consortium"
    # Whoever added it can change it, also when they are not a focal point any more
    own = await add(client, team["reader"], ghfc, "Added by a viewer")
    await edit(client, team["reader"], own, title="Still theirs")
    await remove(client, team["reader"], own)
    await remove(client, team["reader"], own, expect=404)


async def test_a_form_does_not_turn_the_stage_back(client, team, bodies):  # noqa: F811
    found = await add(client, team["writer"], bodies["ghfc"], stage="pursuing_coordinator")
    await to_stage(client, team["head"], found, "submitted")
    assert (await edit(client, team["writer"], found, title="New title"))["stage"] == "submitted"
    await call(client, team["writer"], "PUT", f"/fundraising/{found['id']}/stage", {"stage": "won"}, 422)


async def test_focal_points_work_for_the_body(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc, rows = bodies["ghfc"], team["rows"]
    for name in ("stranger", "teamlead", "project"):
        await sql("UPDATE staff_access SET full_name = $2 WHERE email = $1", others[name]["email"], f"{name.title()} Óladóttir")
    assert {(p["full_name"], p["org_id"]) for p in (await overview(client, team["reader"]))["people"]} == {
        (f"{name} Óladóttir", ghfc) for name in ("Head", "Writer", "Reader", "Teamlead", "Project")}
    assert [p["full_name"] for p in (await overview(client, team["reader"]))["people"] if p["is_me"]] == ["Reader Óladóttir"]
    everyone = (await overview(client, team["hr"]))["people"]
    assert "example.com" not in str(everyone)
    assert ("Stranger Óladóttir", bodies["phcc"]) in {(p["full_name"], p["org_id"]) for p in everyone}
    for wrong in (others["stranger"]["row"], rows["it"]):
        await add(client, team["head"], ghfc, expect=400, people=[str(wrong)])
    assert await titles(client, team["head"]) == []

    found = await add(client, team["head"], ghfc, people=[rows["reader"], rows["writer"], rows["reader"]])
    assert [p["full_name"] for p in found["people"]] == ["Reader Óladóttir", "Writer Óladóttir"]
    # Someone whose access is off doesn't count any more, and someone who moved can stay
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", rows["reader"])
    await sql("UPDATE staff_access SET org_id = $2, role = 'viewer' WHERE id = $1", rows["writer"], bodies["phcc"])
    [now] = (await overview(client, team["head"]))["calls"]
    assert [p["full_name"] for p in now["people"]] == ["Writer Óladóttir"]
    await edit(client, team["head"], now, title="Still with them")


async def test_someone_in_a_department_without_a_body(client, team, bodies, policy):  # noqa: F811
    """HR in GHFC's Policy department: can be a focal point there."""
    await change(client, team["hr"], team["rows"]["hr"], department_id=policy["id"])
    found = await add(client, team["head"], bodies["ghfc"], people=[team["rows"]["hr"]])
    assert found["people"][0]["full_name"] == "Hr Óladóttir"


async def test_what_a_call_needs(client, team, bodies):  # noqa: F811
    ghfc = bodies["ghfc"]
    for wrong in ({"funder": " "}, {"title": ""}, {"title": "x" * 301}, {"link": "javascript:alert(1)"}, {"proposal_link": "drive.example.com"},
                  {"deadline": "1999-01-01"}, {"stage": "maybe"}, {"people": ["me"]}):
        await add(client, team["head"], ghfc, **{"title": "A call", "expect": 422, **wrong})
    await add(client, team["head"], ghfc, expect=400, second_deadline=day(30))
    await add(client, team["head"], ghfc, expect=400, deadline=day(30), second_deadline=day(30))
    both = await add(client, team["head"], ghfc, deadline=day(-5), second_deadline=day(30), link="https://fund.example.com/" + "a" * 900)
    assert both["next_deadline"] == day(30) and both["passed"] is False


async def test_the_next_deadline_comes_first(client, team, bodies):  # noqa: F811
    for title, first, second in (("No date", None, None), ("Late", 90, None), ("Second stage", -20, 40), ("Soon", 5, 200), ("alpha", 90, None), ("Over", -40, -3)):
        await add(client, team["head"], bodies["ghfc"], title, deadline=first and day(first), second_deadline=second and day(second))
    seen = (await overview(client, team["reader"]))["calls"]
    assert [c["title"] for c in seen] == ["Over", "Soon", "Second stage", "alpha", "Late", "No date"]
    assert [c["title"] for c in seen if c["passed"]] == ["Over"]


async def test_the_audit_log(client, team, bodies):  # noqa: F811
    found = await add(client, team["writer"], bodies["ghfc"], coordinator="Kim Sample, kim@example.com", notes="Between us")
    await edit(client, team["writer"], found, title="A new title")
    await to_stage(client, team["writer"], found, "writing")
    await to_stage(client, team["writer"], found, "writing")  # nothing changed
    await remove(client, team["head"], found)
    [(target, added)] = await logged("staff.funding_added")
    assert str(target) == found["id"] and (added["call"], added["body"], added["stage"]) == ("Better clinics", "GHFC", "available")
    [(_, changed)] = await logged("staff.funding_stage")
    assert (changed["before"], changed["stage"], changed["call"]) == ("available", "writing", "A new title")
    assert len(await logged("staff.funding_changed")) == len(await logged("staff.funding_removed")) == 1
    everything = await sql("SELECT STRING_AGG(metadata::text, ' ') FROM audit_logs WHERE action LIKE 'staff.funding%'", fetch="fetchval")
    assert "kim@example.com" not in everything and "Between us" not in everything


# ── Its deadlines ────────────────────────────────────────────────────────────

async def test_its_focal_points_see_the_deadlines_in_the_calendar(client, team, bodies, boss):  # noqa: F811
    found = await add(client, team["head"], bodies["ghfc"], people=[team["rows"]["reader"]], deadline=day(5), second_deadline=day(20))

    async def seen(who):
        entries = (await call(client, who, "GET", f"/calendar?first={day(0)}&last={day(30)}"))["entries"]
        return [(e["id"], e["title"], e["day"], e["is_mine"], e["can_edit"]) for e in entries if e["kind"] == "funding"]
    assert await seen(team["reader"]) == [(found["id"], "Better clinics", day(5), True, False), (found["id"], "Better clinics", day(20), True, False)]
    for who in (team["head"], team["writer"], team["hr"], team["it"], boss):
        assert await seen(who) == []
    await to_stage(client, team["reader"], found, "submitted")
    assert await seen(team["reader"]) == []


async def test_a_deadline_that_has_passed_waits_for_its_focal_points(client, team, bodies):  # noqa: F811
    ghfc, reader = bodies["ghfc"], [team["rows"]["reader"]]

    async def waiting(who):
        return (await call(client, who, "GET", "/me"))["funding_waiting"]
    over = await add(client, team["head"], ghfc, people=reader, deadline=day(-3))
    await add(client, team["head"], ghfc, people=reader, deadline=day(-3), second_deadline=day(3))
    await add(client, team["head"], ghfc, people=reader)
    await add(client, team["head"], ghfc, people=reader, deadline=day(-3), stage="no_go")
    assert over["passed"] and await waiting(team["reader"]) == 1
    assert await waiting(team["head"]) == await waiting(team["it"]) == 0
    await to_stage(client, team["reader"], over, "submitted")
    assert await waiting(team["reader"]) == 0


async def test_the_reminders_in_the_morning_email(client, team, bodies, outbox):  # noqa: F811
    """Two weeks before, again when it is close, and once more when it has passed."""
    deadline = MONDAY + timedelta(days=21)
    found = await add(client, team["head"], bodies["ghfc"], people=[team["rows"]["reader"]], deadline=deadline.isoformat())

    async def on(when):
        emails = await morning(outbox, when)
        assert set(emails) <= {"reader"}
        return lines(emails["reader"]) if emails else []
    assert await on(MONDAY) == []
    assert await on(MONDAY + timedelta(days=4)) == []  # 17 days before
    [line] = await on(MONDAY + timedelta(days=7))
    assert line.startswith("The deadline of “Better clinics” (Sample Fund) is on Monday ")
    assert await on(MONDAY + timedelta(days=8)) == []  # they know
    [line] = await on(deadline - timedelta(days=3))  # the Friday before
    assert line.startswith("The deadline of “Better clinics” (Sample Fund) is on Monday ")
    [line] = await on(deadline + timedelta(days=1))
    assert line.startswith("The deadline of “Better clinics” was ") and line.endswith("choose its stage in the fundraising list.")
    await to_stage(client, team["reader"], found, "submitted")
    assert await on(deadline + timedelta(days=9)) == []


async def test_the_reminder_says_which_deadline(client, team, bodies, outbox):  # noqa: F811
    await add(client, team["head"], bodies["ghfc"], people=[team["rows"]["reader"], team["rows"]["writer"]],
              deadline=TUESDAY.isoformat(), second_deadline=(TUESDAY + timedelta(days=60)).isoformat())
    await choose(client, team["writer"], topics=("news",))
    emails = await morning(outbox)
    assert set(emails) == {"reader"} and lines(emails["reader"]) == ["The first deadline of “Better clinics” (Sample Fund) is tomorrow."]


# ── The sheet from before VOCHE ──────────────────────────────────────────────

SHEET = """Focal Point\t\t\t\t\t\t\t\t\t\t\t
Focal Point\tFunder\tStage\tCall ID\tCall Title\tDeadline\tExpected Budget\tCoordinator\tPartners\tWP's Involved\tLink\t
Writer & Reader\tSample Fund\tPursuing Coordinator\tSF-1\tBetter clinics\t"17 February 2040
16 September 2040"\t€2–3m\t\tCity Clinic\tWP2, WP4\thttps://fund.example.com/1\tAsk in January
Nobody\tOther Fund\tSubmitted unsuccessful\t\tSafe water\tMid-January\tTBA\tKim Sample\t\t\tSee https://fund.example.com/2 (page 3)\t
Reader\tOther Fund\t\tOF-9\t\t\t\t\t\t\t\t
Focal Point\tFunder\tStage\tCall ID\tCall Title\tDeadline\tExpected Budget\tCoordinator\tPartners\tWP's Involved\tLink\t
\t\tNo Go\tX-1\tWithout a funder\t\t\t\t\t\t\t
Writer\tSample Fund\tIn Consortium\tsf 1\tbetter  Clinics\t\t\t\t\t\t\t
"""


def test_reading_the_sheet():
    found = lists.read("fundraising", SHEET)
    assert not found.problem and [r.line for r in found.rows] == [3, 4, 5, 7, 8]  # the rows of the sheet, also when a cell has two lines
    assert {c["name"]: c["read_as"] for c in found.columns}["Column L, which has no name"] is None
    assert found.rows[0].values["people"] == "Writer & Reader" and "notes" not in {key for r in found.rows for key in r.values if r[key]}
    named = lists.read("fundraising", SHEET.replace("Link\t\n", "Link\tNotes\n"))
    assert named.rows[0]["notes"] == "Ask in January"
    assert {lists.FUNDING_STAGES[lists.plain_key(text)] for text in ("Screening for Coordinator", "Pursuing Coordinator")} == {"pursuing_coordinator"}
    assert set(lists.FUNDING_STAGES.values()) == {"forthcoming", "available", "pursuing_coordinator", "coordinator_found", "in_consortium", "writing",
                                                  "submitted", "awarded", "unsuccessful", "no_go"}


async def test_bringing_in_the_sheet(client, team, bodies):  # noqa: F811
    found = (await bring_in(client, team["head"], bodies["ghfc"], fundraising=SHEET))["fundraising"]
    assert counts(found) == (3, 0, 0, 2)
    assert row(found, "Without a funder")["notes"] == ["The funder is missing."]
    assert next(r for r in found["rows"] if r["line"] == 8)["notes"] == ["This call is in the list twice. Row 3 counts."]
    calls = {c["title"]: c for c in (await overview(client, team["reader"]))["calls"]}
    assert set(calls) == {"Better clinics", "Safe water", "Other Fund"}

    clinics = calls["Better clinics"]
    assert (clinics["stage"], clinics["deadline"], clinics["second_deadline"]) == ("pursuing_coordinator", "2040-02-17", "2040-09-16")
    assert (clinics["call_ref"], clinics["budget"], clinics["partners"], clinics["work_packages"]) == ("SF-1", "€2–3m", "City Clinic", "WP2, WP4")
    assert clinics["link"] == "https://fund.example.com/1" and clinics["notes"] is None and clinics["author_name"] == "Head Óladóttir"
    assert [p["full_name"] for p in clinics["people"]] == ["Reader Óladóttir", "Writer Óladóttir"] and clinics["is_mine"]
    water = calls["Safe water"]
    assert water["stage"] == "unsuccessful" and water["deadline"] is None and water["people"] == [] and water["link"] == "https://fund.example.com/2"
    assert water["notes"].splitlines() == ["Deadline in the old list: Mid-January", "Focal point in the old list: Nobody",
                                           "The link in the old list: See https://fund.example.com/2 (page 3)"]
    assert len(row(found, "Safe water")["notes"]) == 2 and calls["Other Fund"]["stage"] == "available"
    [(_, summary)] = await logged("staff.imported")
    assert "Kim Sample" not in str(summary)


async def test_bringing_it_in_again(client, team, bodies):  # noqa: F811
    """What is in VOCHE stays. The sheet only fills in what is empty."""
    ghfc = bodies["ghfc"]
    await bring_in(client, team["head"], ghfc, fundraising=SHEET)
    again = (await bring_in(client, team["head"], ghfc, fundraising=SHEET))["fundraising"]
    assert counts(again) == (0, 0, 3, 2)
    clinics = next(c for c in (await overview(client, team["head"]))["calls"] if c["title"] == "Better clinics")
    await to_stage(client, team["head"], clinics, "writing")
    await edit(client, team["head"], clinics, budget=None, people=[], partners="Only us")
    found = (await bring_in(client, team["head"], ghfc, fundraising=SHEET))["fundraising"]
    assert counts(found) == (0, 1, 2, 2) and row(found, "Better clinics")["about"] == "expected budget added, focal point added"
    after = next(c for c in (await overview(client, team["head"]))["calls"] if c["title"] == "Better clinics")
    assert (after["stage"], after["budget"], after["partners"], len(after["people"])) == ("writing", "€2–3m", "Only us", 2)


async def test_who_can_bring_in_the_sheet(client, team, bodies, boss, others):  # noqa: F811
    ghfc, phcc = bodies["ghfc"], bodies["phcc"]
    for who in (team["head"], team["writer"], others["project"], team["it"], boss):
        assert [found["key"] for found in await call(client, who, "GET", "/import")] == ["fundraising"]
        await check(client, who, ghfc, fundraising=SHEET)
        await check(client, who, ghfc, expect=403, people="Name,Email\nAda,ada.ida@example.com")
        await check(client, who, ghfc, expect=403, fundraising=SHEET, people="Name,Email\nAda,ada.ida@example.com")
    assert len(await call(client, team["hr"], "GET", "/import")) == 5
    assert (await overview(client, team["head"]))["can_import"] == [ghfc] and set((await overview(client, boss))["can_import"]) == {ghfc, phcc}
    await check(client, team["head"], phcc, expect=403, fundraising=SHEET)
    for who in (team["reader"], others["stranger"]):
        await call(client, who, "GET", "/import", expect=403)
        await check(client, who, ghfc, expect=403, fundraising=SHEET)
        assert (await overview(client, who))["can_import"] == []
    assert await sql("SELECT COUNT(*) FROM staff_funding_calls", fetch="fetchval") == 0


async def test_a_first_name_that_two_people_have(client, team, bodies):  # noqa: F811
    twin = await staff_login("twin")
    await on_the_list(twin, "viewer", bodies["ghfc"])
    await sql("UPDATE staff_access SET full_name = 'Writer Other' WHERE email = $1", twin["email"])
    text = "Funder,Call title,Focal point\nSample Fund,One,Writer\nSample Fund,Two,Writer Other\nSample Fund,Three," + twin["email"]
    found = (await bring_in(client, team["head"], bodies["ghfc"], fundraising=text))["fundraising"]
    assert "VOCHE can't tell who Writer is" in row(found, "One")["notes"][1]
    people = {c["title"]: [p["full_name"] for p in c["people"]] for c in (await overview(client, team["head"]))["calls"]}
    assert people == {"One": [], "Two": ["Writer Other"], "Three": ["Writer Other"]}


# ── The database ─────────────────────────────────────────────────────────────

async def test_the_migration_matches_the_schema():
    folder = Path(__file__).parents[1] / "db"
    migration, schema = ((folder / name).read_text(encoding="utf-8") for name in ("migrations/031_staff_funding.sql", "schema.sql"))
    for table in ("staff_funding_calls", "staff_funding_people"):
        start = f"CREATE TABLE IF NOT EXISTS {table} ("
        assert migration.split(start)[1].split("\n);")[0] == schema.split(start)[1].split("\n);")[0]
