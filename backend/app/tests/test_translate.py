"""DeepL translation of block text: cache, safe fallback and visibility (milestone 1.3). No network."""
import json
import logging

import httpx
import pytest

from app.core.config import settings
from app.db.postgres import PostgresDB
from app.tests.test_clinical_phase2 import trial, user
from app.tests.test_topics import run, topic

API = "/api/v1/translate"
KEY = "test-deepl-key"


class DeepL:
    """Stands in for api-free.deepl.com. `failure` is a status code or an exception to raise."""

    def __init__(self):
        self.calls = []
        self.failure = None
        self.body = None  # raw response text, sent instead of the usual answer
        self.detected = "EN"  # what DeepL says the source language is
        self.held = []  # database connections in use at the time of each call

    def answer(self, url, kwargs):
        self.calls.append(kwargs)
        pool = PostgresDB.get_pool()
        self.held.append(pool.get_size() - pool.get_idle_size())
        if isinstance(self.failure, Exception):
            raise self.failure
        request = httpx.Request("POST", url)
        if self.failure:
            return httpx.Response(self.failure, request=request)
        if self.body is not None:
            return httpx.Response(200, request=request, text=self.body)
        data = kwargs["data"]
        return httpx.Response(200, request=request, json={"translations": [
            {"text": f"{data['target_lang']}:{text}", "detected_source_language": self.detected}
            for text in data["text"]
        ]})


@pytest.fixture
def deepl(monkeypatch):
    fake = DeepL()
    real_post = httpx.AsyncClient.post

    # The test client is an httpx client too, so only calls to DeepL are answered here
    async def post(self, url, *args, **kwargs):
        if str(url) == settings.deepl_api_url:
            return fake.answer(str(url), kwargs)
        return await real_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(settings, "deepl_api_key", KEY)
    return fake


async def guide(status="published", title="Consent", body="Plain words.", language="en"):
    return str(await run(
        "INSERT INTO guides (title, slug, body_markdown, reading_time_mins, status, language) "
        "VALUES ($1, $2, $3, 1, $4, $5) RETURNING id",
        title, f"{title.lower()}-{status}", body, status, language,
    ))


async def get(client, source_table, source_id, lang="fr"):
    return await client.get(API, params={"source_table": source_table, "source_id": source_id, "lang": lang})


async def fields(client, source_table, source_id, lang="fr"):
    res = await get(client, source_table, source_id, lang)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["source_table"], body["source_id"], body["lang"]) == (source_table, source_id, lang)
    return body["fields"]


def original(text, source_lang="en"):
    return {"text": text, "translated": False, "source_lang": source_lang}


def translated(text, source_lang="en"):
    return {"text": text, "translated": True, "source_lang": source_lang}


# ---------------------------------------------------------------- translating and caching

async def test_translates_in_one_request(client, deepl):
    guide_id = await guide()
    assert await fields(client, "guides", guide_id) == {
        "title": translated("FR:Consent"), "body_markdown": translated("FR:Plain words."),
    }
    [call] = deepl.calls
    assert call["data"] == {"text": ["Consent", "Plain words."], "source_lang": "EN", "target_lang": "FR"}
    assert call["headers"] == {"Authorization": f"DeepL-Auth-Key {KEY}"}


async def test_english_target_is_en_gb(client, deepl):
    guide_id = await guide(language="fr")
    assert (await fields(client, "guides", guide_id, "en"))["title"] == translated("EN-GB:Consent", "fr")
    assert deepl.calls[0]["data"]["source_lang"] == "FR"


async def test_translation_is_cached(client, deepl):
    guide_id = await guide()
    first = await fields(client, "guides", guide_id)
    assert await fields(client, "guides", guide_id) == first
    assert len(deepl.calls) == 1


async def test_changed_source_retranslates(client, deepl):
    guide_id = await guide()
    await fields(client, "guides", guide_id)
    await run("UPDATE guides SET body_markdown = 'New words.' WHERE id = $1", guide_id)
    assert (await fields(client, "guides", guide_id))["body_markdown"] == translated("FR:New words.")
    assert deepl.calls[1]["data"]["text"] == ["New words."]
    assert await run("SELECT COUNT(*) FROM translations_cache") == 2


async def test_no_key_returns_original(client, deepl, monkeypatch):
    monkeypatch.setattr(settings, "deepl_api_key", "")
    guide_id = await guide()
    assert (await fields(client, "guides", guide_id))["title"] == original("Consent")
    assert not deepl.calls
    assert await run("SELECT COUNT(*) FROM translations_cache") == 0


async def test_same_language_skips_deepl(client, deepl):
    guide_id = await guide(language="fr")
    assert (await fields(client, "guides", guide_id))["title"] == original("Consent", "fr")
    assert not deepl.calls


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("slow"), 456, 429, 503, ValueError(KEY)])
async def test_deepl_errors_fall_back(client, deepl, caplog, failure):
    guide_id = await guide()
    deepl.failure = failure
    with caplog.at_level(logging.WARNING):
        assert await fields(client, "guides", guide_id) == {
            "title": original("Consent"), "body_markdown": original("Plain words."),
        }
    assert "DeepL" in caplog.text and KEY not in caplog.text
    assert await run("SELECT COUNT(*) FROM translations_cache") == 0


async def test_no_database_connection_is_held_while_deepl_is_called(client, deepl):
    await fields(client, "guides", await guide())
    assert deepl.held == [0]


