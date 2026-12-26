"""Goals and learning agreements (migration 020): the person signs, then their lead, then HR."""
from datetime import date, timedelta

import pytest

from app.services.agreement_pdf import _text
from app.tests.test_staff_area import STAFF, bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_verifications import person, sql

SOON = (date.today() + timedelta(days=60)).isoformat()
TEXT = {
    "summary": "Writes the policy briefs.\nKeeps the calendar.",
    "deliverables": [
        {"what": "A brief on malaria funding", "done_when": "It is on the website", "target_date": SOON},
        {"what": "Two webinars", "done_when": "Both have taken place", "target_date": SOON},
    ],
    "learning_goals": [{"goal": "Speaking in public", "type": "on_the_job"}],
}


@pytest.fixture(autouse=True)
async def own_names(team):  # noqa: F811
    """Everyone has their own name, or a wrong signature would not be noticed."""
    await sql("UPDATE staff_access SET full_name = INITCAP(SPLIT_PART(email, '.', 1)) || ' Óladóttir'")


async def overview(client, who):
    return {row["staff_id"]: row for row in await call(client, who, "GET", "/agreements")}


async def name_of(client, who):
    return (await call(client, who, "GET", "/me"))["full_name"]


async def written(client, team):  # noqa: F811
    """writer's agreement with everything filled in, not signed yet."""
    started = await call(client, team["writer"], "POST", "/agreements", {"staff_id": team["rows"]["writer"]}, 201)
    return await call(client, team["writer"], "PUT", f"/agreements/{started['id']}", TEXT)


async def signed(client, team, agreement=None):  # noqa: F811
    agreement = agreement or await written(client, team)
    return await call(client, team["writer"], "POST", f"/agreements/{agreement['id']}/sign",
                      {"signature": await name_of(client, team["writer"])})


async def decide(client, who, agreement, expect=200, **answer):
    body = {"approve": True, "round": agreement["round"], "signature": await name_of(client, who), **answer}
    return await call(client, who, "POST", f"/agreements/{agreement['id']}/decision", body, expect)


# ── From the first word to the PDF ───────────────────────────────────────────

async def test_the_whole_way(client, team, policy):  # noqa: F811
    writer, head, hr, row = team["writer"], team["head"], team["hr"], team["rows"]["writer"]
    assert (await overview(client, writer))[row]["status"] == "not_started"
    started = await call(client, writer, "POST", "/agreements", {"staff_id": row}, 201)
    assert started["status"] == "draft" and started["step"] == "person" and len(started["missing"]) == 3
    # Starting twice gives the same one
    assert (await call(client, writer, "POST", "/agreements", {"staff_id": row}, 201))["id"] == started["id"]

    saved = await call(client, writer, "PUT", f"/agreements/{started['id']}", TEXT)
    assert {name: saved[name] for name in TEXT} == TEXT and not saved["missing"]
    sent = await signed(client, team, saved)
    assert sent["status"] == "waiting_for_lead" and sent["round"] == 1 and sent["step"] is None

    assert [(await call(client, who, "GET", "/me"))["agreements_waiting"] for who in (writer, head, hr)] == [0, 1, 0]
    seen = await call(client, head, "GET", f"/agreements/{sent['id']}")
    assert seen["step"] == "lead" and seen["sign_as"] == await name_of(client, head) and seen["contract_type"] == "volunteer"
    by_lead = await decide(client, head, seen)
    assert by_lead["status"] == "waiting_for_hr" and by_lead["lead_signature"] and by_lead["step"] is None

    assert [(await call(client, who, "GET", "/me"))["agreements_waiting"] for who in (writer, head, hr)] == [0, 0, 1]
    await call(client, writer, "GET", f"/agreements/{sent['id']}/pdf", expect=409)
    done = await decide(client, hr, sent)
    assert done["status"] == "approved" and done["hr_signature"] and done["hr_signed_at"]
    for who in (writer, head, hr):
        res = await client.get(f"{STAFF}/agreements/{sent['id']}/pdf", headers=who["headers"])
        assert res.status_code == 200 and res.content.startswith(b"%PDF") and res.headers["cache-control"] == "private, no-store"

    # Final: nobody can change it, and what it says stays as it was that day
    await call(client, writer, "PUT", f"/agreements/{sent['id']}", TEXT, 409)
    await decide(client, hr, sent, 409, approve=False, comment="One more thing")
    await change(client, hr, row, job_title="Head of Policy")
    assert (await call(client, writer, "GET", f"/agreements/{sent['id']}"))["job_title"] == "Policy Officer"
    # New goals go in a new one, and the old one stays
    second = await call(client, writer, "POST", "/agreements", {"staff_id": row}, 201)
    assert second["id"] != sent["id"] and second["status"] == "draft"
    assert sorted(r["status"] for r in await call(client, writer, "GET", "/agreements")) == ["approved", "draft"]


