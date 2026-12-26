"""The calendar of the staff (migration 027): who adds and sees what, what repeats, time zones, and who is away."""
from datetime import datetime, timezone

import pytest

from app.tests.test_staff_area import bodies, on_the_list, staff_login, team  # noqa: F401 (fixtures)
from app.tests.test_staff_dashboard import boss  # noqa: F401 (fixture)
from app.tests.test_staff_directory import call, change, policy  # noqa: F401 (fixtures)
from app.tests.test_staff_leaving import logged
from app.tests.test_staff_news import others  # noqa: F401 (fixture)
from app.tests.test_verifications import person, sql

JANUARY = ("2027-01-01", "2027-01-31")
MEETING = {"kind": "meeting", "start_time": "10:00", "end_time": "11:00", "time_zone": "Europe/Berlin"}


async def calendar(client, who, days=JANUARY, expect=200):
    return await call(client, who, "GET", f"/calendar?first={days[0]}&last={days[1]}", expect=expect)


async def shown(client, who, days=JANUARY):
    """What each day says, in the order they come."""
    return [(e["day"][5:], e["title"] or e["person_name"]) for e in (await calendar(client, who, days))["entries"]]


async def names(client, who):
    return [e["title"] or e["person_name"] for e in (await calendar(client, who))["entries"]]


async def add(client, who, title="Closed", expect=201, **more):
    return await call(client, who, "POST", "/calendar", {"kind": "event", "title": title, "starts_on": "2027-01-12", **more}, expect)


async def away(client, who, first="2027-01-12", last="2027-01-15", expect=201, **more):
    return await call(client, who, "POST", "/calendar", {"kind": "away", "starts_on": first, "ends_on": last, **more}, expect)


def values(entry, **changes):
    """What the form sends back."""
    fields = ("title", "text", "link", "starts_on", "start_time", "end_time", "time_zone", "repeats", "repeats_until")
    return {**{name: entry[name] for name in fields}, "ends_on": entry["last_day"], **changes}


async def edit(client, who, entry, expect=200, **changes):
    return await call(client, who, "PUT", f"/calendar/{entry['id']}", values(entry, **changes), expect)


async def remove(client, who, entry, day=None, expect=204):
    await call(client, who, "DELETE", f"/calendar/{entry['id']}{f'?day={day}' if day else ''}", expect=expect)


# ── Who adds something, and who sees it ──────────────────────────────────────

async def test_who_can_add_for_whom(client, team, bodies, policy, boss, others):  # noqa: F811
    """The same people as for the news."""
    here = {"org_id": bodies["ghfc"]}
    for who in (team["hr"], team["it"], boss, team["head"], team["writer"], others["teamlead"], others["project"], team["reader"]):
        posts_for = (await call(client, who, "GET", "/news"))["audiences"]
        seen = await calendar(client, who)
        assert seen["audiences"] == posts_for and seen["can_be_away"]
    await add(client, team["hr"])
    await add(client, others["project"], **here)
    await add(client, others["teamlead"], department_id=others["finance"], **here)
    await add(client, others["teamlead"], department_id=policy["id"], expect=403, **here)
    await add(client, others["teamlead"], expect=403)  # not for everyone
    await add(client, team["reader"], expect=403, **here)
    await add(client, team["hr"], expect=403, org_id=bodies["clinic"])  # not one of the main bodies
    assert (await client.get("/api/v1/staff/calendar?first=2027-01-01&last=2027-01-31")).status_code == 401
    await call(client, team["guest"], "GET", "/calendar?first=2027-01-01&last=2027-01-31", expect=401)


