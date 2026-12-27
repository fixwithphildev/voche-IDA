"""HR's lists from before VOCHE (migration 030): reading them, the check that saves nothing, and what goes in. Everyone here is invented."""
from datetime import date

import pytest

from app.services import staff_import_lists as lists
from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, entries, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import logged
from app.tests.test_verifications import sql

PEOPLE = f"""Name,Email,Department,Lead,Role,Start date,End date,Weekly hours,Alumni
Ada Obi,Ada.IDA@example.com,Policy,Bo Lind,Policy Officer,2025-02-01,{day(200)},20,No
Bo Lind,bo.ida@example.com,Policy,,Head of Policy,2024-01-15,,40,No
Cem Kaya,cem.ida@example.com,policy,Bo Lind,Intern,2024-03-01,2024-09-30,"12,5",Yes
"""
DEPARTMENTS = "Department,Lead,HR contact\nPolicy,Bo Lind,hr.ida@example.com\nFinance,,\n"
AGREEMENTS = """Agreement ID,Person,Department,Contract type,Lead signer,HR signer,Status,Person signed,Lead signed,HR signed,PDF
A1,Ada Obi,Policy,Internship,Bo Lind,hr.ida@example.com,Archived,2025-02-03,2025-02-05,2025-02-07,https://drive.example.com/a1
A2,ada.ida@example.com,Policy,Staff,Bo Lind,Old Hand,Archived,2026-01-08,2026-01-09,2026-01-10,
B1,Bo Lind,Policy,Staff,,hr.ida@example.com,Lead sign-off,2026-12-01,,,
"""
DELIVERABLES = f"""Agreement ID,Deliverable,Done when,Target date,Status,Claim done date,Lead confirmation date,Note,Last check-in
A1,Map the partners,The map is online,2025-05-01,Confirmed,2025-04-20,2025-04-25,,
A2,Policy brief,Published,{day(20)},In progress,,,Draft is with the team,2026-12-10
A2,Panel event,Held,{day(-10)},Claimed done,{day(-12)},,,2026-12-01
B1,Team plan,Agreed with the team,{day(60)},Not started,,,,
"""
ALL = {"people": PEOPLE, "departments": DEPARTMENTS, "agreements": AGREEMENTS, "deliverables": DELIVERABLES}


async def check(client, who, org_id, expect=200, **texts):
    return await call(client, who, "POST", "/import/check", {"org_id": org_id, "lists": texts}, expect)


async def bring_in(client, who, org_id, **texts):
    """Check and import, like HR does. Returns the lists of the answer by name."""
    seen = await check(client, who, org_id, **texts)
    done = await call(client, who, "POST", "/import", {"org_id": org_id, "lists": texts, "fingerprint": seen["fingerprint"]})
    assert done["saved"] and not seen["saved"] and done["lists"] == seen["lists"]
    return {found["key"]: found for found in done["lists"]}


def counts(found):
    return found["new"], found["changed"], found["same"], found["left_out"]


def row(found, label):
    return next(r for r in found["rows"] if r["label"] == label)


async def by_email(email):
    return await sql("SELECT * FROM staff_access s LEFT JOIN staff_profiles p ON p.staff_id = s.id WHERE s.email = $1", email, fetch="fetchrow")


# ── Reading ──────────────────────────────────────────────────────────────────

def test_dates():
    assert {lists.to_date(text, None) for text in ("2026-02-01", "2026/2/1", "1.2.2026", "01.02.2026", "1 Feb 2026", "1st February 2026", "Feb 1, 2026",
                                                   "2026-02-01T09:30:00Z", "2026-02-01 09:30")} == {date(2026, 2, 1)}
    assert lists.to_date("31/01/2026", None) == date(2026, 1, 31) and lists.to_date("1/31/26", None) == date(2026, 1, 31)
    assert lists.to_date("01/02/2026", True) == date(2026, 2, 1) and lists.to_date("01/02/2026", False) == date(2026, 1, 2)
    assert lists.to_date("02/02/2026", None) == date(2026, 2, 2)
    assert [lists.to_date(text, None) for text in ("", " ", "ongoing", "TBD")] == [None] * 4
    for wrong in ("01/02/2026", "soon", "2026-02-30", "31/31/2026", "1 Foo 2026", "2206-01-01", "46023"):
        with pytest.raises(lists.Unreadable):
            lists.to_date(wrong, None)
    assert lists.day_first(["01/02/2026", "31/01/2026", "text"]) is True and lists.day_first(["01/31/2026"]) is False
    assert lists.day_first(["01/02/2026"]) is None and lists.day_first(["31/01/2026", "01/31/2026"]) is None