@pytest.mark.parametrize("asks", ["head", "hr"])
async def test_changes_go_back_to_the_person_and_every_signature_is_gone(client, team, policy, asks):  # noqa: F811
    sent = await signed(client, team)
    if asks == "hr":
        await decide(client, team["head"], sent)
    await decide(client, team[asks], sent, 422, approve=False, comment="  ")
    back = await decide(client, team[asks], sent, approve=False, comment="Make the first one smaller")
    assert back["status"] == "changes_requested" and back["changes_text"] == "Make the first one smaller"
    assert await name_of(client, team[asks]) in back["changes_by"]
    assert not any(back[f"{who}_signature"] for who in ("person", "lead", "hr"))

    mine = await call(client, team["writer"], "GET", f"/agreements/{sent['id']}")
    assert mine["my_turn"] and mine["summary"] == TEXT["summary"]  # the same text, to edit
    again = await signed(client, team, mine)
    assert again["status"] == "waiting_for_lead" and again["round"] == 2
    # Whoever still has the first version open can't sign the second one unread
    await decide(client, team["head"], sent, 409)
    assert (await decide(client, team["head"], again))["status"] == "waiting_for_hr"


# ── Who sees it ──────────────────────────────────────────────────────────────

async def test_only_the_person_their_lead_and_hr_see_it(client, team, bodies, policy):  # noqa: F811
    admin = await staff_login("admin")
    await on_the_list(admin, "admin", bodies["ghfc"])
    namesake = await person(client, "namesake", "other", "admin")  # a VOCHE admin with the writer's address
    await sql("UPDATE users SET email = $2 WHERE id = $1", namesake["id"], team["writer"]["email"])
    row, draft = team["rows"]["writer"], await written(client, team)

    # While it is a draft, the lead and HR know that it exists but can't read it
    for name in ("head", "hr"):
        assert (await overview(client, team[name]))[row]["status"] == "draft"
        assert not (await overview(client, team[name]))[row]["can_open"]
        await call(client, team[name], "GET", f"/agreements/{draft['id']}", expect=403)
    sent = await signed(client, team, draft)
    for name in ("writer", "head", "hr"):
        assert (await call(client, team[name], "GET", f"/agreements/{sent['id']}"))["summary"] == TEXT["summary"]
    for who in (team["it"], team["reader"], admin, namesake):
        assert row not in await overview(client, who)
        for method, path, body in (("GET", "", None), ("GET", "/pdf", None), ("PUT", "", TEXT), ("POST", "/sign", {"signature": "x"}),
                                   ("POST", "/decision", {"approve": True, "round": 1, "signature": "x"})):
            await call(client, who, method, f"/agreements/{sent['id']}{path}", body, 404)
    assert (await client.get(f"{STAFF}/agreements")).status_code == 401
    # HR sees everyone, also who hasn't started; a lead only their own people and themselves
    assert set(await overview(client, team["hr"])) == {str(r["id"]) for r in await sql("SELECT id FROM staff_access", fetch="fetch")}
    assert set(await overview(client, team["head"])) == {row, team["rows"]["head"]}


async def test_the_audit_log_never_says_what_is_in_it(client, team, policy):  # noqa: F811
    sent = await signed(client, team)
    await decide(client, team["head"], sent, approve=False, comment="Secret remark")
    again = await signed(client, team, sent)
    await decide(client, team["head"], again)
    await decide(client, team["hr"], again)
    entries = await sql("SELECT action, metadata::text AS metadata FROM audit_logs WHERE action LIKE 'staff.agreement%' ORDER BY created_at", fetch="fetch")
    assert [e["action"].removeprefix("staff.agreement_") for e in entries] == [
        "signed", "changes_asked", "signed", "signed_by_lead", "approved"]
    assert not any(word in e["metadata"] for e in entries for word in ("Secret", "malaria", "volunteer"))


# ── Who signs ────────────────────────────────────────────────────────────────

async def test_nobody_signs_for_someone_else(client, team, policy):  # noqa: F811
    rows = team["rows"]
    await call(client, team["head"], "POST", "/agreements", {"staff_id": rows["writer"]}, 403)
    draft = await written(client, team)
    await call(client, team["writer"], "POST", f"/agreements/{draft['id']}/sign", {"signature": "Somebody Else"}, 400)
    sent = await signed(client, team, draft)
    await call(client, team["head"], "PUT", f"/agreements/{sent['id']}", TEXT, 403)
    await decide(client, team["writer"], sent, 409)
    await decide(client, team["hr"], sent, 409)  # first the lead
    await decide(client, team["head"], sent, 400, signature=await name_of(client, team["writer"]))
    assert (await call(client, team["writer"], "GET", f"/agreements/{sent['id']}"))["status"] == "waiting_for_lead"


