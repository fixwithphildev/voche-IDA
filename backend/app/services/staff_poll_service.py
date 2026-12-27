"""
Short polls for the staff (migration 035).

HR and management ask everyone, a body or a department a few questions, and only they see the results. Asked are
those who work there, once each. The questions can't be changed once the poll is out.

  with names   the results show who answered what, from the first answer on
  anonymous    VOCHE keeps that someone has answered, and what was answered, but not which answer is whose. The
               results show once the poll is closed and at least 5 people have answered. A closed poll never opens
               again: otherwise one more answer could be told apart from those before
"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.services import staff_service as area
from app.services.staff_audience_service import AUTHOR, JOINS, audiences, can_post, own_place
from app.services.staff_directory_service import own_address
from app.services.staff_service import Staff

FEWEST = 5  # answers before anyone sees the results of an anonymous poll
STARS = (1, 5)

# Those who are asked. n is the poll, or anything else with org_id and department_id
_ASKED = """
    staff_access s LEFT JOIN staff_profiles p ON p.staff_id = s.id
    WHERE s.is_active AND (n.org_id IS NULL OR (s.org_id = n.org_id AND (n.department_id IS NULL OR p.department_id = n.department_id)))
"""
# $1 is my address, $2 is today. mine: the place on the staff list where I am asked
_POLLS = f"""
    SELECT * FROM (
        SELECT n.*, COALESCE(body.short_name, body.org_name) AS body_name, team.name AS department_name, author.full_name AS author_name,
               n.closed_at IS NOT NULL OR n.closes_on < $2 AS closed,
               (SELECT s.id FROM {_ASKED} AND s.email = $1 ORDER BY s.org_id NULLS FIRST, s.id LIMIT 1) AS mine,
               EXISTS (SELECT 1 FROM staff_poll_people done JOIN staff_access me ON me.id = done.staff_id
                       WHERE done.poll_id = n.id AND me.email = $1) AS answered,
               (SELECT COUNT(DISTINCT s.email) FROM {_ASKED}) AS people_asked,
               (SELECT COUNT(*) FROM staff_poll_people done WHERE done.poll_id = n.id) AS people_answered
        FROM staff_polls n {JOINS} {AUTHOR}
    ) poll
