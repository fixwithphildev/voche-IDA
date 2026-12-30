"""Asking for a community and starting one, the sections a community uses, and closing a whole community."""
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.models.user_model import UserModel
from app.tests.test_community_committees import NEW, make_committee, settings, slugs
from app.tests.test_community_items import share as add_resource, suggest
from app.tests.test_community_sharing import answer, received, share, share_id
from app.tests.test_community_spaces import call, code, ida, make_space, names, people, show, told  # noqa: F401  (ida and people are fixtures)
from app.tests.test_mentions import rename, run, suggested, write
from app.tests.test_moderation import BASE, fetch, fetchrow, make_community, make_post, make_user, notifications_for

pytestmark = pytest.mark.anyio

HOSTING = f"{BASE}/community/hosting"
ASKED = {
    "organisation": "Coalición Salud", "name": "Salud Comunitaria", "purpose": "For the health workers of our coalition.",
    "run_by": "I coordinate the coalition. Two colleagues read new posts.", "link": "https://www.example.org",
    "language": "es", "membership": "no",
}


async def hosting(client, method, path, user=None, **kwargs):
    return await client.request(method, f"{HOSTING}{path}", headers=user["headers"] if user else {}, **kwargs)


async def ask(client, user, **changes):
    return await hosting(client, "PUT", "/mine", user, json={**ASKED, **changes})


async def overview(client, admin) -> dict:
    res = await hosting(client, "GET", "", admin)
    assert res.status_code == 200, res.text
    return res.json()


async def decide(client, admin, approve=True, waiting=None, **more):
    waiting = waiting or (await overview(client, admin))["waiting"][0]
    return await hosting(client, "POST", f"/requests/{waiting['id']}/decision", admin,
                         json={"approve": approve, "submitted_at": waiting["submitted_at"], **more})


async def counted(client, admin) -> int:
    return (await client.get(f"{BASE}/system/admin/overview", headers=admin["headers"])).json()["queues"]["pending_communities"]


# ----------------------------------------------------------------------
# Asking
# ----------------------------------------------------------------------
async def test_a_yes_makes_the_community_and_its_owner(client, people):  # noqa: F811
    asker, admin = people["outsider"], people["voche"]
    res = await ask(client, asker)
    assert res.status_code == 200, res.text
    assert [(a["status"], a["name"], a["language"], a["community_slug"]) for a in res.json()] == [("pending", "Salud Comunitaria", "es", None)]
    assert await told(admin) == ["An organisation asks for a community"] and await told(people["member"]) == []

    waiting = (await overview(client, admin))["waiting"]
    assert [(w["organisation"], w["email"], w["membership"], w["refused_before"]) for w in waiting] == [("Coalición Salud", asker["email"], "no", 0)]
    assert await slugs(client, asker) == {}  # nothing exists before the yes

    assert (await decide(client, admin, hosting="fee")).status_code == 204
    space = await show(client, asker, "salud-comunitaria")
    assert (space["my_role"], space["visibility"], space["joining"], space["language"]) == ("owner", "listed", "request", "es")
    assert (space["description"], space["sections_off"], space["parent_slug"]) == (ASKED["purpose"], [], None)
    assert "hosting" not in space  # what was agreed is not for the members
    assert (await settings(client, asker, "salud-comunitaria")).status_code == 204
    note = (await notifications_for(asker, "community_update"))[0]
    assert (note["title"], note["link"]) == ("Salud Comunitaria is ready", "/community/salud-comunitaria?tab=manage")
    mine = (await hosting(client, "GET", "/mine", asker)).json()
    assert [(a["status"], a["community_slug"]) for a in mine] == [("approved", "salud-comunitaria")]

    found = await overview(client, admin)
    assert found["waiting"] == [] and found["communities"] == [{
        "slug": "salud-comunitaria", "name": "Salud Comunitaria", "visibility": "listed", "hosting": "fee", "is_open": True,
        "member_count": 1, "owners": ["Test outsider"],
    }]
    logged = await fetchrow("SELECT * FROM audit_logs WHERE action = 'community.started'")
    assert str(logged["user_id"]) == admin["id"] and "Coalición Salud" in logged["metadata"]
    assert code(await decide(client, admin, waiting=waiting[0])) == (409, "ALREADY_DECIDED")
    assert (await ask(client, asker, name="Another one")).status_code == 200  # they can ask for a second one


