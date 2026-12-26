"""
The dashboard of the staff area: how everyone is doing at a glance, for HR and management.

It adds nothing of its own. It counts what the directory, the agreements, the tasks and the checklists
for joining and leaving already say, with their rules, so a task is late here when it is late there.

  tasks       deliverables, tasks given by the lead or HR, action items, and tasks of projects. Not what people
              wrote for themselves
  agreement   stuck: not approved, and nothing has happened for two weeks
  joining     starts in the next 30 days, or started in the last 30
  leaving     the last day is in the next 30 days

The projects on it come from staff_project_service.py. HR and management see all of them.
"""
import csv
import io
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_agreement_service as agreements
from app.services import staff_directory_service as directory
from app.services import staff_leaving_service as leaving
from app.services import staff_onboarding_service as onboarding
from app.services import staff_project_service as projects
from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.admin_service import csv_cell
from app.services.staff_service import Staff

MONTH = timedelta(days=30)
STUCK_AFTER = timedelta(days=14)
COUNTS = ("on_track", "blocked", "late", "to_confirm", "confirmed")

# Whose access ended lately. The contract may have ended before that
_LEFT = f"""
    SELECT s.id AS staff_id, s.full_name, p.job_title, o.org_id, COALESCE(o.short_name, o.org_name) AS body_name,
           d.name AS department_name, LEAST(p.end_date, s.updated_at::date) AS left_on
    FROM staff_access s
    {directory.WORKPLACE}
    WHERE NOT s.is_active AND LEAST(p.end_date, s.updated_at::date) >= $1
    ORDER BY left_on DESC, LOWER(s.full_name), s.id
"""


def _count(their_tasks: List[Dict[str, Any]]) -> Dict[str, int]:
    """Each task once: what is blocked and late is late."""
    counts = dict.fromkeys(COUNTS, 0)
    for task in their_tasks:
        if task["finished"] or task["status"] == "done":
            counts["confirmed" if task["finished"] else "to_confirm"] += 1
        else:
            counts["late" if task["overdue"] else "blocked" if task["status"] == "blocked" else "on_track"] += 1
    return counts


def _agreement(theirs: List[Dict[str, Any]], role: str, here_since: date, today: date) -> Dict[str, Any]:
    """Where they are with their agreement. Theirs come newest first."""
    approved = next((a for a in theirs if a["status"] == "approved"), None)
    # New goals only count once they are signed: until then the approved agreement is the one that holds
    signed = next((a for a in theirs if a["status"] in ("waiting_for_lead", "waiting_for_hr", "changes_requested")), None)
    current = signed or approved or (theirs[0] if theirs else None)
    if not current or (current["id"] is None and role == "management"):
        return {"agreement_status": None, "agreement_since": None, "agreement_stuck": False}
    since = current["updated_at"].date() if current["id"] else here_since
    return {"agreement_status": current["status"], "agreement_since": since,
            "agreement_stuck": current["status"] != "approved" and since <= today - STUCK_AFTER}


