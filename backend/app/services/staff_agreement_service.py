"""
Goals and learning agreements (migration 020). Someone writes what they will deliver and learn and
signs it, then their lead signs, then HR. The signed agreement is kept as a PDF (agreement_pdf.py).
Those that were signed before VOCHE come from HR's list and have no PDF here: staff_import_service.py.

  draft              the person is writing; nobody else can open it yet
  waiting_for_lead   signed by the person
  waiting_for_hr     signed by the lead too
  changes_requested  the lead or HR asked for changes: no signature counts any more, and the person
                     edits the same text and signs again
  approved           signed by HR. Nothing changes after that; new goals go in a new agreement. The
                     deliverables are now tasks (staff_task_service.py), which the person's team sees too

Only the person, their lead, HR and management see the agreement, like the contract in the directory. Management
only reads it, unless they are the person's lead. The lead is looked up each time: when someone gets another lead, a waiting agreement waits for the new one.

A signature is the signer's own name, typed by themselves while signed in with their staff login.
The three signatures come from three people, so HR can't approve what they signed as the lead.
"""
import asyncio
import json
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services import staff_task_service as tasks
from app.services.agreement_pdf import agreement_pdf
from app.services.staff_directory_service import WORKPLACE, own_address
from app.services.staff_service import Staff

DELIVERABLES = (2, 5)
LEARNING_GOALS = (1, 3)
WRITING = ("draft", "changes_requested")
CONTENT = ("summary", "deliverables", "learning_goals")

