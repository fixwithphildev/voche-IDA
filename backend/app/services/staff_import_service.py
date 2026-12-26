"""
Bringing in the lists from before VOCHE (migration 030): HR's lists of the people of one body, its departments,
the agreements and their deliverables, and the fundraising list. Reading the lists: staff_import_lists.py.

Only HR can bring in theirs, because they say what is in people's contracts. The fundraising list: whoever can
change every call of the body (staff_funding_service.py). They check the lists first: that
does everything and then undoes it, so what they see is what will happen. Saving does the same thing again,
and stops if the outcome has become a different one.

  What is in VOCHE stays. A list only fills in what is still empty, so the same list twice changes nothing.
  A row that can't be right is left out, and the others go in. The answer says why, row by row.
  Nobody can sign in because of a list: new people get a code from HR or the IT department. They are viewers,
  or leads if they lead a department. A list never ends the access of someone who has it now.
  Those who had already left come in without access, and with a leaving checklist that is finished.
  An agreement that was signed in the old system stays signed: VOCHE keeps who signed and when, and says where
  that comes from. One that wasn't finished becomes a draft, because everyone signs for themselves.
  What the fundraising list says in a way VOCHE can't use, such as "in summer" for a deadline, goes to the notes of the call.
"""
import hashlib
import json
from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from pydantic import validate_email

from app.services import staff_directory_service as directory
from app.services import staff_funding_service as funding
from app.services import staff_import_lists as lists
from app.services import staff_service as area
from app.services.staff_import_lists import Row, Unreadable, plain, plain_key
from app.services.staff_leaving_service import STEPS
from app.services.staff_service import Staff
from app.services.staff_task_service import _today

DETAILS = {"job_title": "job title", "department_id": "department", "reports_to": "lead", "contract_type": "contract type",
           "weekly_hours": "weekly hours", "start_date": "start date", "end_date": "last day", "location": "location"}
IN_A_DRAFT = 5  # deliverables, as in the form
_ONE_AT_A_TIME = 2026030  # any number, for the lock


class LeftOut(Exception):
    """This row doesn't go in, and why."""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def _may_import(staff: Staff, name: str, org_id: Optional[str] = None) -> bool:
    if name != "fundraising":
        return staff.hr
    return staff.sees_all or any(funding.manages(staff, body) for body in ([org_id] if org_id else staff.bodies))


def _noon(day: date) -> datetime:
    """The list only knows the day. At noon it is the same day for everyone who looks."""
    return datetime.combine(day, time(12), timezone.utc)


