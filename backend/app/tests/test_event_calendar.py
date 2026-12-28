"""An event for someone's own calendar: the right hour in every time zone, and a file every calendar can read."""
import re
from datetime import date, time, timedelta

import pytest
from httpx import AsyncClient

from app.db.postgres import PostgresDB
from app.services.event_calendar_service import _folded, _text, file_name

BASE = "/api/v1"
SUMMER = date(date.today().year + 1, 7, 1)
WINTER = date(date.today().year + 1, 1, 15)


async def make_event(day=SUMMER, zone="UTC", **values) -> str:
    values = {"title": "Living with malaria", "description": "What patients told us.", "location": "Online",
              "status": "upcoming", "approval_status": "approved", **values}
    async with PostgresDB.get_pool().acquire() as conn:
        return str(await conn.fetchval(
            """
            INSERT INTO events (title, description, type, organizer, event_date, event_time, timezone, location, status, approval_status)
            VALUES ($1, $2, 'webinar', 'IDA', $3, $4, $5, $6, $7, $8) RETURNING event_id
            """,
            values["title"], values["description"], day, time(14, 30), zone, values["location"], values["status"],
            values["approval_status"],
        ))


async def get_file(client: AsyncClient, event_id: str):
    return await client.get(f"{BASE}/events/{event_id}/calendar.ics")


def fields(text: str) -> dict:
    """The lines of the file, joined again where they were folded."""
    lines = text.replace("\r\n ", "").split("\r\n")
    return dict(line.split(":", 1) for line in lines if line)


@pytest.mark.anyio
@pytest.mark.parametrize("day, zone, hour", [
    (SUMMER, "UTC", "143000"),
    (SUMMER, "Africa/Lagos", "133000"),
    (SUMMER, "Europe/Zurich", "123000"),  # summer time
    (WINTER, "Europe/Zurich", "133000"),
    (WINTER, "America/New_York", "193000"),
    (WINTER, "Asia/Kolkata", "090000"),
])
async def test_it_starts_at_the_right_moment(client: AsyncClient, setup_test_db, day, zone, hour):
    event_id = await make_event(day, zone)
    file = fields((await get_file(client, event_id)).text)
    assert file["DTSTART"] == f"{day:%Y%m%d}T{hour}Z"
    page = (await client.get(f"{BASE}/events/{event_id}")).json()
    listed = (await client.get(f"{BASE}/events/")).json()["data"][0]
    assert re.sub(r"[-:]", "", page["starts_at"]) == re.sub(r"[-:]", "", listed["starts_at"]) == file["DTSTART"]
    assert listed["timezone"] == zone


@pytest.mark.anyio
async def test_an_event_late_in_the_evening_can_be_on_the_next_day_elsewhere(client: AsyncClient, setup_test_db):
    event_id = await make_event(WINTER, "Pacific/Honolulu")
    file = fields((await get_file(client, event_id)).text)
    assert file["DTSTART"] == f"{WINTER + timedelta(days=1):%Y%m%d}T003000Z"
    assert file["DTEND"] == f"{WINTER + timedelta(days=1):%Y%m%d}T013000Z"


@pytest.mark.anyio
async def test_the_file(client: AsyncClient, setup_test_db):
    event_id = await make_event(title="Malaria, TB; and HIV\\AIDS", description="First line\r\nSecond, with é " + "ü" * 200)
    res = await get_file(client, event_id)
    assert res.status_code == 200
    assert res.headers["content-type"] == "text/calendar; charset=utf-8"
    assert res.headers["content-disposition"].startswith("inline")
    assert "Malaria TB and HIVAIDS.ics" in res.headers["content-disposition"]

    assert all(len(line.encode()) <= 75 for line in res.text.split("\r\n"))
    assert "\n" not in res.text.replace("\r\n", "")
    file = fields(res.text)
    assert file["SUMMARY"] == "Malaria\\, TB\\; and HIV\\\\AIDS"
    assert file["DESCRIPTION"].startswith("First line\\nSecond\\, with é üü")
    assert file["DESCRIPTION"].endswith(f"/events/{event_id}")
    assert file["LOCATION"] == "Online"
    assert file["UID"] == f"{event_id}@voche.org"


@pytest.mark.anyio
async def test_the_link_to_join_is_not_in_the_file(client: AsyncClient, setup_test_db):
    event_id = await make_event()
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET virtual_link = 'https://meet.example.com/secret'")
    assert "meet.example.com" not in (await get_file(client, event_id)).text.replace("\r\n ", "")


@pytest.mark.anyio
@pytest.mark.parametrize("values", [
    {"approval_status": "pending"}, {"approval_status": "rejected"}, {"status": "cancelled"}, {"zone": "GMT+2"}, {"zone": "nowhere"},
])
async def test_no_file(client: AsyncClient, setup_test_db, values):
    assert (await get_file(client, await make_event(**values))).status_code == 404


@pytest.mark.anyio
async def test_an_unknown_time_zone_does_not_break_the_pages(client: AsyncClient, setup_test_db):
    unknown, known = await make_event(zone="nowhere"), await make_event(zone="UTC")
    res = await client.get(f"{BASE}/events/{unknown}")
    assert res.status_code == 200
    assert res.json()["starts_at"] is None
    listed = {e["event_id"]: e["starts_at"] for e in (await client.get(f"{BASE}/events/")).json()["data"]}
    assert listed[unknown] is None and listed[known]


@pytest.mark.anyio
async def test_an_event_that_does_not_exist(client: AsyncClient, setup_test_db):
    assert (await get_file(client, "00000000-0000-0000-0000-000000000000")).status_code == 404


def test_text_can_not_add_lines_of_its_own():
    assert _text("Hello\r\nBEGIN:VEVENT\rX\tY\x00") == "Hello\\nBEGIN:VEVENT\\nX Y "
    assert _folded("short") == "short"
    assert file_name({"title": "../\"\r\n?"}) == "event.ics"