async def test_three_different_people_sign(client, team, policy):  # noqa: F811
    """HR people have a lead and an agreement too, and can be someone's lead."""
    rows, hr = team["rows"], team["hr"]
    second = await staff_login("second")
    rows["second"] = await on_the_list(second, "hr")
    await change(client, hr, rows["writer"], reports_to=rows["hr"])
    sent = await signed(client, team)
    await decide(client, hr, sent)  # as the lead
    await decide(client, hr, sent, 403)  # not again as HR
    assert not (await overview(client, hr))[rows["writer"]]["my_turn"]
    assert (await overview(client, second))[rows["writer"]]["my_turn"]  # the HR contact can't, so it waits for any other
    assert (await decide(client, second, sent))["status"] == "approved"


async def test_a_new_lead_signs_what_was_waiting_for_the_old_one(client, team, policy):  # noqa: F811
    rows, sent = team["rows"], await signed(client, team)
    await change(client, team["hr"], rows["writer"], reports_to=rows["reader"])
    await call(client, team["head"], "GET", f"/agreements/{sent['id']}", expect=404)
    assert (await decide(client, team["reader"], sent))["lead_signature"] == await name_of(client, team["reader"])


async def test_signing_needs_a_lead_and_the_pdf_needs_the_contract(client, team, bodies, policy):  # noqa: F811
    rows = team["rows"]
    draft = await written(client, team)
    await change(client, team["hr"], rows["writer"], department_id=None, contract_type=None)
    res = await call(client, team["writer"], "POST", f"/agreements/{draft['id']}/sign",
                     {"signature": await name_of(client, team["writer"])}, 409)
    assert "lead" in res["detail"]
    await change(client, team["hr"], rows["writer"], department_id=policy["id"])
    sent = await signed(client, team, draft)
    await decide(client, team["head"], sent)
    assert "contract type" in (await decide(client, team["hr"], sent, 409))["detail"]
    await change(client, team["hr"], rows["writer"], contract_type="intern")
    assert (await decide(client, team["hr"], sent))["contract_type"] == "intern"


async def test_someone_who_left(client, team, policy):  # noqa: F811
    """What was approved stays with HR; what was still waiting is not on anyone's list."""
    sent, row = await signed(client, team), team["rows"]["writer"]
    await call(client, team["it"], "PATCH", f"/people/{row}", {"is_active": False})
    assert row not in await overview(client, team["hr"])
    await decide(client, team["head"], sent, 404)
    await call(client, team["it"], "PATCH", f"/people/{row}", {"is_active": True})
    await decide(client, team["head"], sent)
    await decide(client, team["hr"], sent)
    await call(client, team["it"], "PATCH", f"/people/{row}", {"is_active": False})
    assert (await overview(client, team["hr"]))[row]["status"] == "approved"


# ── What has to be in it ─────────────────────────────────────────────────────

@pytest.mark.parametrize("changes, says", [
    ({"summary": "  "}, "your role"),
    ({"deliverables": TEXT["deliverables"][:1]}, "at least 2 deliverables"),
    ({"deliverables": [TEXT["deliverables"][0], {"what": "Webinars", "done_when": "", "target_date": SOON}]}, "Deliverable 2"),
    ({"deliverables": [{**TEXT["deliverables"][0], "target_date": None}, TEXT["deliverables"][1]]}, "Deliverable 1: choose"),
    ({"deliverables": [{**TEXT["deliverables"][0], "target_date": "2025-01-31"}, TEXT["deliverables"][1]]}, "has passed"),
    ({"learning_goals": [{"goal": " ", "type": None}]}, "learning goal"),
    ({"learning_goals": [{"goal": "French", "type": None}]}, "choose how"),
])
async def test_a_draft_can_be_unfinished_but_not_signed(client, team, policy, changes, says):  # noqa: F811
    draft = await written(client, team)
    saved = await call(client, team["writer"], "PUT", f"/agreements/{draft['id']}", {**TEXT, **changes})
    assert len(saved["missing"]) == 1 and says in saved["missing"][0]
    res = await call(client, team["writer"], "POST", f"/agreements/{draft['id']}/sign",
                     {"signature": await name_of(client, team["writer"])}, 400)
    assert says in res["detail"]


@pytest.mark.parametrize("too_much", [
    {"deliverables": TEXT["deliverables"] * 3}, {"learning_goals": TEXT["learning_goals"] * 4}, {"summary": "x" * 2001},
    {"learning_goals": [{"goal": "French", "type": "by_magic"}]}, {"deliverables": [{"what": "x", "target_date": "soon"}]},
])
async def test_limits(client, team, policy, too_much):  # noqa: F811
    draft = await written(client, team)
    await call(client, team["writer"], "PUT", f"/agreements/{draft['id']}", {**TEXT, **too_much}, 422)


def test_names_in_the_pdf():
    assert _text("Łukasz Żółć, Ștefan, Ọlá") == "Łukasz Żółć, Ștefan, Ọlá"
    assert _text("Ṣọlá") == "Sọlá"  # the font has no Ṣ
    assert _text("<b>A & B</b>\n王") == "&lt;b&gt;A &amp; B&lt;/b&gt;<br/>?"
