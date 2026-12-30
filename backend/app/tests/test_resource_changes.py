"""Correcting a resource, replacing its file, taking it out and putting it back: who may, what waits, who is told."""
import pytest

from app.db.postgres import PostgresDB
from app.services.storage_service import get_private_storage
from app.tests.test_community_items import (  # noqa: F401  (ida and resource_id are fixtures)
    PDF, VIDEO, decide, get, headers, ida, ids, logged, remove, resource_id, share,
)
from app.tests.test_community_spaces import people  # noqa: F401  (a fixture)
from app.tests.test_event_details import add, put_slides
from app.tests.test_moderation import BASE, fetchrow, notifications_for
from app.tests.test_resource_event_approvals import make_user

pytestmark = pytest.mark.anyio

NEW_PDF = b"%PDF-1.4\n% second edition\n" + b"1" * 300
FORM = {
    "title": "Malaria members handbook", "description": "A handbook about malaria that only the members of IDA get.",
    "type": "document", "category": "Education", "language": "en",
}


async def correct(client, resource, user, file=None, **new):
    form = {name: value for name, value in {**FORM, **new}.items() if value is not None}
    return await client.put(
        f"{BASE}/resources/{resource}", data=form, headers=headers(user),
        files={"file": ("second.pdf", file, "application/pdf")} if file else None,
    )


async def take_out(client, resource, user, reason=None):
    return await client.post(f"{BASE}/resources/{resource}/take-out", json={"reason": reason}, headers=headers(user))


async def put_back(client, resource, user):
    return await client.post(f"{BASE}/resources/{resource}/put-back", headers=headers(user))


async def buttons(client, resource, user) -> list:
    res = await get(client, f"/resources/{resource}", user)
    assert res.status_code == 200, res.text
    return [name for name in ("can_change", "changes_at_once", "can_take_out", "can_put_back") if res.json()[name]]


async def file_key() -> str:
    return (await fetchrow("SELECT file_key FROM resources"))["file_key"]


async def messages(user) -> list:
    return [n["title"] for n in await notifications_for(user, "resource_update")]


@pytest.fixture
async def theirs(client, people, ida):  # noqa: F811
    """An approved resource that a member of IDA shared."""
    res = await share(client, people["member"], ida)
    assert res.status_code == 201 and res.json()["approval_status"] == "pending", res.text
    found = res.json()["resource_id"]
    assert (await decide(client, "resources", found, people["moderator"])).status_code == 200
    return found


# ----------------------------------------------------------------------
# Correcting
# ----------------------------------------------------------------------
async def test_moderators_correct_it_at_once(client, people, ida, theirs):  # noqa: F811
    old = await file_key()
    res = await correct(client, theirs, people["moderator"], title="Malaria handbook", disease_area="Malaria", version_note="First edition")
    assert res.status_code == 200, res.text
    now = (await get(client, f"/resources/{theirs}", people["guest"])).json()
    assert (now["title"], now["disease_area"], now["version_note"]) == ("Malaria handbook", "Malaria", "First edition")
    assert now["version_at"] is None and now["has_file"] and await file_key() == old  # still the same file

    res = await correct(client, theirs, people["voche"], file=NEW_PDF, version_note="Second edition")
    assert res.json()["approval_status"] == "approved" and res.json()["version_at"]
    assert res.json()["file_name"] == "second.pdf" and res.json()["file_size"] == len(NEW_PDF)
    assert await get_private_storage().read(old) is None
    assert await get_private_storage().read(await file_key()) == NEW_PDF
    assert theirs in await ids(client, "resources", people["guest"], ida)
    assert (await logged(theirs, people["moderator"]))[-1] == "resource.changed"


async def test_whoever_shared_it_waits_for_approval_again(client, people, ida, theirs):  # noqa: F811
    assert await buttons(client, theirs, people["member"]) == ["can_change", "can_take_out"]
    before = len(await notifications_for(people["moderator"], "community_update")) + len(await messages(people["moderator"]))
    res = await correct(client, theirs, people["member"], file=NEW_PDF)
    assert res.status_code == 200 and res.json()["approval_status"] == "pending", res.text
    assert len(await notifications_for(people["moderator"], "community_update")) + len(await messages(people["moderator"])) == before + 1
    assert theirs not in await ids(client, "resources", people["guest"], ida)
    assert (await get(client, f"/resources/{theirs}/file", people["guest"])).status_code == 404

    # Another correction while it waits tells nobody again
    assert (await correct(client, theirs, people["member"], title="Malaria book")).status_code == 200
    assert len(await notifications_for(people["moderator"], "community_update")) + len(await messages(people["moderator"])) == before + 1
    assert (await decide(client, "resources", theirs, people["moderator"])).status_code == 200
    assert theirs in await ids(client, "resources", people["guest"], ida)


