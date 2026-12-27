"""
The emails to the staff (migration 029).

One email in the morning, on working days, with everything that waits for someone in the staff area.
It is only sent when there is something new in it, or something from an earlier email still waits
after a week. Those who prefer it get it on Mondays, or never, and choose what it is about:

  tasks     their check-in, tasks that are late or due soon, and tasks to confirm. Leads and HR
            also hear which tasks of their people are late. And the deadlines of the calls for proposals
            they look after and of the projects they lead, two weeks and three days before
  lists     agreements to sign, and the steps of the onboarding and leaving checklists
  calendar  meetings, deadlines, events and days off until the next email
  news      new posts, by title

What is in it comes from the same places as the numbers on the tabs, so nobody reads in an email
what they can't see in the staff area. An email can end up with someone else, so it doesn't say
who is leaving or what is in the board room, and nothing about contracts, surveys or what was written in a check-in or handover.

Only people who have chosen a password get one. There is no clock here: cron_manager asks every
hour the server is awake, and the website wakes it up in the morning (frontend/api/morning.js).
"""
import html
import json
import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.core.config import settings
from app.services import staff_agreement_service as agreements
from app.services import staff_board_service as board
from app.services import staff_calendar_service as calendars
from app.services import staff_funding_service as funding
from app.services import staff_leaving_service as leaving
from app.services import staff_login_service as logins
from app.services import staff_news_service as news
from app.services import staff_onboarding_service as onboarding
from app.services import staff_poll_service as polls
from app.services import staff_project_service as projects
from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.email import EmailError, EmailService, page, text_block
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff

logger = logging.getLogger(__name__)

TOPICS = ("tasks", "lists", "calendar", "news")
MORNING = 6  # UTC: between 7 and 9 in Switzerland, depending on the summer time
AGAIN = timedelta(days=7)  # what still waits after this is worth another email
SOON = timedelta(days=3)  # so a Friday covers the Monday
IN_GOOD_TIME = timedelta(days=14)  # a proposal and a project take longer than a task
RECENTLY = timedelta(days=14)
MOST_LINES = 8  # of each part
MOST_FAILURES = 3  # in a row: then something is wrong with the sending, not with an address

WAITING, LATE, COMING, INFO, CALENDAR, NEWS = "Waiting for you", "Late tasks of others", "Due soon", "Good to know", "On the calendar", "News"
PARTS = (WAITING, LATE, COMING, INFO, CALENDAR, NEWS)


@dataclass
class Line:
    part: str
    key: str  # the same as long as it is the same thing, to know if it was in an email before
    text: str
    once: bool = False  # said one time, however long it stays
    count: int = 1  # how many things it is about


def _day(day: date, today: date) -> str:
    if day == today:
        return "today"
    if day == today + timedelta(days=1):
        return "tomorrow"
    return f"on {day:%A} {day.day} {day:%B}{f' {day.year}' if day.year != today.year else ''}"


def _steps(steps: List[Dict[str, Any]]) -> str:
    return "1 step waits for you" if len(steps) == 1 else f"{len(steps)} steps wait for you"


# ----------------------------------------------------------------------
# What there is to say
# ----------------------------------------------------------------------
async def _tasks(conn, staff: Staff, today: date, until: date) -> List[Line]:
    me, seen, lines = own_address(staff), await tasks.overview(conn, staff), []
    for person in seen["people"]:
        if person["is_mine"] and person["checkin_due"]:
            lines.append(Line(WAITING, f"checkin:{person['staff_id']}:{person['next_checkin_on']}",
                              "Time for your check-in: go through your open tasks and say how they are going."))
    for task in seen["tasks"]:
        title, due, late = f"“{task['title']}”", task["due_date"], f"late:{task['id']}:{task['due_date']}"
        if task["is_mine"] and task["overdue"]:
            lines.append(Line(WAITING, late, f"{title} was due {_day(due, today)}. Finish it, or say what is in the way."))
        elif task["my_turn"]:
            lines.append(Line(WAITING, f"done:{task['id']}:{task['done_at']}", f"{task['full_name']} has finished {title}. Confirm it, or send it back."))
        elif task["overdue"] and (task["is_lead"] or (staff.hr and task["hr_email"] in (None, me))):
            lines.append(Line(LATE, late, f"{task['full_name']}: {title} was due {_day(due, today)}."))
        elif task["is_mine"] and task["status"] in tasks.OPEN and due <= max(today + SOON, until):
            lines.append(Line(COMING, f"soon:{task['id']}:{due}", f"{title} is due {_day(due, today)}."))
    return lines


