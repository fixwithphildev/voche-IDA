"""Files in chats: what can be sent, who can open one, and when they are deleted. And removing a reported message."""
import io
import zipfile

import pytest

from app.core import cron_manager
from app.services import attachment_service, chat_service, storage_service
from app.tests.test_chats import colleagues, direct, get, send
from app.tests.test_moderation import notifications_for
from app.tests.test_request_answers import PDF
from app.tests.test_requests import people  # noqa: F401  (a fixture)
from app.tests.test_verifications import BASE, PNG, organisation, sql


def office(main="word/document.xml", *more, contents="[Content_Types].xml") -> bytes:
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as z:
        for name in (contents, main, *more):
            z.writestr(name, "x")
    return file.getvalue()


SCAN = ("scan.pdf", PDF, "application/pdf")


async def send_files(client, user, chat_id, *files, body=""):
    return await client.post(f"{BASE}/messaging/chats/{chat_id}/files", data={"body": body},
                             files=[("files", file) for file in files], headers=user["headers"])


async def sent(client, user, chat_id, *files, body=""):
    res = await send_files(client, user, chat_id, *(files or (SCAN,)), body=body)
    assert res.status_code == 201, res.text
    return res.json()


async def open_file(client, user, chat_id, file_id):
    return await client.get(f"{BASE}/messaging/chats/{chat_id}/files/{file_id}", headers=user["headers"])


async def delete(client, user, chat_id, message_id):
    res = await client.delete(f"{BASE}/messaging/chats/{chat_id}/messages/{message_id}", headers=user["headers"])
    assert res.status_code == 200, res.text
    return res.json()


async def keys() -> list:
    return [row["file_key"] for row in await sql("SELECT file_key FROM message_files ORDER BY created_at, id", fetch="fetch")]


async def stored(key) -> bool:
    return await storage_service.get_private_storage().read(key) is not None


async def report(client, user, message_id):
    res = await client.post(f"{BASE}/moderation/reports", headers=user["headers"],
                            json={"target_type": "message", "target_id": message_id, "reason": "harassment"})
    assert res.status_code == 201, res.text
    return res.json()["report_id"]


async def queued(client, user, status="open") -> dict:
    res = await client.get(f"{BASE}/moderation/queue", params={"status": status}, headers=user["headers"])
    return next(item for item in res.json()["data"] if item["target_type"] == "message")


async def open_reported(client, user, report_id, file_id):
    return await client.get(f"{BASE}/moderation/reports/{report_id}/files/{file_id}", headers=user["headers"])


async def decide(client, user, report_id, action, **body):
    return await client.post(f"{BASE}/moderation/reports/{report_id}/decide", json={"action": action, **body}, headers=user["headers"])


@pytest.fixture
async def pair(client, people):  # noqa: F811
    """Two colleagues and their chat."""
    doctor, researcher = await colleagues(people)
    return doctor, researcher, (await direct(client, doctor, researcher))["id"]


# ----------------------------------------------------------------------
# Sending and opening
# ----------------------------------------------------------------------
async def test_files_with_and_without_a_text(client, people, pair):  # noqa: F811
    doctor, researcher, chat_id = pair
    both = await sent(client, doctor, chat_id, SCAN, ("../x/photo <1>.JPG", PNG, "image/jpeg"), body="  The scan we talked about ")
    assert both["body"] == "The scan we talked about" and both["file_count"] == 2
    assert [(f["file_name"], f["content_type"], f["file_size"]) for f in both["files"]] == [
        ("scan.pdf", "application/pdf", len(PDF)), ("photo 1.png", "image/png", len(PNG)),
    ]
    alone = await sent(client, doctor, chat_id)
    assert alone["body"] is None and len(alone["files"]) == 1

    page = (await get(client, researcher, f"/chats/{chat_id}/messages"))["data"]
    assert [(m["body"], len(m["files"])) for m in page] == [("The scan we talked about", 2), (None, 1)]
    last = (await get(client, researcher, "/chats"))[0]["last_message"]
    assert (last["body"], last["file_count"], last["is_deleted"]) == (None, 1, False)
    assert (await get(client, researcher, "/unread"))["unread"] == 2

    # Everyone in the chat can open a file, and nobody else: the VOCHE Team is told the same as a stranger
    file_id = both["files"][0]["id"]
    for user in (doctor, researcher):
        link = (await open_file(client, user, chat_id, file_id)).json()
        assert link["file_name"] == "scan.pdf" and (await client.get(link["url"])).content == PDF
    for user in (people["policymaker"], people["admin"]):
        assert (await open_file(client, user, chat_id, file_id)).status_code == 404
    assert (await client.get(f"{BASE}/messaging/chats/{chat_id}/files/{file_id}")).status_code == 401
    # Not through another chat of theirs either
    await organisation("Policy Group", "ngo", admin=doctor, member=people["policymaker"])
    other = await direct(client, doctor, people["policymaker"])
    assert (await open_file(client, people["policymaker"], other["id"], file_id)).status_code == 404


