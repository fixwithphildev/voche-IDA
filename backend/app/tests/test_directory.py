"""The people directory: only people who asked to be in it, and nobody sees what they shouldn't."""
import json

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_community_spaces import code, make_space
from app.tests.test_moderation import BASE, fetch, fetchrow, make_user, notifications_for

DIRECTORY = f"{BASE}/directory"
TEXTS = {
    "role_title": "Community nurse", "country": "KE", "about": "I run a vaccine clinic near Kisumu.",
    "languages": ["en", "sw"], "topics": ["Malaria", "Vaccines"], "link": "https://www.linkedin.com/in/example",
}


async def sql(query, *args):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.execute(query, *args)


async def call(client, method, path="", user=None, **kwargs):
    return await client.request(method, f"{DIRECTORY}{path}", headers=user["headers"] if user else {}, **kwargs)


async def send(client, user, **changes) -> dict:
    res = await call(client, "PUT", "/me", user, json={**TEXTS, **changes})
    assert res.status_code == 200, res.text
    return res.json()


async def answer(client, moderator, user, decision="approve", reason=None):
    waiting = {p["user_id"]: p for p in (await call(client, "GET", "/waiting", moderator)).json()["data"]}
    return await call(client, "POST", f"/{user['id']}/decision", moderator, json={
        "decision": decision, "reason": reason, "submitted_at": waiting[user["id"]]["submitted_at"],
    })


async def listed(client, moderator, *users, **changes) -> None:
    for user in users:
        await send(client, user, **changes)
        res = await answer(client, moderator, user)
        assert res.status_code == 204, res.text


async def seen(client, user, **params) -> set:
    """The ids of the people this user finds. Every way to look has to agree about each of them."""
    res = await call(client, "GET", "", user, params=params)
    assert res.status_code == 200, res.text
    found = {p["user_id"] for p in res.json()["data"]}
    assert res.json()["meta"]["total"] == len(found)
    return found


async def make_organisation(name, *members, org_type="hospital", verified=False) -> str:
    async with PostgresDB.get_pool().acquire() as conn:
        org_id = str(await conn.fetchval(
            "INSERT INTO organizations (org_name, org_type, country, contact_email, verification_status) "
            "VALUES ($1, $2, 'Kenya', 'org@example.com', $3) RETURNING org_id", name, org_type, "verified" if verified else "unverified",
        ))
        for user in members:
            await conn.execute("INSERT INTO organization_members (org_id, user_id, role, status) VALUES ($1, $2, 'member', 'approved')",
                               org_id, user["id"])
    return org_id


async def verify_company(user, org_id) -> None:
    await sql("INSERT INTO verifications (user_id, organisation_id, target_type, license_number, status) "
              "VALUES ($1, $2, 'corporate_rep', 'REG-1', 'approved')", user["id"], org_id)


@pytest.fixture
async def people(client, setup_test_db):
    kinds = {"nurse": "healthcare_professional", "patient": "patient", "carer": "caregiver", "researcher": "researcher",
             "company": "industry", "voche": "admin"}
    return {name: await make_user(client, f"{name}@example.com", kind) for name, kind in kinds.items()}


# ----------------------------------------------------------------------
# Who is in it
# ----------------------------------------------------------------------
async def test_nobody_is_listed_without_asking(client, people):
    await sql("UPDATE user_profiles SET profile_visibility = 'public', bio = 'I live with HIV'")
    assert await seen(client, people["researcher"]) == set()
    mine = (await call(client, "GET", "/me", people["nurse"])).json()
    assert mine["status"] is None and mine["about"] is None
    res = await call(client, "GET", f"/{people['nurse']['id']}", people["researcher"])
    assert code(res) == (404, "NOT_FOUND")


