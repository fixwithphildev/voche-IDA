"""The staff area (migrations 017 and 018): codes and passwords, what each role may do, and that guests stay out."""
import asyncio
from pathlib import Path

import pytest

from app.core.security import create_jwt
from app.db.postgres import PostgresDB
from app.db.seed import seed_db
from app.tests.test_verifications import BASE, person, sql

STAFF = f"{BASE}/staff"


@pytest.fixture
async def bodies(client, setup_test_db):
    """Two of the main bodies, and an ordinary organisation."""
    async def add(name, short_name, lead):
        return str(await sql(
            "INSERT INTO organizations (org_name, short_name, org_type, country, contact_email, is_lead_body) "
            "VALUES ($1, $2, 'coalition', 'Switzerland', 'hi@example.com', $3) RETURNING org_id",
            name, short_name, lead, fetch="fetchval"))
    return {
        "ghfc": await add("Global Health Finance Coalition", "GHFC", True),
        "phcc": await add("Primary Healthcare Coalition", "PHCC", True),
        "clinic": await add("City Clinic", None, False),
    }


async def staff_login(name):
    """Signed in to the staff area as name.ida@example.com."""
    email = f"{name}.ida@example.com"
    login = await sql("INSERT INTO staff_logins (email) VALUES ($1) RETURNING id", email, fetch="fetchval")
    token = create_jwt({"sub": str(login), "area": "staff", "v": 1})
    return {"login": str(login), "email": email, "headers": {"Authorization": f"Bearer {token}"}}


async def on_the_list(user, role, org_id=None, active=True):
    return str(await sql(
        "INSERT INTO staff_access (email, full_name, role, org_id, is_active) VALUES ($1, 'Test Person', $2, $3, $4) RETURNING id",
        user["email"], role, org_id, active, fetch="fetchval"))


@pytest.fixture
async def team(client, bodies):
    users = {name: await staff_login(name) for name in ("it", "hr", "head", "writer", "reader")}
    users["guest"] = await person(client, "guest", "other")
    users["rows"] = {
        "it": await on_the_list(users["it"], "superadmin"),
        "hr": await on_the_list(users["hr"], "hr"),
        "head": await on_the_list(users["head"], "admin", bodies["ghfc"]),
        "writer": await on_the_list(users["writer"], "editor", bodies["ghfc"]),
        "reader": await on_the_list(users["reader"], "viewer", bodies["ghfc"]),
    }
    return users


def new_person(**overrides):
    return {"full_name": "Ada Obi", "email": "ada.ida@example.com", "role": "viewer", **overrides}


async def add(client, team, bodies, **overrides):
    """IT adds someone. Returns the answer, which has their one-time code."""
    res = await client.post(f"{STAFF}/people", json=new_person(**{"org_id": bodies["ghfc"], **overrides}), headers=team["it"]["headers"])
    assert res.status_code == 201, res.text
    return res.json()


async def enter(client, path, email="ada.ida@example.com", **data):
    return await client.post(f"{STAFF}/login{path}", json={"email": email, **data})


def bearer(res):
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


# ── Getting in ───────────────────────────────────────────────────────────────

async def test_guests_stay_out(client, team, bodies):
    guest = team["guest"]
    for method, path, body in (
        ("GET", "/me", None), ("GET", "/people", None), ("POST", "/people", new_person(org_id=bodies["ghfc"])),
        ("PATCH", f"/people/{team['rows']['reader']}", {"role": "admin"}),
        ("POST", f"/people/{team['rows']['reader']}/code", None),
        ("PATCH", f"/bodies/{bodies['ghfc']}", {"country": "Kenya"}),
    ):
        for headers in (guest["headers"], {}, {"Authorization": "Bearer nonsense"}):
            res = await client.request(method, STAFF + path, json=body, headers=headers)
            assert res.status_code == 401 and res.json()["detail"]["code"] == "staff_sign_in", (method, path, res.text)
    # Registering a staff address on the public site doesn't open it either, and Security staff are not staff here
    await sql("UPDATE users SET email = $2 WHERE id = $1", guest["id"], "boss.ida@example.com")
    await on_the_list({"email": "boss.ida@example.com"}, "superadmin")
    guard = await person(client, "guard", "other", "security")
    for user in (guest, guard):
        assert (await client.get(f"{STAFF}/me", headers=user["headers"])).status_code == 401


