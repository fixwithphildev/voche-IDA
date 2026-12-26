"""Leaving (migration 025): the checklist, who sees and does what, access that ends by itself, the certificate and the alumni."""
import json

import pytest

from app.tests.test_staff_agreements import decide, own_names, signed  # noqa: F401 (fixtures)
from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss, day, export, shown  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_tasks import approved, rule, say
from app.tests.test_verifications import person, sql

SURVEY = {"reason": "studies", "rating": 4, "went_well": "The team", "could_be_better": " "}
CERTIFICATE = {"job_title": "Policy Officer", "start_date": "2026-01-15"}
EVERY_STEP = ["handover", "files", "handover_checked", "survey", "certificate", "access", "slack", "drive"]


async def seen(client, who):
    return {p["staff_id"]: p for p in (await call(client, who, "GET", "/leaving"))["people"]}


async def theirs(client, who, row):
    """The checklist by the key of each step."""
    leaving = (await seen(client, who))[row]
    return {**leaving, "steps": {step["key"]: step for step in leaving["steps"]}}


async def tick(client, who, row, step, done=True, expect=200):
    return await call(client, who, "PUT", f"/leaving/{row}/steps/{step}", {"done": done}, expect)


async def last_day(client, who, row, on, expect=200):
    return await call(client, who, "PUT", f"/leaving/{row}/last-day", {"last_day": on}, expect)


async def menu(client, who):
    me = await call(client, who, "GET", "/me")
    return me["sees_leaving"], me["leaving_myself"], me["leaving_waiting"]


async def logged(action):
    rows = await sql("SELECT target_id, metadata FROM audit_logs WHERE action = $1 ORDER BY created_at", action, fetch="fetch")
    return [(str(r["target_id"]), json.loads(r["metadata"]) if isinstance(r["metadata"], str) else r["metadata"]) for r in rows]


@pytest.fixture
async def leaver(client, team, policy):  # noqa: F811
    """writer leaves in ten days. They work in the Policy department, which head leads."""
    await last_day(client, team["hr"], team["rows"]["writer"], day(10))
    return team["rows"]["writer"]


# ── When it starts and stops ─────────────────────────────────────────────────

async def test_it_starts_30_days_before_the_last_day(client, team, policy, boss):  # noqa: F811
    row, hr = team["rows"]["writer"], team["hr"]
    await change(client, hr, row, end_date=day(31))
    assert await seen(client, hr) == {}
    assert await menu(client, team["writer"]) == (False, False, 0)
    assert (await call(client, hr, "GET", "/leaving"))["others"]

    await change(client, hr, row, end_date=day(30))
    mine = await theirs(client, team["writer"], row)
    assert list(mine["steps"]) == EVERY_STEP and mine["status"] == "in_progress" and mine["last_day"] == day(30)
    assert [mine["steps"][k]["due_date"] for k in ("handover", "files", "access", "slack")] == [day(23), day(27), day(31), day(32)]
    assert await menu(client, team["writer"]) == (True, True, 0)  # nothing waits yet, it is a month away
    entry = await shown(client, boss, row)
    assert (entry["leaving_status"], entry["leaving_done"], entry["leaving_steps"], entry["leaving_next"]) == ("in_progress", 0, 8, "Write the handover")

    # Another year: it stops, and starts again with what was written if that wasn't long ago
    await call(client, team["writer"], "PUT", f"/leaving/{row}/handover", {"text": "It is all in the folder"})
    await last_day(client, hr, row, day(400))
    assert await seen(client, hr) == {} and await menu(client, team["writer"]) == (False, False, 0)
    await last_day(client, hr, row, day(5))
    assert (await theirs(client, hr, row))["handover"] == "It is all in the folder"
    await last_day(client, hr, row, None)
    assert await seen(client, hr) == {}
    await sql("UPDATE staff_leaving SET stopped_at = NOW() - INTERVAL '31 days'")
    await last_day(client, hr, row, day(5))
    assert (await theirs(client, hr, row))["handover"] is None