async def _funding(conn, staff: Staff, today: date, until: date) -> List[Line]:
    lines = []
    for call in await funding.mine_to_submit(conn, staff):
        day, key = funding.next_deadline(call, today), f"funding:{call['id']}"
        which = "" if not call["second_deadline"] else "first " if day == call["deadline"] else "second "
        if day < today:
            lines.append(Line(WAITING, f"{key}:{day}:passed", f"The {which}deadline of “{call['title']}” was {_day(day, today)}. Say how it went: choose its stage in the fundraising list."))
        elif day <= today + IN_GOOD_TIME:
            # The same call counts as new again when it gets close
            near = "near" if day <= max(today + SOON, until) else "ahead"
            lines.append(Line(COMING, f"{key}:{day}:{near}", f"The {which}deadline of “{call['title']}” ({call['funder']}) is {_day(day, today)}."))
    return lines


async def _projects(conn, staff: Staff, today: date, until: date) -> List[Line]:
    lines = []
    for project in await projects.mine(conn, staff):
        day, title, key = project["deadline"], f"“{project['title']}”", f"project:{project['id']}"
        if not project["is_lead"]:
            continue
        if day and day < today:
            lines.append(Line(WAITING, f"{key}:{day}:passed", f"The deadline of the project {title} was {_day(day, today)}. Say that it is finished, or choose a new one."))
        elif project["quiet"]:
            last = project["updated_at"].date()
            lines.append(Line(WAITING, f"{key}:{last}:quiet", f"The last update of the project {title} was {_day(last, today)}. Say how it is going now."))
        if day and today <= day <= today + IN_GOOD_TIME:
            near = "near" if day <= max(today + SOON, until) else "ahead"
            lines.append(Line(COMING, f"{key}:{day}:{near}", f"The deadline of the project {title} is {_day(day, today)}."))
    return lines


async def _polls(conn, staff: Staff, today: date, until: date) -> List[Line]:
    lines = []
    for poll in await polls.for_me(conn, staff):
        day = poll["closes_on"]
        # It counts as new again when it is about to close
        near = "near" if day <= max(today + SOON, until) else "ahead"
        lines.append(Line(WAITING, f"poll:{poll['id']}:{near}", f"A short poll asks for your answers: “{poll['title']}”. The last day is {_day(day, today).removeprefix('on ')}."))
    return lines


async def _board(conn, staff: Staff) -> List[Line]:
    what = {"paper": "There is a new paper", "minutes": "There are new minutes", "resolution": "There is a new resolution"}
    return [Line(INFO, f"board:{item['id']}", f"{what[item['kind']]} in the board room.", once=True) for item in await board.new_items(conn, staff)]


async def _lists(conn, staff: Staff, today: date) -> List[Line]:
    lines = []
    for agreement in await agreements.overview(conn, staff):
        name, step, version = agreement["full_name"], agreement["step"], f"{agreement['id']}:{agreement['round']}"
        if agreement["my_turn"]:
            lines.append(Line(WAITING, f"agreement:{version}:{step}", {
                "person": "Your agreement came back with a request for changes. Change it and sign it again.",
                "lead": f"{name} has signed their agreement. Read it and sign it, or ask for changes.",
                "hr": f"The agreement of {name} is signed by both and waits for HR to approve it."}[step]))
        elif agreement["status"] == "approved" and agreement["hr_signed_at"].date() >= today - RECENTLY and (agreement["is_mine"] or agreement["is_lead"]):
            lines.append(Line(INFO, f"approved:{agreement['id']}", once=True, text=(
                "Your agreement is approved. The deliverables are on your list of tasks." if agreement["is_mine"] else f"The agreement of {name} is approved.")))
    for person in await onboarding.overview(conn, staff):
        steps = [step for step in person["steps"] if step["my_turn"]]
        if steps:
            whose = "Your onboarding" if person["is_mine"] else f"The onboarding of {person['full_name']}"
            lines.append(_checklist("onboarding", person, steps, whose, today))
    for person in await leaving.overview(conn, staff):
        steps = [step for step in person["steps"] if step["my_turn"]]
        if steps:
            whose = "Before you leave" if person["is_mine"] else "Someone has left" if person["has_left"] else "Someone is leaving"
            lines.append(_checklist("leaving", person, steps, whose, today))
        elif not person["is_mine"] and not person["has_left"] and (staff.hr or person["is_lead"]):
            lines.append(Line(INFO, f"ends:{person['staff_id']}:{person['last_day']}", once=True,
                              text=f"Someone's last day is {_day(person['last_day'], today)}. Their leaving checklist has started."))
    return lines