async def test_a_code_then_a_password_of_their_own(client, team, bodies):
    ada = await add(client, team, bodies)
    code = ada["code"]
    assert len(code) == 6 and code.isdigit() and ada["login_state"] == "code_waiting" and ada["code_expires_at"]
    stored = await sql("SELECT code_hash FROM staff_logins WHERE email = $1", ada["email"], fetch="fetchval")
    assert code not in stored

    # In the password box the code only leads to choosing a password
    for typed in (code, f" {code[:3]} {code[3:]}"):
        res = await enter(client, "", password=typed)
        assert res.status_code == 409 and res.json()["detail"]["code"] == "choose_password" and "access_token" not in res.text
    # Looking whether the code is right doesn't use it up. Written with a space, and the address in capitals
    assert (await enter(client, "/code", email="ADA.ida@Example.com", code=f"{code[:3]} {code[3:]}")).status_code == 204
    me = await client.get(f"{STAFF}/me", headers=bearer(await enter(client, "/password", code=code, password="k7#q")))
    assert me.json()["bodies"][0]["my_role"] == "viewer" and me.json()["staff_login"] and me.json()["full_name"] == "Ada Obi"

    # Used once. From now on it is the password
    assert (await enter(client, "/code", code=code)).status_code == 401
    assert (await enter(client, "/password", code=code, password="other1")).status_code == 401
    assert (await enter(client, "", password=code)).status_code == 401
    headers = bearer(await enter(client, "", email="Ada.Ida@example.com", password="k7#q"))
    assert (await client.get(f"{STAFF}/me", headers=headers)).status_code == 200
    assert (await enter(client, "", password="K7#q")).status_code == 401
    listed = (await client.get(f"{STAFF}/people", headers=team["it"]["headers"])).json()
    assert next(p for p in listed if p["email"] == ada["email"])["login_state"] == "ready"
    assert not any("code" in p or "password" in str(p) for p in listed)


async def test_a_code_used_twice_at_the_same_moment_works_once(client, team, bodies):
    code = (await add(client, team, bodies))["code"]
    answers = await asyncio.gather(*(enter(client, "/password", code=code, password=f"pw-{i}x") for i in range(3)))
    assert sorted(a.status_code for a in answers) == [200, 401, 401]


@pytest.mark.parametrize("password", ["k7#", "k7#q12345", "k7 q", "1234", "8765", "aaaa", "Password", "cdef", "qwerty", ""])
async def test_passwords_that_are_refused(client, team, bodies, password):
    code = (await add(client, team, bodies))["code"]
    res = await enter(client, "/password", code=code, password=password)
    assert res.status_code == 400 and res.json()["detail"]["code"] == "password_rules" and res.json()["detail"]["message"]
    res = await enter(client, "/password", code=code, password=code)
    assert res.status_code == 400
    # The code is still good, with 4 as well as with 8 characters
    assert (await enter(client, "/password", code=code, password="k7#q" if len(password) % 2 else "k7#q-2Zé")).status_code == 200


async def test_an_old_code_no_longer_works(client, team, bodies):
    ada = await add(client, team, bodies)
    await sql("UPDATE staff_logins SET code_expires_at = NOW() - INTERVAL '1 minute' WHERE email = $1", ada["email"])
    assert (await enter(client, "/code", code=ada["code"])).status_code == 401
    assert (await enter(client, "", password=ada["code"])).status_code == 401
    assert (await enter(client, "/password", code=ada["code"], password="k7#q")).status_code == 401
    listed = (await client.get(f"{STAFF}/people", headers=team["hr"]["headers"])).json()
    assert next(p for p in listed if p["email"] == ada["email"])["login_state"] == "code_expired"