async def test_nothing_is_late_from_the_start(client, team, policy):  # noqa: F811
    row, hr = team["rows"]["writer"], team["hr"]
    for last, due in ((2, [2, 2, 2, 2, 2, 3, 4, 4]), (-5, [3] * 8)):  # three days for each step, or until they go
        await last_day(client, hr, row, day(last))
        found = await theirs(client, hr, row)
        assert [step["due_date"] for step in found["steps"].values()] == [day(n) for n in due] and found["status"] == "in_progress"
    await sql("UPDATE staff_leaving SET started_at = NOW() - INTERVAL '6 days'")
    found = await theirs(client, hr, row)
    assert found["status"] == "late" and [key for key, step in found["steps"].items() if step["overdue"]] == [k for k in EVERY_STEP if k != "access"]


async def test_only_hr_sets_the_last_day(client, team, policy, boss, leaver):  # noqa: F811
    for who in (team["it"], team["head"], team["writer"], team["reader"], boss):
        await last_day(client, who, leaver, day(20), 403)
    await last_day(client, team["hr"], leaver, "2020-01-01", 400)  # before the start date
    await last_day(client, team["hr"], "00000000-0000-0000-0000-000000000000", day(20), 404)
    others = (await call(client, team["hr"], "GET", "/leaving"))["others"]
    assert leaver not in {p["staff_id"] for p in others} and len(others) == 5
    assert (await call(client, team["head"], "GET", "/leaving"))["others"] == []
    # What changed is in the audit log, but not the date
    assert (leaver, ["end_date"]) in [(target, m["fields"]) for target, m in await logged("staff.details_changed")]


# ── Who sees and does what ───────────────────────────────────────────────────

async def test_the_steps(client, team, policy, leaver):  # noqa: F811
    writer, head, hr, row = team["writer"], team["head"], team["hr"], leaver
    assert await menu(client, writer) == (True, True, 2)  # the handover and the files are due within a week from now
    assert await menu(client, head) == (True, False, 0)
    assert await menu(client, team["reader"]) == (False, False, 0)

    # The lead checks a handover once there is one
    assert "no handover" in (await tick(client, head, row, "handover_checked", expect=403))["detail"]
    assert "Write the handover" in (await tick(client, writer, row, "handover", expect=403))["detail"]
    await call(client, head, "PUT", f"/leaving/{row}/handover", {"text": "Mine"}, 403)
    await call(client, writer, "PUT", f"/leaving/{row}/handover", {"text": "  "}, 422)
    written = await call(client, writer, "PUT", f"/leaving/{row}/handover", {"text": "Ask Ada about the report."})
    assert written["steps"][0]["done_at"] and written["handover"] == "Ask Ada about the report."
    await sql("UPDATE staff_profiles SET end_date = CURRENT_DATE + 3")
    assert await menu(client, head) == (True, False, 1)
    await tick(client, writer, row, "handover_checked", expect=403)
    checked = await tick(client, head, row, "handover_checked")
    assert next(s for s in checked["steps"] if s["key"] == "handover_checked")["done_by_name"]
    assert await menu(client, head) == (True, False, 0)
    # Changed after that: the lead has to read it again
    await call(client, writer, "PUT", f"/leaving/{row}/handover", {"text": "Ask Ada and Ben about the report."})
    assert await menu(client, head) == (True, False, 1)

    # The person ticks their files, and can take it back
    for done in (True, False, True):
        files = (await tick(client, writer, row, "files", done))["steps"][1]
        assert (files["done_at"] is not None, files["can_untick"], files["can_tick"]) == (done, done, not done)
    await tick(client, head, row, "files", False, 403)
    for who, step in ((writer, "slack"), (head, "drive"), (writer, "certificate"), (hr, "access"), (team["it"], "slack")):
        await tick(client, who, row, step, expect=404 if who is team["it"] else 403)
    await tick(client, hr, row, "nonsense", expect=404)
    # HR can tick what isn't needed
    assert next(s for s in (await tick(client, hr, row, "survey"))["steps"] if s["key"] == "survey")["done_at"]


