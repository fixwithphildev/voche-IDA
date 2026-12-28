"""The link to join an online event: who gets it, and that nobody else can find it anywhere."""
import pytest
from httpx import AsyncClient

from app.db.postgres import PostgresDB
from app.tests.test_event_recordings import BASE, make_event, register, team  # noqa: F401 (team is a fixture)

LINK = "https://meet.example.com/living-with-malaria"


async def online_event(created_by: str | None = None, **values) -> str:
    event_id = await make_event(days=3, **values)
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE events SET virtual_link = $2, created_by = $3 WHERE event_id = $1", event_id, LINK, created_by)
    return event_id


async def page(client: AsyncClient, event_id: str, user: dict | None = None) -> dict:
    res = await client.get(f"{BASE}/events/{event_id}", headers=user["headers"] if user else {})
    assert res.status_code == 200
    return res.json()


@pytest.mark.anyio
async def test_it_comes_with_the_registration_and_goes_with_it(client: AsyncClient, team):  # noqa: F811
    event_id = await online_event()
    member = team["member"]
    before = await page(client, event_id, member)
    assert (before["is_online"], before["virtual_link"]) == (True, None)

    assert (await client.post(f"{BASE}/events/{event_id}/register", headers=member["headers"])).status_code == 200
    assert (await page(client, event_id, member))["virtual_link"] == LINK
    assert (await page(client, event_id, team["other"]))["virtual_link"] is None

    assert (await client.delete(f"{BASE}/events/{event_id}/register", headers=member["headers"])).status_code == 200
    assert (await page(client, event_id, member))["virtual_link"] is None


@pytest.mark.anyio
async def test_the_team_and_whoever_suggested_it(client: AsyncClient, team):  # noqa: F811
    event_id = await online_event(created_by=team["member"]["id"])
    for person in ("admin", "security", "member"):
        assert (await page(client, event_id, team[person]))["virtual_link"] == LINK, person
    assert (await page(client, event_id, team["other"]))["virtual_link"] is None


@pytest.mark.anyio
async def test_a_visitor_finds_it_nowhere(client: AsyncClient, team):  # noqa: F811
    event_id = await online_event()  # nobody suggested it: that must not match a visitor
    await register(event_id, team["member"])
    assert (await page(client, event_id))["is_online"] is True
    for address in (f"{event_id}", "", f"{event_id}/calendar.ics"):
        res = await client.get(f"{BASE}/events/{address}")
        assert res.status_code == 200
        assert "meet.example.com" not in res.text.replace("\r\n ", "")


@pytest.mark.anyio
async def test_an_event_without_a_link(client: AsyncClient, team):  # noqa: F811
    event_id = await make_event(days=3)
    seen = await page(client, event_id, team["admin"])
    assert (seen["is_online"], seen["virtual_link"]) == (False, None)


@pytest.mark.anyio
async def test_my_events_only_has_the_links_of_my_registrations(client: AsyncClient, team):  # noqa: F811
    event_id = await online_event()
    await register(event_id, team["member"])
    await register(event_id, team["other"], status="cancelled")
    mine = (await client.get(f"{BASE}/users/me/events", headers=team["member"]["headers"])).json()["data"]
    assert [e["virtual_link"] for e in mine] == [LINK]
    assert (await client.get(f"{BASE}/users/me/events", headers=team["other"]["headers"])).json()["data"] == []