def test_hours():
    assert [float(lists.to_hours(text)) for text in ("20", "37,5", "8.5h", "10 hours", "12 hrs/week", "20 hours a week")] == [20, 37.5, 8.5, 10, 12, 20]
    assert [lists.to_hours(text) for text in ("0", "81", "100%", "a few", "")] == [None] * 5


def test_columns_are_found_by_many_names():
    # From a sheet, from a program, with a title above it, and with semicolons as Excel writes them here
    for text in ("Full name\tE-mail address\tStart date (YYYY-MM-DD)\nAda\ta@example.com\t2026-01-01",
                 "full_name,email,start_date\nAda,a@example.com,2026-01-01",
                 "\ufeffOur team 2026;;\n\nName;Email;Joined on\nAda;a@example.com;2026-01-01"):
        found = lists.read("people", text)
        assert not found.problem and len(found.rows) == 1, text
        assert found.rows[0].values == {"full_name": "Ada", "email": "a@example.com", "start_date": "2026-01-01"}
        assert found.rows[0].line == len(text.split("\n"))
    # Quotes, commas and new lines in a cell; the address counts if there is a name too; empty cells of other programs
    found = lists.read("departments", 'Department,Lead name,Lead email,HR,Shoe size\n"Policy,\nand more",Bo,bo@example.com,None,44\n,,,,\n')
    assert found.rows[0].values == {"name": "Policy,\nand more", "lead": "bo@example.com"} and len(found.rows) == 1
    assert {c["name"]: c["read_as"] for c in found.columns}["Shoe size"] is None
    assert lists.read("people", "Ada,a@example.com").problem.startswith("The names of the columns are missing")
    assert lists.read("people", "Name,Department\nAda,Policy").problem == "This column is missing: Email."
    assert lists.read("people", "Name,Email\n").problem == "There are no rows under the names of the columns."


# ── Who ──────────────────────────────────────────────────────────────────────

async def test_only_hr(client, team, bodies, boss):  # noqa: F811
    for who in (team["it"], team["head"], team["writer"], team["reader"], boss):
        await check(client, who, bodies["ghfc"], 403, people=PEOPLE)
        await call(client, who, "POST", "/import", {"org_id": bodies["ghfc"], "lists": ALL, "fingerprint": "x"}, 403)
    hr = team["hr"]
    assert [found["key"] for found in await call(client, hr, "GET", "/import")] == ["people", "departments", "agreements", "deliverables", "fundraising"]
    await check(client, hr, bodies["clinic"], 404, people=PEOPLE)  # not one of the main bodies
    await check(client, hr, bodies["ghfc"], 400)
    await check(client, hr, bodies["ghfc"], 400, people="  ")
    await check(client, hr, bodies["ghfc"], 422, secrets="Name")


# ── What happens ─────────────────────────────────────────────────────────────