async def test_only_hr_reads_the_survey(client, team, policy, boss, leaver):  # noqa: F811
    path = f"/leaving/{leaver}/survey"
    await call(client, team["writer"], "PUT", path, {**SURVEY, "rating": 6}, 422)
    await call(client, team["writer"], "PUT", path, {**SURVEY, "reason": "money"}, 422)
    await call(client, team["hr"], "PUT", path, SURVEY, 403)
    answered = await call(client, team["writer"], "PUT", path, SURVEY)
    assert answered["survey"] == {**SURVEY, "could_be_better": None}
    assert (await theirs(client, team["hr"], leaver))["survey"]["went_well"] == "The team"
    for who in (team["head"], boss):
        entry = await theirs(client, who, leaver)
        assert entry["survey"] is None and entry["contact"] is None and entry["steps"]["survey"]["done_at"]
    # Management reads the handover too, and ticks nothing
    assert not any(s["can_tick"] or s["can_untick"] or s["my_turn"] for s in (await theirs(client, boss, leaver))["steps"].values())
    await tick(client, boss, leaver, "files", expect=403)
    assert team["rows"]["reader"] not in await seen(client, team["hr"])
    await call(client, team["reader"], "PUT", path, SURVEY, 404)


async def test_who_comes_after_them(client, team, bodies, policy):  # noqa: F811
    """A lead who leaves: the department and the people who report to them need someone else."""
    hr, head = team["hr"], team["rows"]["head"]
    await change(client, hr, team["rows"]["reader"], reports_to=head)
    await last_day(client, hr, head, day(3))
    step = (await theirs(client, hr, head))["steps"]["successor"]
    assert step["details"] == "Someone else is needed for the department Policy and 1 person who reports to Head Óladóttir." and step["my_turn"]
    await tick(client, hr, head, "successor", expect=403)
    await call(client, hr, "PATCH", f"/departments/{policy['id']}", {"lead_id": team["rows"]["reader"]})
    await change(client, hr, team["rows"]["reader"], reports_to=None)
    assert "successor" not in (await theirs(client, hr, head))["steps"]


# ── Access ends by itself ────────────────────────────────────────────────────

async def test_access_ends_after_the_last_day(client, team, policy, leaver):  # noqa: F811
    writer, it, hr = team["writer"], team["it"], team["hr"]
    await sql("UPDATE staff_leaving SET handover = 'All in the folder', handover_at = NOW()")
    await last_day(client, hr, leaver, day(0))
    await call(client, writer, "GET", "/me")  # the last day itself still counts
    assert await seen(client, it) == {} and await menu(client, it) == (False, False, 0)

    await last_day(client, hr, leaver, day(-2))
    refused = await client.get(f"{STAFF}/me", headers=writer["headers"])
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "access_off"
    assert [(target, m["role"], m["body"]) for target, m in await logged("staff.access_ended")] == [(leaver, "editor", "GHFC")]

    # Now it is the IT department's turn, and they see nothing else
    assert await menu(client, it) == (True, False, 2)
    left = await theirs(client, it, leaver)
    assert list(left["steps"]) == ["access", "slack", "drive"] and left["steps"]["access"]["done_at"] and left["has_left"]
    assert left["email"] == writer["email"] and left["last_day"] == day(-2)
    assert [left[name] for name in ("handover", "survey", "contact", "start_date", "contract_type", "open_tasks", "delivered")] == [None] * 5 + [[], []]
    for step in ("slack", "drive"):
        await tick(client, it, leaver, step)
    assert await menu(client, it) == (True, False, 0)
    await tick(client, it, leaver, "files", expect=404)
    everything = await theirs(client, hr, leaver)
    assert everything["steps"]["slack"]["done_by_name"] and everything["handover"] == "All in the folder"

    # IT can't open what ended by itself. HR can, by moving the last day
    switched = await call(client, it, "PATCH", f"/people/{leaver}", {"is_active": True}, 409)
    assert "last day" in switched["detail"]
    await last_day(client, hr, leaver, day(100))
    assert (await call(client, writer, "GET", "/me"))["full_name"]
    assert len(await logged("staff.access_given_back")) == 1


