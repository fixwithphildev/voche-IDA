"""The handbook and the links of the staff (migration 028): who adds what for whom, who sees it, and who changes it."""
from pathlib import Path

import pytest

from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss  # noqa: F401 (fixture)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import logged
from app.tests.test_staff_news import others  # noqa: F401 (fixture)
from app.tests.test_verifications import person, sql

HANDBOOK = {"kind": "policy", "version": "2.1", "dated": "2026-11-02"}


async def links(client, who):
    return await call(client, who, "GET", "/links")


async def titles(client, who):
    return [link["title"] for link in (await links(client, who))["links"]]


async def add(client, who, title="Shared folder", expect=201, **more):
    return await call(client, who, "POST", "/links", {"kind": "drive", "title": title, "link": "https://drive.example.com/a", **more}, expect)


async def edit(client, who, before, expect=200, **changes):
    values = {name: before[name] for name in ("title", "text", "link", "version", "dated")}
    return await call(client, who, "PUT", f"/links/{before['id']}", {**values, **changes}, expect)


async def remove(client, who, link, expect=204):
    await call(client, who, "DELETE", f"/links/{link['id']}", expect=expect)


# ── Who adds, and who sees ───────────────────────────────────────────────────

async def test_who_can_add_for_whom(client, team, bodies, policy, boss, others):  # noqa: F811
    """The same people as for the news. The handbook and the policies: only HR and the IT department."""
    here = {"org_id": bodies["ghfc"]}
    for who in (team["hr"], team["it"], boss, team["head"], team["writer"], others["teamlead"], others["project"], team["reader"]):
        seen = await links(client, who)
        assert seen["audiences"] == (await call(client, who, "GET", "/news"))["audiences"]
        assert seen["can_add_policies"] is (who in (team["hr"], team["it"]))
    await add(client, boss)
    await add(client, others["project"], kind="slack", **here)
    await add(client, others["teamlead"], department_id=others["finance"], **here)
    await add(client, others["teamlead"], department_id=policy["id"], expect=403, **here)
    await add(client, team["head"], expect=403)  # not for everyone
    await add(client, team["reader"], expect=403, **here)
    await add(client, team["hr"], expect=403, org_id=bodies["clinic"])  # not one of the main bodies

    await add(client, team["it"], "Handbook", **HANDBOOK)
    await add(client, team["hr"], "Travel policy", **HANDBOOK, **here)
    for who in (boss, team["head"], others["project"]):
        await add(client, who, expect=403, **HANDBOOK, **here)
    assert (await client.get("/api/v1/staff/links")).status_code == 401
    await call(client, team["guest"], "GET", "/links", expect=401)


