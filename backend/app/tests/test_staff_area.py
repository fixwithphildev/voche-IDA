"""The staff area (migration 017): who gets in, what each role may do, and that guests stay out."""
from pathlib import Path

import pytest

from app.core.security import create_jwt
from app.db.postgres import PostgresDB
from app.db.seed import seed_db
from app.tests.test_google_sign_in import fake_google, google_token  # noqa: F401  (a fixture)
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


async def google_user(client, name, role="user"):
    """An account signed in with Google as name.ida@example.com."""
    email = f"{name}.ida@example.com"
    user = await person(client, name, "other", role)
    token = create_jwt({"sub": user["id"], "user_type": "other", "google_email": email})
    return {"id": user["id"], "email": email, "password_headers": user["headers"],
            "headers": {"Authorization": f"Bearer {token}"}}


async def on_the_list(user, role, org_id=None, active=True):
    return str(await sql(
        "INSERT INTO staff_access (email, full_name, role, org_id, is_active) VALUES ($1, 'Test Person', $2, $3, $4) RETURNING id",
        user["email"], role, org_id, active, fetch="fetchval"))


@pytest.fixture
async def team(client, bodies):
    users = {name: await google_user(client, name) for name in ("it", "hr", "head", "writer", "reader", "guest")}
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


async def staff_flags(client, headers) -> set:
    """What the account says about the staff area. The website shows the menu link from /users/me."""
    answers = [await client.get(f"{BASE}/users/me", headers=headers), await client.get(f"{BASE}/auth/me", headers=headers),
               await client.patch(f"{BASE}/users/me", json={"show_organization": True}, headers=headers)]
    assert [a.status_code for a in answers] == [200, 200, 200], [a.text for a in answers]
    return {a.json()["is_staff"] for a in answers}


# ── Getting in ───────────────────────────────────────────────────────────────

async def test_guests_stay_out(client, team, bodies):
    guest = team["guest"]
    for method, path, body in (
        ("GET", "/me", None), ("GET", "/people", None), ("POST", "/people", new_person(org_id=bodies["ghfc"])),
        ("PATCH", f"/people/{team['rows']['reader']}", {"role": "admin"}),
        ("PATCH", f"/bodies/{bodies['ghfc']}", {"country": "Kenya"}),
    ):
        res = await client.request(method, STAFF + path, json=body, headers=guest["headers"])
        assert res.status_code == 403 and res.json()["detail"]["code"] == "not_staff", (method, path, res.text)
        assert (await client.request(method, STAFF + path, json=body)).status_code in (401, 403)
    # Nothing in their account says otherwise
    assert await staff_flags(client, guest["headers"]) == {False}


async def test_a_password_never_opens_the_staff_area(client, team):
    """Anyone can register someone else's address with a password: only Google proves whose it is."""
    for name in ("it", "head"):
        await sql("UPDATE users SET email = $2 WHERE id = $1", team[name]["id"], team[name]["email"])
        res = await client.get(f"{STAFF}/me", headers=team[name]["password_headers"])
        assert res.status_code == 403 and res.json()["detail"]["code"] == "staff_google_only"
        assert await staff_flags(client, team[name]["password_headers"]) == {False}


async def test_signing_in_with_google_opens_it(client, bodies):
    await on_the_list({"email": "ada@example.com"}, "viewer", bodies["phcc"])
    # The address is compared in small letters
    res = await client.post(f"{BASE}/auth/google", json={"credential": google_token(email="Ada@Example.com")})
    assert res.status_code == 200, res.text
    headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    # A new account chooses its type first, like everyone else
    assert (await client.get(f"{STAFF}/me", headers=headers)).status_code == 401
    await sql("UPDATE users SET status = 'active', user_type = 'other' WHERE LOWER(email) = 'ada@example.com'")

    me = await client.get(f"{STAFF}/me", headers=headers)
    assert me.status_code == 200, me.text
    assert [(b["short_name"], b["my_role"], b["can_edit"]) for b in me.json()["bodies"]] == [("PHCC", "viewer", False)]
    assert await staff_flags(client, headers) == {True}
    assert await sql("SELECT last_seen_at FROM staff_access WHERE email = 'ada@example.com'", fetch="fetchval")


async def test_an_address_google_did_not_confirm_is_not_enough(client, bodies):
    first = await client.post(f"{BASE}/auth/google", json={"credential": google_token()})
    assert first.status_code == 200
    await sql("UPDATE users SET status = 'active', user_type = 'other' WHERE email = 'ada@example.com'")
    await on_the_list({"email": "boss@example.com"}, "superadmin")
    # The same Google account now shows a staff address, without the confirmation
    res = await client.post(f"{BASE}/auth/google", json={
        "credential": google_token(email="boss@example.com", email_verified=False)})
    assert res.status_code == 200
    staff = await client.get(f"{STAFF}/me", headers={"Authorization": f"Bearer {res.json()['access_token']}"})
    assert staff.status_code == 403 and staff.json()["detail"]["code"] == "staff_google_only"