async def test_nobody_signs_in_after_their_last_day(client, team, bodies):  # noqa: F811
    added = await call(client, team["it"], "POST", "/people", {"full_name": "Ada Obi", "email": "ada.ida@example.com", "role": "viewer", "org_id": bodies["ghfc"]}, 201)
    chosen = {"email": "ada.ida@example.com", "code": added["code"], "password": "k7!pQ"}
    assert (await client.post(f"{STAFF}/login/password", json=chosen)).status_code == 200
    await sql("INSERT INTO staff_profiles (staff_id, end_date) VALUES ($1, CURRENT_DATE - 2)", added["id"])
    res = await client.post(f"{STAFF}/login", json={"email": chosen["email"], "password": chosen["password"]})
    assert res.status_code == 403 and res.json()["detail"]["code"] == "access_off"


async def test_someone_it_switched_off_stays_off(client, team, policy, leaver):  # noqa: F811
    await call(client, team["it"], "PATCH", f"/people/{leaver}", {"is_active": False})
    assert (await theirs(client, team["it"], leaver))["steps"]["access"]["done_at"]  # they left earlier than planned
    await last_day(client, team["hr"], leaver, day(100))
    assert (await client.get(f"{STAFF}/me", headers=team["writer"]["headers"])).status_code == 403
    # HR can still say that someone has left whose access was switched off without a last day
    reader = team["rows"]["reader"]
    await call(client, team["it"], "PATCH", f"/people/{reader}", {"is_active": False})
    others = {p["staff_id"]: p for p in (await call(client, team["hr"], "GET", "/leaving"))["others"]}
    assert others[reader]["is_active"] is False and others[leaver]["last_day"] == day(100)
    assert reader in {p["staff_id"] for p in (await last_day(client, team["hr"], reader, day(-5)))["people"]}


async def test_someone_who_still_works_for_another_body(client, team, bodies, policy, leaver):  # noqa: F811
    await on_the_list(team["writer"], "viewer", bodies["phcc"])
    assert not {"slack", "drive"} & set((await theirs(client, team["hr"], leaver))["steps"])  # they still need both
    await last_day(client, team["hr"], leaver, day(-2))
    me = await call(client, team["writer"], "GET", "/me")
    assert [b["short_name"] for b in me["bodies"]] == ["PHCC"]
    await call(client, team["writer"], "PUT", f"/leaving/{leaver}/alumni", {"show_as_alumni": True})
    assert await call(client, team["hr"], "GET", "/alumni") == []


async def test_a_voche_admin_does_the_it_steps(client, team, policy, leaver):  # noqa: F811
    """They have no staff login, so they are nobody's lead: not even of someone without one."""
    admin = await person(client, "chief", "other", "admin")
    await sql("UPDATE staff_departments SET lead_id = NULL")
    await last_day(client, team["hr"], leaver, day(-2))
    assert list((await theirs(client, admin, leaver))["steps"]) == ["access", "slack", "drive"]
    assert (await tick(client, admin, leaver, "drive"))["steps"][2]["done_by_name"] == "the IT department"


# ── The certificate ──────────────────────────────────────────────────────────