async def test_guessing_a_code_in_the_password_box_counts_too(client, team, bodies):
    code = (await add(client, team, bodies))["code"]
    guesses = [await enter(client, path, **{name: "999"}) for path, name in (("", "password"), ("/code", "code")) * 3]
    assert [g.status_code for g in guesses] == [401] * 5 + [429]
    assert (await enter(client, "", password=code)).status_code == 429


@pytest.mark.parametrize("path,wrong,right", [("", "password", "password"), ("/code", "code", "code")])
async def test_guessing_is_stopped(client, team, bodies, path, wrong, right):
    ada = await add(client, team, bodies)
    secret = ada["code"]
    if not path:
        secret = "k7#q"
        assert (await enter(client, "/password", code=ada["code"], password=secret)).status_code == 200
    guess = {wrong: "999" if path else "nope"}

    # Many at once count as many
    first = await asyncio.gather(*(enter(client, path, **guess) for _ in range(8)))
    assert sorted(r.status_code for r in first) == [401] * 5 + [429] * 3
    res = await enter(client, path, **{right: secret})  # not even the right one, until the wait is over
    assert res.status_code == 429 and res.json()["detail"]["code"] == "login_wait"
    await sql("UPDATE staff_logins SET locked_until = NOW() - INTERVAL '1 second' WHERE email = $1", ada["email"])
    for _ in range(5):
        assert (await enter(client, path, **guess)).status_code == 401
    res = await enter(client, path, **{right: secret})
    assert res.status_code == 429 and res.json()["detail"]["code"] == "login_blocked"
    assert await sql("SELECT COUNT(*) FROM audit_logs WHERE action = 'staff.login_blocked'", fetch="fetchval") == 1

    # A new code opens it again
    listed = (await client.get(f"{STAFF}/people", headers=team["hr"]["headers"])).json()
    assert next(p for p in listed if p["email"] == ada["email"])["login_state"] == "blocked"
    code = (await client.post(f"{STAFF}/people/{ada['id']}/code", headers=team["hr"]["headers"])).json()["code"]
    assert (await enter(client, "/password", code=code, password="n3w!")).status_code == 200


async def test_signing_in_clears_earlier_wrong_tries(client, team, bodies):
    code = (await add(client, team, bodies))["code"]
    assert (await enter(client, "/password", code=code, password="k7#q")).status_code == 200
    for _ in range(3):
        for _ in range(4):
            assert (await enter(client, "", password="nope")).status_code == 401
        assert (await enter(client, "", password="k7#q")).status_code == 200


async def test_an_unknown_address_gets_the_same_answer(client, team, bodies):
    code = (await add(client, team, bodies))["code"]
    assert (await enter(client, "/password", code=code, password="k7#q")).status_code == 200
    for path, data in (("", {"password": "nope"}), ("/code", {"code": "000000"}), ("/password", {"code": "000000", "password": "k7#q"})):
        known, unknown = await enter(client, path, **data), await enter(client, path, email="nobody@example.com", **data)
        assert known.status_code == unknown.status_code == 401 and known.json() == unknown.json()


async def test_a_new_code_ends_the_old_password_and_sessions(client, team, bodies):
    ada = await add(client, team, bodies)
    old = bearer(await enter(client, "/password", code=ada["code"], password="k7#q"))
    res = await client.post(f"{STAFF}/people/{ada['id']}/code", headers=team["hr"]["headers"])
    assert res.status_code == 200 and res.json()["code"] and res.json()["login_state"] == "code_waiting"
    assert (await client.get(f"{STAFF}/me", headers=old)).status_code == 401
    assert (await enter(client, "", password="k7#q")).status_code == 401
    bearer(await enter(client, "/password", code=res.json()["code"], password="n3w!"))


