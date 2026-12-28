"""Correcting and cancelling events: who may, what is refused, and who is told what."""
from datetime import date, timedelta

import pytest
from httpx import AsyncClient

from app.db.postgres import PostgresDB
from app.tests.test_event_recordings import (  # noqa: F401 (team is a fixture)
    BASE, audit_actions, listed, make_event, notifications_for, register, team,
)

LINK = "https://meet.example.com/living-with-malaria"


async def set_columns(event_id: str, **columns) -> None:
    async with PostgresDB.get_pool().acquire() as conn:
        for name, value in columns.items():
            await conn.execute(f"UPDATE events SET {name} = $2 WHERE event_id = $1", event_id, value)


async def online_event(days: int = 10, **columns) -> str:
    event_id = await make_event(days=days)
    await set_columns(event_id, virtual_link=LINK, location="Online", timezone="Africa/Lagos", **columns)
    return event_id


async def change(client: AsyncClient, event_id: str, who: dict | None, **new):
    """Sends the whole event, like the website does, with something new in it."""
    now = (await client.get(f"{BASE}/events/{event_id}", headers=who["headers"] if who else {})).json()
    fields = ("title", "description", "type", "organizer", "event_date", "event_time", "timezone", "location", "virtual_link")
    return await client.put(
        f"{BASE}/events/{event_id}", json={**{f: now.get(f) for f in fields}, **new}, headers=who["headers"] if who else {},
    )


async def cancel(client: AsyncClient, event_id: str, who: dict | None, reason: str | None = None):
    return await client.post(f"{BASE}/events/{event_id}/cancel", json={"reason": reason}, headers=who["headers"] if who else {})


async def messages(who: dict) -> list:
    return [n["message"] for n in await notifications_for(who, "event_update")]


@pytest.mark.asyncio
async def test_only_the_team_can_change_or_cancel(client, team):  # noqa: F811
    event_id = await online_event(created_by=team["member"]["id"])  # not even whoever suggested it
    for who, status in ((None, 401), (team["member"], 403), (team["other"], 403)):
        assert (await change(client, event_id, who, title="Another title")).status_code == status
        assert (await cancel(client, event_id, who)).status_code == status
    assert (await listed(client, event_id))["title"] == "Living with malaria"
    assert await audit_actions(event_id) == []

    assert (await change(client, event_id, team["security"], title="Another title")).status_code == 200
    assert (await cancel(client, event_id, team["security"])).status_code == 200
    assert await audit_actions(event_id) == ["event.changed", "event.cancelled"]


@pytest.mark.asyncio
async def test_people_are_told_about_a_new_moment(client, team):  # noqa: F811
    event_id = await online_event(created_by=team["other"]["id"])
    await register(event_id, team["member"])
    await register(event_id, team["admin"])
    res = await change(client, event_id, team["admin"], event_date="2031-01-14", event_time="09:30")
    assert res.json() == {"changed": ["event_date", "event_time"], "people_told": 2}

    said = ['"Living with malaria": It now starts on Tuesday 14 January 2031 at 09:30 (Lagos time).']
    assert await messages(team["member"]) == said
    assert await messages(team["other"]) == said  # suggested it
    assert await messages(team["admin"]) == []  # changed it themselves
    assert (await listed(client, event_id))["starts_at"] == "2031-01-14T08:30:00Z"


@pytest.mark.asyncio
async def test_the_moment_counts_not_how_it_is_written(client, team):  # noqa: F811
    event_id = await online_event()  # 15:00 in Lagos is 14:00 UTC
    await register(event_id, team["member"])
    assert (await change(client, event_id, team["admin"], event_time="14:00", timezone="UTC")).json()["people_told"] == 0
    assert (await change(client, event_id, team["admin"], timezone="Asia/Tokyo")).json()["people_told"] == 1
    assert "at 14:00 (Tokyo time)." in (await messages(team["member"]))[0]


@pytest.mark.asyncio
async def test_people_are_told_about_a_new_link_or_place_but_not_the_link_itself(client, team):  # noqa: F811
    event_id = await online_event()
    await register(event_id, team["member"])
    await register(event_id, team["other"], "cancelled")
    await change(client, event_id, team["admin"], virtual_link="https://zoom.example.com/new")
    assert await messages(team["member"]) == ['"Living with malaria": There is a new link to join.']
    page = (await client.get(f"{BASE}/events/{event_id}", headers=team["member"]["headers"])).json()
    assert page["virtual_link"] == "https://zoom.example.com/new"

    await change(client, event_id, team["admin"], virtual_link=None, location="Geneva, Hall 2")
    assert '"Living with malaria": The place is now: Geneva, Hall 2. You can\'t join it online any more.' in await messages(team["member"])
    assert await messages(team["other"]) == []  # cancelled their registration