async def test_a_no_says_why(client, people):  # noqa: F811
    asker, admin = people["outsider"], people["voche"]
    await ask(client, asker)
    assert code(await decide(client, admin, approve=False)) == (422, "REASON_NEEDED")
    assert (await decide(client, admin, approve=False, reason="Please tell us more about the coalition.")).status_code == 204
    note = (await notifications_for(asker, "community_update"))[0]
    assert "Please tell us more" in note["message"] and note["link"] == "/communities/apply"
    assert await slugs(client, admin) == {}
    assert (await fetchrow("SELECT action FROM audit_logs WHERE action LIKE 'community.start%'"))["action"] == "community.start_refused"

    again = (await ask(client, asker, purpose="For 300 health workers in Mexico.")).json()
    assert [(a["status"], a["reason"]) for a in again] == [("pending", None), ("refused", "Please tell us more about the coalition.")]
    assert (await overview(client, admin))["waiting"][0]["refused_before"] == 1


async def test_changing_a_request_and_taking_it_back(client, people):  # noqa: F811
    asker, admin = people["outsider"], people["voche"]
    await ask(client, asker)
    read = (await overview(client, admin))["waiting"][0]
    mine = (await ask(client, asker, name="Salud para todos")).json()
    assert [a["name"] for a in mine] == ["Salud para todos"]  # still one
    assert len(await told(admin)) == 1 and await counted(client, admin) == 1
    assert code(await decide(client, admin, waiting=read)) == (409, "CHANGED")

    # Who is suspended can't run a community
    await run("UPDATE users SET status = 'suspended' WHERE id = $1", asker["id"])
    read = {**read, "submitted_at": mine[0]["submitted_at"]}
    assert code(await decide(client, admin, waiting=read)) == (409, "NOT_ACTIVE")
    assert await counted(client, admin) == 0
    await run("UPDATE users SET status = 'active' WHERE id = $1", asker["id"])

    assert (await hosting(client, "DELETE", "/mine", asker)).status_code == 204
    assert code(await hosting(client, "DELETE", "/mine", asker)) == (404, "NOT_FOUND")
    assert code(await decide(client, admin, waiting=read)) == (404, "NOT_FOUND")
    assert (await hosting(client, "GET", "/mine", asker)).json() == []


async def test_a_name_belongs_to_one_community(client, people):  # noqa: F811
    asker, admin = people["outsider"], people["voche"]
    await make_space("ida")
    await make_space("secret", "hidden", "invite")
    assert code(await ask(client, asker, name="SPACE ida")) == (409, "NAME_TAKEN")
    # They don't learn that a hidden one exists; the admin does, and chooses another name
    assert (await ask(client, asker, name="Space secret")).status_code == 200
    assert code(await decide(client, admin)) == (409, "NAME_TAKEN")
    assert (await decide(client, admin, name="Space two")).status_code == 204
    assert (await show(client, asker, "space-two"))["my_role"] == "owner"


@pytest.mark.parametrize("changes", [
    {"organisation": " "}, {"name": "ab"}, {"purpose": ""}, {"run_by": " "}, {"language": "xx"}, {"membership": "maybe"},
    {"link": "http://example.org"}, {"link": "javascript:alert(1)"}, {"link": "https://user:secret@example.org"},
])
async def test_what_a_request_needs(client, people, changes):  # noqa: F811
    assert (await ask(client, people["outsider"], **changes)).status_code == 422


async def test_without_a_link(client, people):  # noqa: F811
    assert (await ask(client, people["outsider"], link="")).json()[0]["link"] is None


async def test_a_company_is_checked_first(client, people):  # noqa: F811
    company = await make_user(client, "rep@example.com", "industry")
    assert code(await ask(client, company)) == (403, "COMPANY_NOT_VERIFIED")
    assert await fetchrow("SELECT 1 FROM community_applications") is None


async def test_only_voche_admins_decide(client, people, ida):  # noqa: F811
    await ask(client, people["outsider"])
    security = await make_user(client, "security@example.com", "patient")
    await run("UPDATE users SET platform_role = 'security' WHERE id = $1", security["id"])
    waiting = (await overview(client, people["voche"]))["waiting"][0]
    new = {"name": "One more", "description": "A community."}
    for user, status in ((None, 401), (people["owner"], 403), (people["outsider"], 403), (security, 403)):
        assert (await hosting(client, "GET", "", user)).status_code == status
        assert (await hosting(client, "POST", "", user, json=new)).status_code == status
        assert (await decide(client, user or {"headers": {}}, waiting=waiting)).status_code == status
        assert (await hosting(client, "PUT", "/communities/ida", user, json={"hosting": "fee"})).status_code == status
        assert (await hosting(client, "POST", "/communities/ida/open", user)).status_code == status
    assert (await hosting(client, "GET", "/mine")).status_code == 401 and (await hosting(client, "PUT", "/mine", json=ASKED)).status_code == 401


async def test_what_happens_when_the_account_is_deleted(client, people):  # noqa: F811
    await ask(client, people["outsider"])
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(people["outsider"]["id"])
    assert await fetchrow("SELECT 1 FROM community_applications") is None