def _checklist(kind: str, person: Dict[str, Any], steps: List[Dict[str, Any]], whose: str, today: date) -> Line:
    """One line for each checklist. It counts as new again once a step is late."""
    late, first = any(step["overdue"] for step in steps), min(steps, key=lambda step: step["due_date"])
    text = f"{whose}: {_steps(steps)}"
    if person["is_mine"]:
        text += f". Next: “{first['title']}”, {'which was ' if first['overdue'] else ''}due {_day(first['due_date'], today)}"
    elif late:
        text += ", and it is late" if len(steps) == 1 else ", and some are late"
    return Line(WAITING, f"{kind}:{person['staff_id']}:{'late' if late else 'open'}", f"{text}.", count=len(steps))


async def _calendar(conn, staff: Staff, now: datetime, until: date) -> List[Line]:
    """From now until the next email, and a few hours more for those who start early."""
    today, last_moment, lines = now.date(), datetime.combine(until, time(MORNING + 3), timezone.utc), []
    entries = (await calendars.calendar(conn, staff, today, until))["entries"]
    for entry in sorted(entries, key=lambda e: (e["day"], e.get("starts_at") or datetime.min.replace(tzinfo=timezone.utc))):
        day, kind = entry["day"], entry["kind"]
        when, key = _day(day, today).capitalize(), f"{kind}:{entry['id']}:{day}"
        if kind == "meeting" and now <= entry["starts_at"] <= last_moment:
            place = entry["time_zone"].split("/")[-1].replace("_", " ")
            lines.append(Line(CALENDAR, f"{key}:{entry['start_time']}", f"{when}, {entry['start_time']:%H:%M} to {entry['end_time']:%H:%M} ({place} time): {entry['title']}"))
        elif kind in ("deadline", "event", "day_off") and today <= day <= until:
            label = {"deadline": "deadline, ", "event": "", "day_off": "day off, "}[kind]
            lasts = f" (until {entry['last_day'].day} {entry['last_day']:%B})" if entry["last_day"] > day else ""
            lines.append(Line(CALENDAR, key, f"{when}: {label}{entry['title']}{lasts}"))
    return lines


async def _news(conn, staff: Staff) -> List[Line]:
    return [Line(NEWS, f"news:{post['id']}", f"{post['title']} ({post['department_name'] or post['body_name'] or 'for everyone'})", once=True)
            for post in await news.new_posts(conn, staff)]


async def _all(conn, staff: Staff, left_out: List[str], now: datetime, until: date) -> List[Line]:
    lines = []
    if "tasks" not in left_out:
        lines += await _tasks(conn, staff, now.date(), until)
        lines += await _funding(conn, staff, now.date(), until)
        lines += await _projects(conn, staff, now.date(), until)
    if "lists" not in left_out:
        lines += await _lists(conn, staff, now.date())
        lines += await _polls(conn, staff, now.date(), until)
    if "calendar" not in left_out:
        lines += await _calendar(conn, staff, now, until)
    if "news" not in left_out:
        lines += await _news(conn, staff)
        lines += await _board(conn, staff)
    return lines


# ----------------------------------------------------------------------
# The email
# ----------------------------------------------------------------------
def _next_morning(today: date, how_often: str) -> date:
    if how_often == "weekly" or today.weekday() >= 4:
        return today + timedelta(days=7 - today.weekday())
    return today + timedelta(days=1)


def _written(name: Optional[str], lines: List[Line]) -> tuple[str, str, str]:
    """The subject, the HTML and the plain text."""
    count = sum(line.count for line in lines if line.part == WAITING)
    if count:
        subject = "1 thing waits for you on VOCHE" if count == 1 else f"{count} things wait for you on VOCHE"
    else:
        subject = {CALENDAR: "Coming up on VOCHE", NEWS: "News on VOCHE"}.get(lines[0].part, "Your VOCHE update")
    body, plain = [], [f"Hello {name}," if name else "Hello,"]
    for part in PARTS:
        texts = [line.text for line in lines if line.part == part]
        if not texts:
            continue
        if len(texts) > MOST_LINES:
            texts = [*texts[:MOST_LINES], f"And {len(texts) - MOST_LINES} more in the staff area."]
        items = "".join(f'<li style="margin:0 0 8px;">{html.escape(text)}</li>' for text in texts)
        body.append(f'<h2 style="margin:20px 0 8px;font-size:15px;color:#1f2340;">{part}</h2>'
                    f'<ul style="margin:0;padding-left:20px;font-size:15px;line-height:1.5;color:#3d4463;">{items}</ul>')
        plain.append("\n".join([part, *(f"- {text}" for text in texts)]))
    site = settings.frontend_url.rstrip("/")
    choose = f"{site}/staff?emails=1"
    below = f'You get this because you work with VOCHE. <a href="{html.escape(choose)}" style="color:#0066cc;">Choose which emails you get</a>.'
    plain += [f"Open the staff area: {site}/staff", f"Choose which emails you get: {choose}"]
    return subject, page(subject, text_block(plain[0]) + "".join(body), f"{site}/staff", "Open the staff area", below), "\n\n".join(plain)


