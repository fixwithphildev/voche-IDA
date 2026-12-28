"""Recordings of events: who may add the link, when, which links, and who is told."""
from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from app.db.postgres import PostgresDB
from app.tests.test_resource_event_approvals import event_payload, make_user, notifications_for

BASE = "/api/v1"
VIDEO = "https://www.youtube.com/watch?v=abc123"


@pytest.fixture
async def team(client: AsyncClient, setup_test_db):
    people = {
        "admin": await make_user(client, "admin@example.com", "admin"),
        "security": await make_user(client, "security@example.com"),
        "member": await make_user(client, "member@example.com"),
        "other": await make_user(client, "other@example.com"),
    }
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE users SET platform_role = 'security' WHERE id = $1", people["security"]["id"])
    return people


async def make_event(days: int = -1, **columns) -> str:
    values = {"status": "upcoming", "approval_status": "approved", **columns}
    async with PostgresDB.get_pool().acquire() as conn:
        return str(await conn.fetchval(
            """
            INSERT INTO events (title, description, type, organizer, event_date, event_time, status, approval_status)
            VALUES ('Living with malaria', $1, 'webinar', 'IDA', $2, '15:00', $3, $4) RETURNING event_id
            """,
            ("What patients told us. " * 30).strip(), date.today() + timedelta(days=days), values["status"], values["approval_status"],
        ))


async def register(event_id: str, user: dict, status: str = "registered") -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "INSERT INTO event_registrations (event_id, user_id, status) VALUES ($1, $2, $3)", event_id, user["id"], status,
        )


async def put(client, event_id, user, link=VIDEO, agreed=True):
    return await client.put(
        f"{BASE}/events/{event_id}/recording", json={"link": link, "people_agreed": agreed},
        headers=user["headers"] if user else {},
    )


async def listed(client, event_id) -> dict:
    events = (await client.get(f"{BASE}/events/")).json()["data"]
    return next(e for e in events if e["event_id"] == event_id)


async def audit_actions(event_id: str) -> list:
    async with PostgresDB.get_pool().acquire() as conn:
        rows = await conn.fetch("SELECT action FROM audit_logs WHERE target_id::text = $1 ORDER BY created_at", event_id)
    return [r["action"] for r in rows]


@pytest.mark.asyncio
async def test_everyone_sees_the_recording_the_team_added(client, team):
    event_id = await make_event()
    assert (await listed(client, event_id))["recording_link"] is None

    res = await put(client, event_id, team["security"], f"  {VIDEO} ")
    assert res.status_code == 200, res.text
    assert res.json()["recording_link"] == VIDEO

    assert (await listed(client, event_id))["recording_link"] == VIDEO
    detail = (await client.get(f"{BASE}/events/{event_id}")).json()
    assert detail["recording_link"] == VIDEO and detail["recording_added_at"]
    assert "recording_added_by" not in detail  # who on the team did it is only in the audit log
    assert await audit_actions(event_id) == ["event.recording_added"]


@pytest.mark.asyncio
async def test_only_the_team_can_add_or_remove_one(client, team):
    event_id = await make_event()
    assert (await put(client, event_id, None)).status_code == 401
    assert (await put(client, event_id, team["member"])).status_code == 403
    await put(client, event_id, team["admin"])
    assert (await client.delete(f"{BASE}/events/{event_id}/recording", headers=team["member"]["headers"])).status_code == 403
    assert (await listed(client, event_id))["recording_link"] == VIDEO


