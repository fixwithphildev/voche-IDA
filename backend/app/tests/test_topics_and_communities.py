"""Topics and search next to the communities: nothing of a community gets out through them, imported trials find their
topic, and what they keep about a member is in the export and goes with the account."""
import json

import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.models.user_model import UserModel
from app.tests.test_community_items import event_id, headers, ida, resource_id  # noqa: F401  (fixtures)
from app.tests.test_community_sharing import others, share, stop  # noqa: F401  (others is a fixture)
from app.tests.test_community_spaces import people  # noqa: F401  (a fixture)
from app.tests.test_data_export import download
from app.tests.test_moderation import BASE, make_user
from app.tests.test_reviews import review, url as reviews_url
from app.tests.test_topics import hub, link, run, titles, topic, trial

pytestmark = pytest.mark.anyio
FIRST_TOPICS = MIGRATIONS_DIR / "059_first_topics.sql"


async def seen(client, trial_id, user=None) -> dict:
    """What the topic page, a trial of the same topic and the search show of the community's event and resource."""
    page = await hub(client, headers(user))
    related = (await client.get(f"{BASE}/trials/{trial_id}/related", headers=headers(user))).json()
    found = (await client.get(f"{BASE}/search", params={"q": "malaria members briefing"}, headers=headers(user))).json()
    return {
        "topic": titles(page, "events") + titles(page, "resources"),
        "trial": [item["title"] for item in related["events"] + related["resources"]],
        "search": [item["title"] for group in found["groups"] if group["block_type"] == "event" for item in group["items"]],
    }


async def test_what_a_community_keeps_for_itself_stays_there(client, people, ida, others, event_id, resource_id):  # noqa: F811
    topic_id, trial_id, voche = await topic(), await trial("A trial"), people["voche"]
    for kind, item in (("trial", trial_id), ("event", event_id), ("resource", resource_id)):
        await link(topic_id, kind, item)
    briefing, handbook = "Malaria members briefing", "Malaria members handbook"
    nothing = {"topic": [], "trial": [], "search": []}

    # Also not for a member: these pages are the same for everyone
    for user in (None, people["outsider"], people["member"]):
        assert await seen(client, trial_id, user) == nothing
    # With one other community is not with everyone
    await share(client, people["admin"], "event", event_id)
    assert await seen(client, trial_id) == nothing

    for kind, item in (("event", event_id), ("resource", resource_id)):
        assert (await share(client, voche, kind, item, None)).json() == {"status": "accepted"}
    everything = {"topic": [briefing, handbook], "trial": [briefing, handbook], "search": [briefing]}
    assert await seen(client, trial_id) == everything

    # A community that is closed takes its things with it, and they come back with it
    await run("UPDATE communities SET is_active = FALSE WHERE community_id = $1", ida)
    assert await seen(client, trial_id) == nothing
    await run("UPDATE communities SET is_active = TRUE WHERE community_id = $1", ida)
    assert await seen(client, trial_id) == everything

    for kind, item in (("event", event_id), ("resource", resource_id)):
        shared = await run(f"SELECT share_id FROM community_shares WHERE {kind}_id = $1 AND shared_with IS NULL", item)
        assert (await stop(client, voche, shared)).status_code == 204
    assert await seen(client, trial_id) == nothing


async def test_the_first_topics_and_their_trials(client):
    both = await trial("Two diseases", disease="HIV")
    await run("UPDATE clinical_trials SET metadata = $2::jsonb WHERE trial_id = $1", both, json.dumps({"areas": ["HIV", "Tuberculosis"]}))
    malaria, odd = await trial("Malaria"), await trial("Odd", disease="Cancer")
    await run("UPDATE clinical_trials SET metadata = '{\"areas\": \"HIV\"}'::jsonb WHERE trial_id = $1", odd)
    await run("INSERT INTO topics (name, slug, topic_type, plain_summary) VALUES ('HIV', 'hiv', 'theme', 'Our own words')")

    async with PostgresDB.get_pool().acquire() as conn:
        for _ in range(2):  # safe to run again
            await conn.execute(FIRST_TOPICS.read_text(encoding="utf-8"))
        rows = await conn.fetch("SELECT b.block_id::text AS trial, t.slug FROM block_topics b JOIN topics t ON t.id = b.topic_id")
        assert {(r["trial"], r["slug"]) for r in rows} == {(both, "hiv"), (both, "tuberculosis"), (malaria, "malaria")}
        assert await conn.fetchval("SELECT plain_summary FROM topics WHERE slug = 'hiv'") == "Our own words"
        assert await conn.fetchval("SELECT COUNT(*) FROM topics") == 3


async def test_the_first_topics_are_the_ones_of_the_sample_data():
    """seed.py and the migration both add them, for different databases."""
    seed = (MIGRATIONS_DIR.parent / "seed.py").read_text(encoding="utf-8")
    sql = FIRST_TOPICS.read_text(encoding="utf-8")
    facts = [fact for line in sql.splitlines() if line.strip().startswith("'[") for fact in json.loads(line.strip()[1:-2])]
    assert len(facts) == 9 and all(f'"{fact}"' in seed for fact in facts)


async def test_a_members_reviews_and_topics_are_theirs(client):
    ada, topic_id, trial_id = await make_user(client, "ada@example.com"), await topic(), await trial("A trial")
    assert (await client.post(f"{BASE}/topics/{topic_id}/follow", headers=ada["headers"])).status_code < 300
    assert (await client.post(reviews_url(trial_id), headers=ada["headers"], json=review(review_text="Kind nurses"))).status_code == 201

    rows = (await download(client, ada))[0]["data"]
    assert [(r["trial"], r["text"]) for r in rows["Your reviews of trials"]] == [("A trial", "Kind nurses")]
    assert [r["topic"] for r in rows["Topics you follow"]] == ["HIV"]
    assert [(r["about"], r["agreed"]) for r in rows["What you agreed to"]] == [("experience_review", True)]

    # Like a post, the review stays without the name
    async with PostgresDB.get_pool().acquire() as conn:
        await UserModel(conn).anonymize_user(ada["id"])
    assert await run("SELECT COUNT(*) FROM user_topic_interests") == 0
    left = (await client.get(reviews_url(trial_id))).json()["reviews"]
    assert [(r["author_name"], r["review_text"]) for r in left] == [("Deleted User", "Kind nurses")]