async def send_morning_emails(conn, now: Optional[datetime] = None) -> int:
    """Look once a morning for everyone who hasn't been looked at yet. Returns how many emails went out."""
    now = now or datetime.now(timezone.utc)
    today = now.date()
    if not EmailService.configured() or now.hour < MORNING or today.weekday() >= 5:
        return 0
    await logins.end_access(conn)
    due = await conn.fetch(
        """
        SELECT * FROM (
            SELECT l.id, l.email, COALESCE(e.how_often, 'daily') AS how_often, COALESCE(e.left_out, '{}') AS left_out,
                   COALESCE(e.told, '{}') AS told, e.checked_on
            FROM staff_logins l LEFT JOIN staff_emails e ON e.login_id = l.id
            WHERE l.password_hash IS NOT NULL AND EXISTS (SELECT 1 FROM staff_access s WHERE s.email = l.email AND s.is_active)
        ) who
        WHERE how_often <> 'never' AND (checked_on IS NULL OR checked_on < CASE how_often WHEN 'weekly' THEN $2::date ELSE $1::date END)
        ORDER BY email
        """, today, today - timedelta(days=today.weekday()))
    sent = failures = 0
    for person in due:
        if EmailService.why_not(person["email"]):
            continue
        try:
            staff = await area.staff_for_login(conn, person)
            told = {key: date.fromisoformat(day) for key, day in json.loads(person["told"]).items()}
            lines = await _all(conn, staff, person["left_out"], now, _next_morning(today, person["how_often"]))
            new = {line.key for line in lines if line.key not in told or (not line.once and told[line.key] <= today - AGAIN)}
            if new:
                await EmailService.send(staff.email, *_written(staff.full_name, [line for line in lines if not line.once or line.key in new]))
                sent, failures = sent + 1, 0
        except EmailError:
            failures += 1
            if failures == MOST_FAILURES:
                break
            continue  # tried again in an hour
        except Exception:  # noqa: BLE001
            logger.exception(f"The morning email for staff login {person['id']} could not be made")
            continue
        kept = {line.key: (today if line.key in new else told[line.key]).isoformat() for line in lines}
        await conn.execute(
            "INSERT INTO staff_emails (login_id, told, checked_on) VALUES ($1, $2, $3) "
            "ON CONFLICT (login_id) DO UPDATE SET told = EXCLUDED.told, checked_on = EXCLUDED.checked_on",
            person["id"], json.dumps(kept), today)
    return sent


# ----------------------------------------------------------------------
# What someone chooses
# ----------------------------------------------------------------------
async def choice(conn, staff: Staff) -> Dict[str, Any]:
    """An admin with their own VOCHE account has no staff login and gets no morning email, but can test the sending."""
    row = await conn.fetchrow("SELECT how_often, left_out FROM staff_emails WHERE login_id = $1", staff.login_id) if staff.login_id else None
    why_not = EmailService.why_not(staff.email)
    return {
        "how_often": (row["how_often"] if row else "daily") if staff.login_id else None,
        "topics": [topic for topic in TOPICS if not row or topic not in row["left_out"]],
        "sending": why_not is None, "why_not": why_not if staff.superadmin else None,
    }


async def choose(conn, staff: Staff, *, how_often: str, topics: List[str]) -> Dict[str, Any]:
    if not staff.login_id:
        raise HTTPException(status_code=403, detail="Sign in with your own staff login to choose your emails.")
    await conn.execute(
        "INSERT INTO staff_emails (login_id, how_often, left_out) VALUES ($1, $2, $3) "
        "ON CONFLICT (login_id) DO UPDATE SET how_often = EXCLUDED.how_often, left_out = EXCLUDED.left_out",
        staff.login_id, how_often, [topic for topic in TOPICS if topic not in topics])
    return await choice(conn, staff)


async def send_test(staff: Staff) -> None:
    """To themselves, to see if the sending is set up well. The answer says what went wrong."""
    if not staff.superadmin:
        raise HTTPException(status_code=403, detail="Only the IT department (superadmins) can do this.")
    subject, text = "VOCHE can send emails", "This is a test. If you can read it, the sending works."
    try:
        await EmailService.send(staff.email, subject, page(subject, text_block(text)), text)
    except EmailError as e:
        raise HTTPException(status_code=502, detail=str(e))