# ----------------------------------------------------------------------
# Started by a VOCHE admin
# ----------------------------------------------------------------------
async def test_an_admin_starts_one(client, people):  # noqa: F811
    admin = people["voche"]
    res = await hosting(client, "POST", "", admin, json={"name": "Global Health", "description": "A community.", "visibility": "hidden"})
    assert res.status_code == 201 and res.json()["slug"] == "global-health"
    space = await show(client, admin, "global-health")
    assert (space["my_role"], space["joining"], space["language"]) == ("owner", "invite", "en")
    assert code(await hosting(client, "POST", "", admin, json={"name": "global HEALTH", "description": "Again."})) == (409, "NAME_TAKEN")
    assert (await call(client, "GET", "/global-health", people["member"])).status_code == 404

    assert (await hosting(client, "PUT", "/communities/global-health", admin, json={"hosting": "member"})).status_code == 204
    assert (await overview(client, admin))["communities"][0]["hosting"] == "member"
    assert (await hosting(client, "PUT", "/communities/nowhere", admin, json={"hosting": "member"})).status_code == 404
    # Only a VOCHE admin changes the name of a community
    hidden = {"visibility": "hidden", "joining": "invite"}
    assert (await settings(client, admin, "global-health", name="Global Health Now", **hidden)).status_code == 204
    assert (await show(client, admin, "global-health"))["name"] == "Global Health Now"
    await make_space("ida")
    assert code(await settings(client, admin, "global-health", name="space IDA", **hidden)) == (409, "NAME_TAKEN")


# ----------------------------------------------------------------------
# Sections
# ----------------------------------------------------------------------
async def test_nothing_new_in_a_section_that_is_off(client, people, ida):  # noqa: F811
    owner, member = people["owner"], people["member"]
    post = await make_post(client, ida, people["moderator"], title="From before")
    event = (await suggest(client, people["moderator"], ida)).json()["event_id"]
    assert (await settings(client, owner, "ida", sections_off=["resources", "events", "discussions", "events"])).status_code == 204
    assert (await show(client))["sections_off"] == ["discussions", "events", "resources"]
    assert next(s for s in (await call(client, "GET", "")).json() if s["slug"] == "ida")["sections_off"] == ["discussions", "events", "resources"]

    for user in (owner, member, people["voche"]):  # also not from its admins
        await write(client, ida, user, "Is anyone here today?", expect=409)
        await write(client, ida, user, "Is anyone here today?", post_id=post["post_id"], expect=409)
        assert code(await suggest(client, user, ida)) == (409, "SECTION_IS_OFF")
        assert code(await add_resource(client, user, ida)) == (409, "SECTION_IS_OFF")
    assert "doesn't use events" in (await suggest(client, member, ida)).text

    # What was there stays, and its writer can still correct it
    url = f"{BASE}/community/{ida}/posts/{post['post_id']}"
    assert (await client.get(url, headers=member["headers"])).status_code == 200
    assert (await client.patch(url, headers=people["moderator"]["headers"], json={"title": "From before, corrected"})).status_code == 200
    assert (await client.get(f"{BASE}/events/{event}", headers=member["headers"])).status_code == 200

    assert (await settings(client, owner, "ida")).status_code == 204  # said nothing about sections: they stay as they are
    assert len((await show(client))["sections_off"]) == 3
    assert (await settings(client, owner, "ida", sections_off=[])).status_code == 204
    await write(client, ida, member, "Is anyone here today?")
    logged = await fetch("SELECT metadata FROM audit_logs WHERE action = 'community.settings_changed' ORDER BY created_at")
    assert '"after": ["discussions", "events", "resources"]' in logged[0]["metadata"]


async def test_sections_and_language_are_checked(client, people, ida):  # noqa: F811
    for changes in ({"sections_off": ["committees"]}, {"language": "xx"}, {"language": "English"}):
        assert (await settings(client, people["owner"], "ida", **changes)).status_code == 422
    assert (await settings(client, people["owner"], "ida", language="fr")).status_code == 204
    assert (await call(client, "POST", "/ida/committees", people["owner"], json=NEW)).status_code == 201
    assert (await show(client, None, "ida-vaccines-committee"))["language"] == "fr"  # like the community it is in


async def test_nothing_is_shared_into_a_section_that_is_off(client, people, ida):  # noqa: F811
    phcc = await make_user(client, "phcc@example.com", "patient")
    await make_space("phcc", moderator=phcc, owner=people["voche"])
    first, second = [(await make_post(client, ida, people["owner"], title=title))["post_id"] for title in ("First note", "Second note")]
    assert (await share(client, people["owner"], "post", first)).status_code == 201
    asked = await share_id(client, people["owner"], "post", first)
    assert (await settings(client, people["voche"], "phcc", sections_off=["discussions"])).status_code == 204
    assert code(await share(client, people["owner"], "post", second)) == (409, "SECTION_IS_OFF")
    assert code(await answer(client, phcc, asked)) == (409, "SECTION_IS_OFF")
    assert (await answer(client, phcc, asked, accept=False)).status_code == 204
    assert await received(client, phcc) == {}