async def test_a_refused_one_can_be_corrected(client, people, ida):  # noqa: F811
    found = (await share(client, people["member"], ida)).json()["resource_id"]
    await decide(client, "resources", found, people["moderator"], "reject", "The cover is missing")
    assert (await get(client, f"/resources/{found}", people["member"])).json()["rejection_reason"] == "The cover is missing"
    assert await buttons(client, found, people["member"]) == ["can_change"]
    res = await correct(client, found, people["member"], file=NEW_PDF)
    assert (res.json()["approval_status"], res.json()["rejection_reason"]) == ("pending", None)


async def test_nobody_else_can_touch_it(client, people, ida, theirs):  # noqa: F811
    for who, status in (("guest", 403), ("outsider", 404), (None, 401)):
        user = people[who] if who else None
        assert (await correct(client, theirs, user, file=NEW_PDF)).status_code == status, who
        assert (await take_out(client, theirs, user, "I don't like it")).status_code == status, who
        assert (await put_back(client, theirs, user)).status_code == status, who
    assert await buttons(client, theirs, people["guest"]) == []
    await remove(ida, people["member"])  # whoever left can't change it, or take it out
    assert (await correct(client, theirs, people["member"])).status_code in (403, 404)
    assert (await fetchrow("SELECT title, approval_status FROM resources"))["approval_status"] == "approved"


async def test_for_all_of_voche(client, people, ida):  # noqa: F811
    doctor = await make_user(client, "doctor@example.com", "healthcare_professional", verified=True)
    found = (await share(client, doctor)).json()["resource_id"]
    await decide(client, "resources", found, people["voche"])
    assert (await correct(client, found, people["owner"])).status_code == 403  # runs IDA, not this
    assert (await correct(client, found, people["voche"], title="Corrected by the team")).json()["approval_status"] == "approved"
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE users SET is_verified = FALSE WHERE id = $1", doctor["id"])
    assert (await correct(client, found, doctor)).status_code == 403  # can't share any more
    assert await buttons(client, found, doctor) == ["can_take_out"]


async def test_the_file_and_the_link(client, people, ida, theirs):  # noqa: F811
    team, old = people["moderator"], await file_key()
    assert (await correct(client, theirs, team, type="video")).status_code == 400  # it has a PDF
    assert (await correct(client, theirs, team, keep_file="false")).status_code == 422  # nothing to open
    assert (await correct(client, theirs, team, file=b"not a pdf at all")).status_code == 400
    assert (await correct(client, theirs, team, url="ftp://example.org/x")).status_code == 422
    assert (await correct(client, theirs, team, title="Hi")).status_code == 422
    assert await file_key() == old and await get_private_storage().read(old) == PDF

    res = await correct(client, theirs, team, type="video", url=VIDEO, keep_file="false")
    assert res.status_code == 200 and not res.json()["has_file"] and res.json()["version_at"]
    assert await get_private_storage().read(old) is None