# {agreements} joins the table: LEFT JOIN also gives the people who have no agreement yet
_AGREEMENT = f"""
    SELECT a.id, COALESCE(a.status, 'not_started') AS status, s.id AS staff_id, s.full_name, s.email,
           COALESCE(o.short_name, o.org_name) AS body_name, o.org_name AS body_full_name,
           d.name AS department_name, p.job_title, p.contract_type, p.start_date,
           COALESCE(boss.id, lead.id) AS lead_id, COALESCE(boss.full_name, lead.full_name) AS lead_name,
           COALESCE(boss.email, lead.email) AS lead_email, hr.full_name AS hr_name, hr.email AS hr_email,
           a.summary, a.deliverables, a.learning_goals, a.round, a.person_signature, a.person_signed_at,
           a.lead_signature, a.lead_signed_at, signer.email AS lead_signer_email, a.hr_signature, a.hr_signed_at,
           a.changes_text, a.changes_by, a.changes_at, a.details, a.updated_at, a.imported_at, a.old_link
    FROM staff_access s
    {{agreements}} staff_agreements a ON a.staff_id = s.id
    {WORKPLACE}
    LEFT JOIN staff_access signer ON signer.id = a.lead_signed_by
    WHERE (s.is_active OR a.status = 'approved')
      AND ($1 OR s.email = $2 OR COALESCE(boss.email, lead.email) = $2)
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------
def _missing(agreement: Dict[str, Any]) -> List[str]:
    """What still has to be written before the person can sign."""
    missing = []
    if not agreement["summary"]:
        missing.append("Write what you will do in your role.")
    deliverables, goals = agreement["deliverables"], agreement["learning_goals"]
    if len(deliverables) < DELIVERABLES[0]:
        missing.append(f"Add at least {DELIVERABLES[0]} deliverables.")
    if len(goals) < LEARNING_GOALS[0]:
        missing.append("Add at least one learning goal.")
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()  # today, in every time zone
    for number, item in enumerate(deliverables, start=1):
        if not item["what"]:
            missing.append(f"Deliverable {number}: write what will be achieved.")
        if not item["done_when"]:
            missing.append(f"Deliverable {number}: write how you will know it is done.")
        if not item["target_date"]:
            missing.append(f"Deliverable {number}: choose a target date.")
        elif item["target_date"] < yesterday:
            missing.append(f"Deliverable {number}: the target date has passed. Choose a later one.")
    for number, item in enumerate(goals, start=1):
        if not item["goal"]:
            missing.append(f"Learning goal {number}: write what you want to learn.")
        if not item["type"]:
            missing.append(f"Learning goal {number}: choose how you will learn it.")
    return missing


def _step(row, staff: Staff) -> Optional[str]:
    """What this person can do with it now: write and sign it, sign it as the lead, or approve it as HR."""
    me = own_address(staff)
    if me is None:
        return None
    if row["email"] == me:
        return "person" if row["status"] in WRITING else None
    if row["status"] == "waiting_for_lead" and row["lead_email"] == me:
        return "lead"
    if row["status"] == "waiting_for_hr" and staff.hr and row["lead_signer_email"] != me:
        return "hr"
    return None


def _entry(row, staff: Staff) -> Dict[str, Any]:
    me, step = own_address(staff), _step(row, staff)
    entry = {**dict(row), "step": step, "is_mine": row["email"] == me, "is_lead": row["lead_email"] == me}
    # Every HR person can approve, but it waits for the department's HR contact if they are able to
    for_any_hr = row["hr_email"] in (None, row["email"], row["lead_signer_email"])
    entry["my_turn"] = (step == "lead" or (step == "hr" and (for_any_hr or row["hr_email"] == me))
                        or (step == "person" and row["status"] == "changes_requested"))
    entry["can_open"] = row["id"] is not None and (entry["is_mine"] or row["status"] != "draft")
    return entry


def _full(row, staff: Staff) -> Dict[str, Any]:
    entry = _entry(row, staff)
    for name in ("deliverables", "learning_goals"):
        entry[name] = json.loads(row[name])
    if row["details"]:  # approved: as it was on that day
        entry.update(json.loads(row["details"]))
    entry["missing"] = _missing(entry) if entry["step"] == "person" else []
    entry["sign_as"] = {"person": row["full_name"], "lead": row["lead_name"], "hr": staff.full_name}.get(entry["step"])
    return entry


async def overview(conn, staff: Staff) -> List[Dict[str, Any]]:
    """Mine first, then what waits for me, then by name. One entry for each agreement, and one for everyone without."""
    rows = await conn.fetch(
        f"{_AGREEMENT.format(agreements='LEFT JOIN')} ORDER BY LOWER(s.full_name), s.id, a.created_at DESC",
        staff.sees_records, own_address(staff),
    )
    return sorted((_entry(row, staff) for row in rows), key=lambda entry: (not entry["is_mine"], not entry["my_turn"]))


async def waiting_for_me(conn, staff: Staff) -> int:
    return sum(entry["my_turn"] for entry in await overview(conn, staff))


async def _row(conn, staff: Staff, agreement_id: str, *, lock: bool = False):
    row = await conn.fetchrow(f"{_AGREEMENT.format(agreements='JOIN')} AND a.id = $3 {'FOR UPDATE OF a' if lock else ''}",
                              staff.sees_records, own_address(staff), agreement_id)
    if not row:
        raise _refuse(404, "This agreement was not found, or it is not yours to see.")
    if not _entry(row, staff)["can_open"]:
        raise _refuse(403, f"{row['full_name']} is still writing this agreement. You can read it once they have signed it.")
    return row


async def agreement(conn, staff: Staff, agreement_id: str) -> Dict[str, Any]:
    return _full(await _row(conn, staff, agreement_id), staff)


async def pdf(conn, staff: Staff, agreement_id: str) -> tuple[str, bytes]:
    row = await _row(conn, staff, agreement_id)
    if row["status"] != "approved":
        raise _refuse(409, "The PDF is made when HR approves the agreement.")
    if row["imported_at"]:
        raise _refuse(404, "This agreement was signed before VOCHE, so the PDF is where HR kept it.")
    return (f"Goals and Learning Agreement - {row['full_name']}.pdf",
            await conn.fetchval("SELECT pdf FROM staff_agreements WHERE id = $1", agreement_id))


# ----------------------------------------------------------------------
# Writing and signing
# ----------------------------------------------------------------------
async def start(conn, staff: Staff, staff_id: str) -> Dict[str, Any]:
    """My new agreement in this position, or the one I am already working on."""
    mine = await conn.fetchval("SELECT id FROM staff_access WHERE id = $1 AND email = $2 AND is_active",
                               staff_id, own_address(staff))
    if not mine:
        raise _refuse(403, "Everyone starts their own agreement, with their own staff login.")
    await conn.execute(
        "INSERT INTO staff_agreements (staff_id) VALUES ($1) ON CONFLICT (staff_id) WHERE status <> 'approved' DO NOTHING", mine)
    open_one = await conn.fetchval("SELECT id FROM staff_agreements WHERE staff_id = $1 AND status <> 'approved'", mine)
    return await agreement(conn, staff, str(open_one))


async def _mine_to_write(conn, staff: Staff, agreement_id: str):
    row = await _row(conn, staff, agreement_id, lock=True)
    if row["email"] != own_address(staff):
        raise _refuse(403, "Only the person can change their agreement. You can ask for changes when it is your turn to sign.")
    if _step(row, staff) != "person":
        raise _refuse(409, "This agreement is approved, so it can't change any more." if row["status"] == "approved"
                      else "You have signed this agreement. It can only change if your lead or HR asks for changes.")
    return row


async def save(conn, staff: Staff, agreement_id: str, content: Dict[str, Any]) -> Dict[str, Any]:
    """The whole text, finished or not."""
    async with conn.transaction():
        await _mine_to_write(conn, staff, agreement_id)
        await conn.execute(
            "UPDATE staff_agreements SET summary = $2, deliverables = $3, learning_goals = $4, updated_at = NOW() WHERE id = $1",
            agreement_id, content["summary"], json.dumps(content["deliverables"]), json.dumps(content["learning_goals"]),
        )
    return await agreement(conn, staff, agreement_id)


def _plain(name: str) -> str:
    """Capitals, accents and extra spaces make no difference in a signature."""
    letters = unicodedata.normalize("NFKD", name)
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).casefold().split())


def _check_signature(typed: Optional[str], name: Optional[str]) -> str:
    if not name or _plain(typed or "") != _plain(name):
        raise _refuse(400, f"To sign, type your full name as it is on the staff list: {name}")
    return name


async def _log(conn, staff: Staff, action: str, row, **more) -> None:
    """Never what the agreement says: more people read the audit log than may see it."""
    await area.log(conn, staff, action, {"body": row["body_name"] or "All bodies", **more},
                   target_type="staff_agreement", target_id=str(row["id"]))


async def sign(conn, staff: Staff, agreement_id: str, signature: str) -> Dict[str, Any]:
    """The person signs what is saved, and it goes to their lead."""
    async with conn.transaction():
        row = await _mine_to_write(conn, staff, agreement_id)
        missing = _full(row, staff)["missing"]
        if missing:
            raise _refuse(400, " ".join(missing))
        if not row["lead_id"]:
            raise _refuse(409, "You don't have a lead yet, so nobody can sign after you. Ask HR to add one in the staff directory.")
        name = _check_signature(signature, row["full_name"])
        # A draft from HR's old list is one of ours from here on: all three sign in VOCHE, and it gets a PDF
        await conn.execute(
            "UPDATE staff_agreements SET status = 'waiting_for_lead', round = round + 1, person_signature = $2, "
            "person_signed_at = NOW(), imported_at = NULL, updated_at = NOW() WHERE id = $1", agreement_id, name,
        )
        await _log(conn, staff, "staff.agreement_signed", row)
    return await agreement(conn, staff, agreement_id)


async def _my_turn_to_decide(conn, staff: Staff, agreement_id: str, round_read: int):
    row = await _row(conn, staff, agreement_id, lock=True)
    if _step(row, staff) not in ("lead", "hr"):
        if row["status"] == "waiting_for_hr" and staff.hr:
            raise _refuse(403, "Someone else from HR has to approve this one: you can't approve your own agreement, "
                               "or one that you signed as the lead.")
        raise _refuse(409, "This agreement is not waiting for you. Load the page again to see where it is.")
    if row["round"] != round_read:
        raise _refuse(409, "This agreement was changed after you opened it. Load the page again and read it before you decide.")
    return row


async def ask_for_changes(conn, staff: Staff, agreement_id: str, *, round_read: int, comment: str) -> Dict[str, Any]:
    """Back to the person. The signatures go: they were for the text as it was."""
    async with conn.transaction():
        row = await _my_turn_to_decide(conn, staff, agreement_id, round_read)
        step = _step(row, staff)
        await conn.execute(
            "UPDATE staff_agreements SET status = 'changes_requested', person_signature = NULL, person_signed_at = NULL, "
            "lead_signature = NULL, lead_signed_by = NULL, lead_signed_at = NULL, "
            "changes_text = $2, changes_by = $3, changes_at = NOW(), updated_at = NOW() WHERE id = $1",
            agreement_id, comment, row["lead_name"] if step == "lead" else f"{staff.full_name} (HR)",
        )
        await _log(conn, staff, "staff.agreement_changes_asked", row, by=step)
    return await agreement(conn, staff, agreement_id)


async def approve(conn, staff: Staff, agreement_id: str, *, round_read: int, signature: Optional[str]) -> Dict[str, Any]:
    """The lead signs and it goes to HR. HR signs and it is final."""
    async with conn.transaction():
        row = await _my_turn_to_decide(conn, staff, agreement_id, round_read)
        now = datetime.now(timezone.utc)
        if _step(row, staff) == "lead":
            name = _check_signature(signature, row["lead_name"])
            await conn.execute(
                "UPDATE staff_agreements SET status = 'waiting_for_hr', lead_signature = $2, lead_signed_by = $3, "
                "lead_signed_at = $4, updated_at = $4 WHERE id = $1", agreement_id, name, row["lead_id"], now,
            )
            await _log(conn, staff, "staff.agreement_signed_by_lead", row)
        else:
            name = _check_signature(signature, staff.full_name)
            await _finish(conn, staff, row, name, now)
            await _log(conn, staff, "staff.agreement_approved", row)
    return await agreement(conn, staff, agreement_id)


async def _finish(conn, staff: Staff, row, hr_signature: str, now: datetime) -> None:
    unknown = [label for name, label in (("job_title", "job title"), ("contract_type", "contract type"), ("start_date", "start date"))
               if not row[name]]
    if unknown:
        raise _refuse(409, f"Fill in {row['full_name']}'s {', '.join(unknown)} in the staff directory first. The PDF needs it.")
    details = {name: row[name] for name in ("full_name", "job_title", "body_name", "body_full_name", "department_name", "contract_type")}
    details["start_date"] = row["start_date"].isoformat()
    signed = {**_full(row, staff), **details, "hr_signature": hr_signature, "hr_signed_at": now}
    document = await asyncio.to_thread(agreement_pdf, signed)
    hr_id = await conn.fetchval("SELECT id FROM staff_access WHERE email = $1 AND role = 'hr' AND is_active", staff.email)
    await conn.execute(
        "UPDATE staff_agreements SET status = 'approved', hr_signature = $2, hr_signed_by = $3, hr_signed_at = $4, "
        "details = $5, pdf = $6, updated_at = $4 WHERE id = $1",
        row["id"], hr_signature, hr_id, now, json.dumps(details), document,
    )
    await tasks.from_agreement(conn, row["id"])