@pytest.mark.asyncio
async def test_people_who_registered_are_told_once(client, team):
    event_id = await make_event()
    await register(event_id, team["member"])
    await register(event_id, team["other"], "cancelled")
    await register(event_id, team["admin"])

    assert (await put(client, event_id, team["admin"])).json()["people_told"] == 1
    notes = await notifications_for(team["member"], "event_update")
    assert [(n["title"], n["link"]) for n in notes] == [("The recording is ready", f"/events/{event_id}")]
    assert await notifications_for(team["other"], "event_update") == []  # cancelled
    assert await notifications_for(team["admin"], "event_update") == []  # added it themselves

    # Correcting the link, or removing it and adding it again, tells nobody a second time
    assert (await put(client, event_id, team["admin"], "https://vimeo.com/1")).json()["people_told"] == 0
    res = await client.delete(f"{BASE}/events/{event_id}/recording", headers=team["admin"]["headers"])
    assert res.status_code == 204
    assert (await listed(client, event_id))["recording_link"] is None
    assert (await put(client, event_id, team["admin"])).json()["people_told"] == 0
    assert len(await notifications_for(team["member"], "event_update")) == 1
    assert await audit_actions(event_id) == [
        "event.recording_added", "event.recording_changed", "event.recording_removed", "event.recording_added",
    ]


@pytest.mark.asyncio
async def test_not_before_the_event_and_not_for_every_event(client, team):
    admin = team["admin"]
    assert (await put(client, await make_event(days=1), admin)).status_code == 409
    assert (await put(client, await make_event(days=0), admin)).status_code == 200
    assert (await put(client, await make_event(status="cancelled"), admin)).status_code == 409
    assert (await put(client, await make_event(approval_status="pending"), admin)).status_code == 404
    assert (await put(client, "00000000-0000-0000-0000-000000000000", admin)).status_code == 404
    empty = await client.delete(f"{BASE}/events/{await make_event()}/recording", headers=admin["headers"])
    assert empty.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("link", [
    "http://youtube.com/watch", "javascript:alert(1)", "youtube.com/watch", "https://", "https://localhost/video",
    "https://youtube.com@evil.example/video", "https://youtube.com/a video", "https://[bad/video", " ", "https://a.com/" + "x" * 500,
])
async def test_links_that_are_refused(client, team, link):
    event_id = await make_event()
    assert (await put(client, event_id, team["admin"], link)).status_code == 422
    assert (await listed(client, event_id))["recording_link"] is None


@pytest.mark.asyncio
async def test_the_people_in_it_must_have_agreed(client, team):
    event_id = await make_event()
    assert (await put(client, event_id, team["admin"], agreed=False)).status_code == 422


@pytest.mark.asyncio
async def test_an_admin_adds_an_event_from_before_voche_with_its_recording(client, team):
    past = event_payload(
        event_date=(date.today() - timedelta(days=200)).isoformat(), virtual_link=None,
        recording_link=VIDEO, people_agreed=True,
    )
    res = await client.post(f"{BASE}/events/", json=past, headers=team["admin"]["headers"])
    assert res.status_code == 201, res.text
    event = res.json()
    assert (event["approval_status"], event["status"], event["recording_link"]) == ("approved", "completed", VIDEO)
    assert (await listed(client, event["event_id"]))["recording_link"] == VIDEO
    # It is over: nobody can register
    late = await client.post(f"{BASE}/events/{event['event_id']}/register", headers=team["member"]["headers"])
    assert late.status_code == 400


@pytest.mark.asyncio
async def test_a_past_event_needs_a_recording_and_an_admin(client, team):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    admin, member = team["admin"]["headers"], team["member"]["headers"]

    async def post(headers, **changes):
        return (await client.post(f"{BASE}/events/", json=event_payload(**changes), headers=headers)).status_code

    assert await post(admin, event_date=yesterday) == 422
    assert await post(admin, event_date=yesterday, recording_link=VIDEO) == 422  # nobody confirmed the people agreed
    assert await post(admin, event_date=tomorrow, recording_link=VIDEO, people_agreed=True) == 422
    assert await post(member, event_date=yesterday, recording_link=VIDEO, people_agreed=True) == 403
    assert await post(member, event_date=tomorrow) == 201


@pytest.mark.asyncio
async def test_the_list_has_the_start_of_the_description(client, team):
    event = await listed(client, await make_event())
    assert event["description"].startswith("What patients told us.") and len(event["description"]) == 300