def _checklist(name: str, checklist: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """How far they are with their onboarding or with leaving, if they have a checklist."""
    if not checklist:
        return {f"{name}_status": None, f"{name}_done": 0, f"{name}_steps": 0, f"{name}_next": None}
    still_open = [step["title"] for step in checklist["steps"] if not step["done_at"]]  # they come in the order in which they are due
    return {f"{name}_status": checklist["status"], f"{name}_done": len(checklist["steps"]) - len(still_open),
            f"{name}_steps": len(checklist["steps"]), f"{name}_next": still_open[0] if still_open else None}


def _joining(start: Optional[date], today: date) -> Optional[str]:
    return None if not start or abs(start - today) > MONTH else "soon" if start > today else "new"


async def dashboard(conn, staff: Staff) -> Dict[str, Any]:
    if not staff.sees_records:
        raise HTTPException(status_code=403, detail="Only HR and management can open the dashboard.")
    today = datetime.now(timezone.utc).date()
    work = await tasks.overview(conn, staff)
    given, checkins, agreed = defaultdict(list), {}, defaultdict(list)
    for task in work["tasks"]:
        if task["kind"] != "own":
            given[task["staff_id"]].append(task)
    for person in work["people"]:
        checkins[person["staff_id"]] = person
    for agreement in await agreements.overview(conn, staff):
        agreed[agreement["staff_id"]].append(agreement)
    begun = {checklist["staff_id"]: checklist for checklist in await onboarding.overview(conn, staff)}
    ending = {checklist["staff_id"]: checklist for checklist in await leaving.overview(conn, staff)}
    listed = {row["id"]: row for row in await conn.fetch("SELECT id, role, created_at FROM staff_access WHERE is_active")}

    people = []
    for entry in await directory.directory(conn, staff):
        row, checkin = listed.get(entry["id"]), checkins.get(entry["id"])
        if not row or not checkin:  # added a moment ago, between these questions
            continue
        contract = entry["contract"]
        here_since = max(filter(None, (row["created_at"].date(), contract["start_date"])))
        people.append({
            **{name: entry[name] for name in ("full_name", "email", "job_title", "org_id", "body_name", "department_id",
                                              "department_name", "lead_name", "hr_name")},
            "staff_id": entry["id"], **_count(given[entry["id"]]), **_agreement(agreed[entry["id"]], row["role"], here_since, today),
            **_checklist("onboarding", begun.get(entry["id"])), **_checklist("leaving", ending.get(entry["id"])),
            **{name: contract[name] for name in ("contract_type", "start_date", "end_date")}, "joining": _joining(contract["start_date"], today),
            **{name: checkin[name] for name in ("last_checkin_at", "next_checkin_on", "checkin_due")},
        })
    people.sort(key=lambda person: (person["full_name"].casefold(), str(person["staff_id"])))
    left = [{**dict(row), **_checklist("leaving", ending.get(row["staff_id"]))} for row in await conn.fetch(_LEFT, today - MONTH)]
    return {"people": people, "left": left}


# ----------------------------------------------------------------------
# As a file
# ----------------------------------------------------------------------
_WORDS = {
    "not_started": "Not started", "in_progress": "In progress", "blocked": "Blocked", "done": "Done, not confirmed yet",
    "confirmed": "Confirmed", "draft": "Draft", "waiting_for_lead": "Waiting for lead", "changes_requested": "Changes requested",
    "waiting_for_hr": "Waiting for HR", "approved": "Approved", "deliverable": "Agreement", "assigned": "Lead or HR", "meeting": "Meeting", "project": "Project",
    "late": "Late", "finished": "Finished", "staff": "Staff", "contributor": "Contributor", "intern": "Intern", "volunteer": "Volunteer", "consultant": "Consultant",
    "planned": "Not started", "running": "Running", "on_hold": "On hold", "stopped": "Stopped",
    "green": "Green: on track", "amber": "Amber: needs attention", "red": "Red: needs help",
}
_IN_WORDS = ("stage", "health", "contract_type", "agreement_status", "onboarding_status", "leaving_status", "kind", "status")
_PEOPLE = {
    "Name": "full_name", "Email": "email", "Job title": "job_title", "Body": "body_name", "Department": "department_name",
    "Lead": "lead_name", "HR contact": "hr_name", "Contract": "contract_type", "Start date": "start_date", "End date": "end_date",
    "Agreement": "agreement_status", "Agreement since": "agreement_since", "Agreement stuck": "agreement_stuck",
    "Onboarding": "onboarding_status", "Onboarding steps done": "onboarding_done", "Onboarding steps": "onboarding_steps",
    "Leaving": "leaving_status", "Leaving steps done": "leaving_done", "Leaving steps": "leaving_steps",
    "Tasks on track": "on_track", "Tasks blocked": "blocked", "Tasks late": "late", "Tasks waiting to be confirmed": "to_confirm",
    "Tasks confirmed": "confirmed", "Last check-in": "last_checkin_at", "Next check-in": "next_checkin_on", "Check-in is late": "checkin_due",
}
_TASKS = {
    "Name": "full_name", "Body": "body_name", "Department": "department_name", "Lead": "lead_name", "Task": "title",
    "Details": "details", "From": "kind", "Due date": "due_date", "Status": "status", "Late": "overdue",
    "Done on": "done_at", "Confirmed on": "confirmed_at", "Confirmed by": "confirmed_by_name",
}
_PROJECTS = {
    "Project": "title", "Body": "body_name", "Department": "department_name", "Leads": "leads", "Stage": "stage", "How it goes": "health",
    "Deadline": "deadline", "Deadline has passed": "passed", "Last update on": "updated_at", "Last update": "update_text",
    "Tasks": "tasks", "Tasks done": "tasks_done", "What it should achieve": "details",
}


def _text(name: str, value: Any) -> str:
    if isinstance(value, bool):
        value = "Yes" if value else "No"
    elif isinstance(value, datetime):
        value = value.date()
    elif name in _IN_WORDS:
        value = _WORDS.get(value)
    return csv_cell(value)


async def export(conn, staff: Staff, what: str, org_id: Optional[str]) -> str:
    """CSV with one row for each person, task or project, of one body or of all."""
    people = [person for person in (await dashboard(conn, staff))["people"] if not org_id or str(person["org_id"]) == org_id]
    if what == "projects":
        columns = _PROJECTS
        rows = [{**project, "body_name": project["body_name"] or "All bodies", "health": project["health"] if project["stage"] in projects.NOT_OVER else None,
                 "leads": ", ".join(person["full_name"] for person in project["people"] if person["leads"])}
                for project in (await projects.overview(conn, staff))["projects"] if not org_id or str(project["org_id"]) == org_id]
    elif what == "people":
        columns, rows = _PEOPLE, people
    else:
        theirs = {person["staff_id"] for person in people}
        columns = _TASKS
        rows = [{**task, "status": "finished"} if task["finished"] and task["status"] == "done" else task
                for task in (await tasks.overview(conn, staff))["tasks"] if task["kind"] != "own" and task["staff_id"] in theirs]
    body = await area.body(conn, staff, org_id) if org_id else None
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    writer.writerows([_text(name, row[name]) for name in columns.values()] for row in rows)
    await area.log(conn, staff, "staff.dashboard_exported",
                   {"body": (body["short_name"] or body["name"]) if body else "All bodies", "what": what, "rows": len(rows)})
    return out.getvalue()
