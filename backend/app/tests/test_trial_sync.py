import json
from datetime import date

import pytest

from app.core.config import settings
from app.db.postgres import PostgresDB
from app.services import trial_sync_service as sync
from app.services.email import EmailService


def study(nct="NCT90000001", status="RECRUITING", phases=("PHASE2", "PHASE3"), condition="Malaria", country="Kenya"):
    """A ClinicalTrials.gov API v2 study record, trimmed to the fields we read."""
    return {"protocolSection": {
        "identificationModule": {"nctId": nct, "briefTitle": f"{condition} study {nct}"},
        "statusModule": {
            "overallStatus": status,
            "startDateStruct": {"date": "2025-03"},
            "completionDateStruct": {"date": "2027-12-31"},
        },
        "descriptionModule": {"briefSummary": "Tests a new treatment."},
        "conditionsModule": {"conditions": [condition, "Fever"]},
        "designModule": {"phases": list(phases), "enrollmentInfo": {"count": 300}},
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Health Institute"}},
        "eligibilityModule": {
            "eligibilityCriteria": "Inclusion: confirmed infection", "minimumAge": "18 Years",
            "maximumAge": "6 Months", "sex": "ALL",
        },
        "contactsLocationsModule": {"locations": [
            {"facility": "Nairobi Hospital", "city": "Nairobi", "country": country, "status": "RECRUITING"},
            {"facility": "No city here", "country": country},
        ]},
    }}


# ---------------------------------------------------------------- normalization

def test_normalize_maps_api_fields():
    t = sync.normalize(study())
    assert (t["nct_id"], t["status"], t["phase"], t["disease_area"]) == ("NCT90000001", "Recruiting", "Phase 3", "Malaria")
    assert t["start_date"] == date(2025, 3, 1) and t["estimated_completion"] == date(2027, 12, 31)
    assert t["eligibility_rules"] == {"min_age": 18, "max_age": 0, "gender": "all", "conditions": ["Malaria", "Fever"],
                                      "inclusion_list": [], "exclusion_list": []}
    assert t["countries"] == ["Kenya"] and [s["site_name"] for s in t["sites"]] == ["Nairobi Hospital"]
    assert t["metadata"]["source_url"].endswith("NCT90000001")


def test_normalize_skips_records_that_do_not_fit():
    assert sync.normalize(study(phases=("NA",))) is None          # observational, no phase
    assert sync.normalize(study(status="NO_LONGER_AVAILABLE")) is None
    assert sync.parse_age("N/A") is None and sync.parse_age(None) is None
    assert sync.parse_date("not a date") is None


# ---------------------------------------------------------------- sync runs

def register(by_condition, later=(), name="clinicaltrials_gov"):
    """A source with these open studies per condition, and these answers when asked about single ones."""
    async def open_trials(condition):
        return [sync.normalize(s) for s in by_condition.get(condition, [])]

    async def by_ids(nct_ids):
        found = [sync.normalize(s) for s in later]
        return [t for t in found if t["nct_id"] in nct_ids]
    return sync.TrialSource(name, open_trials, by_ids)


@pytest.fixture
def conditions(monkeypatch):
    monkeypatch.setattr(settings, "trial_sync_conditions", "Malaria, HIV")


@pytest.fixture
def emails(monkeypatch):
    sent = []

    async def fake(email, title, trial_id, count=1):
        sent.append(email)
    monkeypatch.setattr(EmailService, "send_trial_alert", staticmethod(fake))
    return sent


async def make_user(conn, email, user_type="patient", condition=None, interests=None):
    uid = await conn.fetchval(
        "INSERT INTO users (email, password_hash, user_type, display_name) VALUES ($1, 'x', $2, $1) RETURNING id",
        email, user_type,
    )
    await conn.execute(
        "INSERT INTO user_profiles (user_id, condition, interests) VALUES ($1, $2, $3::jsonb)",
        uid, condition, json.dumps(interests or []),
    )
    return uid