# ----------------------------------------------------------------------
# Taking out and putting back
# ----------------------------------------------------------------------
async def test_a_moderator_takes_it_out_with_a_reason(client, people, ida, theirs):  # noqa: F811
    assert (await take_out(client, theirs, people["moderator"], "  ")).status_code == 422
    assert (await take_out(client, theirs, people["moderator"], "It is out of date")).status_code == 204
    assert (await take_out(client, theirs, people["moderator"], "Again")).status_code == 409
    assert "Your resource was taken out" in await messages(people["member"])

    for who in ("guest", "outsider"):
        assert theirs not in await ids(client, "resources", people[who])
        for path in ("", "/file", "/download"):
            assert (await get(client, f"/resources/{theirs}{path}", people[who])).status_code == 404
    seen = (await get(client, f"/resources/{theirs}", people["member"])).json()
    assert (seen["approval_status"], seen["rejection_reason"], seen["withdrawn"]) == ("archived", "It is out of date", False)

    # Those who can put it back find it
    for who, status in (("moderator", 200), ("voche", 200), ("member", 403), ("guest", 403), ("outsider", 404)):
        res = await get(client, "/resources/taken-out", people[who], community_id=ida)
        assert res.status_code == status, who
        if status == 200:
            assert [r["resource_id"] for r in res.json()["data"]] == [theirs]
            assert bool(res.json()["data"][0]["submitter_email"]) == (who == "voche")
    assert (await get(client, "/resources/taken-out", people["voche"])).json()["data"] == []  # those for all of VOCHE
    assert (await get(client, "/resources/taken-out", people["moderator"])).status_code == 403
    assert (await decide(client, "resources", theirs, people["moderator"])).status_code == 409

    assert await buttons(client, theirs, people["moderator"]) == ["can_change", "changes_at_once", "can_put_back"]
    assert (await put_back(client, theirs, people["member"])).status_code == 403
    assert (await put_back(client, theirs, people["moderator"])).status_code == 204
    assert (await put_back(client, theirs, people["moderator"])).status_code == 409
    assert theirs in await ids(client, "resources", people["guest"], ida)
    assert "Your resource is back" in await messages(people["member"])
    assert (await logged(theirs, people["moderator"]))[-2:] == ["resource.taken_out", "resource.put_back"]


async def test_whoever_shared_it_can_take_it_out_themselves(client, people, ida, theirs):  # noqa: F811
    told = await messages(people["member"])
    assert (await take_out(client, theirs, people["member"])).status_code == 204
    assert await messages(people["member"]) == told
    seen = (await get(client, f"/resources/{theirs}", people["member"])).json()
    assert seen["withdrawn"] and seen["rejection_reason"] is None
    # That was their decision: a moderator doesn't get it back
    assert (await get(client, "/resources/taken-out", people["moderator"], community_id=ida)).json()["data"] == []
    assert await buttons(client, theirs, people["moderator"]) == []
    assert (await put_back(client, theirs, people["moderator"])).status_code == 409
    assert (await correct(client, theirs, people["moderator"])).status_code == 409
    # They send it in again
    assert (await correct(client, theirs, people["member"])).json()["approval_status"] == "pending"


async def test_a_moderator_takes_out_their_own(client, people, ida, resource_id):  # noqa: F811
    assert (await take_out(client, resource_id, people["moderator"])).status_code == 204
    assert await buttons(client, resource_id, people["moderator"]) == ["can_change", "changes_at_once", "can_put_back"]
    assert (await put_back(client, resource_id, people["moderator"])).status_code == 204
    assert await messages(people["moderator"]) == []


async def test_what_belongs_to_an_event_is_changed_there(client, people, ida):  # noqa: F811
    event_id = await add(client, people["moderator"], ida, days=-1)
    found = (await put_slides(client, event_id, people["moderator"], file=PDF)).json()["resource_id"]
    assert (await correct(client, found, people["moderator"])).status_code == 409
    assert (await take_out(client, found, people["moderator"], "Not needed")).status_code == 409
    assert await buttons(client, found, people["moderator"]) == []


# ----------------------------------------------------------------------
# Finding them
# ----------------------------------------------------------------------
async def test_filters(client, people):  # noqa: F811
    team = people["voche"]
    malaria = (await share(client, team, title="About mosquito nets", disease_area=" Malaria ", description="How to use a net well at home.")).json()
    french = (await share(client, team, title="Un guide pour tous", language="fr", version_note="Édition 2026")).json()
    assert (malaria["disease_area"], malaria["version_note"], french["version_note"]) == ("Malaria", None, "Édition 2026")
    for filters, expected in (
        ({"disease_area": "Malaria"}, [malaria]), ({"disease_area": "Cancer"}, []), ({"language": "fr"}, [french]),
    ):
        res = await get(client, "/resources/", **filters)
        assert [r["resource_id"] for r in res.json()["data"]] == [r["resource_id"] for r in expected], filters
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute("UPDATE resources SET description = 'Nothing about it here at all.'")
    found = await get(client, "/resources/", search="malaria")
    assert [r["resource_id"] for r in found.json()["data"]] == [malaria["resource_id"]]