async def test_a_community_can_keep_its_members_to_itself(client, people, ida):  # noqa: F811
    await rename(Ada=people["owner"], Ben=people["moderator"], Me=people["member"])
    assert await suggested(client, ida, people["member"], search="ada") == ["Ada"]
    assert (await settings(client, people["owner"], "ida", sections_off=["members"])).status_code == 204
    for who in ("member", "guest"):
        assert code(await call(client, "GET", "/ida/members", people[who])) == (403, "MODERATORS_ONLY")
    for who in ("moderator", "admin", "owner", "voche"):
        assert len(await names(client, people[who])) == 5

    # Also not by mentioning someone, or in the people directory
    assert await suggested(client, ida, people["member"]) == []
    post = await write(client, ida, people["moderator"], "Who has nets left over in the north?")
    assert await suggested(client, ida, people["member"], post_id=post["post_id"]) == ["Ben"]
    await write(client, ida, people["member"], "Perhaps @Ada knows.", people["owner"], post_id=post["post_id"])
    assert await fetchrow("SELECT 1 FROM content_mentions") is None
    for who, choices, status in (("member", [], 403), ("moderator", ["ida"], 200)):
        headers = people[who]["headers"]
        found = (await client.get(f"{BASE}/directory/filters", headers=headers)).json()
        assert [c["slug"] for c in found["communities"]] == choices
        assert (await client.get(f"{BASE}/directory", params={"community": "ida"}, headers=headers)).status_code == status


async def test_an_open_forum_has_all_sections(client, people):  # noqa: F811
    await write(client, await make_community(), people["member"], "Is anyone here today?")


# ----------------------------------------------------------------------
# Closing a whole community
# ----------------------------------------------------------------------
async def test_closing_a_community_takes_everything_in_it(client, people, ida):  # noqa: F811
    admin = people["voche"]
    await make_committee("early", owner=people["member"])
    await make_committee("vaccines", owner=people["member"])
    await make_committee("nets", parent="vaccines", member=people["guest"])
    await make_committee("board", visibility="hidden", joining="invite", owner=people["moderator"])
    await run("UPDATE communities SET is_group = TRUE WHERE slug = 'nets'")
    assert (await call(client, "POST", "/early/close", people["owner"])).status_code == 204
    await make_space("phcc")

    assert code(await call(client, "POST", "/ida/close", people["owner"])) == (403, "VOCHE_ADMINS_ONLY")
    waiting = (await suggest(client, people["guest"], (await show(client, admin, "nets"))["community_id"])).json()["event_id"]
    assert code(await call(client, "POST", "/ida/close", admin)) == (409, "SOMETHING_WAITS")
    await run("DELETE FROM events WHERE event_id = $1", waiting)
    assert (await call(client, "POST", "/ida/close", admin)).status_code == 204
    assert await slugs(client, admin) == {"phcc": None}
    assert (await notifications_for(people["owner"], "community_update"))[0]["link"] == "/community"
    assert [(c["slug"], c["is_open"]) for c in (await overview(client, admin))["communities"]] == [("phcc", True), ("ida", False)]
    assert (await ask(client, people["outsider"], name="Space ida")).status_code == 200  # they can't know, the admin will
    assert code(await decide(client, admin)) == (409, "NAME_TAKEN")

    assert (await hosting(client, "POST", "/communities/ida/open", admin)).status_code == 204
    assert (await hosting(client, "POST", "/communities/ida/open", admin)).status_code == 404
    assert await slugs(client, admin) == {"phcc": None, "ida": None, "vaccines": "ida", "nets": "vaccines", "board": "ida"}  # not early
    assert (await show(client, people["owner"]))["my_role"] == "owner"
    logged = await fetch("SELECT action, metadata FROM audit_logs WHERE action IN ('community.closed', 'community.reopened') ORDER BY created_at")
    assert [r["action"] for r in logged] == ["community.closed", "community.reopened"] and "Space nets" in logged[0]["metadata"]


async def test_the_migration_can_run_again(client, people, ida):  # noqa: F811
    await ask(client, people["outsider"])
    await settings(client, people["owner"], "ida", sections_off=["events"], language="fr")
    sql = (MIGRATIONS_DIR / "051_community_requests_and_sections.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(sql)
    space = await show(client)
    assert (space["sections_off"], space["language"]) == (["events"], "fr") and await counted(client, people["voche"]) == 1
