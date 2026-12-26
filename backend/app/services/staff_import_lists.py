"""
Reading the lists from before VOCHE: text from a CSV file, or copied out of a sheet. What is done with it: staff_import_service.py.

The lists come out of other systems, so the names of the columns are recognised loosely: "Start date",
"start_date" and "Joined on" are the same. A column nobody recognises is reported, never guessed.
"""
import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional

MAX_ROWS = 2000
_EMPTY = ("-", "–", "—", "n/a", "none", "null", "nan")  # how other systems write an empty cell
_NO_DATE_YET = ("ongoing", "open", "openended", "indefinite", "permanent", "unlimited", "present", "pending", "tbd", "tbc")


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    also: tuple = ()  # other names for it, as plain_key() writes them
    needed: bool = False
    hint: str = ""


_PERSON_HINT = "Their email address, or their name as in the people list"
_DATE_HINT = "Like 2026-01-31"

LISTS: Dict[str, List[Column]] = {
    "people": [
        Column("full_name", "Name", ("fullname", "person", "staffmember", "employee", "employeename"), True),
        Column("email", "Email", ("emailaddress", "mail", "workemail", "companyemail", "staffemail"), True, "The address they sign in with"),
        Column("department", "Department", ("dept", "departmentname", "team"), hint="As in the departments list, or in VOCHE"),
        Column("lead", "Lead", ("leadname", "leademail", "manager", "linemanager", "supervisor", "reportsto", "teamlead", "departmentlead"), hint=_PERSON_HINT),
        Column("job_title", "Job title", ("role", "position", "title", "jobrole", "function")),
        Column("contract_type", "Contract type", ("contract", "type", "employmenttype"), hint="Staff, contributor, intern, volunteer or consultant"),
        Column("weekly_hours", "Weekly hours", ("hours", "hoursperweek", "hoursweek", "hoursaweek", "weeklyhour")),
        Column("start_date", "Start date", ("start", "startdate", "startedon", "joined", "joinedon", "joiningdate", "startsat", "from"), hint=_DATE_HINT),
        Column("end_date", "End date", ("end", "enddate", "lastday", "contractend", "contractenddate", "endson", "endsat", "until"), hint="Their last day. Empty: no end yet"),
        Column("location", "Location", ("city", "country", "basedin")),
        Column("left", "Alumni", ("alumniflag", "isalumni", "alumnus", "hasleft", "status", "offboarded"), hint="Yes for those who have left"),
    ],
    "departments": [
        Column("name", "Department", ("dept", "departmentname", "team"), True),
        Column("lead", "Lead", ("leadname", "leademail", "leadsigner", "departmentlead", "manager", "head"), hint=_PERSON_HINT),
        Column("hr", "HR contact", ("hr", "hrname", "hremail", "hrsigner", "hrcontactemail", "hrcontactname"), hint="Someone with the HR role in VOCHE"),
    ],
    "agreements": [
        Column("ref", "Agreement ID", ("id", "agreement", "agreementno", "agreementnumber", "agreementref", "reference", "ref"), hint="The deliverables list points to it"),
        Column("person", "Person", ("name", "fullname", "personname", "staffmember", "employee", "email", "personemail", "staffemail"), True, _PERSON_HINT),
        Column("department", "Department", ("dept", "departmentname", "team")),
        Column("contract_type", "Contract type", ("contract", "type", "employmenttype"), hint="Staff, contributor, intern, volunteer or consultant"),
        Column("lead", "Lead", ("leadsigner", "leadname", "leademail", "leadsignername", "leadsigneremail", "manager")),
        Column("hr", "HR contact", ("hr", "hrsigner", "hrname", "hremail", "hrsignername", "hrsigneremail", "hrapprover")),
        Column("status", "Status", ("state", "agreementstatus"), True, "Draft, lead sign-off, HR approval or archived"),
        Column("person_signed", "Signed by the person on", ("personsigned", "personsignedat", "personsigneddate", "personsignedon", "staffsigned",
                                                            "staffsigneddate", "signed", "signedat", "signeddate", "signedon", "submitted", "submittedat"), hint=_DATE_HINT),
        Column("lead_signed", "Signed by the lead on", ("leadsigned", "leadsignedat", "leadsigneddate", "leadsignedon", "leadsignoff", "leadsignoffdate",
                                                        "leadapproved", "leadapprovedat", "leadapprovaldate"), hint=_DATE_HINT),
        Column("hr_signed", "Approved by HR on", ("hrsigned", "hrsignedat", "hrsigneddate", "hrsignedon", "hrapproved", "hrapprovedat", "hrapproveddate", "hrapproval",
                                                  "hrapprovaldate", "approved", "approvedat", "approvedon", "approveddate", "archivedat", "archivedon"), hint=_DATE_HINT),
        Column("link", "PDF link", ("pdf", "pdfurl", "file", "fileurl", "document", "documentlink", "url"), hint="Where the signed agreement is kept, such as Google Drive"),
        Column("summary", "Role and tasks", ("summary", "summaryoftasks", "tasks", "roledescription")),
    ],
    "deliverables": [
        Column("ref", "Agreement ID", ("agreement", "agreementno", "agreementnumber", "agreementref", "reference", "ref"), hint="As in the agreements list"),
        Column("person", "Person", ("name", "fullname", "personname", "staffmember", "employee", "email", "personemail", "staffemail", "owner"),
               hint="Instead of the agreement ID, for someone with one agreement"),
        Column("what", "Deliverable", ("deliverables", "title", "deliverabletitle", "task", "what"), True),
        Column("done_when", "Done when", ("successmetric", "measure", "definitionofdone", "description", "details")),
        Column("target_date", "Target date", ("due", "duedate", "dueon", "deadline", "target", "date"), True, _DATE_HINT),
        Column("status", "Status", ("state", "progress", "deliverablestatus"), hint="Not started, in progress, blocked, done or confirmed"),
        Column("done_on", "Done on", ("claimdone", "claimdonedate", "claimeddone", "claimeddonedate", "claimeddoneat", "claimeddoneon", "donedate", "doneat"), hint=_DATE_HINT),
        Column("confirmed_on", "Confirmed by the lead on", ("leadconfirmation", "leadconfirmationdate", "leadconfirmed", "leadconfirmeddate", "leadconfirmedat",
                                                            "confirmed", "confirmedat", "confirmeddate", "confirmedon"), hint=_DATE_HINT),
        Column("note", "Note", ("notes", "comment", "comments", "usernotes", "remarks")),
        Column("checked_in_on", "Last check-in", ("lastcheckindate", "lastcheckinat", "checkin", "checkindate"), hint=_DATE_HINT),
    ],
    "fundraising": [
        Column("funder", "Funder", ("donor", "fundingbody", "fundingagency", "agency", "organisation", "organization"), True),
        Column("title", "Call title", ("title", "call", "topic", "opportunity", "name"), hint="Empty: the name of the funder stands there"),
        Column("ref", "Call ID", ("id", "callref", "callnumber", "reference", "topicid")),
        Column("stage", "Stage", ("status", "state", "phase"), hint="Such as pursuing coordinator, in consortium, submitted or no go"),
        Column("people", "Focal point", ("focalpoints", "focalperson", "responsible", "owner", "lead", "assignedto"),
               hint="First names are enough if nobody else at the body has the same. Several: with a comma between them"),
        Column("deadline", "Deadline", ("deadlines", "due", "duedate", "closingdate", "submissiondeadline", "date"), hint="Like 2026-01-31. Two of them if there is a first stage"),
        Column("budget", "Expected budget", ("budget", "amount", "funding", "expectedfunding", "value")),
        Column("coordinator", "Coordinator", ("coordinators", "leadorganisation", "leadpartner")),
        Column("partners", "Partners", ("partner", "consortium", "consortiumpartners")),
        Column("work_packages", "Work packages", ("wps", "wp", "wpsinvolved", "wpinvolved", "workpackagesinvolved")),
        Column("link", "Link", ("url", "calllink", "website", "webpage")),
        Column("proposal_link", "Proposal link", ("proposal", "proposalurl", "proposaldocument")),
        Column("notes", "Notes", ("note", "comment", "comments", "remarks")),
    ],
}