async def test_sync_inserts_updates_logs_and_notifies_once(client, conditions, emails):
    async with PostgresDB.get_pool().acquire() as conn:
        alert_user = await make_user(conn, "alert_user@example.com")
        await conn.execute(
            "INSERT INTO trial_alerts (user_id, disease_area, location, alert_frequency) VALUES ($1, 'malaria', 'Kenya', 'instant')",
            alert_user,
        )
        weekly_user = await make_user(conn, "weekly_user@example.com")
        await conn.execute("INSERT INTO trial_alerts (user_id, phase, alert_frequency) VALUES ($1, 'Phase 3', 'weekly')", weekly_user)
        profile_user = await make_user(conn, "profile_user@example.com", interests=["HIV"])
        both_user = await make_user(conn, "both_user@example.com", condition="Malaria")
        await conn.execute("INSERT INTO trial_alerts (user_id, disease_area) VALUES ($1, 'Malaria')", both_user)
        await make_user(conn, "unrelated@example.com", condition="Diabetes")

        source = register({
            "Malaria": [study("NCT90000001"), study("NCT90000002", phases=("NA",))],
            "HIV": [study("NCT90000003", condition="HIV Infections", phases=("PHASE1",), country="Uganda")],
        })
        log = await sync.run_sync(conn, [source])
        assert (log["status"], log["records_fetched"], log["records_inserted"], log["records_updated"]) == ("success", 3, 2, 0)

        notes = await conn.fetch(
            "SELECT u.email, n.type, n.link FROM notifications n JOIN users u ON u.id = n.user_id ORDER BY u.email, n.link"
        )
        malaria_id = await conn.fetchval("SELECT trial_id FROM clinical_trials WHERE nct_id = 'NCT90000001'")
        hiv_id = await conn.fetchval("SELECT trial_id FROM clinical_trials WHERE nct_id = 'NCT90000003'")
        got = {(n["email"], n["type"], n["link"]) for n in notes}
        assert got == {
            ("alert_user@example.com", "trial_alert", f"/trials/{malaria_id}"),
            ("weekly_user@example.com", "trial_alert", f"/trials/{malaria_id}"),   # Phase 3 alert
            ("both_user@example.com", "trial_alert", f"/trials/{malaria_id}"),     # alert wins over profile match
            ("profile_user@example.com", "trial_match", f"/trials/{hiv_id}"),
        }
        assert emails == ["alert_user@example.com"]  # only instant alerts are emailed
        sites = await conn.fetchval("SELECT count(*) FROM trial_sites WHERE trial_id = $1", malaria_id)
        assert sites == 1

        # Second run: same studies are updates, and nobody is notified again.
        log = await sync.run_sync(conn, [source])
        assert (log["records_inserted"], log["records_updated"]) == (0, 2)
        assert await conn.fetchval("SELECT count(*) FROM notifications") == len(got)
        assert await conn.fetchval("SELECT count(*) FROM trial_sites WHERE trial_id = $1", malaria_id) == 1
        assert await conn.fetchval("SELECT count(*) FROM trial_sync_logs") == 2


async def test_sync_records_the_registry_on_new_and_updated_trials(client, conditions):
    sources = [register({"Malaria": [study("NCT90000001")]})]
    registry = "SELECT registry_source FROM clinical_trials WHERE nct_id = 'NCT90000001'"
    async with PostgresDB.get_pool().acquire() as conn:
        await sync.run_sync(conn, sources)
        assert await conn.fetchval(registry) == "clinicaltrials_gov"
        await conn.execute("UPDATE clinical_trials SET registry_source = 'manual'")
        await sync.run_sync(conn, sources)
        assert await conn.fetchval(registry) == "clinicaltrials_gov"