async def test_the_check_saves_nothing(client, team, bodies):  # noqa: F811
    tables = ("staff_access", "staff_profiles", "staff_departments", "staff_agreements", "staff_tasks", "staff_leaving", "staff_logins", "audit_logs")
    before = [await sql(f"SELECT COUNT(*) FROM {table}", fetch="fetchval") for table in tables]
    seen = await check(client, team["hr"], bodies["ghfc"], **ALL)
    assert [await sql(f"SELECT COUNT(*) FROM {table}", fetch="fetchval") for table in tables] == before
    assert {found["key"]: counts(found) for found in seen["lists"]} == {
        "people": (3, 0, 0, 0), "departments": (2, 0, 0, 0), "agreements": (3, 0, 0, 0), "deliverables": (4, 0, 0, 0)}
    assert (await check(client, team["hr"], bodies["ghfc"], **ALL))["fingerprint"] == seen["fingerprint"]

    # Someone else adds Ada in the meantime: what HR saw is not what would happen any more
    await on_the_list({"email": "ada.ida@example.com"}, "editor", bodies["ghfc"])
    await call(client, team["hr"], "POST", "/import", {"org_id": bodies["ghfc"], "lists": ALL, "fingerprint": seen["fingerprint"]}, 409)
    assert not await by_email("bo.ida@example.com")