def plain(text: Optional[str]) -> str:
    """Capitals, accents and extra spaces make no difference."""
    letters = unicodedata.normalize("NFKD", text or "")
    return " ".join("".join(c for c in letters if not unicodedata.combining(c)).casefold().split())


def plain_key(text: Optional[str]) -> str:
    """Only the letters and digits, without what stands in brackets: "Start date (DD/MM)" is startdate."""
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", plain(text)))


_KNOWN = {name: {key: c for c in columns for key in (plain_key(c.label), plain_key(c.key), *c.also)} for name, columns in LISTS.items()}


@dataclass
class Row:
    line: int  # as in the sheet
    values: Dict[str, str]

    def __getitem__(self, key: str) -> str:
        return self.values.get(key, "")


@dataclass
class ReadList:
    rows: List[Row] = field(default_factory=list)
    columns: List[Dict[str, Optional[str]]] = field(default_factory=list)  # name: as in the sheet, read_as: ours or None
    problem: Optional[str] = None  # why none of it can be read


def read(name: str, text: str) -> ReadList:
    known = _KNOWN[name]
    best: tuple = (0, None, None)
    for delimiter in "\t;,":
        try:
            sheet = list(csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), delimiter=delimiter))
        except csv.Error:
            continue
        for number, cells in enumerate(sheet[:10]):  # a title can stand above the names of the columns
            score = len({known[key].key for key in map(plain_key, cells) if key in known})
            if score > best[0]:
                best = (score, number, sheet)
    score, header, sheet = best
    if not score:
        return ReadList(problem="The names of the columns are missing. They belong in the first row, such as Name and Email.")

    columns = [(cell.strip(), known.get(plain_key(cell))) for cell in sheet[header]]
    found = ReadList(columns=[{"name": cell, "read_as": column and column.label} for cell, column in columns if cell])
    missing = [c.label for c in LISTS[name] if c.needed and c not in [column for _, column in columns]]
    if missing:
        found.problem = f"{'This column is' if len(missing) == 1 else 'These columns are'} missing: {', '.join(missing)}."
        return found
    for line, cells in enumerate(sheet[header + 1:], start=header + 2):
        values: Dict[str, str] = {}
        for (_, column), cell in zip(columns, cells):
            cell = cell.strip()
            # Two columns can say the same, such as the lead's name and their address: the address is the surer one
            if column and cell and cell.lower() not in _EMPTY and (column.key not in values or ("@" in cell and "@" not in values[column.key])):
                values[column.key] = cell
        # The names of the columns can be there a second time, further down
        if values and not all(column is known.get(plain_key(cell)) for (_, column), cell in zip(columns, cells) if column and cell.strip()):
            found.rows.append(Row(line, values))
    for number, (name_of_it, _) in enumerate(columns):
        if not name_of_it and any(len(cells) > number and cells[number].strip() for cells in sheet[header + 1:]):
            found.columns.append({"name": f"Column {chr(65 + number) if number < 26 else number + 1}, which has no name", "read_as": None})
    if not found.rows:
        found.problem = "There are no rows under the names of the columns."
    elif len(found.rows) > MAX_ROWS:
        return ReadList(columns=found.columns, problem=f"This list has more than {MAX_ROWS} rows. Split it in two.")
    return found