async def test_new_trials_get_their_topics_once(client, conditions):
    linked = "SELECT t.slug FROM block_topics b JOIN topics t ON t.id = b.topic_id JOIN clinical_trials c ON c.trial_id = b.block_id WHERE c.nct_id = $1 ORDER BY t.slug"
    both, one = study("NCT90000001"), study("NCT90000002")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("INSERT INTO topics (name, slug, topic_type, plain_summary) VALUES ('HIV', 'hiv', 'condition', 's'), ('Malaria', 'malaria', 'condition', 's')")
        await sync.run_sync(conn, [register({"Malaria": [both, one], "HIV": [both]})])
        assert [r["slug"] for r in await conn.fetch(linked, "NCT90000001")] == ["hiv", "malaria"]
        assert [r["slug"] for r in await conn.fetch(linked, "NCT90000002")] == ["malaria"]
        # What an admin takes off stays off
        await conn.execute("DELETE FROM block_topics WHERE topic_id = (SELECT id FROM topics WHERE slug = 'hiv')")
        await sync.run_sync(conn, [register({"Malaria": [both, one], "HIV": [both]})])
        assert [r["slug"] for r in await conn.fetch(linked, "NCT90000001")] == ["malaria"]


async def test_failed_fetch_is_logged(client, conditions):
    async def broken(condition):
        raise RuntimeError("ClinicalTrials.gov unreachable")
    async with PostgresDB.get_pool().acquire() as conn:
        log = await sync.run_sync(conn, [sync.TrialSource("clinicaltrials_gov", broken, broken)])
    assert log["status"] == "failed" and "unreachable" in log["error_details"]
    assert log["sync_completed_at"] is not None


async def test_scheduled_sync_is_off_by_default(client, monkeypatch):
    called = []

    async def spy(*args, **kwargs):
        called.append(1)
    monkeypatch.setattr(sync, "run_sync", spy)
    await sync.scheduled_sync()
    assert called == []

    # Switched on, it runs once a day, however often the server starts
    monkeypatch.setattr(settings, "trial_sync_enabled", True)
    await sync.scheduled_sync()
    assert called == [1]
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("INSERT INTO trial_sync_logs (status) VALUES ('failed')")
        await sync.scheduled_sync()
        assert called == [1, 1]
        await conn.execute("INSERT INTO trial_sync_logs (status) VALUES ('success')")
        await sync.scheduled_sync()
        assert called == [1, 1]
        await conn.execute("UPDATE trial_sync_logs SET sync_started_at = NOW() - INTERVAL '23 hours'")
        await sync.scheduled_sync()
        assert called == [1, 1, 1]


def test_register_text_is_made_readable():
    assert sync.tidy("Inclusion:\n\n* Age \\>= 18\n  * CD4 \\< 200\n* a*b") == "Inclusion:\n\n• Age >= 18\n  • CD4 < 200\n• a*b"
    assert sync.tidy(None) is None


def test_countries_of_all_sites_are_kept():
    s = study()
    s["protocolSection"]["contactsLocationsModule"]["locations"] = (
        [{"facility": "H", "city": f"City {i}", "country": "Kenya"} for i in range(sync.MAX_SITES_PER_TRIAL)]
        + [{"facility": "H", "city": "Lagos", "country": "Nigeria"}]
    )
    t = sync.normalize(s)
    assert t["countries"] == ["Kenya", "Nigeria"] and len(t["sites"]) == sync.MAX_SITES_PER_TRIAL


async def test_short_names_of_countries_work(client, conditions):
    async with PostgresDB.get_pool().acquire() as conn:
        alert_user = await make_user(conn, "usa_alert@example.com")
        await conn.execute("INSERT INTO trial_alerts (user_id, location) VALUES ($1, ' usa')", alert_user)
        await sync.run_sync(conn, [register({"Malaria": [
            study("NCT95000001", country="United States"), study("NCT95000002", country="Russia"), study("NCT95000003", country="USA")]})])
        note = await conn.fetchrow("SELECT link, message FROM notifications WHERE user_id = $1", alert_user)
        assert note["link"] != "/trials" and "NCT95000001" in note["message"]
    for params, expected in (({"location": "us"}, 1), ({"location": "USA"}, 2), ({"location": "United States"}, 1), ({"location": "Russ"}, 1), ({"keyword": "usa"}, 2)):
        res = await client.get("/api/v1/trials", params=params)
        assert res.json()["total"] == expected, params