async def test_who_makes_codes(client, team):
    async def ask(name, target):
        return (await client.post(f"{STAFF}/people/{team['rows'][target]}/code", headers=team[name]["headers"])).status_code

    for name in ("head", "writer", "reader"):
        assert await ask(name, "reader") == 403
    # HR could sign in with a code it makes: never for someone with more rights
    assert [await ask("hr", t) for t in ("it", "hr")] == [403, 403]
    await on_the_list(team["writer"], "superadmin")  # an editor in one body who is also in the IT department
    assert await ask("hr", "writer") == 403
    assert [await ask("hr", t) for t in ("head", "reader")] == [200, 200]
    shown = {p["id"]: p["can_make_code"] for p in (await client.get(f"{STAFF}/people", headers=team["hr"]["headers"])).json()}
    assert [shown[team["rows"][n]] for n in ("it", "hr", "head", "writer", "reader")] == [False, False, True, False, True]
    assert await ask("it", "hr") == 200
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = $1", team["rows"]["reader"])
    assert await ask("it", "reader") == 400


async def test_signing_out_ends_the_session(client, team):
    headers = team["reader"]["headers"]
    assert (await client.post(f"{STAFF}/logout", headers=headers)).status_code == 204
    assert (await client.get(f"{STAFF}/me", headers=headers)).status_code == 401
    assert (await client.get(f"{STAFF}/me", headers=team["writer"]["headers"])).status_code == 200


async def test_the_two_logins_stay_apart(client, team, bodies):
    """A staff login is not a VOCHE account, even if the ids were the same."""
    guest, reader = team["guest"], team["reader"]
    assert (await client.get(f"{BASE}/users/me", headers=reader["headers"])).status_code == 401
    await sql("UPDATE staff_logins SET id = $2 WHERE id = $1", reader["login"], guest["id"])
    same_id = {"Authorization": f"Bearer {create_jwt({'sub': guest['id'], 'area': 'staff', 'v': 1})}"}
    assert (await client.get(f"{STAFF}/me", headers=same_id)).status_code == 200
    assert (await client.get(f"{BASE}/users/me", headers=same_id)).status_code == 401
    assert (await client.get(f"{STAFF}/me", headers=guest["headers"])).status_code == 401


async def test_voche_admins_get_in_with_their_own_account(client, bodies):
    boss = await person(client, "boss", "other", "admin")
    me = (await client.get(f"{STAFF}/me", headers=boss["headers"])).json()
    assert me["superadmin"] and me["can_manage_people"] and not me["staff_login"] and len(me["bodies"]) == 2
    # So there is always someone who can make the first code
    res = await client.post(f"{STAFF}/people", json=new_person(role="superadmin"), headers=boss["headers"])
    assert res.status_code == 201 and res.json()["code"]
    await sql("UPDATE users SET status = 'suspended' WHERE id = $1", boss["id"])
    assert (await client.get(f"{STAFF}/me", headers=boss["headers"])).status_code == 401


# ── What each role sees ──────────────────────────────────────────────────────

async def test_what_each_role_sees(client, team, bodies):
    other = await staff_login("other")
    await on_the_list(other, "viewer", bodies["phcc"])

    async def seen(name):
        me = (await client.get(f"{STAFF}/me", headers=team[name]["headers"])).json()
        people = (await client.get(f"{STAFF}/people", headers=team[name]["headers"])).json()
        return {b["short_name"] for b in me["bodies"]}, people

    for name in ("it", "hr"):  # every body, everyone, with their addresses
        shown, people = await seen(name)
        assert shown == {"GHFC", "PHCC"} and len(people) == 6 and all(p["email"] for p in people)
    for name in ("head", "writer", "reader"):  # only their own body
        shown, people = await seen(name)
        assert shown == {"GHFC"} and {p["body_name"] for p in people} == {"GHFC"} and len(people) == 3
        assert all(bool(p["email"]) == bool(p["login_state"]) == (name == "head") for p in people)
        res = await client.get(f"{STAFF}/people", params={"org_id": bodies["phcc"]}, headers=team[name]["headers"])
        assert res.status_code == 404
    # An organisation that is not one of the main bodies is not part of the staff area
    res = await client.get(f"{STAFF}/people", params={"org_id": bodies["clinic"]}, headers=team["it"]["headers"])
    assert res.status_code == 404


# ── People and roles ─────────────────────────────────────────────────────────

