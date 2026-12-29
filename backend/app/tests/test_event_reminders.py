"""Reminders for people who registered for an event: the right moment, once, and only for them."""
from datetime import datetime, timedelta, timezone

import pytest

from app.db.postgres import PostgresDB
from app.services.event_reminder_service import send_event_reminders
from app.tests.test_community_spaces import ida, make_space, people  # noqa: F401  (ida and people are fixtures)
from app.tests.test_event_calendar import WINTER, make_event
from app.tests.test_moderation import BASE, fetch, notifications_for

pytestmark = pytest.mark.anyio

START = datetime(WINTER.year, WINTER.month, WINTER.day, 14, 30, tzinfo=timezone.utc)  # as make_event does, in UTC


async def run(sql, *values):
    async with PostgresDB.get_pool().acquire() as conn:
        return await conn.execute(sql, *values)


async def register(event_id, *users, before=timedelta(days=9), status="registered"):
    for user in users:
        await run("INSERT INTO event_registrations (event_id, user_id, status, registered_at, updated_at) VALUES ($1, $2, $3, $4, $4)",
                  event_id, user["id"], status, START - before)


async def round_at(moment) -> int:
    async with PostgresDB.get_pool().acquire() as conn:
        return await send_event_reminders(conn, now=moment)


async def reminders(user) -> list:
    return [(n["title"], n["message"], n["link"]) for n in await notifications_for(user, "event_reminder")]


async def test_one_the_day_before_and_one_shortly_before(client, people):  # noqa: F811
    event_id = await make_event(WINTER, title="Living with malaria")
    await run("UPDATE events SET virtual_link = 'https://meet.example.com/secret-room' WHERE event_id = $1", event_id)
    await register(event_id, people["member"], people["guest"])
    await register(event_id, people["owner"], status="cancelled")
    assert await round_at(START - timedelta(hours=25)) == 0
    assert await round_at(START - timedelta(hours=23, minutes=30)) == 2
    assert await round_at(START - timedelta(hours=22)) == 0  # not again
    day = f"{WINTER:%A} {WINTER.day} {WINTER:%B %Y}"
    first = ("Reminder: Living with malaria", f"It starts on {day} at 14:30 (UTC). Place: Online. You find the link to join on its page.",
             f"/events/{event_id}")
    assert await reminders(people["member"]) == [first]

    assert await round_at(START - timedelta(minutes=76)) == 0
    assert await round_at(START - timedelta(minutes=40)) == 2
    assert await round_at(START - timedelta(minutes=5)) == 0
    assert await round_at(START + timedelta(minutes=5)) == 0
    second = ("Starting soon: Living with malaria", "It starts at 14:30 (UTC). Place: Online. You find the link to join on its page.",
              f"/events/{event_id}")
    assert await reminders(people["member"]) == [first, second] == await reminders(people["guest"])
    for name in ("owner", "outsider"):
        assert await reminders(people[name]) == []


async def test_the_moment_follows_the_time_zone(client, people):  # noqa: F811
    event_id = await make_event(WINTER, "America/New_York")  # 19:30 UTC
    await register(event_id, people["member"])
    assert await round_at(START - timedelta(hours=20)) == 0
    assert await round_at(START - timedelta(hours=18)) == 1
    assert "at 14:30 (New York time)" in (await reminders(people["member"]))[0][1]


async def test_every_hour_is_often_enough(client, people):  # noqa: F811
    """Wherever the hourly rounds fall, both reminders come."""
    for minute in (0, 1, 29, 30, 31, 59):
        event_id = await make_event(WINTER)
        await register(event_id, people["member"])
        told = [await round_at(START - timedelta(hours=hour, minutes=minute)) for hour in range(26, -1, -1)]
        assert sum(told) == 2, minute
        await run("DELETE FROM events")


async def test_who_registers_late_only_gets_the_second(client, people):  # noqa: F811
    event_id = await make_event(WINTER)
    await register(event_id, people["member"], before=timedelta(hours=5))
    assert await round_at(START - timedelta(hours=4)) == 0
    assert await round_at(START - timedelta(hours=1)) == 1


async def test_a_moved_event_has_a_new_reminder(client, people):  # noqa: F811
    event_id = await make_event(WINTER)
    await register(event_id, people["member"])
    assert await round_at(START - timedelta(hours=20)) == 1
    await run("UPDATE events SET event_date = event_date + 7 WHERE event_id = $1", event_id)
    assert await round_at(START - timedelta(hours=19)) == 0
    assert await round_at(START + timedelta(days=6, hours=2)) == 1


@pytest.mark.parametrize("changes", [{"status": "cancelled"}, {"approval_status": "pending"}, {"status": "completed"}])
async def test_not_for_an_event_that_does_not_take_place(client, people, changes):  # noqa: F811
    event_id = await make_event(WINTER, **changes)
    await register(event_id, people["member"])
    assert await round_at(START - timedelta(hours=20)) == 0


async def test_an_unknown_time_zone_only_tells_the_day(client, people):  # noqa: F811
    event_id = await make_event(WINTER, "Our time")
    await register(event_id, people["member"])
    assert await round_at(START - timedelta(hours=20)) == 1  # the evening before
    assert "at 14:30 (Our time)" in (await reminders(people["member"]))[0][1]
    assert await round_at(START - timedelta(minutes=30)) == 0


async def test_not_for_who_left_the_community_or_switched_it_off(client, people, ida):  # noqa: F811
    event_id = await make_event(WINTER)
    await run("UPDATE events SET community_id = $2 WHERE event_id = $1", event_id, ida)
    await register(event_id, people["member"], people["guest"], people["admin"], people["outsider"])
    res = await client.patch(f"{BASE}/users/me/preferences/notifications", headers=people["admin"]["headers"],
                           json={"notificationTypes": {"event_reminder": False}})
    assert res.status_code == 200, res.text
    await run("DELETE FROM community_members WHERE user_id = $1", people["guest"]["id"])
    assert await round_at(START - timedelta(hours=20)) == 1
    assert len(await reminders(people["member"])) == 1


async def test_a_very_long_title_fits(client, people):  # noqa: F811
    event_id = await make_event(WINTER, title="Malaria " * 60)
    await register(event_id, people["member"])
    assert await round_at(START - timedelta(hours=20)) == 1


async def test_the_job_runs(client, people):  # noqa: F811
    from app.core.cron_manager import cron_manager, event_reminders

    assert [job.interval for job in cron_manager.jobs if job.name == "event_reminders"] == [3600]
    in_three_hours = datetime.now(timezone.utc) + timedelta(hours=3)
    event_id = await make_event()
    await run("UPDATE events SET event_date = $2, event_time = $3 WHERE event_id = $1", event_id, in_three_hours.date(),
              in_three_hours.time().replace(microsecond=0))
    await register(event_id, people["member"])
    await run("UPDATE event_registrations SET updated_at = NOW() - INTERVAL '3 days'")
    await event_reminders()
    await event_reminders()
    assert len(await reminders(people["member"])) == 1
    assert (await fetch("SELECT day_reminder_for IS NOT NULL AS done FROM event_registrations"))[0]["done"]