async def test_who_sees_it(client, team, bodies, policy, boss, others):  # noqa: F811
    ghfc = bodies["ghfc"]
    await add(client, team["hr"], "All")
    await add(client, boss, "GHFC", org_id=ghfc)
    await add(client, team["it"], "PHCC", org_id=bodies["phcc"])
    await add(client, team["head"], "Policy", org_id=ghfc, department_id=policy["id"])
    for who in (team["hr"], team["it"], boss):
        assert await names(client, who) == ["All", "GHFC", "PHCC", "Policy"]
    assert await names(client, team["writer"]) == ["All", "GHFC", "Policy"]
    assert await names(client, team["reader"]) == ["All", "GHFC"]
    assert await names(client, others["stranger"]) == ["All", "PHCC"]
    await change(client, team["hr"], team["rows"]["reader"], department_id=policy["id"])
    assert await names(client, team["reader"]) == ["All", "GHFC", "Policy"]


async def test_who_changes_and_removes_it(client, team, bodies, boss):  # noqa: F811
    entry = await add(client, team["head"], "Retreat", org_id=bodies["ghfc"], ends_on="2027-01-14", link="https://example.com/plan")
    assert (entry["day"], entry["last_day"], entry["can_edit"], entry["starts_at"]) == ("2027-01-12", "2027-01-14", True, None)
    for who in (team["writer"], team["reader"], boss):
        seen = (await calendar(client, who))["entries"][0]
        assert not seen["can_edit"]
        await edit(client, who, seen, 403)
        await remove(client, who, seen, expect=403)
    assert (await edit(client, team["head"], entry, title="Team retreat", ends_on="2027-01-13"))["last_day"] == "2027-01-13"
    assert (await edit(client, team["hr"], entry, title="Retreat", text="", ends_on=None))["last_day"] == "2027-01-12"
    await remove(client, team["it"], entry)
    assert await names(client, team["head"]) == []
    await remove(client, team["head"], entry, expect=404)

    # From an admin with their own VOCHE account
    chief = await person(client, "chief", "other", "admin")
    entry = await add(client, chief, "From IT")
    assert entry["author_name"] is None and entry["can_edit"]
    await edit(client, team["head"], entry, 403, title="Mine")
    # What is not for me is not there
    entry = await add(client, team["hr"], org_id=bodies["phcc"])
    await edit(client, team["head"], entry, 404, title="Mine")


async def test_the_audit_log_says_for_whom_not_what(client, team, bodies, policy):  # noqa: F811
    entry = await add(client, team["head"], "Secret plan", org_id=bodies["ghfc"], department_id=policy["id"])
    trip = await away(client, team["reader"])
    await edit(client, team["head"], entry, title="Other plan")
    await remove(client, team["head"], entry)
    added = await logged("staff.calendar_added")
    assert [(target, about["kind"], about["body"]) for target, about in added] == [(entry["id"], "event", "GHFC"), (trip["id"], "away", "One person")]
    for action in ("staff.calendar_added", "staff.calendar_changed", "staff.calendar_removed"):
        for _, about in await logged(action):
            assert "plan" not in str(about) and "2027" not in str(about)


# ── What it needs ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("wrong, status", [
    ({"title": " "}, 400), ({"title": "a" * 201}, 422), ({"text": "a" * 2001}, 422), ({"link": "javascript:alert(1)"}, 422),
    ({"starts_on": "0027-01-12"}, 422), ({"kind": "party"}, 422), ({"ends_on": "2027-01-11"}, 400), ({"ends_on": "2028-02-12"}, 400),
    ({"kind": "meeting"}, 400), ({**MEETING, "end_time": "10:00"}, 400), ({**MEETING, "time_zone": "Mars/Base"}, 400), ({**MEETING, "time_zone": None}, 400),
    ({**MEETING, "repeats": "week", "repeats_until": "2027-01-11"}, 400), ({**MEETING, "repeats": "day"}, 422),
])
async def test_what_can_not_be_saved(client, team, wrong, status):  # noqa: F811
    await add(client, team["hr"], expect=status, **wrong)
    assert await names(client, team["hr"]) == []