async def test_the_certificate(client, team, policy, boss, own_names):  # noqa: F811
    writer, head, hr, row = team["writer"], team["head"], team["hr"], team["rows"]["writer"]
    tasks = list((await approved(client, team)).values())
    for task in tasks:
        await say(client, writer, task, "done")
    await last_day(client, hr, row, day(5))
    await rule(client, head, tasks[0])
    path = f"/leaving/{row}/certificate"
    before = await theirs(client, hr, row)
    assert before["delivered"] == [tasks[0]["title"]] and [t["title"] for t in before["open_tasks"]] == [t["title"] for t in tasks[1:]]
    await call(client, hr, "GET", path, expect=404)
    for who in (writer, head, boss, team["it"]):
        await call(client, who, "POST", path, CERTIFICATE, 403)
    await call(client, hr, "POST", path, {**CERTIFICATE, "start_date": day(6)}, 400)
    made = await call(client, hr, "POST", path, {"job_title": "Senior Policy Officer", "start_date": "2026-01-15"}, 201)
    assert made["has_certificate"] and made["job_title"] == "Senior Policy Officer" and made["start_date"] == "2026-01-15"

    for who in (writer, hr, boss):
        res = await client.get(f"{STAFF}{path}", headers=who["headers"])
        assert res.status_code == 200 and res.content.startswith(b"%PDF") and "attachment" in res.headers["content-disposition"]
    assert (await theirs(client, head, row))["steps"]["certificate"]["done_at"]
    await call(client, head, "GET", path, expect=404)

    # Work that was done on the last day can still be confirmed after it
    await last_day(client, hr, row, day(-2))
    assert (await rule(client, head, tasks[1]))["status"] == "confirmed"
    assert (await theirs(client, hr, row))["delivered"] == [t["title"] for t in tasks[:2]]
    await call(client, hr, "POST", path, CERTIFICATE, 201)
    assert len(await logged("staff.certificate_made")) == 2


async def test_hr_does_not_make_their_own(client, team, bodies):  # noqa: F811
    row = team["rows"]["hr"]
    await last_day(client, team["hr"], row, day(5))
    await call(client, team["hr"], "POST", f"/leaving/{row}/certificate", CERTIFICATE, 403)
    colleague = await staff_login("hanna")
    await on_the_list(colleague, "hr")
    await call(client, colleague, "POST", f"/leaving/{row}/certificate", CERTIFICATE, 201)


# ── Alumni ───────────────────────────────────────────────────────────────────

async def test_alumni_choose_to_be_found(client, team, bodies, policy, boss, leaver):  # noqa: F811
    writer, hr, reader = team["writer"], team["hr"], team["reader"]
    path = f"/leaving/{leaver}/alumni"
    await call(client, writer, "PUT", path, {"show_as_alumni": False, "contact": " writer@example.org "})
    await call(client, team["head"], "PUT", path, {"show_as_alumni": True}, 403)
    assert await call(client, hr, "GET", "/alumni") == []  # still here
    await last_day(client, hr, leaver, day(-2))
    for who in (reader, team["it"]):
        assert await call(client, who, "GET", "/alumni") == []
    for who in (hr, boss):
        found, = await call(client, who, "GET", "/alumni")
        assert (found["staff_id"], found["show_as_alumni"], found["contact"], found["left_on"]) == (leaver, False, "writer@example.org", day(-2))

    # Later they tell HR that they would like to be on it
    await call(client, hr, "PUT", path, {"show_as_alumni": True, "contact": "https://example.org/writer"})
    found, = await call(client, reader, "GET", "/alumni")
    assert (found["job_title"], found["department_name"], found["contact"]) == ("Policy Officer", "Policy", "https://example.org/writer")
    stranger = await staff_login("stranger")
    await on_the_list(stranger, "viewer", bodies["phcc"])
    assert await call(client, stranger, "GET", "/alumni") == []
    assert [m["shown"] for _, m in await logged("staff.alumni_changed")] == [True]


async def test_the_dashboard_says_what_is_still_open(client, team, policy, boss, leaver):  # noqa: F811
    await last_day(client, team["hr"], leaver, day(-9))
    await sql("UPDATE staff_leaving SET started_at = NOW() - INTERVAL '20 days'")
    left, = (await call(client, boss, "GET", "/dashboard"))["left"]
    assert (left["staff_id"], left["left_on"], left["leaving_status"], left["leaving_done"], left["leaving_steps"]) == (leaver, day(-9), "late", 1, 8)
    for step in EVERY_STEP:
        if step != "access":
            await tick(client, team["hr"], leaver, step)
    left, = (await call(client, boss, "GET", "/dashboard"))["left"]
    assert (left["leaving_status"], left["leaving_next"]) == ("finished", None)
    assert leaver not in {p["staff_id"] for p in (await call(client, boss, "GET", "/dashboard"))["people"]}