async def test_a_profile_waits_until_the_team_read_it(client, people):
    nurse, researcher, voche = people["nurse"], people["researcher"], people["voche"]
    assert (await send(client, nurse))["status"] == "pending"
    assert await seen(client, researcher) == set() == await seen(client, nurse)
    assert [n["title"] for n in await notifications_for(voche, "moderation_action")] == ["New profile to review"]
    overview = (await client.get(f"{BASE}/system/admin/overview", headers=voche["headers"])).json()
    assert overview["queues"]["pending_profiles"] == 1

    assert (await answer(client, voche, nurse)).status_code == 204
    assert await seen(client, researcher) == {nurse["id"]}
    person = (await call(client, "GET", f"/{nurse['id']}", researcher)).json()
    assert {text: person[text] for text in TEXTS} == TEXTS and person["is_me"] is False
    assert (await call(client, "GET", f"/{nurse['id']}", nurse)).json()["is_me"] is True
    assert "You are in the directory" in [n["title"] for n in await notifications_for(nurse, "moderation_action")]
    assert (await call(client, "GET", "/waiting", voche)).json() == {"data": [], "total": 0}

    # Out at once, and nothing is kept
    assert (await call(client, "DELETE", "/me", nurse)).status_code == 204
    assert await seen(client, researcher) == set() and await fetch("SELECT * FROM directory_profiles") == []
    assert (await call(client, "DELETE", "/me", nurse)).status_code == 404


async def test_a_refusal_says_why_and_can_be_put_right(client, people):
    nurse, voche = people["nurse"], people["voche"]
    await send(client, nurse, about="Buy my miracle cure")
    assert code(await answer(client, voche, nurse, "reject")) == (422, "REASON_NEEDED")
    assert (await answer(client, voche, nurse, "reject", "No advertising, please.")).status_code == 204
    mine = (await call(client, "GET", "/me", nurse)).json()
    assert (mine["status"], mine["reason"]) == ("refused", "No advertising, please.")
    assert await seen(client, people["researcher"]) == set()
    # Even when only words are taken away: the team said no to it
    mine = await send(client, nurse, about="")
    assert (mine["status"], mine["reason"]) == ("pending", None)


async def test_only_new_words_wait_again(client, people):
    nurse, researcher, voche = people["nurse"], people["researcher"], people["voche"]
    await listed(client, voche, nurse)
    for fewer in ({"country": "UG"}, {"languages": ["fr"]}, {"about": None}, {"topics": ["Malaria"]}, {"link": ""}):
        assert (await send(client, nurse, **fewer))["status"] == "listed", fewer
        await sql("UPDATE directory_profiles SET about = $1, topics = $2, link = $3", TEXTS["about"], TEXTS["topics"], TEXTS["link"])
    for new in ({"about": "Something else"}, {"role_title": "Doctor"}, {"link": "https://example.com/me"}, {"topics": ["HIV/AIDS"]}):
        assert (await send(client, nurse, **new))["status"] == "pending", new
        assert await seen(client, researcher) == set()
        await sql("UPDATE directory_profiles SET status = 'listed', about = $1, role_title = $2, topics = $3, link = $4",
                  TEXTS["about"], TEXTS["role_title"], TEXTS["topics"], TEXTS["link"])


async def test_the_team_decides_about_what_it_read(client, people):
    nurse, voche = people["nurse"], people["voche"]
    await send(client, nurse)
    [read] = (await call(client, "GET", "/waiting", voche)).json()["data"]
    assert read["email"] == nurse["email"]
    await send(client, nurse, about="Something nobody read")
    body = {"decision": "approve", "submitted_at": read["submitted_at"]}
    assert code(await call(client, "POST", f"/{nurse['id']}/decision", voche, json=body)) == (409, "CHANGED")
    assert (await answer(client, voche, nurse)).status_code == 204
    assert code(await call(client, "POST", f"/{nurse['id']}/decision", voche, json=body)) == (409, "ALREADY_DECIDED")