@pytest.mark.parametrize("body", [
    "<html>Bad gateway</html>",
    '{"translations": [',
    '{"translations": [{"text": "Only one"}]}',
    '{"translations": [{"text": null}, {"text": "Two"}]}',
    '{"translations": [{"text": 1}, {"text": "Two"}]}',
])
async def test_unusable_answers_fall_back_and_are_not_cached(client, deepl, body):
    guide_id = await guide()
    deepl.body = body
    assert await fields(client, "guides", guide_id) == {
        "title": original("Consent"), "body_markdown": original("Plain words."),
    }
    assert len(deepl.calls) == 1
    assert await run("SELECT COUNT(*) FROM translations_cache") == 0


# ---------------------------------------------------------------- each block, visible rows only

async def test_topic_key_facts_come_back_as_a_list(client, deepl):
    topic_id = await topic()
    await run("UPDATE topics SET key_facts = $2::jsonb WHERE id = $1", topic_id, json.dumps(["One", "Two"]))
    assert await fields(client, "topics", topic_id) == {
        "plain_summary": translated("FR:About it."), "key_facts": translated(["FR:One", "FR:Two"]),
    }
    assert len(deepl.calls) == 1

    # One new fact fails to translate: the list is shown in one language, the original
    await run("UPDATE topics SET key_facts = $2::jsonb WHERE id = $1", topic_id, json.dumps(["One", "Three"]))
    deepl.failure = 503
    result = await fields(client, "topics", topic_id)
    assert result["key_facts"] == original(["One", "Three"])
    assert result["plain_summary"] == translated("FR:About it.")


async def test_trial_layers_and_draft_trials(client, deepl):
    trial_id = await trial("Study")
    await run("UPDATE clinical_trials SET plain_summary = 'Summary', visits_and_time = 'Two visits', "
              "language = 'es' WHERE trial_id = $1", trial_id)
    # Layers nobody has written are left out
    assert await fields(client, "clinical_trials", trial_id) == {
        "plain_summary": translated("FR:Summary", "es"),
        "visits_and_time": translated("FR:Two visits", "es"),
    }
    draft = await trial("Secret", status="Draft")
    await run("UPDATE clinical_trials SET plain_summary = 'Secret' WHERE trial_id = $1", draft)
    assert (await get(client, "clinical_trials", draft)).status_code == 404
    assert len(deepl.calls) == 1


@pytest.mark.parametrize("status", ["draft", "archived"])
async def test_hidden_guide_is_404(client, deepl, status):
    guide_id = await guide(status)
    assert (await get(client, "guides", guide_id)).status_code == 404
    assert not deepl.calls


async def review(client, text="Kind staff."):
    """A published review on a visible trial, tagged 'en' as the form leaves it."""
    _, author = await user(client, "member@example.com")
    trial_id = await trial("Study")
    consent = await run("INSERT INTO user_consents (user_id, consent_type, version, granted) "
                        "VALUES ($1, 'experience_review', 'v1', TRUE) RETURNING id", author)
    return trial_id, str(await run(
        "INSERT INTO experience_reviews (trial_id, author_id, consent_id, overall_rating, review_text, "
        "participation_date) VALUES ($1, $2, $3, 4, $4, '2025-03-01') RETURNING id",
        trial_id, author, consent, text,
    ))


async def test_review_language_is_detected_not_read_from_its_tag(client, deepl):
    _, review_id = await review(client, "Personnel aimable.")
    deepl.detected = "FR"
    # Tagged 'en', asked for in English: still sent, with no source language
    expected = {"review_text": translated("EN-GB:Personnel aimable.", "fr")}
    assert await fields(client, "experience_reviews", review_id, "en") == expected
    assert deepl.calls[0]["data"] == {"text": ["Personnel aimable."], "target_lang": "EN-GB"}
    # The cache remembers the detected language
    assert await fields(client, "experience_reviews", review_id, "en") == expected
    assert len(deepl.calls) == 1


async def test_review_already_in_the_target_language_stays_original(client, deepl):
    _, review_id = await review(client, "Personnel aimable.")
    deepl.detected = "FR"
    expected = {"review_text": original("Personnel aimable.", "fr")}
    assert await fields(client, "experience_reviews", review_id) == expected
    assert await fields(client, "experience_reviews", review_id) == expected
    assert len(deepl.calls) == 1


async def test_review_without_a_detected_language_is_not_cached(client, deepl):
    _, review_id = await review(client)
    deepl.body = '{"translations": [{"text": "Personnel aimable."}]}'
    assert await fields(client, "experience_reviews", review_id) == {"review_text": original("Kind staff.")}
    assert await run("SELECT COUNT(*) FROM translations_cache") == 0


async def test_reviews_only_when_published_on_a_visible_trial(client, deepl):
    trial_id, review_id = await review(client)
    assert await fields(client, "experience_reviews", review_id) == {"review_text": translated("FR:Kind staff.")}

    await run("UPDATE clinical_trials SET status = 'Draft' WHERE trial_id = $1", trial_id)
    assert (await get(client, "experience_reviews", review_id)).status_code == 404
    await run("UPDATE clinical_trials SET status = 'Recruiting' WHERE trial_id = $1", trial_id)
    await run("UPDATE experience_reviews SET moderation_status = 'hidden' WHERE id = $1", review_id)
    assert (await get(client, "experience_reviews", review_id)).status_code == 404


@pytest.mark.parametrize("source_table", ["topics", "clinical_trials", "guides", "experience_reviews"])
async def test_missing_row_is_404(client, deepl, source_table):
    assert (await get(client, source_table, "00000000-0000-0000-0000-000000000000")).status_code == 404


@pytest.mark.parametrize("values", [
    {"source_table": "users"}, {"source_id": "1"}, {"lang": "de"}, {"lang": "fr; --"},
])
async def test_bad_parameters_are_422(client, deepl, values):
    params = {"source_table": "guides", "source_id": "00000000-0000-0000-0000-000000000000", "lang": "fr"}
    assert (await client.get(API, params={**params, **values})).status_code == 422
    assert not deepl.calls