async def test_what_does_not_belong_to_a_kind_is_left_out(client, team):  # noqa: F811
    extra = {"ends_on": "2027-01-14", "repeats": "week", "start_time": "10:00", "end_time": "09:00", "time_zone": "Mars/Base"}
    event = await add(client, team["hr"], **extra)
    assert (event["last_day"], event["repeats"], event["start_time"], event["time_zone"]) == ("2027-01-14", None, None, None)
    deadline = await add(client, team["hr"], kind="deadline", **extra)
    assert (deadline["last_day"], deadline["repeats"], deadline["start_time"]) == ("2027-01-12", "week", None)


async def test_not_too_many_days_at_once(client, team):  # noqa: F811
    await calendar(client, team["hr"], ("2027-01-01", "2028-01-01"), 400)
    await calendar(client, team["hr"], ("2027-01-02", "2027-01-01"), 400)
    await calendar(client, team["hr"], ("0001-01-01", "0001-01-02"), 422)


# ── Meetings ─────────────────────────────────────────────────────────────────

async def test_a_weekly_meeting_stays_at_the_same_hour_in_summer(client, team):  # noqa: F811
    await add(client, team["hr"], "Weekly", **{**MEETING, "starts_on": "2027-03-23", "repeats": "week"})
    entries = (await calendar(client, team["hr"], ("2027-03-22", "2027-03-31")))["entries"]
    starts = [datetime.fromisoformat(e["starts_at"].replace("Z", "+00:00")).astimezone(timezone.utc) for e in entries]
    assert [(s.day, s.hour) for s in starts] == [(23, 9), (30, 8)]  # 10:00 in Berlin; summer time begins on the 28th
    assert {e["start_time"][:5] for e in entries} == {"10:00"} and {e["starts_on"] for e in entries} == {"2027-03-23"}


async def test_a_meeting_on_the_edge_is_there_for_other_time_zones(client, team):  # noqa: F811
    """Early on 1 February in Auckland is still January in Europe."""
    await add(client, team["hr"], "Early", **{**MEETING, "starts_on": "2027-02-01", "time_zone": "Pacific/Auckland"})
    entry = (await calendar(client, team["hr"]))["entries"][0]
    assert entry["day"] == "2027-02-01" and entry["starts_at"].startswith("2027-01-31T21:00")


async def test_what_repeats(client, team):  # noqa: F811
    hr = team["hr"]
    await add(client, hr, "Every week", **{**MEETING, "starts_on": "2026-12-29", "repeats": "week", "repeats_until": "2027-01-19"})
    assert await shown(client, hr) == [("01-05", "Every week"), ("01-12", "Every week"), ("01-19", "Every week")]
    assert await shown(client, hr, ("2027-01-25", "2027-02-20")) == []
    assert await shown(client, hr, ("2026-11-01", "2026-12-20")) == []

    await add(client, hr, "Second Tuesday", kind="deadline", repeats="month")
    await add(client, hr, "Last Friday", kind="deadline", repeats="month", starts_on="2027-01-29")
    assert await shown(client, hr, ("2027-02-01", "2027-04-30")) == [
        ("02-09", "Second Tuesday"), ("03-09", "Second Tuesday"), ("04-13", "Second Tuesday"),
        ("02-26", "Last Friday"), ("03-26", "Last Friday"), ("04-30", "Last Friday")]


async def test_one_of_them_can_be_removed(client, team, bodies):  # noqa: F811
    hr = team["hr"]
    entry = await add(client, hr, "Call", **{**MEETING, "starts_on": "2027-01-05", "repeats": "two_weeks"})
    assert await shown(client, hr) == [("01-05", "Call"), ("01-19", "Call")]
    await remove(client, team["reader"], entry, "2027-01-19", expect=403)
    await remove(client, hr, entry, "2027-01-19")
    await remove(client, hr, entry, "2027-01-19", expect=404)
    await remove(client, hr, entry, "2027-01-06", expect=404)
    assert await shown(client, hr) == [("01-05", "Call")]

    # A new title keeps it removed; other days begin afresh
    await edit(client, hr, entry, title="Team call")
    assert await shown(client, hr) == [("01-05", "Team call")]
    await edit(client, hr, entry, title="Team call", repeats="week")
    assert [day for day, _ in await shown(client, hr)] == ["01-05", "01-12", "01-19", "01-26"]
    await remove(client, hr, entry)
    assert await shown(client, hr) == []


