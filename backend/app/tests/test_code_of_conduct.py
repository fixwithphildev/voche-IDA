"""The Code of Conduct: who accepted it, and what waits until they do."""
import re
import uuid
from pathlib import Path

import pytest

from app.core.conduct import CONDUCT_VERSION
from app.db.postgres import PostgresDB

BASE = "/api/v1"
PASSWORD = "StrongPassword123!"
SOME_ID = str(uuid.uuid4())

# Everything other members read
WRITING = [
    ("POST", f"/community/{SOME_ID}/posts"),
    ("PATCH", f"/community/{SOME_ID}/posts/{SOME_ID}"),
    ("POST", f"/community/{SOME_ID}/posts/{SOME_ID}/replies"),
    ("PATCH", f"/community/{SOME_ID}/replies/{SOME_ID}"),
    ("POST", "/events/"),
    ("POST", "/resources/submit"),
    ("POST", f"/resources/{SOME_ID}/rating"),
    ("POST", "/requests"),
    ("POST", f"/requests/{SOME_ID}/submit"),
    ("POST", f"/requests/{SOME_ID}/responses"),
    ("POST", f"/requests/{SOME_ID}/feedback"),
    ("POST", "/messaging/chats/direct"),
    ("POST", "/messaging/chats/group"),
    ("POST", f"/messaging/chats/{SOME_ID}/members"),
    ("POST", f"/messaging/chats/{SOME_ID}/messages"),
    ("POST", "/connections"),
]


async def sql(query, *args, fetch="execute"):
    async with PostgresDB.get_pool().acquire() as conn:
        return await getattr(conn, fetch)(query, *args)


@pytest.fixture(autouse=True)
async def as_on_the_real_site(setup_test_db):
    """The other tests start with people who accepted it (see conftest)."""
    await sql("ALTER TABLE users ALTER COLUMN conduct_version DROP DEFAULT")
    yield
    await sql(f"ALTER TABLE users ALTER COLUMN conduct_version SET DEFAULT '{CONDUCT_VERSION}'")


async def join(client, email="ada@example.com", **extra) -> dict:
    res = await client.post(f"{BASE}/auth/register", json={
        "email": email, "password": PASSWORD, "first_name": "Ada", "last_name": "Lund", "user_type": "patient", **extra,
    })
    assert res.status_code == 201, res.text
    res = await client.post(f"{BASE}/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def me(client, headers) -> dict:
    return (await client.get(f"{BASE}/users/me", headers=headers)).json()


async def test_accepted_on_the_sign_up_form(client):
    headers = await join(client, conduct_version=CONDUCT_VERSION)
    assert (await me(client, headers))["conduct_accepted"] is True
    row = await sql("SELECT conduct_version, conduct_accepted_at FROM users", fetch="fetchrow")
    assert row["conduct_version"] == CONDUCT_VERSION and row["conduct_accepted_at"] is not None


@pytest.mark.parametrize("extra", [{}, {"conduct_version": "2020-01-01"}])
async def test_asked_later_if_the_form_did_not_send_the_current_one(client, extra):
    headers = await join(client, **extra)
    assert (await me(client, headers))["conduct_accepted"] is False


@pytest.mark.parametrize("method,path", WRITING)
async def test_nothing_is_written_before_it_is_accepted(client, method, path):
    headers = await join(client)
    res = await client.request(method, BASE + path, headers=headers, json={})
    assert res.status_code == 403, res.text
    assert res.json()["detail"]["code"] == "conduct_required"

    # Afterwards the answer is about what was sent, not about the Code of Conduct
    res = await client.post(f"{BASE}/users/me/code-of-conduct", json={"version": CONDUCT_VERSION}, headers=headers)
    assert res.status_code == 200 and res.json()["conduct_accepted"] is True
    res = await client.request(method, BASE + path, headers=headers, json={})
    assert "conduct_required" not in res.text


async def test_reading_reporting_and_leaving_need_no_yes(client):
    headers = await join(client)
    for path in ("/community/feed", "/requests", "/messaging/chats", "/notifications"):
        assert (await client.get(BASE + path, headers=headers)).status_code == 200, path
    other = await join(client, "bo@example.com")
    other_id = (await me(client, other))["id"]
    res = await client.post(f"{BASE}/moderation/reports", headers=headers, json={"target_type": "user", "target_id": other_id, "reason": "spam"})
    assert res.status_code == 201, res.text
    assert (await client.delete(f"{BASE}/users/me", headers=headers)).status_code == 200


async def test_a_new_version_is_asked_again(client):
    headers = await join(client, conduct_version=CONDUCT_VERSION)
    await sql("UPDATE users SET conduct_version = '2020-01-01'")
    assert (await me(client, headers))["conduct_accepted"] is False
    # The page they have open still shows the old text
    res = await client.post(f"{BASE}/users/me/code-of-conduct", json={"version": "2020-01-01"}, headers=headers)
    assert res.status_code == 409
    assert (await me(client, headers))["conduct_accepted"] is False


async def test_the_first_date_is_kept(client):
    headers = await join(client, conduct_version=CONDUCT_VERSION)
    first = await sql("SELECT conduct_accepted_at FROM users", fetch="fetchval")
    await client.post(f"{BASE}/users/me/code-of-conduct", json={"version": CONDUCT_VERSION}, headers=headers)
    assert await sql("SELECT conduct_accepted_at FROM users", fetch="fetchval") == first


async def test_visitors_are_asked_to_sign_in(client):
    assert (await client.post(f"{BASE}/users/me/code-of-conduct", json={"version": CONDUCT_VERSION})).status_code in (401, 403)


def test_the_website_shows_the_same_version():
    page = Path(__file__).parents[3] / "frontend/src/pages/Legal/conduct.ts"
    if not page.exists():
        pytest.skip("only the server's files are here")
    assert re.search(r"CONDUCT_VERSION = '([^']+)'", page.read_text(encoding="utf-8")).group(1) == CONDUCT_VERSION
