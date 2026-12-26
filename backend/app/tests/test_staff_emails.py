"""The morning email to the staff (migration 029): what is in it, who gets it and when, and the sending itself."""
import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from app.core import cron_manager as jobs
from app.core.config import settings
from app.db.postgres import PostgresDB
from app.db.seed import seed_db
from app.services import email as mail
from app.services.email import EmailError, EmailService
from app.services.staff_email_service import send_morning_emails
from app.tests.test_staff_agreements import decide, own_names, signed  # noqa: F401 (fixtures)
from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_calendar import MEETING, away
from app.tests.test_staff_calendar import add as add_to_calendar
from app.tests.test_staff_dashboard import boss, day  # noqa: F401 (fixtures)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import last_day
from app.tests.test_staff_news import others, post  # noqa: F401 (fixtures)
from app.tests.test_staff_onboarding import new, steps  # noqa: F401 (fixtures)
from app.tests.test_staff_tasks import add as add_task
from app.tests.test_staff_tasks import say
from app.tests.test_verifications import person, sql

TODAY = datetime.now(timezone.utc).date()
MONDAY = TODAY + timedelta(days=-TODAY.weekday() % 7)  # today, if it is one
TUESDAY, FRIDAY = MONDAY + timedelta(days=1), MONDAY + timedelta(days=4)


@pytest.fixture
async def outbox(team, monkeypatch):  # noqa: F811
    """Everyone in the team has a password, and emails end up here instead of in the post."""
    sent = []

    async def send(to, subject, html_content, text_content):
        sent.append({"to": to.split(".")[0], "subject": subject, "html": html_content, "text": text_content})
        return True
    monkeypatch.setattr(EmailService, "send", staticmethod(send))
    monkeypatch.setattr(settings, "brevo_api_key", "a key")
    monkeypatch.setattr(settings, "email_from", "support@voche.org")
    await sql("UPDATE staff_logins SET password_hash = 'chosen'")
    return sent


async def morning(outbox, on=MONDAY, at=time(6, 30)):
    """The emails of that morning, by who got them."""
    outbox.clear()
    async with PostgresDB.get_pool().acquire() as conn:
        count = await send_morning_emails(conn, datetime.combine(on, at, timezone.utc))
    assert count == len(outbox) == len({email["to"] for email in outbox})
    return {email["to"]: email for email in outbox}


def lines(email):
    return [line[2:] for line in email["text"].splitlines() if line.startswith("- ")]


async def choose(client, who, how_often="daily", topics=("tasks", "lists", "calendar", "news"), expect=200):
    return await call(client, who, "PUT", "/emails", {"how_often": how_often, "topics": list(topics)}, expect)


async def late(client, team, title="The report", who="writer"):  # noqa: F811
    task = await add_task(client, team["hr"], team["rows"][who], title)
    await sql("UPDATE staff_tasks SET due_date = $2 WHERE id = $1", task["id"], TODAY - timedelta(days=3))
    return task


# ── What is in it ────────────────────────────────────────────────────────────

async def test_tasks_for_the_person_their_lead_and_hr(client, team, policy, outbox):  # noqa: F811
    assert await morning(outbox) == {}  # nothing waits for anyone
    await sql("DELETE FROM staff_emails")

    await late(client, team)
    done = await add_task(client, team["hr"], team["rows"]["writer"], "The video <b>")
    await say(client, team["writer"], done, "done")
    await add_task(client, team["hr"], team["rows"]["writer"], "The slides", due_date=TUESDAY.isoformat())
    await add_task(client, team["hr"], team["rows"]["writer"], "In a month")
    emails = await morning(outbox)

    assert set(emails) == {"writer", "head", "hr"}
    was = f"was due on {TODAY - timedelta(days=3):%A} {(TODAY - timedelta(days=3)).day} "
    mine = lines(emails["writer"])
    assert len(mine) == 2 and mine[0].startswith(f"“The report” {was}") and mine[1] == "“The slides” is due tomorrow."
    lead = lines(emails["head"])
    assert lead[0] == "Writer Óladóttir has finished “The video <b>”. Confirm it, or send it back."
    assert lead[1].startswith(f"Writer Óladóttir: “The report” {was}") and len(lead) == 2
    assert lines(emails["hr"]) == lead[1:]  # the lead confirms, but HR hears what is late
    assert emails["writer"]["subject"] == emails["head"]["subject"] == "1 thing waits for you on VOCHE"
    assert emails["hr"]["subject"] == "Your VOCHE update"
    assert emails["head"]["text"].startswith("Hello Head Óladóttir,")
    assert "The video &lt;b&gt;" in emails["head"]["html"] and "<b>" not in emails["head"]["html"]
    assert f"{settings.frontend_url}/staff?emails=1" in emails["head"]["html"]