@pytest.mark.asyncio
async def test_a_corrected_text_tells_nobody(client, team):  # noqa: F811
    event_id = await online_event()
    await register(event_id, team["member"])
    res = await change(client, event_id, team["admin"], title="Living with malaria today", type="training", organizer="PHCC")
    assert res.json() == {"changed": ["title", "type", "organizer"], "people_told": 0}
    seen = await listed(client, event_id)
    assert (seen["title"], seen["type"], seen["organizer"]) == ("Living with malaria today", "training", "PHCC")
    # Saving without a change is not a change
    assert (await change(client, event_id, team["admin"])).json() == {"changed": [], "people_told": 0}
    assert await audit_actions(event_id) == ["event.changed"]
    assert await messages(team["member"]) == []


@pytest.mark.asyncio
async def test_the_deadline_to_register_moves_along(client, team):  # noqa: F811
    event_id = await online_event(days=1)
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET registration_deadline = NOW() - INTERVAL '1 hour' WHERE event_id = $1", event_id)
    sign_up = f"{BASE}/events/{event_id}/register"
    assert (await client.post(sign_up, headers=team["member"]["headers"])).status_code == 400
    await change(client, event_id, team["admin"], event_date=(date.today() + timedelta(days=30)).isoformat())
    assert (await client.post(sign_up, headers=team["member"]["headers"])).status_code == 200


@pytest.mark.asyncio
@pytest.mark.parametrize("new", [
    {"event_date": (date.today() - timedelta(days=2)).isoformat()},
    {"virtual_link": None, "location": None},
    {"virtual_link": "javascript:alert(1)"},
    {"title": "Hi"},
    {"timezone": ""},
])
async def test_what_an_event_to_come_refuses(client, team, new):  # noqa: F811
    event_id = await online_event()
    assert (await change(client, event_id, team["admin"], **new)).status_code in (400, 422)
    assert (await listed(client, event_id))["title"] == "Living with malaria"
    assert await audit_actions(event_id) == []


@pytest.mark.asyncio
async def test_a_past_event_can_be_corrected_but_not_moved_or_cancelled(client, team):  # noqa: F811
    event_id = await make_event(days=-20)
    await register(event_id, team["member"])
    earlier = (date.today() - timedelta(days=21)).isoformat()
    res = await change(client, event_id, team["admin"], title="Living with malaria, part 1", event_date=earlier)
    assert res.json() == {"changed": ["title", "event_date"], "people_told": 0}
    assert (await change(client, event_id, team["admin"], event_date="2031-01-14")).status_code == 409
    assert (await cancel(client, event_id, team["admin"])).status_code == 409


@pytest.mark.asyncio
async def test_a_cancelled_event_stays_and_says_why(client, team):  # noqa: F811
    event_id = await online_event(created_by=team["other"]["id"])
    await register(event_id, team["member"])
    assert (await cancel(client, event_id, team["admin"], "  The speaker is ill.  ")).json()["people_told"] == 2

    day = date.today() + timedelta(days=10)
    said = f'"Living with malaria" on {day:%A} {day.day} {day:%B %Y} is cancelled. The speaker is ill.'
    assert await messages(team["member"]) == await messages(team["other"]) == [said]
    page = (await client.get(f"{BASE}/events/{event_id}")).json()
    assert (page["status"], page["cancel_reason"]) == ("cancelled", "The speaker is ill.")
    assert (await listed(client, event_id))["status"] == "cancelled"

    assert (await client.post(f"{BASE}/events/{event_id}/register", headers=team["other"]["headers"])).status_code == 400
    assert (await cancel(client, event_id, team["admin"])).status_code == 409
    assert (await change(client, event_id, team["admin"], title="Another title")).status_code == 409
    # Once its day has passed, it leaves the list
    await set_columns(event_id, event_date=date.today() - timedelta(days=2))
    assert event_id not in [e["event_id"] for e in (await client.get(f"{BASE}/events/")).json()["data"]]


@pytest.mark.asyncio
async def test_a_suggestion_is_not_an_event_yet(client, team):  # noqa: F811
    event_id = await online_event(approval_status="pending")
    assert (await change(client, event_id, team["admin"], title="Another title")).status_code == 404
    assert (await cancel(client, event_id, team["admin"])).status_code == 404


@pytest.mark.asyncio
async def test_a_reason_can_be_left_out_but_not_be_a_book(client, team):  # noqa: F811
    event_id = await online_event()
    await register(event_id, team["member"])
    assert (await cancel(client, event_id, team["admin"], "x" * 501)).status_code == 422
    assert (await cancel(client, event_id, team["admin"], "   ")).status_code == 200
    assert (await messages(team["member"]))[0].endswith("is cancelled.")
    assert (await client.get(f"{BASE}/events/{event_id}")).json()["cancel_reason"] is None