async def test_only_superadmins_manage_people(client, team, bodies):
    for name in ("hr", "head", "writer", "reader"):  # HR makes codes, but doesn't choose who works here
        headers = team[name]["headers"]
        res = await client.post(f"{STAFF}/people", json=new_person(org_id=bodies["ghfc"]), headers=headers)
        assert res.status_code == 403, name
        for change in ({"role": "admin"}, {"is_active": False}):
            res = await client.patch(f"{STAFF}/people/{team['rows']['reader']}", json=change, headers=headers)
            assert res.status_code == 403, name
    assert await sql("SELECT COUNT(*) FROM staff_access", fetch="fetchval") == 5


async def test_adding_someone(client, team, bodies):
    gigi = {"full_name": "  Gigi   Obi ", "email": "GIGI.ida@example.com", "role": "editor", "org_id": bodies["phcc"]}
    first = await add(client, team, bodies, **gigi)
    assert (first["full_name"], first["email"], first["body_name"]) == ("Gigi Obi", "gigi.ida@example.com", "PHCC")
    again = await client.post(f"{STAFF}/people", json=gigi, headers=team["it"]["headers"])
    assert again.status_code == 409
    headers = bearer(await enter(client, "/password", email=first["email"], code=first["code"], password="k7#q"))

    # The same person can work for a second body, with the password they have
    second = await add(client, team, bodies, **{**gigi, "role": "viewer", "org_id": bodies["ghfc"]})
    assert second["code"] is None and second["login_state"] == "ready"
    roles = {b["short_name"]: b["my_role"] for b in (await client.get(f"{STAFF}/me", headers=headers)).json()["bodies"]}
    assert roles == {"PHCC": "editor", "GHFC": "viewer"}

    # But not for the IT department or HR: a password others may know doesn't come along
    third = await add(client, team, bodies, **{**gigi, "role": "superadmin", "org_id": None})
    assert third["code"] and third["login_state"] == "code_waiting"
    assert (await client.get(f"{STAFF}/me", headers=headers)).status_code == 401
    assert (await enter(client, "", email=first["email"], password="k7#q")).status_code == 401


async def test_a_role_must_fit_the_body(client, team, bodies):
    it = team["it"]["headers"]
    for bad in (
        new_person(role="viewer"), new_person(role="hr", org_id=bodies["ghfc"]), new_person(role="owner", org_id=bodies["ghfc"]),
        new_person(full_name="  ", org_id=bodies["ghfc"]), new_person(email="not an address", org_id=bodies["ghfc"]),
    ):
        assert (await client.post(f"{STAFF}/people", json=bad, headers=it)).status_code == 422, bad
    assert (await client.post(f"{STAFF}/people", json=new_person(org_id=bodies["clinic"]), headers=it)).status_code == 404
    res = await client.patch(f"{STAFF}/people/{team['rows']['reader']}", json={"role": "superadmin"}, headers=it)
    assert res.status_code == 400


async def test_switching_access_off_works_at_once(client, team):
    it, reader = team["it"]["headers"], team["reader"]["headers"]
    row = f"{STAFF}/people/{team['rows']['reader']}"
    assert (await client.get(f"{STAFF}/me", headers=reader)).status_code == 200
    assert (await client.patch(row, json={"is_active": False}, headers=it)).json()["is_active"] is False
    refused = await client.get(f"{STAFF}/me", headers=reader)  # the same login token
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "access_off"

    # Still on record for those who manage or lead, gone for colleagues
    names = {n: len((await client.get(f"{STAFF}/people", headers=team[n]["headers"])).json()) for n in ("hr", "head", "writer")}
    assert names == {"hr": 5, "head": 3, "writer": 2}
    await client.patch(row, json={"is_active": True, "role": "editor"}, headers=it)
    assert (await client.get(f"{STAFF}/me", headers=reader)).json()["bodies"][0]["my_role"] == "editor"

    logged = await sql("SELECT action, metadata::text AS details FROM audit_logs WHERE action LIKE 'staff.%'", fetch="fetch")
    assert sorted(r["action"] for r in logged) == ["staff.role_changed", "staff.switched_off", "staff.switched_on"]
    assert not any("@" in r["details"] for r in logged)  # no addresses in a log that can't be changed