@pytest.mark.parametrize("data, name", [
    (office("word/document.xml"), "Plan.docx"), (office("word/document2.xml"), "Plan.docx"),
    (office("xl/workbook.xml"), "Budget.xlsx"), (office("ppt/presentation.xml"), "Talk.pptx"),
])
async def test_office_files_are_downloaded(client, pair, data, name):
    doctor, researcher, chat_id = pair
    file = (await sent(client, doctor, chat_id, (name, data, "application/octet-stream")))["files"][0]
    assert file["file_name"] == name and "openxmlformats" in file["content_type"]
    res = await client.get((await open_file(client, researcher, chat_id, file["id"])).json()["url"])
    assert res.content == data and res.headers["content-disposition"].startswith("attachment")


@pytest.mark.parametrize("name, data", [
    ("page.pdf", b"<html><script>alert(1)</script></html>"),
    ("drawing.png", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
    ("setup.pdf", b"MZ" + b"0" * 64),
    ("empty.pdf", b""),
    ("files.docx", office("something/else.xml")),
    ("broken.docx", b"PK\x03\x04" + b"0" * 64),
    ("macros.docx", office("word/document.xml", "word/vbaProject.bin")),
    ("macros.xlsx", office("xl/workbook.xml", "xl/macrosheets/sheet1.xml")),
    ("not office.docx", office("word/document.xml", contents="readme.txt")),
])
async def test_other_files_are_refused(client, pair, name, data):
    doctor, _, chat_id = pair
    res = await send_files(client, doctor, chat_id, SCAN, (name, data, "application/pdf"))
    assert res.status_code == 400 and "without macros" in res.json()["detail"]
    assert await keys() == [] and (await get(client, doctor, f"/chats/{chat_id}/messages"))["data"] == []


async def test_how_many_and_how_big(client, pair, monkeypatch):
    doctor, _, chat_id = pair
    assert (await send_files(client, doctor, chat_id, *[SCAN] * 4)).status_code == 400
    big = ("big.pdf", PDF + b"0" * attachment_service.MAX_FILE_BYTES, "application/pdf")
    assert "5 MB" in (await send_files(client, doctor, chat_id, big)).json()["detail"]
    assert (await send_files(client, doctor, chat_id, SCAN, body="x" * 4001)).status_code == 422
    assert (await client.post(f"{BASE}/messaging/chats/{chat_id}/files", data={"body": "Hello"}, headers=doctor["headers"])).status_code == 422

    monkeypatch.setattr(chat_service, "MAX_FILES_PER_DAY", 3)
    first = await sent(client, doctor, chat_id, SCAN, SCAN)
    await delete(client, doctor, chat_id, first["id"])  # deleting them doesn't give the room back
    assert (await send_files(client, doctor, chat_id, SCAN, SCAN)).status_code == 429
    await sent(client, doctor, chat_id)
    assert (await send(client, doctor, chat_id)).status_code == 201  # a text always can


async def test_the_same_rules_as_for_a_text(client, people, pair):  # noqa: F811
    doctor, researcher, chat_id = pair
    assert (await send_files(client, people["policymaker"], chat_id, SCAN)).status_code == 404
    await client.post(f"{BASE}/connections/blocks", json={"user_id": doctor["id"]}, headers=researcher["headers"])
    text, files = await send(client, doctor, chat_id), await send_files(client, doctor, chat_id, SCAN)
    assert text.status_code == files.status_code == 403 and text.json() == files.json()
    assert await keys() == []


async def test_nothing_is_kept_when_sending_fails(client, pair, monkeypatch):
    doctor, _, chat_id = pair
    saved, storage = [], storage_service.get_private_storage()
    keep = storage.save

    async def save(key, *args):
        saved.append(key)
        if len(saved) == 2:
            raise OSError("The storage is full")
        return await keep(key, *args)

    monkeypatch.setattr(type(storage), "save", lambda self, *args: save(*args))
    with pytest.raises(OSError):
        await send_files(client, doctor, chat_id, SCAN, SCAN)
    assert len(saved) == 2 and not await stored(saved[0]) and await keys() == []


# ----------------------------------------------------------------------
# Deleting
# ----------------------------------------------------------------------
async def test_deleting_a_message_deletes_its_files(client, pair):
    doctor, researcher, chat_id = pair
    message = await sent(client, doctor, chat_id, body="By mistake")
    kept = await sent(client, doctor, chat_id)
    first, second = await keys()
    gone = await delete(client, doctor, chat_id, message["id"])
    assert (gone["files"], gone["file_count"], gone["body"], gone["is_deleted"]) == ([], 0, None, True)
    assert not await stored(first) and await stored(second) and await keys() == [second]
    assert (await open_file(client, researcher, chat_id, message["files"][0]["id"])).status_code == 404
    assert (await open_file(client, researcher, chat_id, kept["files"][0]["id"])).status_code == 200


async def test_a_deleted_account_takes_its_files_along(client, pair):
    doctor, researcher, chat_id = pair
    message = await sent(client, doctor, chat_id, body="Here it is")
    theirs = await sent(client, researcher, chat_id)
    first, second = await keys()
    await sql("UPDATE users SET deletion_scheduled_at = NOW() - INTERVAL '1 day' WHERE id = $1", doctor["id"])
    await cron_manager.purge_deleted_accounts()
    page = (await get(client, researcher, f"/chats/{chat_id}/messages"))["data"]
    assert [(m["id"], m["body"], len(m["files"]), m["file_count"]) for m in page] == [
        (message["id"], "Here it is", 0, 1), (theirs["id"], None, 1, 1),
    ]
    assert not await stored(first) and await stored(second)


# ----------------------------------------------------------------------
# Reports
# ----------------------------------------------------------------------
async def test_the_team_opens_the_files_of_a_reported_message(client, people, pair):  # noqa: F811
    doctor, researcher, chat_id = pair
    message = await sent(client, doctor, chat_id, body="Look at this")
    other = await sent(client, doctor, chat_id)
    key = (await keys())[0]
    file_id, admin = message["files"][0]["id"], people["admin"]
    report_id = await report(client, researcher, message["id"])

    # The sender deletes it: the people in the chat lose the file, the team keeps it until the decision
    await delete(client, doctor, chat_id, message["id"])
    assert (await open_file(client, researcher, chat_id, file_id)).status_code == 404 and await stored(key)
    item = await queued(client, admin)
    assert item["reported_content"] == "Look at this\nFile: scan.pdf" and item["current_content"] is None and item["content_deleted"]
    assert [(f["id"], f["file_name"]) for f in item["files"]] == [(file_id, "scan.pdf")] and "file_key" not in item["files"][0]

    assert (await open_reported(client, researcher, report_id, file_id)).status_code == 403
    assert (await open_reported(client, admin, report_id, other["files"][0]["id"])).status_code == 404  # nobody reported that one
    link = (await open_reported(client, admin, report_id, file_id)).json()
    assert (await client.get(link["url"])).content == PDF
    logged = await sql("SELECT user_id, target_id, metadata::text AS text FROM audit_logs WHERE action = 'file.opened'", fetch="fetch")
    assert len(logged) == 1 and str(logged[0]["user_id"]) == admin["id"] and str(logged[0]["target_id"]) == message["id"]
    assert '"chat_file"' in logged[0]["text"] and doctor["id"] in logged[0]["text"]

    assert (await decide(client, admin, report_id, "delete_content")).status_code == 400  # it is already deleted
    assert (await decide(client, admin, report_id, "resolve_report", reason="Talked to them")).status_code == 200
    assert not await stored(key) and len(await keys()) == 1
    assert (await open_reported(client, admin, report_id, file_id)).status_code == 404
    assert (await queued(client, admin, "closed"))["files"] == []


async def test_a_dismissed_report_changes_nothing(client, people, pair):  # noqa: F811
    doctor, researcher, chat_id = pair
    message = await sent(client, doctor, chat_id)
    report_id = await report(client, researcher, message["id"])
    assert (await queued(client, people["admin"]))["reported_content"] == "File: scan.pdf"
    assert (await decide(client, people["admin"], report_id, "approve_content")).status_code == 200
    file_id = message["files"][0]["id"]
    assert (await open_file(client, researcher, chat_id, file_id)).status_code == 200
    assert (await open_reported(client, people["admin"], report_id, file_id)).status_code == 404  # private again
    assert await notifications_for(doctor) == []


@pytest.mark.parametrize("action, body, title", [
    ("delete_content", {"reason": "Not okay"}, "Your message was removed"),
    ("warn_user", {"reason": "Not okay", "remove_content": True}, "Warning from the moderators"),
])
async def test_the_team_removes_a_message(client, people, pair, monkeypatch, action, body, title):  # noqa: F811
    doctor, researcher, chat_id = pair
    message = await sent(client, doctor, chat_id, body="Look at this")
    key, = await keys()
    report_id = await report(client, researcher, message["id"])
    events = []

    async def capture(items):
        events.extend((user_id, event) for user_ids, event in items for user_id in user_ids)

    monkeypatch.setattr(chat_service.live, "publish_many", capture)
    assert (await decide(client, people["admin"], report_id, "hide_content")).status_code == 400
    res = await decide(client, people["admin"], report_id, action, **body)
    assert res.status_code == 200 and res.json()["data"]["content_status"] == "removed"
    seen = (await get(client, researcher, f"/chats/{chat_id}/messages"))["data"][0]
    assert seen["is_deleted"] and seen["body"] is None and seen["files"] == [] and not await stored(key)
    assert {user for user, event in events if event["type"] == "chat_message_deleted"} == {doctor["id"], researcher["id"]}
    told, = await notifications_for(doctor)
    assert told["title"] == title and "message was" in told["title"] + told["message"]


async def test_the_migration_can_run_again(client, pair):
    doctor, _, chat_id = pair
    await sent(client, doctor, chat_id)
    with open("app/db/migrations/047_chat_files_and_banners.sql", encoding="utf-8") as f:
        await sql(f.read())
    assert len(await keys()) == 1