async def test_a_check_in_that_is_due(client, team, policy, outbox):  # noqa: F811
    await add_task(client, team["hr"], team["rows"]["writer"])
    await sql("UPDATE staff_tasks SET created_at = NOW() - INTERVAL '15 days'")
    emails = await morning(outbox)
    assert set(emails) == {"writer"} and lines(emails["writer"])[0].startswith("Time for your check-in")


async def test_agreements(client, team, policy, outbox):  # noqa: F811
    agreement = await signed(client, team)
    emails = await morning(outbox)
    assert set(emails) == {"head"} and lines(emails["head"]) == ["Writer Óladóttir has signed their agreement. Read it and sign it, or ask for changes."]
    await decide(client, team["head"], agreement)
    emails = await morning(outbox, TUESDAY)
    assert set(emails) == {"hr"} and "waits for HR to approve it" in lines(emails["hr"])[0]
    await decide(client, team["hr"], agreement)
    emails = await morning(outbox, TUESDAY + timedelta(days=1))
    assert set(emails) == {"writer", "head"}
    assert lines(emails["writer"]) == ["Your agreement is approved. The deliverables are on your list of tasks."]
    assert lines(emails["head"]) == ["The agreement of Writer Óladóttir is approved."]
    assert await morning(outbox, TUESDAY + timedelta(days=2)) == {}


async def test_the_onboarding_checklist_is_one_line(client, team, outbox, new):  # noqa: F811
    await choose(client, team["reader"], "never")  # they only hear the welcome post
    emails = await morning(outbox)
    own = lines(emails["writer"])
    assert own[0].startswith("Your onboarding: ") and "Next: “" in own[0] and len(own) == 1
    assert any(line.startswith("The onboarding of Writer Óladóttir: ") for line in lines(emails["head"]))
    assert any(line.startswith("Welcome, Writer Óladóttir!") for line in lines(emails["head"]))


async def test_who_is_leaving_is_not_in_an_email(client, team, policy, outbox):  # noqa: F811
    await last_day(client, team["hr"], team["rows"]["writer"], day(25))
    emails = await morning(outbox)
    assert set(emails) == {"head", "hr"}  # nothing to do for writer yet
    for email in emails.values():
        assert len(lines(email)) == 1 and lines(email)[0].startswith("Someone's last day is on ")
        assert "Writer" not in email["text"] + email["html"] and "writer" not in email["text"] + email["html"]

    await sql("DELETE FROM staff_emails")
    await last_day(client, team["hr"], team["rows"]["writer"], day(4))
    emails = await morning(outbox)
    assert lines(emails["writer"])[0].startswith("Before you leave: ") and "Next: “" in lines(emails["writer"])[0]
    assert "Writer" not in emails["hr"]["text"] and lines(emails["hr"])[0].startswith("Someone is leaving: ")

    await sql("UPDATE staff_profiles SET end_date = $2 WHERE staff_id = $1", team["rows"]["writer"], TODAY - timedelta(days=3))
    emails = await morning(outbox, TUESDAY)
    assert "writer" not in emails  # they have no access any more
    assert lines(emails["it"]) == ["Someone has left: 2 steps wait for you."] or lines(emails["it"]) == ["Someone has left: 2 steps wait for you, and some are late."]


