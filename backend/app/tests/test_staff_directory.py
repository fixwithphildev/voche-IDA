"""The staff directory and departments (migration 019): who sees and changes what about the people who work here."""
import json

import pytest

from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_verifications import person, sql

CONTRACT = {"contract_type": "volunteer", "weekly_hours": 12.5, "start_date": "2026-10-28", "end_date": "2027-04-30"}


async def call(client, who, method, path, body=None, expect=200):
    res = await client.request(method, STAFF + path, json=body, headers=who["headers"])
    assert res.status_code == expect, f"{method} {path}: {res.status_code} {res.text}"
    return res.json() if res.content else None


async def entries(client, who):
    return {e["id"]: e for e in await call(client, who, "GET", "/directory")}


async def change(client, who, row, expect=200, **details):
    return await call(client, who, "PATCH", f"/directory/{row}", details, expect)


@pytest.fixture
async def policy(client, team, bodies):  # noqa: F811
    """GHFC's Policy department: led by head, HR contact hr. writer works there with a contract, reader doesn't."""
    rows = team["rows"]
    department = await call(client, team["hr"], "POST", "/departments", {
        "org_id": bodies["ghfc"], "name": "Policy", "lead_id": rows["head"], "hr_id": rows["hr"]}, 201)
    await change(client, team["hr"], rows["writer"], department_id=department["id"], job_title="Policy Officer", **CONTRACT)
    return department


# ── The directory ────────────────────────────────────────────────────────────

async def test_everyone_sees_who_works_where(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    stranger = await staff_login("stranger")
    stranger_row = await on_the_list(stranger, "viewer", bodies["phcc"])
    await on_the_list(await staff_login("gone"), "viewer", bodies["ghfc"], active=False)

    for name in ("head", "writer", "reader"):
        seen = await entries(client, team[name])
        assert set(seen) == {rows["head"], rows["writer"], rows["reader"]}, name  # not the other body, nobody who left
        assert next(iter(seen)) == rows[name] and seen[rows[name]]["is_me"]  # my own entry first
        writer = seen[rows["writer"]]
        assert (writer["job_title"], writer["department_name"], writer["body_name"]) == ("Policy Officer", "Policy", "GHFC")
        assert (writer["lead_id"], writer["hr_id"]) == (rows["head"], rows["hr"])
        assert not seen[rows["head"]]["lead_id"]  # nobody is their own lead
        assert not writer["all_bodies"]
    assert set(await entries(client, stranger)) == {stranger_row}
    for name in ("it", "hr"):
        assert len(await entries(client, team[name])) == 6

    # HR works for all bodies, but once placed in a department their colleagues there find them
    await change(client, team["it"], rows["hr"], department_id=policy["id"], job_title="HR Manager")
    placed = (await entries(client, team["reader"]))[rows["hr"]]
    assert placed["body_name"] == "GHFC" and placed["all_bodies"]
    ghfc = next(b for b in (await call(client, team["it"], "GET", "/me"))["bodies"] if b["short_name"] == "GHFC")
    assert ghfc["staff_count"] == 4


async def test_contracts_are_only_for_the_person_their_lead_and_hr(client, team, bodies, policy):  # noqa: F811
    boss = {**team, "voche_admin": await person(client, "vocheadmin", "other", "admin")}
    # Another admin of the same body, and a VOCHE account with the address of the person: neither is a reason to see it
    boss["admin"] = await staff_login("admin")
    await on_the_list(boss["admin"], "admin", bodies["ghfc"])
    boss["namesake"] = await person(client, "namesake", "other", "admin")
    await sql("UPDATE users SET email = $2 WHERE id = $1", boss["namesake"]["id"], team["writer"]["email"])

    for name, sees in (("writer", True), ("head", True), ("hr", True), ("it", False), ("reader", False), ("admin", False),
                       ("voche_admin", False), ("namesake", False)):
        res = await client.get(f"{STAFF}/directory", headers=boss[name]["headers"])
        entry = next(e for e in res.json() if e["id"] == team["rows"]["writer"])
        assert entry["contract"] == (CONTRACT if sees else None), name
        assert sees or not any(str(value) in res.text for value in ("volunteer", "12.5", "2026-10-28")), name
        assert entry["can_edit_contract"] == (name == "hr") and entry["is_me"] == (name == "writer"), name
        assert bool(entry["email"]) == (name != "reader"), name


async def test_a_lead_who_leaves_no_longer_sees_contracts(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    # head also works for another body, so they can still sign in after leaving this one
    await on_the_list(team["head"], "admin", bodies["phcc"])
    await call(client, team["it"], "PATCH", f"/people/{rows['head']}", {"is_active": False})
    assert rows["writer"] not in await entries(client, team["head"])
    mine = (await entries(client, team["writer"]))[rows["writer"]]
    assert mine["lead_id"] is None and mine["contract"] == CONTRACT
    assert (await call(client, team["hr"], "GET", "/departments"))[0]["lead_id"] is None
    # Switched back on, everything is as before
    await call(client, team["it"], "PATCH", f"/people/{rows['head']}", {"is_active": True})
    assert (await entries(client, team["head"]))[rows["writer"]]["contract"] == CONTRACT


async def test_reporting_to_someone_else_than_the_department_lead(client, team, policy):  # noqa: F811
    rows = team["rows"]
    changed = await change(client, team["hr"], rows["writer"], reports_to=rows["reader"])
    assert changed["lead_id"] == rows["reader"]
    assert (await entries(client, team["reader"]))[rows["writer"]]["contract"] == CONTRACT
    assert (await entries(client, team["head"]))[rows["writer"]]["contract"] is None
    # The lead of a department gets a lead this way too
    assert (await change(client, team["it"], rows["head"], reports_to=rows["it"]))["lead_id"] == rows["it"]
    assert (await change(client, team["hr"], rows["writer"], reports_to=None))["lead_id"] == rows["head"]


# ── Changing details ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("who, about, place, contract", [
    ("writer", 200, 403, 403),  # the person
    ("head", 403, 403, 403),  # their lead, also the body's admin
    ("hr", 200, 200, 200),
    ("it", 403, 200, 403),
    ("reader", 403, 403, 403),
])
async def test_who_changes_what(client, team, policy, who, about, place, contract):  # noqa: F811
    row = team["rows"]["writer"]
    await change(client, team[who], row, about, location="Lagos, Nigeria", skills=["Writing", "writing", " French "])
    await change(client, team[who], row, place, job_title="Senior Policy Officer")
    # The value it already has gets the same answer, so nobody can find out by trying
    await change(client, team[who], row, contract, weekly_hours=12.5)
    await change(client, team[who], row, contract, weekly_hours=20)
    now = (await entries(client, team["hr"]))[row]
    assert (now["location"], now["skills"]) == (("Lagos, Nigeria", ["Writing", "French"]) if about == 200 else (None, []))
    assert now["job_title"] == ("Senior Policy Officer" if place == 200 else "Policy Officer")
    assert now["contract"]["weekly_hours"] == (20 if contract == 200 else 12.5)
    # One detail they may not change stops all of them
    if about != contract:
        await change(client, team[who], row, 403, location="Paris", weekly_hours=5)
        assert (await entries(client, team["hr"]))[row]["location"] != "Paris"