async def test_the_team_can_take_someone_out(client, people):
    nurse, voche = people["nurse"], people["voche"]
    await listed(client, voche, nurse)
    assert (await call(client, "POST", f"/{nurse['id']}/take-out", voche, json={"reason": " "})).status_code == 422
    assert (await call(client, "POST", f"/{nurse['id']}/take-out", voche, json={"reason": "This isn't your real job."})).status_code == 204
    assert await seen(client, people["researcher"]) == set()
    assert (await call(client, "GET", "/me", nurse)).json()["reason"] == "This isn't your real job."
    assert code(await call(client, "POST", f"/{nurse['id']}/take-out", voche, json={"reason": "Again"})) == (404, "NOT_FOUND")
    done = await fetch("SELECT action, user_id FROM audit_logs WHERE action LIKE 'directory.%' ORDER BY created_at")
    assert [(r["action"], str(r["user_id"])) for r in done] == [("directory.approved", voche["id"]), ("directory.taken_out", voche["id"])]


async def test_only_the_team_decides_and_not_about_themselves(client, people):
    nurse, researcher, voche = people["nurse"], people["researcher"], people["voche"]
    await send(client, nurse)
    assert (await call(client, "GET", "/waiting", nurse)).status_code == 403
    submitted = json.loads(json.dumps((await fetchrow("SELECT submitted_at FROM directory_profiles"))["submitted_at"].isoformat()))
    body = {"decision": "approve", "submitted_at": submitted}
    for user, path, sent in ((nurse, "decision", body), (researcher, "decision", body), (researcher, "take-out", {"reason": "No"})):
        assert (await call(client, "POST", f"/{nurse['id']}/{path}", user, json=sent)).status_code == 403
    await sql("UPDATE users SET platform_role = 'security' WHERE id = $1", nurse["id"])
    assert code(await call(client, "POST", f"/{nurse['id']}/decision", nurse, json=body)) == (403, "YOUR_OWN")
    # An admin's own profile doesn't wait, like an admin's own event
    assert (await send(client, voche))["status"] == "listed"


# ----------------------------------------------------------------------
# Who sees whom
# ----------------------------------------------------------------------
async def test_people_without_an_account_see_nothing(client, people):
    await listed(client, people["voche"], people["nurse"])
    for method, path in (("GET", ""), ("GET", "/filters"), ("GET", "/me"), ("GET", f"/{people['nurse']['id']}"), ("GET", "/waiting"),
                         ("PUT", "/me"), ("DELETE", "/me")):
        res = await call(client, method, path, **({"json": TEXTS} if method == "PUT" else {}))
        assert res.status_code == 401 and "Kisumu" not in res.text, path


async def test_private_details_never_show(client, people):
    nurse, researcher = people["nurse"], people["researcher"]
    await sql("UPDATE user_profiles SET bio = 'secret bio', condition = 'secret condition', license_number = 'secret licence', "
              "location = 'secret town', interests = '[\"secret interest\"]' WHERE user_id = $1", nurse["id"])
    await listed(client, people["voche"], nurse)
    for path in ("", f"/{nurse['id']}", "/filters"):
        text = (await call(client, "GET", path, researcher)).text
        assert "secret" not in text and nurse["email"] not in text, path
    # Nor can they be guessed by searching
    for q in ("secret", nurse["email"], "example.com"):
        assert await seen(client, researcher, q=q) == set()


async def test_blocked_people_dont_see_each_other(client, people):
    nurse, researcher = people["nurse"], people["researcher"]
    await listed(client, people["voche"], nurse, researcher)
    await sql("INSERT INTO user_blocks (blocker_id, blocked_id) VALUES ($1, $2)", nurse["id"], researcher["id"])
    for one, other in ((nurse, researcher), (researcher, nurse)):
        assert await seen(client, one) == {one["id"]}
        assert code(await call(client, "GET", f"/{other['id']}", one)) == (404, "NOT_FOUND")
    assert await seen(client, people["patient"]) == {nurse["id"], researcher["id"]}