async def test_the_calendar_until_the_next_email(client, team, bodies, policy, outbox):  # noqa: F811
    async def add(title, on, **more):
        await add_to_calendar(client, team["hr"], title, org_id=bodies["ghfc"], starts_on=on.isoformat(), **more)
    await add("Gone", MONDAY, **{**MEETING, "start_time": "05:00", "end_time": "06:00"})
    await add("Weekly", MONDAY, **{**MEETING, "start_time": "14:00", "end_time": "15:30"}, repeats="week")
    await add("Proposal", TUESDAY, kind="deadline")
    await add("Retreat", TUESDAY, ends_on=(TUESDAY + timedelta(days=1)).isoformat())
    await add("Later", TUESDAY + timedelta(days=1))
    await add("Holiday", MONDAY + timedelta(days=7), kind="day_off")
    await away(client, team["reader"], MONDAY.isoformat(), TUESDAY.isoformat())

    until = f"{(TUESDAY + timedelta(days=1)).day} {TUESDAY + timedelta(days=1):%B}"
    emails = await morning(outbox)
    assert set(emails) == {"head", "writer", "reader", "hr", "it"}
    assert sorted(lines(emails["reader"])) == sorted([
        "Today, 14:00 to 15:30 (Berlin time): Weekly", "Tomorrow: deadline, Proposal", f"Tomorrow: Retreat (until {until})"])
    assert emails["reader"]["subject"] == "Coming up on VOCHE"
    friday = lines((await morning(outbox, FRIDAY))["reader"])  # covers the weekend and Monday
    assert friday == [f"On Monday {(MONDAY + timedelta(days=7)).day} {MONDAY + timedelta(days=7):%B}: day off, Holiday"] or (
        "day off, Holiday" in friday[0] and len(friday) == 1)
    # The meeting of next Monday is in the afternoon, so that is for the email of that morning
    assert any("Weekly" in line for line in lines((await morning(outbox, MONDAY + timedelta(days=7)))["reader"]))


async def test_news_is_told_once(client, team, bodies, policy, outbox, others):  # noqa: F811
    await sql("UPDATE staff_logins SET password_hash = 'chosen'")
    await post(client, team["head"], "New office", org_id=bodies["ghfc"])
    emails = await morning(outbox)
    assert "head" not in emails and "stranger" not in emails  # who wrote it, and the other body
    assert lines(emails["reader"]) == ["New office (GHFC)"] and emails["reader"]["subject"] == "News on VOCHE"
    assert "From Monday" not in emails["reader"]["text"]  # what it says is in the staff area
    assert await morning(outbox, MONDAY + timedelta(days=8)) == {}

    seen = await call(client, team["reader"], "GET", "/news")
    await post(client, team["hr"], "Second")
    await call(client, team["reader"], "PUT", "/news/seen", {"as_of": seen["as_of"]}, 204)
    emails = await morning(outbox, MONDAY + timedelta(days=9))
    assert lines(emails["reader"]) == ["Second (for everyone)"]


async def test_long_lists_are_cut(client, team, policy, outbox):  # noqa: F811
    for number in range(11):
        await late(client, team, f"Task {number}")
    email = (await morning(outbox))["writer"]
    assert len(lines(email)) == 9 and lines(email)[-1] == "And 3 more in the staff area."
    assert email["subject"] == "11 things wait for you on VOCHE"


# ── When, and to whom ────────────────────────────────────────────────────────

async def test_only_when_there_is_something_new(client, team, policy, outbox):  # noqa: F811
    await late(client, team)
    assert set(await morning(outbox)) == {"writer", "head", "hr"}
    assert await morning(outbox, at=time(9)) == {}  # once a day
    second = await late(client, team, "Another")
    assert await morning(outbox, at=time(10)) == {}
    emails = await morning(outbox, TUESDAY)
    assert set(emails) == {"writer", "head", "hr"} and len(lines(emails["writer"])) == 2  # with what still waits
    assert await morning(outbox, FRIDAY) == {}
    assert set(await morning(outbox, MONDAY + timedelta(days=7))) == {"writer", "head", "hr"}  # the first one, after a week

    await say(client, team["writer"], second, "done")
    assert set(await morning(outbox, TUESDAY + timedelta(days=7))) == {"head"}
    told = json.loads(await sql("SELECT told FROM staff_emails e JOIN staff_logins l ON l.id = e.login_id WHERE l.email LIKE 'writer%'", fetch="fetchval"))
    assert len(told) == 1 and "report" not in str(told)  # what is over is forgotten, and no texts are kept


async def test_not_at_night_nor_in_the_weekend(client, team, policy, outbox):  # noqa: F811
    await late(client, team)
    assert await morning(outbox, at=time(5, 59)) == {}
    for days in (5, 6):
        assert await morning(outbox, MONDAY + timedelta(days=days), time(12)) == {}
    assert await morning(outbox, at=time(18)) != {}  # the server slept until then


async def test_once_a_week_or_never(client, team, policy, outbox):  # noqa: F811
    await choose(client, team["writer"], "weekly")
    await choose(client, team["hr"], "never")
    await late(client, team)
    assert set(await morning(outbox)) == {"writer", "head"}
    await late(client, team, "Another")
    assert set(await morning(outbox, TUESDAY)) == {"head"}
    assert set(await morning(outbox, MONDAY + timedelta(days=7))) == {"writer", "head"}
    await add_to_calendar(client, team["hr"], "Far", starts_on=(MONDAY + timedelta(days=18)).isoformat())
    emails = await morning(outbox, MONDAY + timedelta(days=14))
    assert any("Far" in line for line in lines(emails["writer"])) and not any("Far" in line for line in lines(emails["head"]))