async def test_the_people(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    done = await bring_in(client, hr, bodies["ghfc"], **ALL)
    ada, bo, cem = [await by_email(f"{name}.ida@example.com") for name in ("ada", "bo", "cem")]
    assert (ada["role"], ada["is_active"], ada["job_title"], ada["contract_type"], ada["weekly_hours"]) == ("viewer", True, "Policy Officer", "staff", 20)
    assert (str(ada["start_date"]), str(ada["end_date"]), str(ada["org_id"])) == ("2025-02-01", day(200), bodies["ghfc"])
    assert (bo["role"], bo["is_active"], bo["end_date"]) == ("lead", True, None)  # leads a department
    assert (cem["role"], cem["is_active"], cem["weekly_hours"]) == ("viewer", False, 12.5)
    assert row(done["people"], "Bo Lind")["about"] == "Lead · Head of Policy · Policy" and row(done["people"], "Cem Kaya")["about"].startswith("Has left")
    assert all(not r["notes"] for r in done["people"]["rows"])

    seen = await entries(client, hr)
    ada_entry = seen[str(ada["id"])]
    assert (ada_entry["department_name"], ada_entry["lead_name"], ada_entry["hr_name"]) == ("Policy", "Bo Lind", "Test Person")
    assert ada["reports_to"] is None  # through the department, so a new lead there is theirs too

    # Nobody can sign in yet, and HR makes the code
    assert await sql("SELECT COUNT(*) FROM staff_logins WHERE email LIKE 'ada%'", fetch="fetchval") == 0
    listed = {p["email"]: p for p in await call(client, hr, "GET", "/people")}
    assert listed["ada.ida@example.com"]["login_state"] == "no_code"
    assert (await call(client, hr, "POST", f"/people/{ada['id']}/code"))["code"]

    # What was logged: who came in and how many, not what the lists say
    assert len(await logged("staff.added")) == 3
    [(target, summary)] = await logged("staff.imported")
    assert target == bodies["ghfc"] and {k: summary[k] for k in ("body", *ALL)} == {"body": "GHFC", "people": 3, "departments": 2, "agreements": 3, "deliverables": 4}
    assert "Policy Officer" not in str(summary)


async def test_twice_changes_nothing(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    await bring_in(client, hr, bodies["ghfc"], **ALL)
    tables = ("staff_access", "staff_departments", "staff_agreements", "staff_tasks", "staff_task_notes", "staff_checkins", "staff_leaving", "staff_leaving_ticks")
    before = [await sql(f"SELECT COUNT(*) FROM {table}", fetch="fetchval") for table in tables]
    again = await bring_in(client, hr, bodies["ghfc"], **ALL)
    assert {name: counts(found) for name, found in again.items()} == {
        "people": (0, 0, 3, 0), "departments": (0, 0, 2, 0), "agreements": (0, 0, 3, 0), "deliverables": (0, 0, 4, 0)}
    assert [await sql(f"SELECT COUNT(*) FROM {table}", fetch="fetchval") for table in tables] == before


async def test_what_is_in_voche_stays(client, team, bodies, policy):  # noqa: F811
    """writer is a volunteer in Policy, which head leads."""
    hr, rows = team["hr"], team["rows"]
    people = f"""Name,Email,Department,Lead,Job title,Contract type,Location,End date
Test Person,writer.ida@example.com,Finance,,Director,Staff,Geneva,
Other Name,reader.ida@example.com,Policy,writer.ida@example.com,Assistant,Intern,Bern,{day(-5)}
Test Person,hr.ida@example.com,Policy,,HR Manager,Staff,,
"""
    done = await bring_in(client, hr, bodies["ghfc"], people=people, departments="Department,Lead,HR\nPOLICY,reader.ida@example.com,\nFinance,,\n")
    assert counts(done["people"]) == (0, 3, 0, 0) and counts(done["departments"]) == (1, 0, 1, 0)
    writer, reader, itself = [r for r in done["people"]["rows"]]
    assert writer["about"] == "location added" and "another job title and contract type" in writer["notes"][0] and "another department" in writer["notes"][1]
    seen = await entries(client, hr)
    entry = seen[rows["writer"]]
    assert (entry["job_title"], entry["department_name"], entry["location"], entry["contract"]["contract_type"]) == ("Policy Officer", "Policy", "Geneva", "volunteer")
    assert "another lead" in done["departments"]["rows"][0]["notes"][0]

    # A list never ends someone's access, changes their name or their role
    assert "the address of Test Person, and that name stays" in reader["notes"][0] and any("they still have access" in note for note in reader["notes"])
    entry = seen[rows["reader"]]
    assert (entry["contract"]["end_date"], entry["lead_id"], entry["job_title"]) == (None, rows["writer"], "Assistant")
    # HR has a role for all bodies, and doesn't get a second place on the list
    assert itself["result"] == "changed" and seen[rows["hr"]]["department_name"] == "Policy"
    assert await sql("SELECT COUNT(*) FROM staff_access WHERE email = 'hr.ida@example.com'", fetch="fetchval") == 1


async def test_who_left_before_has_nothing_to_do(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    await bring_in(client, hr, bodies["ghfc"], **ALL)
    found = {p["full_name"]: p for p in (await call(client, hr, "GET", "/leaving"))["people"]}
    assert list(found) == ["Cem Kaya"] and found["Cem Kaya"]["status"] == "finished" and found["Cem Kaya"]["has_left"]
    assert (await call(client, hr, "GET", "/me"))["leaving_waiting"] == 0 and (await call(client, team["it"], "GET", "/me"))["leaving_waiting"] == 0
    alumni = {p["full_name"]: p for p in await call(client, hr, "GET", "/alumni")}
    assert alumni["Cem Kaya"]["left_on"] == "2024-09-30"
    assert await call(client, team["reader"], "GET", "/alumni") == []  # they didn't agree to be found
    assert not (await call(client, hr, "GET", "/dashboard"))["left"]  # not in the last 30 days

    # A mistake in the list: with another last day they are back
    cem = (await by_email("cem.ida@example.com"))["id"]
    await call(client, hr, "PUT", f"/leaving/{cem}/last-day", {"last_day": None})
    assert (await by_email("cem.ida@example.com"))["is_active"]


async def test_the_agreements(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    done = await bring_in(client, hr, bodies["ghfc"], **ALL)
    a1, a2, b1 = done["agreements"]["rows"]
    assert (a1["about"], a1["notes"]) == ("Approved on 7 February 2025", []) and "no link to the signed PDF" in a2["notes"][0] and "comes in as a draft" in b1["notes"][0]
    ada_login = await staff_login("ada")
    theirs = [a for a in await call(client, ada_login, "GET", "/agreements") if a["is_mine"]]
    assert [a["hr_signed_at"][:10] for a in theirs] == ["2026-01-10", "2025-02-07"]  # the newest first

    new, old = [await call(client, ada_login, "GET", f"/agreements/{a['id']}") for a in theirs]
    assert (old["status"], old["contract_type"], old["old_link"], old["job_title"]) == ("approved", "intern", "https://drive.example.com/a1", "Policy Officer")
    assert (old["person_signature"], old["lead_signature"], old["hr_signature"]) == ("Ada Obi", "Bo Lind", "Test Person")
    assert old["person_signed_at"][:10] == "2025-02-03" and old["lead_signed_at"][:10] == "2025-02-05" and old["imported_at"]
    assert new["hr_signature"] == "Old Hand" and new["contract_type"] == "staff" and new["old_link"] is None
    assert [d["what"] for d in new["deliverables"]] == ["Policy brief", "Panel event"] and new["learning_goals"] == []
    await call(client, ada_login, "GET", f"/agreements/{old['id']}/pdf", expect=404)

    # Bo's wasn't finished: Bo goes on with it in VOCHE, and nobody has signed there
    bo = await staff_login("bo")
    [draft] = [a for a in await call(client, bo, "GET", "/agreements") if a["is_mine"]]
    draft = await call(client, bo, "GET", f"/agreements/{draft['id']}")
    assert draft["status"] == "draft" and draft["step"] == "person" and not draft["person_signature"]
    assert [d["what"] for d in draft["deliverables"]] == ["Team plan"] and draft["missing"]


async def test_the_deliverables(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    await bring_in(client, hr, bodies["ghfc"], **ALL)
    seen = await call(client, hr, "GET", "/tasks")
    tasks = {t["title"]: t for t in seen["tasks"]}
    assert {title: t["status"] for title, t in tasks.items()} == {"Map the partners": "confirmed", "Policy brief": "in_progress", "Panel event": "done"}
    mapped, brief, panel = tasks["Map the partners"], tasks["Policy brief"], tasks["Panel event"]
    assert (mapped["done_at"][:10], mapped["confirmed_at"][:10], mapped["confirmed_by_name"]) == ("2025-04-20", "2025-04-25", "Bo Lind")
    assert panel["done_at"][:10] == day(-12) and not panel["overdue"] and brief["due_date"] == day(20) and brief["shared"] and brief["kind"] == "deliverable"
    [note] = (await call(client, hr, "GET", f"/tasks/{brief['id']}"))["notes"]
    assert note["text"] == "From HR's list: Draft is with the team" and note["author_name"] == "Test Person"
    ada = next(p for p in seen["people"] if p["full_name"] == "Ada Obi")
    assert ada["last_checkin_at"][:10] == "2026-12-10"

    # Bo confirms in VOCHE what Ada had finished before
    bo = await staff_login("bo")
    assert (await call(client, bo, "GET", "/me"))["tasks_waiting"] == 1
    await call(client, bo, "POST", f"/tasks/{panel['id']}/decision", {"confirm": True})

    # A row that was wrong the first time can come later, and what happened in VOCHE stays
    more = DELIVERABLES + "A2,Newsletter,Sent,2027-03-01,,,,,\n"
    done = await bring_in(client, hr, bodies["ghfc"], agreements=AGREEMENTS, deliverables=more)
    assert counts(done["deliverables"]) == (1, 0, 4, 0)
    tasks = {t["title"]: t for t in (await call(client, hr, "GET", "/tasks"))["tasks"]}
    assert tasks["Panel event"]["status"] == "confirmed" and tasks["Newsletter"]["status"] == "not_started"
    ada_login = await staff_login("ada")
    newest = next(a for a in await call(client, ada_login, "GET", "/agreements") if a["is_mine"])
    assert len((await call(client, ada_login, "GET", f"/agreements/{newest['id']}"))["deliverables"]) == 3


async def test_a_wrong_row_is_left_out(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    people = f"""Name,Email,Department,Lead,Contract type,Start date,End date,Weekly hours,Alumni
No Address,,,,,,,,
Bad Address,not an address,,,,,,,
,nameless@example.com,,,,,,,
Ada Obi,ada@example.com,,,,,,,
Ada  obi,ADA@example.com,,,,,,,
Finn Oak,shared@example.com,,,,,,,
Gina Elm,Shared@example.com,,,,,,,
Two Ways,two@example.com,,,,03/04/2026,,,
Backwards,back@example.com,,,,2026-05-01,2026-04-01,,
Gone When,gone@example.com,,,,,,,Yes
Not Gone,notgone@example.com,,,,,{day(30)},,Yes
Dana Fox,dana@example.com,Nowhere,Nobody Known,Pirate,,,a lot,
Same Name,same1@example.com,,,,,,,
Same Name,same2@example.com,,,,,,,
Eve Low,eve@example.com,,Same Name,,,,,
"""
    done = await bring_in(client, hr, bodies["ghfc"], people=people)
    found = done["people"]
    assert counts(found) == (5, 0, 0, 10)
    why = {r["label"]: r["notes"] for r in found["rows"]}
    for label, words in (("No Address", "missing"), ("Bad Address", "not an email address"), ("nameless@example.com", "name is missing"),
                         ("Ada  obi", "Row 5 counts"),
                         ("Finn Oak", "Row 8 has the same address"), ("Gina Elm", "Row 7 has the same address"), ("Two Ways", "2026-04-03 or as 2026-03-04"), ("Backwards", "before the start date"),
                         ("Gone When", "end date is missing"), ("Not Gone", "still to come")):
        assert words in why[label][0], (label, why[label])
        assert row(found, label)["result"] == "left_out"
    assert [r["line"] for r in found["rows"]] == list(range(2, 17))
    # What VOCHE doesn't understand stays empty, and it says so
    assert len(why["Dana Fox"]) == 4 and "There are 2 people called Same Name" in why["Eve Low"][0]
    dana = await by_email("dana@example.com")
    assert dana["is_active"] and (dana["contract_type"], dana["weekly_hours"], dana["department_id"], dana["reports_to"]) == (None,) * 4

    departments = "Department,Lead,HR contact\nPolicy,dana@example.com,ada@example.com\n"
    [found] = (await bring_in(client, hr, bodies["ghfc"], departments=departments)).values()
    assert "doesn't have the HR role" in found["rows"][0]["notes"][0] and found["rows"][0]["result"] == "new"
    assert (await by_email("dana@example.com"))["role"] == "viewer"  # they were here already, so only IT changes their role

    agreements = """ID,Name,Status,HR signed,PDF
1,Nobody Known,Archived,2026-01-01,
2,Dana Fox,Lost,2026-01-01,
3,Dana Fox,Archived,,
4,Dana Fox,Archived,2026-01-01,http://drive.example.com
5,Dana Fox,Archived,2026-02-01,https://drive.example.com/5
5,Eve Low,Archived,2026-02-01,
6,Eve Low,Archived,2026-02-01,
"""
    deliverables = f"""Agreement,Name,Deliverable,Target date,Status
4,,No date,,Done
4,,{'x' * 501},2026-03-01,Done
4,,Strange status,2026-03-01,Purple
4,,Confirmed some day,2026-03-01,Confirmed
2,,Its agreement is out,2026-03-01,Done
9,,No agreement,2026-03-01,Done
,Dana Fox,Which one,2026-03-01,Done
,Eve Low,Which one,2026-03-01,Done
Same Name,,Has none,2026-03-01,Done
,,Whose,2026-03-01,Done
"""
    done = await bring_in(client, hr, bodies["ghfc"], agreements=agreements, deliverables=deliverables)
    assert counts(done["agreements"]) == (3, 0, 0, 4)
    notes = [r["notes"][0] if r["notes"] else "" for r in done["agreements"]["rows"]]
    for note, words in zip(notes, ("not on the staff list", "doesn't know the status Lost", "date is missing", "start with https", "", "in the list twice", "no link")):
        assert words in note
    assert counts(done["deliverables"]) == (2, 0, 0, 8)
    notes = [r["notes"][0] for r in done["deliverables"]["rows"]]
    for note, words in zip(notes, ("target date is missing", "longer than 500", "doesn't know the status Purple", "no date of the confirmation", "agreement is left out",
                                   "no agreement of 9", "has 4 agreements", "has 2 agreements", "no agreement of Same Name", "doesn't say which")):
        assert words in note, (note, words)

    seen = {f["key"]: f for f in (await check(client, hr, bodies["ghfc"], people="Email\na@example.com", deliverables=deliverables))["lists"]}
    assert seen["people"]["problem"] == "This column is missing: Name." and "Add the agreements list" in seen["deliverables"]["problem"]
    assert seen["people"]["rows"] == seen["deliverables"]["rows"] == []


async def test_drafts(client, team, bodies, policy):  # noqa: F811
    hr = team["hr"]
    await bring_in(client, hr, bodies["ghfc"], people=PEOPLE, departments=DEPARTMENTS)
    writer = await call(client, team["writer"], "POST", "/agreements", {"staff_id": team["rows"]["writer"]}, 201)
    agreements = "ID,Person,Status\n1,writer.ida@example.com,Draft\n2,Cem Kaya,HR approval\n3,Bo Lind,Changes requested\n"
    deliverables = "Agreement ID,Deliverable,Target date\n" + "1,Theirs,\n2,Late,\n" + "".join(f"3,Plan {n},\n" for n in range(6))
    done = await bring_in(client, hr, bodies["ghfc"], agreements=agreements, deliverables=deliverables)
    assert counts(done["agreements"]) == (1, 0, 1, 1) and counts(done["deliverables"]) == (5, 0, 0, 3)
    assert "continues with that one" in done["agreements"]["rows"][0]["notes"][0] and "has left" in done["agreements"]["rows"][1]["notes"][0]
    assert "at most 5" in done["deliverables"]["rows"][-1]["notes"][0]
    assert (await call(client, team["writer"], "GET", f"/agreements/{writer['id']}"))["deliverables"] == []


async def test_a_draft_from_the_list_is_signed_in_voche(client, team, bodies):  # noqa: F811
    """From the first signature on it is like every other agreement: signed here, with a PDF."""
    hr = team["hr"]
    await bring_in(client, hr, bodies["ghfc"], people=PEOPLE, departments=DEPARTMENTS,
                   agreements="ID,Person,Contract type,Status\n1,Ada Obi,Internship,Draft\n", deliverables=f"Agreement ID,Deliverable,Target date\n1,Map the partners,{day(30)}\n")
    ada, bo = await staff_login("ada"), await staff_login("bo")
    [draft] = await call(client, ada, "GET", "/agreements")
    path = f"/agreements/{draft['id']}"
    assert (await call(client, ada, "GET", path))["imported_at"]
    await call(client, ada, "PUT", path, {
        "summary": "Helps the team", "learning_goals": [{"goal": "Speak in public", "type": "on_the_job"}],
        "deliverables": [{"what": what, "done_when": "It is online", "target_date": day(30)} for what in ("Map the partners", "Policy brief")]})
    sent = await call(client, ada, "POST", f"{path}/sign", {"signature": "Ada Obi"})
    assert sent["status"] == "waiting_for_lead" and not sent["imported_at"]
    await call(client, bo, "POST", f"{path}/decision", {"approve": True, "round": sent["round"], "signature": "Bo Lind"})
    done = await call(client, hr, "POST", f"{path}/decision", {"approve": True, "round": sent["round"], "signature": "Test Person"})
    assert done["status"] == "approved" and not done["imported_at"]
    res = await client.get(f"{STAFF}{path}/pdf", headers=ada["headers"])
    assert res.status_code == 200 and res.content.startswith(b"%PDF")


async def test_dates_are_read_the_same_way_in_all_lists(client, team, bodies):  # noqa: F811
    people = "Name,Email,Start date\nAda Obi,ada@example.com,03/04/2026\nBo Lind,bo@example.com,25/04/2026\n"
    await bring_in(client, team["hr"], bodies["ghfc"], people=people)
    assert str((await by_email("ada@example.com"))["start_date"]) == "2026-04-03"