async def test_who_sees_them(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc = bodies["ghfc"]
    await add(client, team["head"], "Policy team", org_id=ghfc, department_id=policy["id"])
    await add(client, team["it"], "PHCC", org_id=bodies["phcc"])
    await add(client, boss, "GHFC", org_id=ghfc)
    await add(client, team["hr"], "For all")
    await add(client, team["hr"], "a guide", kind="other")
    for who in (team["hr"], team["it"], boss):  # those for everyone first
        assert await titles(client, who) == ["a guide", "For all", "GHFC", "Policy team", "PHCC"]
    assert await titles(client, team["writer"]) == ["a guide", "For all", "GHFC", "Policy team"]
    assert await titles(client, team["reader"]) == ["a guide", "For all", "GHFC"]
    assert await titles(client, others["stranger"]) == ["a guide", "For all", "PHCC"]
    await change(client, team["hr"], team["rows"]["reader"], department_id=policy["id"])
    assert await titles(client, team["reader"]) == ["a guide", "For all", "GHFC", "Policy team"]


# ── Changing and removing ────────────────────────────────────────────────────

async def test_who_changes_and_removes_them(client, team, bodies, policy, boss, others):  # noqa: F811
    """A link belongs to those it is for: everyone who could add it can change it, also when someone else did."""
    link = await add(client, team["head"], org_id=bodies["ghfc"], text="For the reports")
    for who, may in ((team["hr"], True), (team["it"], True), (boss, True), (team["writer"], True), (others["project"], True), (team["reader"], False)):
        assert (await links(client, who))["links"][0]["can_edit"] is may
    after = await edit(client, others["project"], link, title="Reports", text="", link="https://drive.example.com/b")
    assert (after["title"], after["text"], after["link"], after["org_id"], after["kind"]) == (
        "Reports", None, "https://drive.example.com/b", bodies["ghfc"], "drive")
    await edit(client, team["reader"], link, 403)
    await remove(client, team["reader"], link, 403)
    await edit(client, others["stranger"], link, 404)
    await remove(client, others["stranger"], link, 404)

    everyone = await add(client, team["hr"], "For all")
    await edit(client, team["head"], everyone, 403)
    theirs = await add(client, team["head"], "Policy team", org_id=bodies["ghfc"], department_id=policy["id"])
    await remove(client, others["project"], theirs, 404)  # leads no department, so doesn't see it
    await remove(client, boss, link)
    await remove(client, team["writer"], theirs)
    assert await titles(client, team["it"]) == ["For all"]
    await edit(client, team["hr"], link, 404)


async def test_the_handbook_and_the_policies(client, team, bodies, boss):  # noqa: F811
    handbook = await add(client, team["hr"], "Staff handbook", org_id=bodies["ghfc"], **HANDBOOK)
    assert (handbook["version"], handbook["dated"], handbook["can_edit"]) == ("2.1", "2026-11-02", True)
    for who in (boss, team["head"], team["reader"]):
        assert (await links(client, who))["links"][0]["can_edit"] is False
        await edit(client, who, handbook, 403, version="3")
        await remove(client, who, handbook, 403)
    after = await edit(client, team["it"], handbook, version="", dated="2027-01-04")
    assert (after["version"], after["dated"]) == (None, "2027-01-04")
    await edit(client, team["hr"], handbook, 400, dated=None)
    await add(client, team["hr"], expect=400, kind="policy")  # without a date
    # Nothing else has a version
    folder = await add(client, team["hr"], version="2.1", dated="2026-11-02")
    assert (folder["version"], folder["dated"]) == (None, None)
    await remove(client, team["hr"], handbook)


@pytest.mark.parametrize("wrong", [
    {"title": " "}, {"title": "a" * 201}, {"text": "a" * 501}, {"kind": "party"}, {"link": ""}, {"link": "javascript:alert(1)"},
    {"link": "drive.example.com"}, {"link": "https://" + "a" * 500}, {"dated": "0027-01-12"}, {"version": "a" * 51},
])
async def test_what_can_not_be_saved(client, team, wrong):  # noqa: F811
    await add(client, team["hr"], expect=422, **wrong)
    assert await titles(client, team["hr"]) == []


async def test_an_admin_with_their_own_account(client, team):  # noqa: F811
    chief = await person(client, "chief", "other", "admin")
    link = await add(client, chief, "Handbook", **HANDBOOK)
    assert link["can_edit"]
    await remove(client, chief, link)


async def test_the_audit_log_says_what_it_is_not_where(client, team, bodies, policy):  # noqa: F811
    link = await add(client, team["head"], "Secret", org_id=bodies["ghfc"], department_id=policy["id"])
    await edit(client, team["head"], link, title="Secret two")
    await remove(client, team["head"], link)
    for action in ("staff.link_added", "staff.link_changed", "staff.link_removed"):
        [(target, about)] = await logged(action)
        assert target == link["id"] and (about["kind"], about["body"], about["department"]) == ("drive", "GHFC", policy["name"])
        assert "ecret" not in str(about) and "http" not in str(about)


# ── The onboarding steps ─────────────────────────────────────────────────────

async def test_the_first_steps_say_where_to_look(client, team):  # noqa: F811
    """Only as long as HR or the IT department have not written something else."""
    migration = Path(__file__).parents[1].joinpath("db/migrations/028_staff_links.sql").read_text(encoding="utf-8")
    before = "HR tells you where they are. Tick this once you have read them all."
    step = "INSERT INTO staff_onboarding_steps (title, details, days, ticked_by) VALUES ($1, $2, 1, 'person') RETURNING id"
    old, own = [await sql(step, "Read", details, fetch="fetchval") for details in (before, "Ask Hana for the handbook.")]
    await sql(migration)
    details = {row["id"]: row["details"] for row in await sql("SELECT id, details FROM staff_onboarding_steps", fetch="fetch")}
    assert details[old].startswith('They are under "Handbook and links".') and details[own] == "Ask Hana for the handbook."
    assert not any(text and "HR tells you where they are" in text for text in details.values())