async def test_only_about_what_they_chose(client, team, bodies, policy, outbox):  # noqa: F811
    await late(client, team)
    await post(client, team["hr"], "Some news")
    await add_to_calendar(client, team["hr"], "Retreat", starts_on=MONDAY.isoformat())
    for topics, words in ((["news"], ["Some news"]), (["calendar"], ["Retreat"]), (["tasks"], ["The report"]), (["lists"], [])):
        await sql("DELETE FROM staff_emails")
        await choose(client, team["writer"], topics=topics)
        email = (await morning(outbox)).get("writer")
        said = lines(email) if email else []
        assert len(said) == len(words) and all(word in line for word, line in zip(words, said)), topics


async def test_who_gets_none(client, team, policy, outbox):  # noqa: F811
    await late(client, team)
    await sql("UPDATE staff_logins SET password_hash = NULL WHERE email = $1", team["writer"]["email"])  # hasn't started yet, or got a new code
    await sql("UPDATE staff_access SET is_active = FALSE WHERE email = $1", team["head"]["email"])
    assert "writer" not in (emails := await morning(outbox)) and "head" not in emails


async def test_when_the_sending_fails(client, team, policy, outbox, monkeypatch):  # noqa: F811
    await post(client, team["it"], "News")
    tried = []

    async def broken(to, *_):
        tried.append(to)
        raise EmailError("Brevo is closed")
    working = EmailService.send
    monkeypatch.setattr(EmailService, "send", staticmethod(broken))
    assert await morning(outbox) == {} and len(tried) == 3  # it doesn't go on forever
    monkeypatch.setattr(EmailService, "send", staticmethod(working))
    assert set(await morning(outbox, at=time(8))) == {"head", "hr", "reader", "writer"}  # nobody missed it


# ── What someone chooses ─────────────────────────────────────────────────────

async def test_choosing(client, team, monkeypatch):  # noqa: F811
    everything = ["tasks", "lists", "calendar", "news"]
    writer = team["writer"]
    assert await call(client, writer, "GET", "/emails") == {"how_often": "daily", "topics": everything, "sending": False, "why_not": None}
    assert await choose(client, writer, "weekly", ["news", "tasks"]) == {"how_often": "weekly", "topics": ["tasks", "news"], "sending": False, "why_not": None}
    assert (await call(client, writer, "GET", "/emails"))["how_often"] == "weekly"
    assert (await call(client, team["head"], "GET", "/emails"))["how_often"] == "daily"  # each for themselves
    await choose(client, writer, "hourly", expect=422)
    await choose(client, writer, topics=["gossip"], expect=422)
    assert (await choose(client, writer, topics=[]))["topics"] == []
    assert (await client.get("/api/v1/staff/emails")).status_code == 401
    await call(client, team["guest"], "GET", "/emails", expect=401)

    monkeypatch.setattr(settings, "brevo_api_key", "a key")
    monkeypatch.setattr(settings, "email_from", "support@voche.org")
    assert (await call(client, writer, "GET", "/emails"))["sending"]


async def test_the_it_department_can_try_it(client, team, outbox, monkeypatch):  # noqa: F811
    admin = await person(client, "vocheadmin", "other", "admin")
    mine = await call(client, admin, "GET", "/emails")
    assert mine["how_often"] is None and mine["sending"]  # no staff login, so no morning email
    await choose(client, admin, expect=403)
    for who in (admin, team["it"]):
        await call(client, who, "POST", "/emails/test", expect=204)
    assert [email["subject"] for email in outbox] == ["VOCHE can send emails"] * 2
    for who in ("hr", "head", "reader"):
        await call(client, team[who], "POST", "/emails/test", expect=403)

    monkeypatch.undo()  # nothing is set up
    assert "BREVO_API_KEY" in (await call(client, team["it"], "GET", "/emails"))["why_not"]
    assert (await call(client, team["hr"], "GET", "/emails"))["why_not"] is None
    assert "BREVO_API_KEY" in (await call(client, team["it"], "POST", "/emails/test", expect=502))["detail"]


# ── The sending ──────────────────────────────────────────────────────────────

