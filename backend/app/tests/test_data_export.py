"""Download my data: it is complete, and shows nothing private about anyone else."""
import io
import json
import re
import uuid
import zipfile

from app.services.data_export_service import LEFT_OUT, SECTIONS
from app.tests.test_moderation import BASE, fetch, fetchrow, make_community, make_post, make_reply, make_user, report

URL = f"{BASE}/users/me/export"


async def download(client, user) -> tuple:
    res = await client.get(URL, headers=user["headers"])
    assert res.status_code == 200, res.text
    assert res.headers["content-type"] == "application/zip"
    assert re.search(r'filename="voche-my-data-\d{4}-\d\d-\d\d\.zip"', res.headers["content-disposition"])
    archive = zipfile.ZipFile(io.BytesIO(res.content))
    assert sorted(archive.namelist()) == ["my-data.html", "my-data.json"]
    return json.loads(archive.read("my-data.json")), archive.read("my-data.html").decode("utf-8")


async def test_a_new_member(client, setup_test_db):
    ada = await make_user(client, "ada@example.com")
    data, page = await download(client, ada)
    assert data["data"]["Your account"][0]["email"] == "ada@example.com"
    assert data["data"]["Your account"][0]["notification_preferences"]["emailAlerts"] is True
    assert data["data"]["Posts"] == []
    assert "ada@example.com" in page and "Nothing there" in page
    assert "password_hash" not in json.dumps(data) and "$2b$" not in json.dumps(data)
    # It is recorded, and there the next time
    data, _ = await download(client, ada)
    assert [row["action"] for row in data["data"]["What you did on VOCHE"]] == ["download_my_data"]


async def test_only_for_the_person(client, setup_test_db):
    assert (await client.get(URL)).status_code in (401, 403)


async def test_what_ada_wrote_and_nothing_private_of_others(client, setup_test_db):
    ada, bo = await make_user(client, "ada@example.com"), await make_user(client, "bo@example.com")
    doctor = await make_user(client, "doctor@example.com", "healthcare_professional")
    community = await make_community()
    post = await make_post(client, community, ada, "I like <b>walking</b> & reading [1]", "Ada's post")
    other = await make_post(client, community, bo, "Something Bo wrote", "Bo's post")
    await make_reply(client, community, other["post_id"], ada, "A reply from Ada")
    await make_reply(client, community, post["post_id"], bo, "A reply from Bo to Ada")
    assert (await report(client, community, bo, post["post_id"], reason="harassment")).status_code == 201
    assert (await report(client, community, ada, other["post_id"], reason="spam")).status_code == 201

    trial = str((await fetchrow("INSERT INTO clinical_trials (nct_id, title, disease_area, phase, status, sponsor) VALUES ('NCT01', 'A trial', 'Malaria', 'Phase 2', 'Recruiting', 'IDA') RETURNING trial_id"))["trial_id"])
    await fetch("INSERT INTO trial_referrals (trial_id, hcp_user_id, patient_user_id, patient_email, clinical_notes) "
                "VALUES ($1, $2, $3, 'ada@example.com', 'Notes on Ada')", trial, doctor["id"], ada["id"])
    chat = str((await fetchrow("INSERT INTO chat_channels (channel_type, direct_key, created_by) VALUES ('direct', 'k', $1) RETURNING id", ada["id"]))["id"])
    for person, text in ((ada, "Hello from Ada"), (bo, "A secret from Bo")):
        await fetch("INSERT INTO chat_members (channel_id, user_id) VALUES ($1, $2)", chat, person["id"])
        await fetch("INSERT INTO direct_messages (channel_id, sender_id, body) VALUES ($1, $2, $3)", chat, person["id"], text)

    data, page = await download(client, ada)
    rows, everything = data["data"], json.dumps(data, ensure_ascii=False)
    assert [(r["title"], r["text"]) for r in rows["Posts"]] == [("Ada's post", "I like <b>walking</b> & reading [1]")]
    assert [(r["reply_to"], r["text"]) for r in rows["Replies"]] == [("Bo's post", "A reply from Ada")]
    assert [r["text"] for r in rows["Messages you sent"]] == ["Hello from Ada"]
    assert rows["Messages you sent"][0]["chat"] == rows["Chats you are in"][0]["with_whom"][0] == "Test bo"
    assert [r["reason"] for r in rows["Reports you made"]] == ["spam"]
    assert rows["Trials your doctor referred you to"][0]["notes"] == "Notes on Ada"
    for private in ("A secret from Bo", "A reply from Bo", "Something Bo wrote", "harassment", "bo@example.com", bo["id"]):
        assert private not in everything and private not in page, private
    # What people write can't become part of the page
    assert "<b>walking</b>" not in page and "&lt;b&gt;walking&lt;/b&gt; &amp; reading" in page

    data, page = await download(client, doctor)
    assert data["data"]["Patients you referred to trials"][0]["trial"] == "A trial"
    assert "ada@example.com" not in page and "Notes on Ada" not in json.dumps(data)


async def test_nothing_about_members_is_forgotten(client, setup_test_db):
    """Fails when a new table or column points to a member: add it to SECTIONS, or to LEFT_OUT with the reason."""
    queries = " ".join(section.query for section in SECTIONS)
    links = await fetch("""
        SELECT c.conrelid::regclass::text AS table_name, a.attname AS column_name
        FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
        WHERE c.contype = 'f' AND c.confrelid = 'users'::regclass
    """)
    assert len(links) > 40
    wrong = []
    for table, column in ((r["table_name"], r["column_name"]) for r in links):
        exported = any(re.search(rf"\b{table}\b", s.query) and re.search(rf"\b{column}\b", s.query) for s in SECTIONS)
        if exported == (f"{table}.{column}" in LEFT_OUT):
            wrong.append(f"{table}.{column}")
    own = await fetch("SELECT table_name, column_name FROM information_schema.columns "
                      "WHERE table_schema = 'public' AND table_name IN ('users', 'user_profiles') AND column_name NOT IN ('id', 'profile_id', 'user_id')")
    for table, column in ((r["table_name"], r["column_name"]) for r in own):
        section = next(s for s in SECTIONS if f"FROM {table} WHERE" in s.query)
        if bool(re.search(rf"\b{column}\b", section.query)) == (f"{table}.{column}" in LEFT_OUT):
            wrong.append(f"{table}.{column}")
    assert wrong == []
    assert "password" not in queries and "token" not in queries