# ----------------------------------------------------------------------
# What is in a cell
# ----------------------------------------------------------------------
class Unreadable(ValueError):
    """With what to write instead."""


_MONTHS = {name: number for number, names in enumerate((
    ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"), ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
    ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"), ("dec", "december")), start=1) for name in names}
_SLASHES = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4}|\d{2})(?:[ ,T].*)?")


def day_first(cells: List[str]) -> Optional[bool]:
    """Whether 03/04/2026 is the 3rd of April, going by all the dates in the lists. None if they don't tell."""
    parts = [match for match in map(_SLASHES.fullmatch, cells) if match]
    day, month = any(int(p[1]) > 12 for p in parts), any(int(p[2]) > 12 for p in parts)
    return None if day == month else day


def to_date(text: str, is_day_first: Optional[bool]) -> Optional[date]:
    text = text.strip()
    if not text or plain_key(text) in _NO_DATE_YET:
        return None
    try:
        if match := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T].*)?", text):
            found = date(int(match[1]), int(match[2]), int(match[3]))
        elif match := re.fullmatch(r"(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})(?: .*)?", text):
            found = date(int(match[3]), int(match[2]), int(match[1]))
        elif match := _SLASHES.fullmatch(text):
            one, two, year = int(match[1]), int(match[2]), int(match[3]) + (2000 if len(match[3]) == 2 else 0)
            if is_day_first is None and one != two and one <= 12 and two <= 12:
                raise Unreadable(f"{text} can be read in two ways. Write it as {year}-{two:02}-{one:02} or as {year}-{one:02}-{two:02}.")
            first = is_day_first if is_day_first is not None else one > 12
            found = date(year, two, one) if first else date(year, one, two)
        elif match := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[ -]([A-Za-z]+)\.?,?[ -](\d{4})", text):
            found = date(int(match[3]), _MONTHS[match[2].lower()], int(match[1]))
        elif match := re.fullmatch(r"([A-Za-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})", text):
            found = date(int(match[3]), _MONTHS[match[1].lower()], int(match[2]))
        else:
            raise KeyError
    except Unreadable:
        raise
    except (KeyError, ValueError):
        raise Unreadable(f"{text[:40]} is not a date VOCHE can read. Write it like 2026-01-31.")
    if not 2000 <= found.year <= 2100:
        raise Unreadable(f"The year in {text[:40]} can't be right.")
    return found


def to_yes_or_no(text: str) -> bool:
    return plain_key(text) in ("yes", "y", "true", "1", "x", "alumni", "alumnus", "alumna", "left", "hasleft", "former", "offboarded", "inactive")