@pytest.mark.parametrize("details, status", [
    ({"end_date": "2026-01-01"}, 400),  # before the start date it already has
    ({"start_date": "2028-01-01"}, 400),
    ({"weekly_hours": 0}, 422), ({"weekly_hours": 100}, 422), ({"contract_type": "boss"}, 422),
    ({"profile_link": "javascript:alert(1)"}, 422), ({"skills": [f"Skill {i}" for i in range(6)]}, 422),
    ({"skills": ["x" * 51]}, 422), ({"skills": None}, 422), ({"job_title": "x" * 121}, 422),
])
async def test_details_that_are_refused(client, team, policy, details, status):  # noqa: F811
    await change(client, team["hr"], team["rows"]["writer"], status, **details)
    assert (await entries(client, team["hr"]))[team["rows"]["writer"]]["contract"] == CONTRACT


async def test_details_can_be_emptied(client, team, policy):  # noqa: F811
    row = team["rows"]["writer"]
    await change(client, team["writer"], row, pronouns="they/them", skills=["Writing"], profile_link="https://example.com/cv")
    entry = await change(client, team["hr"], row, pronouns=" ", skills=[], profile_link=None, job_title="", department_id=None,
                         contract_type=None, weekly_hours=None, start_date=None, end_date=None)
    assert not any(entry[name] for name in ("pronouns", "skills", "profile_link", "job_title", "department_id", "lead_id", "hr_id"))
    assert not any(entry["contract"].values())