async def test_companies_and_patients_dont_see_each_other(client, people):
    company, patient, carer, nurse, voche = (people[n] for n in ("company", "patient", "carer", "nurse", "voche"))
    acme = await make_organisation("Acme Pharma", org_type="corporate", verified=True)
    # Not before the company is verified: neither looking nor being found
    for method, path in (("GET", ""), ("GET", "/filters"), ("GET", f"/{nurse['id']}"), ("PUT", "/me")):
        assert code(await call(client, method, path, company, json=TEXTS if method == "PUT" else None)) == (403, "COMPANY_NOT_VERIFIED")
    await verify_company(company, acme)
    await listed(client, voche, company, patient, carer, nurse)

    assert await seen(client, company) == {company["id"], nurse["id"]}
    for one in (patient, carer):
        assert await seen(client, one) == {patient["id"], carer["id"], nurse["id"]}
        assert code(await call(client, "GET", f"/{one['id']}", company)) == (404, "NOT_FOUND")
        assert code(await call(client, "GET", f"/{company['id']}", one)) == (404, "NOT_FOUND")
        assert "Acme" not in (await call(client, "GET", "/filters", one)).text
    assert (await call(client, "GET", "/filters", company)).json()["user_types"] == ["healthcare_professional", "industry"]
    # Everyone sees which company it is, whatever they chose for their other organisations
    await sql("UPDATE user_profiles SET show_organization = FALSE WHERE user_id = $1", company["id"])
    assert [o["name"] for o in (await call(client, "GET", f"/{company['id']}", nurse)).json()["organisations"]] == ["Acme Pharma"]
    # A verification that is taken back counts at once
    await sql("UPDATE organizations SET verification_status = 'unverified' WHERE org_id = $1", acme)
    assert await seen(client, nurse) == {patient["id"], carer["id"], nurse["id"]}


@pytest.mark.parametrize("change", ["status = 'suspended'", "status = 'deleted'", "deletion_scheduled_at = NOW() + INTERVAL '7 days'"])
async def test_accounts_that_are_not_active_disappear(client, people, change):
    nurse, researcher, voche = people["nurse"], people["researcher"], people["voche"]
    await listed(client, voche, nurse)
    await send(client, researcher)
    await sql(f"UPDATE users SET {change} WHERE id = ANY($1::uuid[])", [nurse["id"], researcher["id"]])
    assert await seen(client, people["patient"]) == set()
    assert (await call(client, "GET", "/waiting", voche)).json() == {"data": [], "total": 0}


# ----------------------------------------------------------------------
# Searching
# ----------------------------------------------------------------------
async def test_search_and_filters(client, people):
    nurse, researcher, patient, voche = (people[n] for n in ("nurse", "researcher", "patient", "voche"))
    clinic = await make_organisation("Kisumu Clinic", nurse)
    institute = await make_organisation("Quiet Institute", researcher)
    await sql("UPDATE user_profiles SET show_organization = FALSE WHERE user_id = $1", researcher["id"])
    await sql("UPDATE users SET display_name = 'Amina Otieno', is_verified = TRUE WHERE id = $1", nurse["id"])
    await listed(client, voche, nurse)
    await listed(client, voche, researcher, country="FR", role_title="Data scientist", about=None, topics=["Dengue"])

    everyone = {nurse["id"], researcher["id"]}
    for params, found in (
        ({}, everyone), ({"q": "  "}, everyone), ({"q": "amina"}, {nurse["id"]}), ({"q": "NURSE malaria"}, {nurse["id"]}),
        ({"q": "nurse dengue"}, set()), ({"q": "clinic"}, {nurse["id"]}), ({"q": "quiet"}, set()), ({"q": "100%"}, set()),
        ({"country": "FR"}, {researcher["id"]}), ({"user_type": "healthcare_professional"}, {nurse["id"]}),
        ({"organisation_id": clinic}, {nurse["id"]}), ({"organisation_id": institute}, set()),
        ({"country": "KE", "user_type": "researcher"}, set()),
    ):
        assert await seen(client, patient, **params) == found, params

    choices = (await call(client, "GET", "/filters", patient)).json()
    assert choices["countries"] == ["FR", "KE"] and choices["user_types"] == ["healthcare_professional", "researcher"]
    assert [o["name"] for o in choices["organisations"]] == ["Kisumu Clinic"] and choices["communities"] == []
    person = (await call(client, "GET", f"/{nurse['id']}", patient)).json()
    assert person["trust_label"] == "verified_health_worker" and person["organisations"] == [{"id": clinic, "name": "Kisumu Clinic"}]

    first = (await call(client, "GET", "", patient, params={"limit": 1})).json()
    second = (await call(client, "GET", "", patient, params={"limit": 1, "page": 2})).json()
    assert first["meta"] == {"total": 2, "page": 1, "limit": 1, "pages": 2}
    assert {first["data"][0]["user_id"], second["data"][0]["user_id"]} == everyone