async def test_the_audit_log_names_staff(client, team, bodies):
    ada = await add(client, team, bodies)
    await enter(client, "/password", code=ada["code"], password="k7#q")
    await client.post(f"{STAFF}/people/{ada['id']}/code", headers=team["hr"]["headers"])
    await sql("UPDATE staff_access SET full_name = 'Helen HR' WHERE id = $1", team["rows"]["hr"])
    admin = await person(client, "boss", "other", "admin")
    for team_only in (True, False):
        log = await client.get(f"{BASE}/system/audit-logs", params={"category": "staff", "team_only": team_only}, headers=admin["headers"])
        assert [(e["action"], e["actor_name"], e["actor_role"]) for e in log.json()["data"]] == [
            ("staff.code_made", "Helen HR", "staff"), ("staff.password_chosen", "Ada Obi", "staff"), ("staff.added", "Test Person", "staff")]
        assert ada["code"] not in log.text and "k7#q" not in log.text and "@" not in str([e["metadata"] for e in log.json()["data"]])


async def test_nobody_changes_their_own_access(client, team):
    row = f"{STAFF}/people/{team['rows']['it']}"
    for change in ({"is_active": False}, {"role": "hr"}):
        assert (await client.patch(row, json=change, headers=team["it"]["headers"])).status_code == 400
    assert (await client.patch(row, json={"full_name": "Ida Tech"}, headers=team["it"]["headers"])).json()["full_name"] == "Ida Tech"


# ── Body details ─────────────────────────────────────────────────────────────

async def test_who_edits_a_body(client, team, bodies):
    ghfc, phcc = f"{STAFF}/bodies/{bodies['ghfc']}", f"{STAFF}/bodies/{bodies['phcc']}"
    for name, status in (("it", 200), ("head", 200), ("writer", 200), ("reader", 403), ("hr", 403)):
        res = await client.patch(ghfc, json={"description": f"By {name}"}, headers=team[name]["headers"])
        assert res.status_code == status, (name, res.text)
    assert (await client.patch(phcc, json={"description": "Mine"}, headers=team["head"]["headers"])).status_code == 404

    editor = team["writer"]["headers"]
    saved = await client.patch(ghfc, json={"website": "https://example.org", "contact_email": None, "country": None}, headers=editor)
    assert saved.json()["website"] == "https://example.org" and saved.json()["contact_email"] == "hi@example.com"
    assert (await client.patch(ghfc, json={"website": ""}, headers=editor)).json()["website"] is None
    assert (await client.patch(ghfc, json={"website": "javascript:alert(1)"}, headers=editor)).status_code == 422
    # The name and being a main body can't be changed here
    await client.patch(ghfc, json={"name": "Other", "is_lead_body": False}, headers=editor)
    assert await sql("SELECT org_name FROM organizations WHERE org_id = $1 AND is_lead_body", bodies["ghfc"], fetch="fetchval") \
        == "Global Health Finance Coalition"


# ── The five bodies ──────────────────────────────────────────────────────────

async def test_the_main_bodies_are_there_and_the_sample_data_keeps_them(setup_test_db):
    migration = (Path(__file__).resolve().parents[1] / "db" / "migrations" / "017_staff_area.sql").read_text(encoding="utf-8")
    logins = (Path(__file__).resolve().parents[1] / "db" / "migrations" / "018_staff_logins.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        for _ in range(2):  # running it again changes nothing
            await conn.execute(migration)
            await conn.execute(logins)
        await seed_db(conn)
        names = await conn.fetchval("SELECT array_agg(org_name ORDER BY org_name) FROM organizations WHERE is_lead_body")
        assert names == [
            "Global Health Finance Coalition", "Global Infectious Disease", "Global Left",
            "Infectious Disease Alliance", "Primary Healthcare Coalition",
        ]
        assert await conn.fetchval("SELECT COUNT(*) FROM organizations WHERE NOT is_lead_body") == 5
        # Nobody is let in by the migration or the sample data
        assert await conn.fetchval("SELECT COUNT(*) FROM staff_access") == 0
        assert await conn.fetchval("SELECT COUNT(*) FROM staff_logins") == 0