async def test_many_matches_are_one_notification(client, conditions, emails):
    async with PostgresDB.get_pool().acquire() as conn:
        patient = await make_user(conn, "many@example.com", interests=["Malaria", "HIV/AIDS"])
        alert_user = await make_user(conn, "many_alert@example.com")
        await conn.execute("INSERT INTO trial_alerts (user_id, disease_area, alert_frequency) VALUES ($1, 'Malaria', 'instant')", alert_user)
        await sync.run_sync(conn, [register({"Malaria": [study(f"NCT9100000{i}") for i in range(5)], "HIV": [study("NCT91000009", condition="Retroviral Infection")]})])

        notes = await conn.fetch("SELECT type, message, link FROM notifications WHERE user_id = $1", patient)
        assert [(n["type"], n["link"]) for n in notes] == [("trial_match", "/trials")] and "6 new trials" in notes[0]["message"]
        note = await conn.fetchrow("SELECT type, message, link FROM notifications WHERE user_id = $1", alert_user)
        assert (note["type"], note["link"]) == ("trial_alert", "/trials") and "5 new trials" in note["message"]
        assert emails == ["many_alert@example.com"]


async def test_trials_that_close_stop_showing_as_recruiting(client, conditions):
    async with PostgresDB.get_pool().acquire() as conn:
        manual = await conn.fetchval(
            "INSERT INTO clinical_trials (nct_id, title, disease_area, phase, status, sponsor) "
            "VALUES ('NCT92000099', 'Ours', 'Malaria', 'Phase 2', 'Recruiting', 'X') RETURNING trial_id")
        first = register({"Malaria": [study("NCT92000001"), study("NCT92000002"), study("NCT92000003")]})
        await sync.run_sync(conn, [first])
        second = register({"Malaria": [study("NCT92000001")]}, later=[
            study("NCT92000002", status="COMPLETED"), study("NCT92000003", status="UNKNOWN"), study("NCT92000099", status="COMPLETED")])
        log = await sync.run_sync(conn, [second])
        assert (log["status"], log["records_updated"]) == ("success", 3)
        got = {r["nct_id"]: (r["status"], r["open_sites"]) for r in await conn.fetch(
            "SELECT nct_id, status, (SELECT count(*) FROM trial_sites s WHERE s.trial_id = t.trial_id AND s.is_recruiting) AS open_sites FROM clinical_trials t")}
        assert got["NCT92000001"] == ("Recruiting", 1)
        assert got["NCT92000002"] == ("Completed", 0) and got["NCT92000003"] == ("Completed", 0)
        assert await conn.fetchval("SELECT status FROM clinical_trials WHERE trial_id = $1", manual) == "Recruiting"  # not from the register


async def test_a_second_source_adds_trials_but_never_doubles_one(client, conditions):
    async with PostgresDB.get_pool().acquire() as conn:
        official = register({"Malaria": [study("NCT93000001")]})
        other = study("NCT93000001")
        other["protocolSection"]["identificationModule"]["briefTitle"] = "Another title"
        partner = register({"Malaria": [other, study("NCT93000002")]}, name="esperity")
        await sync.run_sync(conn, [official, partner])
        rows = await conn.fetch("SELECT nct_id, title, sync_source FROM clinical_trials ORDER BY nct_id")
        assert [tuple(r) for r in rows] == [
            ("NCT93000001", "Malaria study NCT93000001", "clinicaltrials_gov"),
            ("NCT93000002", "Malaria study NCT93000002", "esperity"),
        ]

        # The register is down and the partner still lists a trial of the register: it stays with the register,
        # and the partner's new trial comes in all the same
        async def broken(condition):
            raise RuntimeError("no answer")
        partner = register({"Malaria": [other, study("NCT93000002"), study("NCT93000003")]}, name="esperity")
        log = await sync.run_sync(conn, [sync.TrialSource("clinicaltrials_gov", broken, broken), partner])
        assert (log["status"], log["error_details"], log["records_inserted"]) == ("failed", "clinicaltrials_gov: no answer", 1)
        assert await conn.fetchval("SELECT sync_source FROM clinical_trials WHERE nct_id = 'NCT93000001'") == "clinicaltrials_gov"