async def test_voche_admins_are_superadmins_when_they_use_google(client, bodies):
    boss = await google_user(client, "boss", role="admin")
    assert (await client.get(f"{STAFF}/me", headers=boss["password_headers"])).status_code == 403
    me = (await client.get(f"{STAFF}/me", headers=boss["headers"])).json()
    assert me["superadmin"] and me["can_manage_people"] and len(me["bodies"]) == 2
    # Security staff are not
    guard = await google_user(client, "guard", role="security")
    assert (await client.get(f"{STAFF}/me", headers=guard["headers"])).status_code == 403


# ── What each role sees ──────────────────────────────────────────────────────

async def test_what_each_role_sees(client, team, bodies):
    other = await google_user(client, "other")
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
        assert all(bool(p["email"]) == (name == "head") for p in people)
        res = await client.get(f"{STAFF}/people", params={"org_id": bodies["phcc"]}, headers=team[name]["headers"])
        assert res.status_code == 404
    # An organisation that is not one of the main bodies is not part of the staff area
    res = await client.get(f"{STAFF}/people", params={"org_id": bodies["clinic"]}, headers=team["it"]["headers"])
    assert res.status_code == 404


# ── People and roles ─────────────────────────────────────────────────────────

async def test_only_superadmins_manage_people(client, team, bodies):
    for name in ("hr", "head", "writer", "reader"):
        headers = team[name]["headers"]
        res = await client.post(f"{STAFF}/people", json=new_person(org_id=bodies["ghfc"]), headers=headers)
        assert res.status_code == 403, name
        for change in ({"role": "admin"}, {"is_active": False}):
            res = await client.patch(f"{STAFF}/people/{team['rows']['reader']}", json=change, headers=headers)
            assert res.status_code == 403, name
    assert await sql("SELECT COUNT(*) FROM staff_access", fetch="fetchval") == 5


async def test_adding_someone_lets_them_in(client, team, bodies):
    it, guest = team["it"]["headers"], team["guest"]
    body = new_person(full_name="  Gigi   Guest ", email=guest["email"].upper(), role="editor", org_id=bodies["phcc"])
    res = await client.post(f"{STAFF}/people", json=body, headers=it)
    assert res.status_code == 201, res.text
    assert (res.json()["full_name"], res.json()["email"], res.json()["body_name"]) == ("Gigi Guest", guest["email"], "PHCC")
    assert (await client.get(f"{STAFF}/me", headers=guest["headers"])).json()["bodies"][0]["my_role"] == "editor"

    again = await client.post(f"{STAFF}/people", json=body, headers=it)
    assert again.status_code == 409
    # The same person can work for a second body
    second = await client.post(f"{STAFF}/people", json={**body, "role": "viewer", "org_id": bodies["ghfc"]}, headers=it)
    assert second.status_code == 201
    roles = {b["short_name"]: b["my_role"] for b in (await client.get(f"{STAFF}/me", headers=guest["headers"])).json()["bodies"]}
    assert roles == {"PHCC": "editor", "GHFC": "viewer"}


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
    assert (await client.get(f"{STAFF}/me", headers=reader)).status_code == 403  # the same login token

    # Still on record for those who manage or lead, gone for colleagues
    names = {n: len((await client.get(f"{STAFF}/people", headers=team[n]["headers"])).json()) for n in ("hr", "head", "writer")}
    assert names == {"hr": 5, "head": 3, "writer": 2}
    await client.patch(row, json={"is_active": True, "role": "editor"}, headers=it)
    assert (await client.get(f"{STAFF}/me", headers=reader)).json()["bodies"][0]["my_role"] == "editor"

    logged = await sql("SELECT action, metadata::text AS details FROM audit_logs WHERE action LIKE 'staff.%'", fetch="fetch")
    assert sorted(r["action"] for r in logged) == ["staff.role_changed", "staff.switched_off", "staff.switched_on"]
    assert not any("@" in r["details"] for r in logged)  # no addresses in a log that can't be changed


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
    async with PostgresDB.get_pool().acquire() as conn:
        for _ in range(2):  # running it again changes nothing
            await conn.execute(migration)
        await seed_db(conn)
        names = await conn.fetchval("SELECT array_agg(org_name ORDER BY org_name) FROM organizations WHERE is_lead_body")
        assert names == [
            "Global Health Finance Coalition", "Global Infectious Disease", "Global Left",
            "Infectious Disease Alliance", "Primary Healthcare Coalition",
        ]
        assert await conn.fetchval("SELECT COUNT(*) FROM organizations WHERE NOT is_lead_body") == 5
        # Nobody is let in by the migration or the sample data
        assert await conn.fetchval("SELECT COUNT(*) FROM staff_access") == 0