CONTRACT_TYPES = {
    **dict.fromkeys(("staff", "employee", "employed", "permanent", "fulltime", "parttime"), "staff"),
    **dict.fromkeys(("contributor", "contributors"), "contributor"),
    **dict.fromkeys(("intern", "internship", "trainee"), "intern"),
    **dict.fromkeys(("volunteer", "volunteering", "voluntary"), "volunteer"),
    **dict.fromkeys(("consultant", "consultancy", "consulting", "freelancer", "freelance"), "consultant"),
}
# True: signed by all three. False: not yet
AGREEMENT_FINISHED = {
    **dict.fromkeys(("archived", "approved", "hrapproved", "signed", "completed", "complete", "final", "finished"), True),
    **dict.fromkeys(("draft", "notstarted", "leadsignoff", "waitingforlead", "pendinglead", "changesrequested", "hrapproval", "waitingforhr", "pendinghr",
                     "inprogress", "pending", "submitted"), False),
}
TASK_STATES = {
    **dict.fromkeys(("notstarted", "todo", "open", "new", "planned"), "not_started"),
    **dict.fromkeys(("inprogress", "ongoing", "started", "ontrack", "overdue", "late", "delayed", "atrisk"), "in_progress"),
    **dict.fromkeys(("blocked", "stuck", "onhold", "paused"), "blocked"),
    **dict.fromkeys(("done", "claimeddone", "doneclaimed", "claimdone", "completed", "complete", "finished", "waitingforconfirmation"), "done"),
    **dict.fromkeys(("confirmed", "leadconfirmed", "doneconfirmed", "approved"), "confirmed"),
}


FUNDING_STAGES = {
    **dict.fromkeys(("forthcoming", "upcoming", "notopenyet", "planned"), "forthcoming"),
    **dict.fromkeys(("available", "open", "new"), "available"),
    **dict.fromkeys(("pursuingcoordinator", "screeningforcoordinator", "searchingforcoordinator", "lookingforcoordinator", "findingcoordinator"), "pursuing_coordinator"),
    **dict.fromkeys(("coordinatorfound", "foundcoordinator"), "coordinator_found"),
    **dict.fromkeys(("inconsortium", "consortium", "joinedconsortium", "consortiumfound"), "in_consortium"),
    **dict.fromkeys(("writing", "writingtheproposal", "writingproposal", "proposaldrafting", "drafting", "draftingproposal", "inpreparation"), "writing"),
    **dict.fromkeys(("submitted", "submittedtba", "submittedpending", "underreview", "underevaluation"), "submitted"),
    **dict.fromkeys(("awarded", "submittedsuccessful", "submittedawarded", "successful", "won", "granted", "funded"), "awarded"),
    **dict.fromkeys(("unsuccessful", "submittedunsuccessful", "declined", "rejected", "notselected", "notawarded", "lost"), "unsuccessful"),
    **dict.fromkeys(("nogo", "notgoing", "dropped", "cancelled", "withdrawn", "notpursuing"), "no_go"),
}


def to_dates(text: str, is_day_first: Optional[bool]) -> List[date]:
    """One day, or several with a new line, "and" or ; between them. In order."""
    days = {to_date(part, is_day_first) for part in re.split(r"[\n;&]|\band\b", text) if part.strip()}
    return sorted(day for day in days if day)


def to_names(text: str) -> List[str]:
    """Jane & Joe, Ada; Bo"""
    return [name for name in (" ".join(part.split()) for part in re.split(r"[\n;,&/+]|\band\b", text)) if name]


def to_links(text: str) -> List[str]:
    return [link.rstrip(".,;)") for link in re.findall(r"https?://\S+", text)]


def to_hours(text: str) -> Optional[Decimal]:
    """20, 20h, 37,5 hours. None if it isn't a number of hours in a week."""
    match = re.fullmatch(r"(\d{1,2}(?:[.,]\d+)?) ?(?:h|hrs?|hours?)?(?: ?(?:/|per|a) ?(?:w|week))?\.?", text.strip().lower())
    hours = round(Decimal(match[1].replace(",", ".")), 1) if match else 0
    return hours if 0 < hours <= 80 else None


def to_address(text: str) -> str:
    """Out of "Jane Doe <jane@example.org>" too."""
    match = re.search(r"<([^<>]+)>", text)
    return (match[1] if match else text).strip().lower()


def as_dict(name: str) -> Dict[str, Any]:
    """What the page needs to know about a list before there is one."""
    return {"key": name, "columns": [{"label": c.label, "needed": c.needed, "hint": c.hint or None} for c in LISTS[name]]}