# ── Away ─────────────────────────────────────────────────────────────────────

async def test_when_someone_is_away(client, team, bodies, boss, others):  # noqa: F811
    entry = await away(client, team["reader"], title="Surgery", text="In hospital", link="https://example.com", org_id=bodies["phcc"])
    assert (entry["title"], entry["text"], entry["link"], entry["org_id"], entry["is_mine"]) == (None, None, None, None, True)
    assert entry["person_name"] and entry["org_ids"] == [bodies["ghfc"]]
    for who in (team["writer"], team["head"], team["it"], team["hr"], boss):
        seen = (await calendar(client, who))["entries"]
        assert [(e["person_name"], e["is_mine"], e["last_day"]) for e in seen] == [(entry["person_name"], False, "2027-01-15")]
        assert seen[0]["can_edit"] is (who is team["hr"])
    assert await names(client, others["stranger"]) == []
    # Also when it began before the days on the screen
    assert len(await shown(client, team["writer"], ("2027-01-15", "2027-01-31"))) == 1

    await edit(client, team["it"], entry, 403, ends_on="2027-01-13")
    assert (await edit(client, team["hr"], entry, ends_on="2027-01-13"))["last_day"] == "2027-01-13"
    await remove(client, team["reader"], entry)
    assert await names(client, team["writer"]) == []


async def test_away_in_every_body_they_work_for(client, team, bodies, others):  # noqa: F811
    await on_the_list(team["reader"], "viewer", bodies["phcc"])
    entry = await away(client, team["reader"])
    assert sorted(entry["org_ids"]) == sorted([bodies["ghfc"], bodies["phcc"]])
    assert len(await names(client, others["stranger"])) == len(await names(client, team["writer"])) == 1
    await away(client, team["hr"])  # works for all bodies, so everyone sees it
    assert len(await names(client, others["stranger"])) == 2


async def test_nobody_is_away_once_they_have_left(client, team):  # noqa: F811
    await away(client, team["reader"])
    await add(client, team["writer"], "Survey", org_id=(await call(client, team["writer"], "GET", "/me"))["bodies"][0]["org_id"])
    await sql("UPDATE staff_access SET is_active = FALSE WHERE id = ANY($1::uuid[])", [team["rows"]["reader"], team["rows"]["writer"]])
    assert await names(client, team["hr"]) == ["Survey"]  # what they added for others stays


async def test_an_admin_with_their_own_account_has_no_time_away(client, team):  # noqa: F811
    chief = await person(client, "chief", "other", "admin")
    assert (await calendar(client, chief))["can_be_away"] is False
    await away(client, chief, expect=403)


# ── Tasks ────────────────────────────────────────────────────────────────────

async def test_tasks_that_are_due(client, team, policy, boss):  # noqa: F811
    """Mine and those of the people I lead. HR and management have the dashboard for the rest."""
    async def give(title, status=None, **more):
        task = await call(client, team["head"], "POST", "/tasks", {
            "staff_id": team["rows"]["writer"], "title": title, "due_date": "2027-01-20", **more}, 201)
        if status:
            await sql("UPDATE staff_tasks SET status = $2 WHERE id = $1", task["id"], status)
        return task

    task = await give("Write the brief", shared=True)
    await give("Finished", "done")
    await give("Later", due_date="2027-02-20")
    assert await shown(client, team["writer"]) == await shown(client, team["head"]) == [("01-20", "Write the brief")]
    mine, theirs = [(await calendar(client, who))["entries"][0] for who in (team["writer"], team["head"])]
    assert (mine["id"], mine["kind"], mine["is_mine"], mine["can_edit"]) == (task["id"], "task", True, False)
    assert not theirs["is_mine"] and theirs["person_name"] == mine["person_name"]
    for who in (team["hr"], boss, team["it"], team["reader"]):
        assert await names(client, who) == []