def _day(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def what_can_be_imported(staff: Staff) -> List[Dict[str, Any]]:
    mine = [lists.as_dict(name) for name in lists.LISTS if _may_import(staff, name)]
    if not mine:
        raise _refuse(403, "You can't import lists.")
    return mine


async def run(conn, staff: Staff, *, org_id: str, texts: Dict[str, str], fingerprint: Optional[str] = None) -> Dict[str, Any]:
    """Without a fingerprint: only check. With the one of the check: save it."""
    if any(name != "fundraising" for name in texts) and not staff.hr:
        raise _refuse(403, "Only HR can import these lists, because they say what is in people's contracts.")
    if not all(_may_import(staff, name, org_id) for name in texts):
        raise _refuse(403, "Only the admins, editors and leads of this body can import its fundraising list.")
    texts = {name: text for name, text in texts.items() if text and text.strip()}
    if not texts:
        raise _refuse(400, "Add at least one list.")
    body = await area.body(conn, staff, org_id)

    transaction = conn.transaction()
    await transaction.start()
    try:
        await conn.execute("SELECT pg_advisory_xact_lock($1)", _ONE_AT_A_TIME)
        outcome = await _Import(conn, staff, body, texts).run()
        found = hashlib.sha256(json.dumps(outcome, sort_keys=True).encode()).hexdigest()
        if fingerprint and fingerprint != found:
            raise _refuse(409, "Something changed in VOCHE after you checked the lists. Check them again, and then import them.")
        if fingerprint:
            await area.log(conn, staff, "staff.imported",
                           {"body": body["short_name"] or body["name"], **{done["key"]: done["new"] + done["changed"] for done in outcome}},
                           target_type="organisation", target_id=org_id)
    except BaseException:
        await transaction.rollback()
        raise
    if fingerprint:
        await transaction.commit()
    else:
        await transaction.rollback()
    return {"saved": bool(fingerprint), "fingerprint": found, "lists": outcome}


class _Import:
    def __init__(self, conn, staff: Staff, body: Dict[str, Any], texts: Dict[str, str]):
        self.conn, self.staff, self.org_id = conn, staff, body["org_id"]
        self.body_name, self.body_full_name = body["short_name"] or body["name"], body["name"]
        self.read = {name: lists.read(name, texts[name]) for name in lists.LISTS if name in texts}
        self.day_first = lists.day_first([cell for found in self.read.values() for row in found.rows for cell in row.values.values()])
        self.outcome: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.by_email: Dict[str, Dict[str, Any]] = {}
        self.by_name: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.departments: Dict[str, Dict[str, Any]] = {}

    async def run(self) -> List[Dict[str, Any]]:
        await self._who_is_there()
        for name, step in (("people", self._people), ("departments", self._departments), ("people", self._places), ("agreements", self._agreements),
                           ("fundraising", self._fundraising)):
            if name in self.read and not self.read[name].problem:
                await step(self.read[name].rows)
        if "deliverables" in self.read and "agreements" not in self.read:
            self.read["deliverables"].problem = "Add the agreements list too. VOCHE needs it to know whose deliverables these are."
        return [self._answer(name, found) for name, found in self.read.items()]

    def _answer(self, name: str, found: lists.ReadList) -> Dict[str, Any]:
        rows = [] if found.problem else sorted(self.outcome[name], key=lambda row: row["line"])
        return {"key": name, "problem": found.problem, "columns": found.columns, "rows": rows,
                **{result: sum(row["result"] == result for row in rows) for result in ("new", "changed", "same", "left_out")}}

    def _note(self, name: str, row: Row, label: str) -> Dict[str, Any]:
        """What happens to this row. Starts as nothing."""
        entry = {"line": row.line, "label": label, "about": "", "result": "same", "notes": []}
        self.outcome[name].append(entry)
        return entry

    # ------------------------------------------------------------------
    # Finding people and departments
    # ------------------------------------------------------------------
    async def _who_is_there(self) -> None:
        # Someone with a role for all bodies can be in the list of one body too. Their own entry here comes last, and counts
        for row in await self.conn.fetch(
                "SELECT id, email, full_name, role, org_id, is_active FROM staff_access WHERE org_id = $1 OR org_id IS NULL "
                "ORDER BY org_id IS NOT NULL, created_at, id", self.org_id):
            self._know({**dict(row), "added": False})
        for row in await self.conn.fetch("SELECT id, name, lead_id, hr_id FROM staff_departments WHERE org_id = $1", self.org_id):
            self.departments[plain(row["name"])] = dict(row)

    def _know(self, person: Dict[str, Any]) -> None:
        before = self.by_email.get(person["email"])
        if before:
            self.by_name[plain(before["full_name"])].remove(before)
        self.by_email[person["email"]] = person
        self.by_name[plain(person["full_name"])].append(person)

    def _find(self, text: str) -> Dict[str, Any]:
        if "@" in text:
            found = [self.by_email[lists.to_address(text)]] if lists.to_address(text) in self.by_email else []
        else:
            found = self.by_name.get(plain(text), [])
        if len(found) == 1:
            return found[0]
        raise LeftOut(f"There are {len(found)} people called {text}. Write the email address instead." if found
                      else f"{text} is not on the staff list or in the people list.")

    def _find_signer(self, text: str, entry: Dict[str, Any], what: str, *, hr: bool = False) -> Optional[Dict[str, Any]]:
        """Someone who can be the lead or HR contact. If not, the row goes in without them."""
        if not text:
            return None
        try:
            found = self._find(text)
        except LeftOut as problem:
            entry["notes"].append(f"No {what} yet: {problem}")
            return None
        if not found["is_active"]:
            entry["notes"].append(f"No {what} yet: {found['full_name']} has left.")
        elif hr and found["role"] != "hr":
            entry["notes"].append(f"No {what} yet: {found['full_name']} doesn't have the HR role in VOCHE. The IT department can give it.")
        else:
            return found
        return None

    def _find_department(self, text: str, entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if text and plain(text) not in self.departments:
            entry["notes"].append(f"No department yet: {text} is not in VOCHE or in the departments list.")
        return self.departments.get(plain(text)) if text else None

    # ------------------------------------------------------------------
    # Reading cells
    # ------------------------------------------------------------------
    def _date(self, text: str, label: str) -> Optional[date]:
        """A wrong date is worse than none: it decides who has access and what is late."""
        try:
            return lists.to_date(text, self.day_first)
        except Unreadable as problem:
            raise LeftOut(f"{label}: {problem}")

    @staticmethod
    def _one_of(choices: Dict[str, Any], text: str, entry: Dict[str, Any], label: str) -> Any:
        if text and plain_key(text) not in choices:
            entry["notes"].append(f"{label} stays empty: VOCHE doesn't know {text[:60]}.")
        return choices.get(plain_key(text)) if text else None

    @staticmethod
    def _short(text: str, limit: int, entry: Dict[str, Any], label: str) -> Optional[str]:
        if len(text) > limit:
            entry["notes"].append(f"{label} stays empty: it is longer than {limit} characters.")
            return None
        return text or None

    # ------------------------------------------------------------------
    # The people
    # ------------------------------------------------------------------
    async def _people(self, rows: List[Row]) -> None:
        """Everyone first, so that a lead can come after the people they lead."""
        self.placed: List[tuple] = []
        seen: Dict[str, int] = {}
        # One address for two people: VOCHE can't know whose it is, and it decides who can sign in
        theirs: Dict[str, Dict[str, int]] = defaultdict(dict)
        for row in rows:
            theirs[lists.to_address(row["email"])].setdefault(plain(row["full_name"]), row.line)
        for row in rows:
            entry = self._note("people", row, row["full_name"] or row["email"] or "No name")
            try:
                email = self._address(row)
                others = [line for name, line in theirs[lists.to_address(row["email"])].items() if name != plain(row["full_name"])]
                if others:
                    raise LeftOut(f"Row {others[0]} has the same address, but another name. Correct the wrong one.")
                if email in seen:
                    raise LeftOut(f"This address is in the list twice. Row {seen[email]} counts.")
                seen[email] = row.line
                name = " ".join(row["full_name"].split())
                if not name or len(name) > 255:
                    raise LeftOut("The name is missing." if not name else "The name is too long.")
                details = {
                    "job_title": self._short(row["job_title"], 120, entry, "The job title"),
                    "contract_type": self._one_of(lists.CONTRACT_TYPES, row["contract_type"], entry, "The contract type"),
                    "weekly_hours": self._hours(row["weekly_hours"], entry),
                    "start_date": self._date(row["start_date"], "Start date"), "end_date": self._date(row["end_date"], "End date"),
                    "location": self._short(row["location"], 120, entry, "The location"),
                }
                person = await self._person(entry, name, email, details, lists.to_yes_or_no(row["left"]))
            except LeftOut as problem:
                entry.update(result="left_out", notes=[str(problem)])
                continue
            self.placed.append((row, entry, person))

    @staticmethod
    def _address(row: Row) -> str:
        if not row["email"]:
            raise LeftOut("The email address is missing. Everyone signs in with theirs.")
        try:
            return validate_email(lists.to_address(row["email"]))[1].lower()
        except ValueError:
            raise LeftOut(f"{row['email'][:60]} is not an email address.")

    @staticmethod
    def _hours(text: str, entry: Dict[str, Any]) -> Optional[Decimal]:
        hours = lists.to_hours(text) if text else None
        if text and hours is None:
            entry["notes"].append(f"The weekly hours stay empty: VOCHE can't read {text[:40]}.")
        return hours

    async def _person(self, entry: Dict[str, Any], name: str, email: str, details: Dict[str, Any], alumni: bool) -> Dict[str, Any]:
        start, end = details["start_date"], details["end_date"]
        if start and end and end < start:
            raise LeftOut("The end date is before the start date.")
        over = end is not None and end < _today()
        if alumni and not over:
            raise LeftOut("They are marked as alumni, but the end date is still to come." if end
                          else "They are marked as alumni, but the end date is missing. Fill in their last day.")
        person = self.by_email.get(email)
        if not person:
            person = {"email": email, "full_name": name, "role": "viewer", "org_id": self.org_id, "is_active": not over, "added": True}
            person["id"] = await self.conn.fetchval(
                "INSERT INTO staff_access (email, full_name, org_id, role, is_active) VALUES ($1, $2, $3, 'viewer', $4) RETURNING id",
                email, name, self.org_id, not over)
            self._know(person)
            entry.update(result="new", about="Has left" if over else "")
            await area.log(self.conn, self.staff, "staff.added", {"role": "viewer", "body": self.body_name, "from_list": True},
                           target_type="staff_access", target_id=str(person["id"]))
        elif plain(person["full_name"]) != plain(name):
            entry["notes"].append(f"In VOCHE this is the address of {person['full_name']}, and that name stays. Check that it is the same person.")
        if over and person["is_active"]:
            entry["notes"].append(f"The list says that their last day was {_day(end)}, but they still have access. If they have left, fill it in under Leaving.")
            details["end_date"] = None
        await self._fill_in(entry, person, details)
        if over and not person["is_active"]:
            await self._left_before(person)
        return person

    async def _fill_in(self, entry: Dict[str, Any], person: Dict[str, Any], details: Dict[str, Any]) -> None:
        """Only what is still empty in VOCHE."""
        now = await self.conn.fetchrow(f"SELECT {', '.join(DETAILS)} FROM staff_profiles WHERE staff_id = $1", person["id"]) or dict.fromkeys(DETAILS)
        details = {name: value for name, value in details.items() if value is not None}
        kept = [DETAILS[name] for name, value in details.items() if now[name] is not None and now[name] != value]
        if kept:
            entry["notes"].append(f"VOCHE already has another {' and '.join([', '.join(kept[:-1]), kept[-1]] if len(kept) > 1 else kept)}, and keeps it.")
        new = {name: value for name, value in details.items() if now[name] is None}
        start, end = new.get("start_date", now["start_date"]), new.get("end_date", now["end_date"])
        if start and end and end < start:
            entry["notes"].append("The dates stay as they are in VOCHE: together with these, the last day would be before the start date.")
            new = {name: value for name, value in new.items() if name not in ("start_date", "end_date")}
        if not new:
            return
        await self.conn.execute(
            f"INSERT INTO staff_profiles (staff_id, {', '.join(new)}) VALUES ($1, {', '.join(f'${i}' for i in range(2, len(new) + 2))}) "
            f"ON CONFLICT (staff_id) DO UPDATE SET {', '.join(f'{name} = EXCLUDED.{name}' for name in new)}, updated_at = NOW()",
            person["id"], *new.values())
        if not person["added"]:
            await area.log(self.conn, self.staff, "staff.details_changed", {"body": self.body_name, "fields": sorted(new)},
                           target_type="staff_access", target_id=str(person["id"]))
        if entry["result"] != "new":
            entry["result"] = "changed"
            entry["about"] = ", ".join(filter(None, (entry["about"], *(f"{DETAILS[name]} added" for name in new))))

    async def _left_before(self, person: Dict[str, Any]) -> None:
        """They left before VOCHE, so nobody has to do anything for it any more. HR can untick a step that is still open."""
        added = await self.conn.fetchval(
            "INSERT INTO staff_leaving (staff_id, access_ended_at) VALUES ($1, CASE WHEN $2 THEN NOW() END) ON CONFLICT DO NOTHING RETURNING staff_id",
            person["id"], person["added"])
        if added:
            await self.conn.execute(
                "INSERT INTO staff_leaving_ticks (staff_id, step, done_by) SELECT $1, step, "
                "(SELECT id FROM staff_access WHERE email = $3 AND is_active ORDER BY created_at LIMIT 1) FROM UNNEST($2::text[]) AS step",
                person["id"], [step for step in STEPS if step not in ("successor", "access")], self.staff.email)

    async def _places(self, rows: List[Row]) -> None:
        """Their department and lead, now that both are there."""
        for row, entry, person in self.placed:
            department = self._find_department(row["department"], entry)
            await self._fill_in(entry, person, {"department_id": department and department["id"]})
            lead = self._find_signer(row["lead"], entry, "lead") if person["is_active"] else None
            where = await self.conn.fetchrow("SELECT p.reports_to, d.lead_id FROM staff_profiles p LEFT JOIN staff_departments d ON d.id = p.department_id "
                                             "WHERE p.staff_id = $1", person["id"])
            # The lead of their department is their lead already
            if lead and lead["email"] != person["email"] and not (where and not where["reports_to"] and where["lead_id"] == lead["id"]):
                await self._fill_in(entry, person, {"reports_to": lead["id"]})
            if entry["result"] == "new":
                parts = (entry["about"], person["role"] == "lead" and "Lead", row["job_title"], department and department["name"])
                entry["about"] = " · ".join(filter(None, parts))

    # ------------------------------------------------------------------
    # The departments
    # ------------------------------------------------------------------
    async def _departments(self, rows: List[Row]) -> None:
        for row in rows:
            name = " ".join(row["name"].split())
            entry = self._note("departments", row, name or "No name")
            if not name or len(name) > 100:
                entry.update(result="left_out", notes=["The name is missing." if not name else "The name is longer than 100 characters."])
                continue
            lead, hr = self._find_signer(row["lead"], entry, "lead"), self._find_signer(row["hr"], entry, "HR contact", hr=True)
            wanted = {"lead_id": lead and lead["id"], "hr_id": hr and hr["id"]}
            entry["about"] = " · ".join(filter(None, (lead and f"Lead: {lead['full_name']}", hr and f"HR: {hr['full_name']}")))
            before = self.departments.get(plain(name))
            if not before:
                entry["result"] = "new"
                after = await directory.add_department(self.conn, self.staff, org_id=self.org_id, name=name, **wanted)
            else:
                kept = [label for key, label in (("lead_id", "lead"), ("hr_id", "HR contact")) if wanted[key] and before[key] and before[key] != wanted[key]]
                if kept:
                    entry["notes"].append(f"VOCHE already has another {' and '.join(kept)}, and keeps {'them' if len(kept) > 1 else 'that one'}.")
                    entry["about"] = ""
                empty = {key: value for key, value in wanted.items() if value and not before[key]}
                if not empty:
                    continue
                entry["result"] = "changed"
                after = await directory.update_department(self.conn, self.staff, str(before["id"]), empty)
            self.departments[plain(name)] = after
            if lead and lead["added"] and lead["role"] == "viewer" and after["lead_id"] == lead["id"]:
                await self.conn.execute("UPDATE staff_access SET role = 'lead' WHERE id = $1", lead["id"])
                lead["role"] = "lead"

    # ------------------------------------------------------------------
    # The agreements and their deliverables
    # ------------------------------------------------------------------
    async def _agreements(self, rows: List[Row]) -> None:
        found = self.read.get("deliverables")
        deliverables = found.rows if found and not found.problem else []
        agreements, refs, people = [], {}, defaultdict(list)
        for row in rows:
            entry = self._note("agreements", row, row["person"] or f"Agreement {row['ref']}")
            agreement = {"row": row, "entry": entry, "id": None, "items": []}
            try:
                person = self._find(row["person"])
                entry["label"] = person["full_name"]
                people[person["id"]].append(agreement)
                if row["ref"]:
                    if plain(row["ref"]) in refs:
                        raise LeftOut(f"The agreement ID {row['ref']} is in the list twice.")
                    refs[plain(row["ref"])] = agreement
                agreement.update(person=person, **self._signed(row))
            except LeftOut as problem:
                entry.update(result="left_out", notes=[str(problem)])
                continue
            agreements.append(agreement)

        for row in deliverables:
            entry = self._note("deliverables", row, row["what"][:120] or "No text")
            try:
                agreement = self._agreement_of(row, refs, people)
                if agreement["entry"]["result"] == "left_out":
                    raise LeftOut("Its agreement is left out.")
                agreement["items"].append((entry, self._deliverable(row, entry, agreement["finished"])))
            except LeftOut as problem:
                entry.update(result="left_out", notes=[str(problem)])
        # The newest first: only that one has the contract type and the department of today
        filled = set()
        for agreement in sorted(agreements, key=lambda a: (a["finished"], -a["approved_on"].toordinal() if a["finished"] else 0)):
            details = await (self._finished if agreement["finished"] else self._draft)(agreement)
            if details and agreement["person"]["id"] not in filled:
                filled.add(agreement["person"]["id"])
                await self._fill_in(agreement["entry"], agreement["person"], details)

    def _signed(self, row: Row) -> Dict[str, Any]:
        finished = lists.AGREEMENT_FINISHED.get(plain_key(row["status"]))
        if finished is None:
            raise LeftOut(f"VOCHE doesn't know the status {row['status'][:60]}." if row["status"] else "The status is missing.")
        days = {name: self._date(row[name], label) for name, label in (
            ("person_signed", "Signed by the person on"), ("lead_signed", "Signed by the lead on"), ("hr_signed", "Approved by HR on"))}
        approved_on = days["hr_signed"] or max(filter(None, days.values()), default=None)
        if finished and not approved_on:
            raise LeftOut("It is signed, but the date is missing. Fill in when HR approved it.")
        return {"finished": finished, "days": days, "approved_on": approved_on}

    def _agreement_of(self, row: Row, refs: Dict[str, Any], people: Dict[Any, List[Any]]) -> Dict[str, Any]:
        if row["ref"] and plain(row["ref"]) in refs:
            return refs[plain(row["ref"])]
        # Some lists have the person's name where others have a number
        if not row["person"] and not row["ref"]:
            raise LeftOut("It doesn't say which agreement it belongs to.")
        if row["ref"] and row["person"]:
            raise LeftOut(f"The agreement {row['ref'][:60]} is not in the agreements list.")
        try:
            theirs = people[self._find(row["person"] or row["ref"])["id"]]
        except LeftOut:
            raise LeftOut(f"There is no agreement of {(row['person'] or row['ref'])[:60]} in the agreements list.")
        if len(theirs) != 1:
            raise LeftOut(f"{row['person'] or row['ref']} has {len(theirs)} agreements in the list. Fill in the agreement ID." if theirs
                          else f"There is no agreement of {(row['person'] or row['ref'])[:60]} in the agreements list.")
        return theirs[0]

    def _deliverable(self, row: Row, entry: Dict[str, Any], finished: bool) -> Dict[str, Any]:
        if not row["what"]:
            raise LeftOut("The text is missing.")
        for name, label in (("what", "The text"), ("done_when", "Done when")):
            if len(row[name]) > 500:
                raise LeftOut(f"{label} is longer than 500 characters. Make it shorter.")
        due, done_on = self._date(row["target_date"], "Target date"), self._date(row["done_on"], "Done on")
        confirmed_on, checked_in_on = self._date(row["confirmed_on"], "Confirmed by the lead on"), self._date(row["checked_in_on"], "Last check-in")
        item = {"what": row["what"], "done_when": row["done_when"], "target_date": due and due.isoformat()}
        if not finished:
            return item
        if not due:
            raise LeftOut("The target date is missing. A task needs one.")
        status = lists.TASK_STATES.get(plain_key(row["status"])) if row["status"] else "confirmed" if confirmed_on else "done" if done_on else "not_started"
        if not status:
            entry["notes"].append(f"It comes in as not started: VOCHE doesn't know the status {row['status'][:60]}.")
            status = "not_started"
        if status == "confirmed" and not (confirmed_on or done_on):
            entry["notes"].append("There is no date of the confirmation in the list, so it gets the one of today.")
        note = row["note"]
        if len(note) > 900:
            entry["notes"].append("The note is too long, so only the beginning goes in.")
        return {**item, "status": status, "done_on": done_on, "confirmed_on": confirmed_on, "note": note[:900], "checked_in_on": checked_in_on}

    async def _finished(self, agreement: Dict[str, Any]) -> Dict[str, Any]:
        """Signed by all three in the old system. Returns what it says about the person."""
        row, entry, person = agreement["row"], agreement["entry"], agreement["person"]
        approved_on, link = agreement["approved_on"], row["link"]
        contract_type = self._one_of(lists.CONTRACT_TYPES, row["contract_type"], entry, "The contract type")
        department = self._find_department(row["department"], entry)
        entry["about"] = f"Approved on {_day(approved_on)}"
        before = await self.conn.fetchrow(
            "SELECT id, deliverables FROM staff_agreements WHERE staff_id = $1 AND imported_at IS NOT NULL AND hr_signed_at = $2", person["id"], _noon(approved_on))
        if before:
            agreement_id, items = before["id"], json.loads(before["deliverables"])
        else:
            if link and (not link.lower().startswith("https://") or len(link) > 500 or any(c.isspace() for c in link)):
                entry["notes"].append("The PDF link stays empty: it has to start with https://.")
                link = ""
            if not link:
                entry["notes"].append("There is no link to the signed PDF, so VOCHE can't show it.")
            profile = await self.conn.fetchrow("SELECT job_title, start_date, contract_type FROM staff_profiles WHERE staff_id = $1", person["id"])
            details = {
                "full_name": person["full_name"], "job_title": profile and profile["job_title"], "body_name": self.body_name, "body_full_name": self.body_full_name,
                "department_name": department["name"] if department else row["department"] or None, "contract_type": contract_type or (profile and profile["contract_type"]),
                "start_date": profile["start_date"].isoformat() if profile and profile["start_date"] else None,
            }
            lead, hr = self._signer_name(row["lead"]), self._signer_name(row["hr"])
            days = {name: day and _noon(day) for name, day in agreement["days"].items()}
            agreement_id, items = await self.conn.fetchval(
                "INSERT INTO staff_agreements (staff_id, status, round, summary, person_signature, person_signed_at, lead_signature, lead_signed_by, lead_signed_at, "
                "hr_signature, hr_signed_by, hr_signed_at, details, imported_at, old_link, created_at, updated_at) "
                "VALUES ($1, 'approved', 1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, NOW(), $12, $10, $10) RETURNING id",
                person["id"], self._short(row["summary"], 2000, entry, "The role and tasks"), person["full_name"], days["person_signed"], *lead, days["lead_signed"], *hr,
                _noon(approved_on), json.dumps(details), link or None), []
            entry["result"] = "new"
        await self._tasks(agreement, agreement_id, items)
        return {"contract_type": contract_type, "department_id": department and department["id"]}

    def _signer_name(self, text: str) -> tuple:
        """Their name, and who that is in VOCHE if they are there."""
        try:
            found = self._find(text) if text else None
        except LeftOut:
            return text[:255], None
        return (found["full_name"], found["id"]) if found else (None, None)

    async def _tasks(self, agreement: Dict[str, Any], agreement_id: Any, items: List[Dict[str, Any]]) -> None:
        """The deliverables that the agreement doesn't have yet, as tasks. How the others go is up to VOCHE now."""
        there, person, checked_in = {(plain(item["what"]), item["target_date"]) for item in items}, agreement["person"], []
        before = len(items)
        for entry, item in agreement["items"]:
            entry["about"] = f"{person['full_name']} · {_day(date.fromisoformat(item['target_date']))}"
            key = (plain(item["what"]), item["target_date"])
            if key in there:
                entry["notes"] = []
                continue
            there.add(key)
            items.append({name: item[name] for name in ("what", "done_when", "target_date")})
            entry["result"] = "new"
            confirmed, done = item["status"] == "confirmed", item["status"] in ("done", "confirmed")
            now = datetime.now(timezone.utc)
            confirmed_at = _noon(item["confirmed_on"] or item["done_on"]) if item["confirmed_on"] or item["done_on"] else now
            task_id = await self.conn.fetchval(
                "INSERT INTO staff_tasks (staff_id, kind, agreement_id, number, title, details, due_date, shared, status, done_at, confirmed_at, confirmed_by, created_at) "
                "SELECT a.staff_id, 'deliverable', a.id, $2::int, $3::text, $4::text, $5::date, TRUE, $6::text, $7::timestamptz, $8::timestamptz, "
                "CASE WHEN $6::text = 'confirmed' THEN a.lead_signed_by END, a.hr_signed_at FROM staff_agreements a WHERE a.id = $1 RETURNING id",
                agreement_id, len(items), item["what"], item["done_when"] or None, date.fromisoformat(item["target_date"]), item["status"],
                (_noon(item["done_on"]) if item["done_on"] else confirmed_at if confirmed else now) if done else None, confirmed_at if confirmed else None)
            if item["note"]:
                await self.conn.execute(
                    "INSERT INTO staff_task_notes (task_id, author_id, text) VALUES ($1, (SELECT id FROM staff_access WHERE email = $2 AND is_active "
                    "ORDER BY created_at LIMIT 1), $3)", task_id, self.staff.email, f"From HR's list: {item['note']}")
            if item["checked_in_on"]:
                checked_in.append(item["checked_in_on"])
        if len(items) > before:
            await self.conn.execute("UPDATE staff_agreements SET deliverables = $2 WHERE id = $1", agreement_id, json.dumps(items))
        if checked_in:
            await self.conn.execute(
                "INSERT INTO staff_checkins (staff_id, created_at) SELECT $1, $2 WHERE NOT EXISTS "
                "(SELECT 1 FROM staff_checkins WHERE staff_id = $1 AND created_at >= $2)", person["id"], _noon(max(checked_in)))

    async def _draft(self, agreement: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Not signed by everyone yet. They sign it in VOCHE, so a signature in the list doesn't count here."""
        row, entry, person = agreement["row"], agreement["entry"], agreement["person"]
        problem = None if person["is_active"] else f"{person['full_name']} has left, so an unfinished agreement isn't needed any more."
        there = await self.conn.fetchrow("SELECT deliverables FROM staff_agreements WHERE staff_id = $1 AND status <> 'approved'", person["id"])
        contract_type = self._one_of(lists.CONTRACT_TYPES, row["contract_type"], entry, "The contract type")
        department = self._find_department(row["department"], entry)
        if problem:
            entry.update(result="left_out", notes=[problem])
        elif there:
            entry["notes"].append(f"{person['full_name']} already has an unfinished agreement in VOCHE, and continues with that one.")
        else:
            entry.update(result="new", about="Draft")
            entry["notes"].append("It wasn't finished, so it comes in as a draft. They complete it and sign it in VOCHE, then their lead and HR.")
            items = [item for _, item in agreement["items"][:IN_A_DRAFT]]
            await self.conn.execute("INSERT INTO staff_agreements (staff_id, summary, deliverables, imported_at) VALUES ($1, $2, $3, NOW())",
                                    person["id"], self._short(row["summary"], 2000, entry, "The role and tasks"), json.dumps(items))
        known = {plain(item["what"]) for item in json.loads(there["deliverables"])} if there else set()
        for number, (deliverable, item) in enumerate(agreement["items"]):
            deliverable["about"] = f"{person['full_name']} · Draft"
            if problem:
                deliverable.update(result="left_out", notes=["Its agreement is left out."])
            elif not there and number < IN_A_DRAFT:
                deliverable["result"] = "new"
            elif plain(item["what"]) not in known:
                deliverable.update(result="left_out", notes=[f"{person['full_name']} already has an unfinished agreement in VOCHE. They can add it there."
                                                             if there else f"A new agreement has at most {IN_A_DRAFT} deliverables."])
        return None if problem else {"contract_type": contract_type, "department_id": department and department["id"]}

    # ------------------------------------------------------------------
    # The fundraising list
    # ------------------------------------------------------------------
    async def _fundraising(self, rows: List[Row]) -> None:
        there = {(plain_key(call["call_ref"]), plain(call["title"])): call for call in await funding.of_body(self.conn, self.staff, self.org_id)}
        seen: Dict[tuple, int] = {}
        for row in rows:
            title = " ".join((row["title"] or row["funder"]).split())
            entry = self._note("fundraising", row, title[:120] or "No title")
            key = (plain_key(row["ref"]), plain(title))
            try:
                if not row["funder"]:
                    raise LeftOut("The funder is missing.")
                if key in seen:
                    raise LeftOut(f"This call is in the list twice. Row {seen[key]} counts.")
                for name, text, limit in (("funder", row["funder"], 200), ("title", title, 300), ("ID", row["ref"], 120)):
                    if len(text) > limit:
                        raise LeftOut(f"The {name} is longer than {limit} characters. Make it shorter.")
            except LeftOut as problem:
                entry.update(result="left_out", notes=[str(problem)])
                continue
            seen[key] = row.line
            call = self._call(row, entry, title)
            before = there.get(key)
            if before:
                await self._complete(entry, before, call)
            else:
                entry["result"] = "new"
                await funding.add(self.conn, self.staff, org_id=self.org_id, **call)

    def _call(self, row: Row, entry: Dict[str, Any], title: str) -> Dict[str, Any]:
        to_notes = []
        if not row["title"]:
            entry["notes"].append("There is no title in the list, so the name of the funder stands there.")
        stage = lists.FUNDING_STAGES.get(plain_key(row["stage"]))
        if not stage:
            entry["notes"].append(f"It comes in as Available: VOCHE doesn't know the stage {row['stage'][:60]}." if row["stage"]
                                  else "It comes in as Available: the list doesn't say the stage.")
        try:
            days = lists.to_dates(row["deadline"], self.day_first)
        except Unreadable:
            days = []
        if row["deadline"] and not 1 <= len(days) <= 2:
            entry["notes"].append("The deadline goes to the notes: VOCHE can't read it as one or two days.")
            to_notes.append(f"Deadline in the old list: {' '.join(row['deadline'].split())}")
            days = []
        people, unknown = self._focal_points(row["people"])
        if unknown:
            entry["notes"].append(f"VOCHE can't tell who {' and '.join(unknown)} {'is' if len(unknown) == 1 else 'are'}, so the name goes to the notes. "
                                  "Choose the focal point in VOCHE.")
            to_notes.append(f"Focal point in the old list: {', '.join(unknown)}")
        links = {}
        for name, label in (("link", "The link"), ("proposal_link", "The proposal link")):
            found = lists.to_links(row[name])
            links[name] = self._short(found[0], 2000, entry, label) if found else None
            if row[name] and " ".join(row[name].split()) != (found[0] if found else ""):
                to_notes.append(f"{label} in the old list: {' '.join(row[name].split())}")
        notes = "\n".join(filter(None, (row["notes"], *to_notes)))
        if len(notes) > 2000:
            entry["notes"].append("The notes are too long, so only the beginning goes in.")
        entry["about"] = " · ".join(filter(None, (
            row["stage"], days and " and ".join(map(_day, days)), people and f"Focal point: {', '.join(p['full_name'] for p in people)}")))
        return {
            "funder": " ".join(row["funder"].split()), "title": title, "call_ref": row["ref"] or None, "stage": stage or "available",
            "deadline": days[0] if days else None, "second_deadline": days[1] if len(days) == 2 else None, "people": [p["id"] for p in people],
            "budget": self._short(row["budget"], 200, entry, "The expected budget"), "coordinator": self._short(row["coordinator"], 500, entry, "The coordinator"),
            "partners": self._short(row["partners"], 2000, entry, "Partners"), "work_packages": self._short(row["work_packages"], 300, entry, "Work packages"),
            **links, "notes": notes[:2000] or None,
        }

    def _focal_points(self, text: str) -> tuple:
        """By address or full name, or by first name if only one person here has it."""
        found, unknown = [], []
        for name in lists.to_names(text):
            if "@" in name:
                matches = [person for email, person in self.by_email.items() if email == lists.to_address(name)]
            else:
                matches = self.by_name.get(plain(name)) or [p for people in self.by_name.values() for p in people if plain(p["full_name"]).split()[:1] == [plain(name)]]
            matches = [p for p in matches if p["is_active"] and p["org_id"] == self.org_id]
            if len(matches) != 1:
                unknown.append(name)
            elif matches[0] not in found:
                found.append(matches[0])
        return found, unknown

    async def _complete(self, entry: Dict[str, Any], before: Dict[str, Any], call: Dict[str, Any]) -> None:
        """A call that is in VOCHE already gets only what is still empty there. Its stage and notes are up to VOCHE now."""
        labels = {"deadline": "deadline", "budget": "expected budget", "coordinator": "coordinator", "partners": "partners",
                  "work_packages": "work packages", "link": "link", "proposal_link": "proposal link", "people": "focal point"}
        new = [name for name in labels if call[name] and not before[name]]
        entry.update(notes=[], about="")
        if not new:
            return
        entry.update(result="changed", about=", ".join(f"{labels[name]} added" for name in new))
        values = {name: before[name] for name in call if name not in ("stage", "people")}
        values.update({name: call[name] for name in new if name != "people"})
        if "deadline" in new:
            values["second_deadline"] = call["second_deadline"]
        await funding.edit(self.conn, self.staff, str(before["id"]), people=call["people"] if "people" in new else [p["staff_id"] for p in before["people"]], **values)