async def test_only_members_search_in_a_community(client, people):
    nurse, researcher, patient, voche = (people[n] for n in ("nurse", "researcher", "patient", "voche"))
    await make_space("ida", visibility="public", member=nurse, guest=researcher)
    await make_space("board", visibility="hidden", joining="invite", owner=nurse)
    await listed(client, voche, nurse, researcher, patient)
    assert await seen(client, nurse, community="ida") == {nurse["id"], researcher["id"]}
    assert await seen(client, nurse, community="board") == {nurse["id"]}
    assert [c["slug"] for c in (await call(client, "GET", "/filters", nurse)).json()["communities"]] == ["board", "ida"]
    # Who is in it is not for others, and a hidden one answers like one that isn't there
    answers = [await call(client, "GET", "", patient, params={"community": slug}) for slug in ("ida", "board", "nowhere")]
    assert [code(res) for res in answers] == [(403, "MEMBERS_ONLY")] * 3 and len({res.text for res in answers}) == 1


# ----------------------------------------------------------------------
# What people send, and what happens to it
# ----------------------------------------------------------------------
@pytest.mark.parametrize("wrong", [
    {"country": "Kenya"}, {"country": "ZZ"}, {"languages": ["swahili"]}, {"languages": ["en"] * 11}, {"about": "x" * 601},
    {"role_title": "x" * 121}, {"topics": ["x" * 61]}, {"topics": [str(n) for n in range(11)]}, {"link": "http://example.com"},
    {"link": "javascript:alert(1)"}, {"link": "https://"}, {"link": "https://user:word@example.com"}, {"link": "https://example.com/a b"},
    {"link": "www.example.com"},
])
async def test_what_cant_be_sent(client, people, wrong):
    res = await call(client, "PUT", "/me", people["nurse"], json={**TEXTS, **wrong})
    assert res.status_code == 422 and await fetch("SELECT * FROM directory_profiles") == []


async def test_everything_can_stay_empty(client, people):
    nurse = people["nurse"]
    res = await call(client, "PUT", "/me", nurse, json={"about": "  ", "topics": ["Malaria", "malaria"], "languages": ["en", "en"]})
    assert res.json()["about"] is None and res.json()["topics"] == ["Malaria"] and res.json()["languages"] == ["en"]


async def test_the_code_of_conduct_comes_first(client, people):
    await sql("UPDATE users SET conduct_version = NULL WHERE id = $1", people["nurse"]["id"])
    res = await call(client, "PUT", "/me", people["nurse"], json=TEXTS)
    assert code(res) == (403, "conduct_required")


async def test_a_reported_person_and_a_deleted_account(client, people):
    nurse, researcher, voche = people["nurse"], people["researcher"], people["voche"]
    await listed(client, voche, nurse)
    res = await client.post(f"{BASE}/moderation/reports", headers=researcher["headers"],
                            json={"target_type": "user", "target_id": nurse["id"], "reason": "spam"})
    assert res.status_code == 201, res.text
    queue = (await client.get(f"{BASE}/moderation/queue", headers=voche["headers"])).text
    assert "Kisumu" in queue  # the team reads what was reported

    from app.models.user_model import UserModel
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(nurse["id"])
    assert await fetch("SELECT * FROM directory_profiles") == [] and await seen(client, researcher) == set()


async def test_the_migration_can_run_again(setup_test_db):
    migration = (MIGRATIONS_DIR / "046_directory.sql").read_text(encoding="utf-8")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(migration)
        await conn.execute(migration)