"""


def _refuse(status_code: int, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail=message)


def _today():
    return datetime.now(timezone.utc).date()


def _poll(row, staff: Staff) -> Dict[str, Any]:
    poll = {**dict(row), "questions": json.loads(row["questions"]), "my_turn": row["mine"] is not None and not row["answered"] and not row["closed"]}
    # Someone who answered can have left since
    poll["people_asked"] = max(row["people_asked"], row["people_answered"])
    if not staff.sees_records:
        poll["people_asked"] = poll["people_answered"] = None
    return poll


async def _polls(conn, staff: Staff, extra: str = "", *args) -> List[Dict[str, Any]]:
    """HR and management: all of them. Others: the open ones where they are asked."""
    rows = await conn.fetch(f"{_POLLS} WHERE ($3 OR (mine IS NOT NULL AND NOT closed)) {extra} ORDER BY closed, closes_on, created_at DESC, id",
                            own_address(staff), _today(), staff.sees_records, *args)
    return sorted((_poll(row, staff) for row in rows), key=lambda poll: not poll["my_turn"])


async def polls(conn, staff: Staff) -> Dict[str, Any]:
    return {"polls": await _polls(conn, staff), "can_make": staff.sees_records,
            "audiences": await audiences(conn, staff) if staff.sees_records else []}


async def for_me(conn, staff: Staff) -> List[Dict[str, Any]]:
    """The ones I still have to answer."""
    return [poll for poll in await _polls(conn, staff) if poll["my_turn"]]


async def _one(conn, staff: Staff, poll_id: str) -> Dict[str, Any]:
    found = await _polls(conn, staff, "AND id = $4", poll_id)
    if not found:
        raise _refuse(404, "This poll is closed, or it isn't for you.")
    return found[0]


def _results_only_for_hr(staff: Staff) -> None:
    if not staff.sees_records:
        raise _refuse(403, "Only HR and management can do this.")


async def _log(conn, staff: Staff, action: str, poll: Dict[str, Any]) -> None:
    about = {"body": poll["body_name"] or "Everyone", **({"department": poll["department_name"]} if poll["department_name"] else {}),
             "anonymous": poll["anonymous"]}
    await area.log(conn, staff, action, about, target_type="staff_poll", target_id=str(poll["id"]))


# ----------------------------------------------------------------------
# HR and management
# ----------------------------------------------------------------------
async def add(conn, staff: Staff, *, org_id: Any, department_id: Any, questions: List[Dict[str, Any]], **values) -> Dict[str, Any]:
    _results_only_for_hr(staff)
    if not await can_post(conn, staff, org_id, department_id):
        raise _refuse(404, "This body or department was not found. It may have just been removed.")
    if values["closes_on"] < _today():
        raise _refuse(400, "Choose a last day that is still to come.")
    asked = await conn.fetchval(f"SELECT COUNT(DISTINCT s.email) FROM (SELECT $1::uuid AS org_id, $2::uuid AS department_id) n, {_ASKED}", org_id, department_id)
    if not asked:
        raise _refuse(400, "Nobody works there yet, so there is nobody to ask.")
    if values["anonymous"] and asked < FEWEST:
        raise _refuse(400, f"Only {asked} {'person works' if asked == 1 else 'people work'} there. An anonymous poll needs at least {FEWEST}, "
                           "or it would be easy to guess who wrote what.")
    columns = {"org_id": org_id, "department_id": department_id, "author_id": await own_place(conn, staff, org_id),
               "questions": json.dumps(questions), **values}
    poll_id = await conn.fetchval(
        f"INSERT INTO staff_polls ({', '.join(columns)}) VALUES ({', '.join(f'${i}' for i in range(1, len(columns) + 1))}) RETURNING id",
        *columns.values())
    added = await _one(conn, staff, str(poll_id))
    await _log(conn, staff, "staff.poll_started", added)
    return added


async def close(conn, staff: Staff, poll_id: str) -> Dict[str, Any]:
    _results_only_for_hr(staff)
    poll = await _one(conn, staff, poll_id)
    if poll["closed"]:
        return poll
    await conn.execute("UPDATE staff_polls SET closed_at = NOW() WHERE id = $1 AND closed_at IS NULL", poll_id)
    await _log(conn, staff, "staff.poll_closed", poll)
    return await _one(conn, staff, poll_id)


async def remove(conn, staff: Staff, poll_id: str) -> None:
    _results_only_for_hr(staff)
    poll = await _one(conn, staff, poll_id)
    await conn.execute("DELETE FROM staff_polls WHERE id = $1", poll_id)
    await _log(conn, staff, "staff.poll_removed", poll)


def _hidden(poll: Dict[str, Any]) -> Optional[str]:
    if not poll["anonymous"]:
        return None
    return "open" if not poll["closed"] else "few" if poll["people_answered"] < FEWEST else None


def _summed_up(question: Dict[str, Any], answers: List[Any], names: List[Optional[str]]) -> Dict[str, Any]:
    """answers: what each person said to this question. None: they left it out, which only a text can be."""
    given = [(name, answer) for name, answer in zip(names, answers) if answer is not None]
    result = {**question, "answered": len(given), "counts": [], "average": None, "texts": []}
    if question["kind"] == "text":
        # In the order of the alphabet, so that the texts of one person can't be found by their place
        result["texts"] = sorted(({"text": answer, "full_name": name} for name, answer in given), key=lambda t: t["text"].casefold())
        return result
    first, last = STARS if question["kind"] == "rating" else (0, len(question["choices"]) - 1)
    result["counts"] = [{"count": sum(answer == value for _, answer in given),
                         "names": sorted((name for name, answer in given if name and answer == value), key=str.casefold)}
                        for value in range(first, last + 1)]
    if question["kind"] == "rating" and given:
        result["average"] = round(sum(answer for _, answer in given) / len(given), 1)
    return result


async def results(conn, staff: Staff, poll_id: str) -> Dict[str, Any]:
    _results_only_for_hr(staff)
    poll = await _one(conn, staff, poll_id)
    hidden = _hidden(poll)
    if hidden:
        return {"poll": poll, "hidden": hidden, "questions": []}
    rows = await conn.fetch(
        "SELECT a.answers, s.full_name FROM staff_poll_answers a LEFT JOIN staff_access s ON s.id = a.staff_id WHERE a.poll_id = $1 ORDER BY a.id", poll_id)
    answers, names = [json.loads(row["answers"]) for row in rows], [row["full_name"] for row in rows]
    return {"poll": poll, "hidden": None,
            "questions": [_summed_up(question, [given[i] for given in answers], names) for i, question in enumerate(poll["questions"])]}


# ----------------------------------------------------------------------
# Answering
# ----------------------------------------------------------------------
def _checked(questions: List[Dict[str, Any]], answers: List[Any]) -> List[Any]:
    if len(answers) != len(questions):
        raise _refuse(400, "This poll has other questions. Reload the page and answer it again.")
    checked = []
    for number, (question, answer) in enumerate(zip(questions, answers), start=1):
        if question["kind"] == "text":
            if answer is not None and not isinstance(answer, str):
                raise _refuse(400, f"Question {number} asks for a text.")
            checked.append(answer or None)
            continue
        first, last = STARS if question["kind"] == "rating" else (0, len(question["choices"]) - 1)
        if not isinstance(answer, int) or not first <= answer <= last:
            raise _refuse(400, f"Choose an answer to question {number}.")
        checked.append(answer)
    return checked


async def answer(conn, staff: Staff, poll_id: str, answers: List[Any]) -> None:
    """Once, and it can't be changed: in an anonymous poll nobody could find it again. It is not in the audit log either."""
    async with conn.transaction():
        await conn.fetchval("SELECT 1 FROM staff_polls WHERE id = $1 FOR UPDATE", poll_id)  # so it isn't closed at the same moment
        poll = await _one(conn, staff, poll_id)
        if poll["mine"] is None:
            raise _refuse(403, "This poll isn't for you.")
        if poll["answered"]:
            raise _refuse(409, "You have already answered this poll.")
        if poll["closed"]:
            raise _refuse(409, "This poll is closed.")
        checked = _checked(poll["questions"], answers)
        await conn.execute("INSERT INTO staff_poll_people (poll_id, staff_id) VALUES ($1, $2)", poll_id, poll["mine"])
        await conn.execute("INSERT INTO staff_poll_answers (poll_id, staff_id, answers) VALUES ($1, $2, $3)",
                           poll_id, None if poll["anonymous"] else poll["mine"], json.dumps(checked))