@pytest.fixture
def brevo(monkeypatch):
    """Instead of Brevo. answer is what it says."""
    class Brevo:
        calls, answer = [], (201, {"messageId": "1"})

        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, headers, json):
            Brevo.calls.append((url, headers, json))
            status, body = Brevo.answer
            return mail.httpx.Response(status, json=body) if isinstance(body, dict) else mail.httpx.Response(status, text=body)
    monkeypatch.setattr(mail.httpx, "AsyncClient", Brevo)
    monkeypatch.setattr(settings, "brevo_api_key", "the-key")
    monkeypatch.setattr(settings, "email_from", "support@voche.org")
    monkeypatch.setattr(settings, "frontend_url", "https://www.voche.org")
    return Brevo


async def test_brevo_gets_the_email(brevo, caplog):
    caplog.set_level("INFO")
    assert await EmailService.send_message("ada@example.org", "Hello <you>", "First & last\n\nSecret text", "https://www.voche.org/x")
    url, headers, body = brevo.calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and headers["api-key"] == "the-key"
    assert body["sender"] == {"name": "VOCHE", "email": "support@voche.org"} and body["to"] == [{"email": "ada@example.org"}]
    assert body["subject"] == "Hello <you>" and "Hello &lt;you&gt;" in body["htmlContent"] and "First &amp; last" in body["htmlContent"]
    assert body["textContent"].endswith("https://www.voche.org/x")
    await EmailService.send_password_reset("ada@example.org", "t0ken")
    assert "https://www.voche.org/reset-password?token=t0ken" in brevo.calls[1][2]["textContent"]
    assert "Secret text" not in caplog.text and "t0ken" not in caplog.text and "the-key" not in caplog.text


async def test_brevo_refuses(brevo, caplog):
    for answer, said in (((401, {"message": "Key not found"}), "Key not found"), ((502, "<html>"), "it gave no reason")):
        brevo.answer = answer
        with pytest.raises(EmailError, match=said):
            await EmailService.send("ada@example.org", "Hi", "Hi", "Hi")
        assert await EmailService.send_message("ada@example.org", "Hi", "Hi") is False  # never raises
    assert "the-key" not in caplog.text


async def test_the_test_site_only_writes_to_those_who_agreed(brevo, monkeypatch):
    monkeypatch.setattr(settings, "frontend_url", "https://preview.voche.org")
    assert not await EmailService.send_message("ada@example.org", "Hi", "Hi") and not brevo.calls
    monkeypatch.setattr(settings, "email_only_to", "Ada@example.org, bo@example.org")
    assert await EmailService.send_message("ada@example.org", "Hi", "Hi")
    assert not await EmailService.send_message("someone@example.org", "Hi", "Hi")
    assert [body["subject"] for _, _, body in brevo.calls] == ["[Test site] Hi"]


async def test_the_sample_accounts_never_get_one(client, setup_test_db, brevo):
    """Some of those addresses belong to someone else."""
    async with PostgresDB.get_pool().acquire() as conn:
        await seed_db(conn)
    seeded = {row["email"] for row in await sql("SELECT email FROM users WHERE email <> 'guest@example.com'", fetch="fetch")}  # the team's guest
    assert seeded and seeded <= mail.SAMPLE_ACCOUNTS
    for address in seeded:
        assert not await EmailService.send_message(address.upper(), "Hi", "Hi")
    assert not brevo.calls


async def test_the_call_that_wakes_the_server(client, monkeypatch):
    asked = []

    async def emails():
        asked.append(1)
    monkeypatch.setattr(jobs, "staff_emails", emails)
    monkeypatch.setattr(jobs, "_last_round", None)
    for _ in range(3):  # everyone can ask, but it only starts once in a while
        res = await client.post("/api/v1/system/morning")
        assert res.status_code == 202 and res.json() == {"status": "started"}
    assert len(asked) == 1


async def test_nothing_happens_until_it_is_set_up(monkeypatch):
    def no_database():
        raise AssertionError("it used the database")
    monkeypatch.setattr(PostgresDB, "get_pool", lambda: type("Pool", (), {"acquire": staticmethod(no_database)})())
    await jobs.staff_emails()


def test_the_website_calls_it_every_working_day():
    website = Path(__file__).resolve().parents[3] / "frontend"
    if not website.exists():
        pytest.skip("only the server is here")
    crons = json.loads((website / "vercel.json").read_text("utf-8"))["crons"]
    assert crons == [{"path": "/api/morning", "schedule": "0 6 * * 1-5"}]  # more than once a day isn't allowed on the free plan
    assert "/api/v1/system/morning" in (website / "api/morning.js").read_text("utf-8")