async def test_people_and_leads_stay_in_their_own_body(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    other = await staff_login("other")
    other_row = await on_the_list(other, "admin", bodies["phcc"])
    advocacy = await call(client, team["hr"], "POST", "/departments", {"org_id": bodies["phcc"], "name": "Advocacy"}, 201)

    await change(client, team["hr"], rows["reader"], 400, department_id=advocacy["id"])
    await change(client, team["hr"], rows["reader"], 400, reports_to=other_row)
    await change(client, team["hr"], rows["reader"], 400, reports_to=rows["reader"])
    await call(client, team["hr"], "PATCH", f"/departments/{policy['id']}", {"lead_id": other_row}, 400)
    # Outside my body: the same answer as for someone who doesn't exist
    nobody = "00000000-0000-0000-0000-000000000000"
    for row in (rows["writer"], nobody):
        await change(client, other, row, 404, location="Here")
    await change(client, team["hr"], rows["reader"], 404, department_id=nobody)
    await change(client, team["hr"], rows["reader"], 404, reports_to=nobody)


async def test_the_audit_log_never_says_what_is_in_a_contract(client, team, policy):  # noqa: F811
    logged = await sql("SELECT action, metadata FROM audit_logs WHERE action = 'staff.details_changed'", fetch="fetch")
    assert len(logged) == 1
    metadata = json.loads(logged[0]["metadata"])
    assert metadata["fields"] == sorted([*CONTRACT, "department_id", "job_title"]) and metadata["body"] == "GHFC"
    assert "volunteer" not in logged[0]["metadata"] and "12.5" not in logged[0]["metadata"]
    # Saving without a change adds nothing
    await change(client, team["hr"], team["rows"]["writer"], **CONTRACT)
    assert await sql("SELECT COUNT(*) FROM audit_logs WHERE action = 'staff.details_changed'", fetch="fetchval") == 1


# ── Departments ──────────────────────────────────────────────────────────────

async def test_who_manages_departments(client, team, bodies, policy):  # noqa: F811
    path = f"/departments/{policy['id']}"
    for name in ("head", "writer", "reader"):
        await call(client, team[name], "POST", "/departments", {"org_id": bodies["ghfc"], "name": "Mine"}, 403)
        await call(client, team[name], "PATCH", path, {"name": "Mine"}, 403)
        await call(client, team[name], "DELETE", path, None, 403)
        shown = await call(client, team[name], "GET", "/departments")
        assert [(d["name"], d["people_count"]) for d in shown] == [("Policy", 1)]
        assert not (await call(client, team[name], "GET", "/me"))["can_manage_departments"]
    stranger = await staff_login("stranger")
    await on_the_list(stranger, "admin", bodies["phcc"])
    assert await call(client, stranger, "GET", "/departments") == []

    for name in ("it", "hr"):
        added = await call(client, team[name], "POST", "/departments", {"org_id": bodies["phcc"], "name": f"  Team   {name} "}, 201)
        assert added["name"] == f"Team {name}" and added["body_name"] == "PHCC"
        renamed = await call(client, team[name], "PATCH", f"/departments/{added['id']}", {"name": "New name"})
        assert renamed["name"] == "New name"
        await call(client, team[name], "DELETE", f"/departments/{added['id']}", None, 204)
        await call(client, team[name], "PATCH", f"/departments/{added['id']}", {"name": "Again"}, 404)


async def test_departments_that_are_refused(client, team, bodies, policy):  # noqa: F811
    rows, hr = team["rows"], team["hr"]
    path = f"/departments/{policy['id']}"
    await call(client, hr, "POST", "/departments", {"org_id": bodies["ghfc"], "name": "POLICY"}, 409)
    await call(client, hr, "POST", "/departments", {"org_id": bodies["phcc"], "name": "Policy"}, 201)  # another body may
    await call(client, hr, "POST", "/departments", {"org_id": bodies["ghfc"], "name": "  "}, 422)
    await call(client, hr, "POST", "/departments", {"org_id": bodies["clinic"], "name": "Ward"}, 404)  # not one of the bodies
    await call(client, hr, "PATCH", path, {"hr_id": rows["head"]}, 400)  # doesn't have the HR role
    await call(client, hr, "DELETE", path, None, 409)  # someone works there
    second = await call(client, hr, "POST", "/departments", {"org_id": bodies["ghfc"], "name": "Events"}, 201)
    await call(client, hr, "PATCH", f"/departments/{second['id']}", {"name": "policy"}, 409)

    cleared = await call(client, hr, "PATCH", path, {"lead_id": None, "hr_id": None})
    assert cleared["name"] == "Policy" and not cleared["lead_id"] and not cleared["hr_id"]
    # Empty once the only person there has left
    await call(client, team["it"], "PATCH", f"/people/{rows['writer']}", {"is_active": False})
    await call(client, hr, "DELETE", path, None, 204)


async def test_guests_see_nothing_of_it(client, team, policy):  # noqa: F811
    for headers in (team["guest"]["headers"], {}):
        for method, path in (("GET", "/directory"), ("PATCH", f"/directory/{team['rows']['writer']}"), ("GET", "/departments"),
                             ("POST", "/departments"), ("PATCH", f"/departments/{policy['id']}"), ("DELETE", f"/departments/{policy['id']}")):
            res = await client.request(method, STAFF + path, json=None if method in ("GET", "DELETE") else {"name": "x"}, headers=headers)
            assert res.status_code == 401 and "Policy" not in res.text, (method, path, res.text)


# ── The Lead role ────────────────────────────────────────────────────────────

async def led_by(client, team):  # noqa: F811
    return {d["name"]: d["lead_id"] for d in await call(client, team["hr"], "GET", "/departments")}


async def test_someone_is_promoted_to_lead(client, team, bodies, policy):  # noqa: F811
    rows, reader = team["rows"], f"/people/{team['rows']['reader']}"
    finance = await call(client, team["hr"], "POST", "/departments", {"org_id": bodies["ghfc"], "name": "Finance"}, 201)
    # The role alone: a lead of a project, chosen under "Reports to". They look at their body like a viewer
    assert (await call(client, team["it"], "PATCH", reader, {"role": "lead"}))["role"] == "lead"
    me = await call(client, team["reader"], "GET", "/me")
    assert me["bodies"][0]["my_role"] == "lead" and not me["bodies"][0]["can_edit"] and not me["can_manage_people"]
    assert await led_by(client, team) == {"Policy": rows["head"], "Finance": None}

    # With departments, also one that someone else led until now: its people get a new lead
    await call(client, team["it"], "PATCH", reader, {"leads": [policy["id"], finance["id"]]})
    assert await led_by(client, team) == {"Policy": rows["reader"], "Finance": rows["reader"]}
    writer = (await entries(client, team["reader"]))[rows["writer"]]
    assert writer["lead_id"] == rows["reader"] and writer["contract"] == CONTRACT
    assert (await entries(client, team["head"]))[rows["writer"]]["contract"] is None

    # Another role doesn't take the departments away; leaving them out of the list does
    await call(client, team["it"], "PATCH", reader, {"role": "editor"})
    assert await led_by(client, team) == {"Policy": rows["reader"], "Finance": rows["reader"]}
    await call(client, team["it"], "PATCH", reader, {"leads": [finance["id"]]})
    assert await led_by(client, team) == {"Policy": None, "Finance": rows["reader"]}

    logged = await sql("SELECT action, metadata::text AS details FROM audit_logs WHERE metadata::text LIKE '%lead%'", fetch="fetch")
    assert sorted(r["action"] for r in logged) == ["staff.department_changed"] * 3 + ["staff.role_changed"] * 2


async def test_a_new_person_starts_as_lead(client, team, bodies, policy):  # noqa: F811
    new = {"full_name": "Ada Obi", "email": "ada.ida@example.com", "role": "lead", "org_id": bodies["ghfc"], "leads": [policy["id"]]}
    ada = await call(client, team["it"], "POST", "/people", new, 201)
    assert ada["role"] == "lead" and ada["code"]
    assert await led_by(client, team) == {"Policy": ada["id"]}
    # HR can give them a new code, like for everyone who works for one body
    assert (await call(client, team["hr"], "POST", f"/people/{ada['id']}/code"))["code"]
    await call(client, team["it"], "POST", "/people", {**new, "email": "eve.ida@example.com", "org_id": None}, 422)


async def test_who_can_be_made_lead_of_what(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    reader, before = f"/people/{rows['reader']}", {"Policy": rows["head"], "Care": None}
    care = await call(client, team["hr"], "POST", "/departments", {"org_id": bodies["phcc"], "name": "Care"}, 201)
    for name in ("hr", "head", "writer", "reader"):
        await call(client, team[name], "PATCH", reader, {"role": "lead", "leads": [policy["id"]]}, 403)
    for leads in ([care["id"]], [policy["id"], care["id"]], ["00000000-0000-0000-0000-000000000000"]):
        await call(client, team["it"], "PATCH", reader, {"role": "lead", "leads": leads}, 400)  # another body's, or removed
    await call(client, team["it"], "PATCH", reader, {"is_active": False, "leads": [policy["id"]]}, 400)
    new = {"full_name": "Ada Obi", "email": "ada.ida@example.com", "role": "lead", "org_id": bodies["ghfc"], "leads": [care["id"]]}
    await call(client, team["it"], "POST", "/people", new, 400)
    # Refused means that nothing changed at all, not even the role
    people = await call(client, team["it"], "GET", "/people")
    assert {p["id"]: p["role"] for p in people}[rows["reader"]] == "viewer" and len(people) == 5
    assert await led_by(client, team) == before