async def test_search_finds_imported_trials_by_the_name_people_use(client, conditions):
    both = study("NCT94000001", condition="Retroviral Infection", country="Uganda")
    async with PostgresDB.get_pool().acquire() as conn:
        await sync.run_sync(conn, [register({"Malaria": [both, study("NCT94000002")], "HIV": [both]})])
        await conn.execute(
            "INSERT INTO clinical_trials (title, disease_area, phase, status, sponsor, countries) VALUES "
            "('Ours', 'Breast Cancer', 'Phase 2', 'Recruiting', 'X', '[\"Kenya\"]'), ('Hidden', 'Secret', 'Phase 2', 'Draft', 'X', '[\"Chad\"]')")

    async def titles(**params):
        res = await client.get("/api/v1/trials", params=params)
        assert res.status_code == 200
        return sorted(t["title"] for t in res.json()["items"])
    first, second = "Retroviral Infection study NCT94000001", "Malaria study NCT94000002"
    assert await titles(disease_areas="HIV") == [first]
    assert await titles(disease_areas="Malaria") == [second, first]
    assert await titles(disease_areas="Cancer") == ["Ours"]
    assert await titles(on_voche="true") == ["Ours"]
    # The search box: disease, place, sponsor and study number, also together
    assert await titles(keyword="HIV") == [first]
    assert await titles(keyword="malaria uganda") == [first]
    assert await titles(keyword="Nairobi") == [second, first]
    assert await titles(keyword="NCT94000002") == [second]
    assert await titles(keyword="malaria france") == []
    assert (await client.get("/api/v1/trials", params={"saved": "true"})).status_code == 401

    overview = (await client.get("/api/v1/trials/overview")).json()
    assert (overview["trials"], overview["countries"]) == (3, 2)
    assert overview["areas"] == [{"name": "Malaria", "trials": 2}, {"name": "Breast Cancer", "trials": 1}, {"name": "HIV", "trials": 1}]

    # Every trial is on exactly one page
    pages = [(await client.get("/api/v1/trials", params={"page": p, "limit": 1})).json() for p in (1, 2, 3)]
    assert {p["items"][0]["title"] for p in pages} == {first, second, "Ours"} and pages[0]["pages"] == 3
    card = next(p["items"][0] for p in pages if p["items"][0]["title"] == second)
    assert (card["summary"], card["sponsor"], card["disease_area"]) == ("Tests a new treatment.", "Health Institute", "Malaria")
    assert (card["start_date"], card["estimated_completion"], card["sync_source"]) == ("2025-03-01", "2027-12-31", "clinicaltrials_gov")

    # A profile says "HIV/AIDS" where the trial says "HIV"
    patient = await login(client, "hiv_aids@example.com", "patient")
    async with PostgresDB.get_pool().acquire() as conn:
        uid = await conn.fetchval("SELECT id FROM users WHERE email = 'hiv_aids@example.com'")
        await conn.execute("INSERT INTO user_profiles (user_id, interests) VALUES ($1, '[\"HIV/AIDS\"]') "
                           "ON CONFLICT (user_id) DO UPDATE SET interests = EXCLUDED.interests", uid)
        trial_id = await conn.fetchval("SELECT trial_id FROM clinical_trials WHERE nct_id = 'NCT94000002'")
    res = await client.get("/api/v1/trials", params={"eligible_for_me": "true"}, headers=patient)
    assert [t["title"] for t in res.json()["items"]] == [first]
    assert (await client.post(f"/api/v1/trials/{trial_id}/save", json={}, headers=patient)).status_code == 201
    res = await client.get("/api/v1/trials", params={"saved": "true"}, headers=patient)
    assert [t["title"] for t in res.json()["items"]] == [second]

    detail = (await client.get(f"/api/v1/trials/{trial_id}")).json()
    assert (detail["sync_source"], detail["on_voche"]) == ("clinicaltrials_gov", False) and detail["last_synced_at"]


# ---------------------------------------------------------------- hooks & endpoints

async def login(client, email, user_type):
    pwd = "StrongPassword123!"
    await client.post("/api/v1/auth/register", json={
        "email": email, "password": pwd, "first_name": "T", "last_name": "U", "user_type": "patient"})
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE users SET user_type = CASE WHEN $2 = 'admin' THEN 'other' ELSE $2 END, platform_role = CASE WHEN $2 = 'admin' THEN 'admin' ELSE 'user' END WHERE email = $1", email, user_type)
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def test_trial_becoming_recruiting_notifies_alerts(client, emails):
    admin = await login(client, "admin_sync@example.com", "admin")
    async with PostgresDB.get_pool().acquire() as conn:
        user = await make_user(conn, "watcher@example.com")
        trial_id = await conn.fetchval(
            "INSERT INTO clinical_trials (title, disease_area, phase, status, sponsor) "
            "VALUES ('TB Vaccine', 'Tuberculosis', 'Phase 2', 'Not yet recruiting', 'X') RETURNING trial_id"
        )
        await conn.execute("INSERT INTO trial_alerts (user_id, trial_id, alert_frequency) VALUES ($1, $2, 'instant')", user, trial_id)

    res = await client.patch(f"/api/v1/trials/{trial_id}/status", json={"status": "Recruiting"}, headers=admin)
    assert res.status_code == 200
    async with PostgresDB.get_pool().acquire() as conn:
        assert await conn.fetchval("SELECT type FROM notifications WHERE user_id = $1", user) == "trial_alert"
    assert emails == ["watcher@example.com"]


async def test_admin_sync_trigger_and_logs(client, conditions, monkeypatch):
    async def fetch(condition):
        return [study("NCT90000009")] if condition == "Malaria" else []
    monkeypatch.setattr(sync, "fetch_from_clinicaltrials_gov", fetch)

    admin = await login(client, "admin_trigger@example.com", "admin")
    patient = await login(client, "patient_trigger@example.com", "patient")
    assert (await client.post("/api/v1/trials/sync", headers=patient)).status_code == 403
    assert (await client.get("/api/v1/trials/sync/logs", headers=patient)).status_code == 403

    res = await client.post("/api/v1/trials/sync", headers=admin)
    assert res.status_code == 202 and res.json()["status"] == "running"
    logs = (await client.get("/api/v1/trials/sync/logs", headers=admin)).json()
    assert logs[0]["id"] == res.json()["sync_id"]
    assert (logs[0]["status"], logs[0]["records_inserted"]) == ("success", 1)  # background task ran after the response


async def test_each_user_hears_about_a_trial_once(client):
    async with PostgresDB.get_pool().acquire() as conn:
        user = await make_user(conn, "two_alerts@example.com")
        await conn.execute("INSERT INTO trial_alerts (user_id, disease_area) VALUES ($1, 'HIV'), ($1, NULL)", user)
        trial_id = await conn.fetchval(
            "INSERT INTO clinical_trials (title, disease_area, phase, status, sponsor) "
            "VALUES ('HIV PrEP', 'HIV', 'Phase 3', 'Recruiting', 'X') RETURNING trial_id"
        )
        assert await sync.notify_matches(conn, [trial_id]) == 1
        assert await sync.notify_matches(conn, [trial_id]) == 0
        assert await conn.fetchval("SELECT count(*) FROM notifications WHERE user_id = $1", user) == 1
