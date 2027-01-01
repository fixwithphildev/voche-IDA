"""Experience reviews: consent records, averages, flags, the topic hub and moderator decisions (milestone 1.2)."""
import asyncio
import logging
from datetime import date, timedelta

import pytest

from app.db.postgres import PostgresDB
from app.services.moderation_service import score_content
from app.tests.test_clinical_phase2 import trial, user
from app.tests.test_topics import hub, link, run, topic


async def fetch(query, *args):
    async with PostgresDB.get_pool().acquire() as conn:
        return [dict(row) for row in await conn.fetch(query, *args)]


def url(trial_id):
    return f"/api/v1/trials/{trial_id}/reviews"


def review(**values):
    return {"overall_rating": 4, "participation_date": "2025-03-01", "consent": True,
            "about_trial_conduct": True, **values}


async def member(client, email="member@example.com", user_type="patient"):
    headers, user_id = await user(client, email, user_type)
    return headers, str(user_id)


async def post(client, trial_id, headers=None, email="member@example.com", **values):
    if headers is None:
        headers, _ = await member(client, email)
    res = await client.post(url(trial_id), headers=headers, json=review(**values))
    assert res.status_code == 201, res.text
    return res.json()


async def listed(client, trial_id, headers=None, **params):
    res = await client.get(url(trial_id), headers=headers or {}, params=params)
    assert res.status_code == 200, res.text
    return res.json()


async def auto_reports(review_id):
    return await fetch("SELECT * FROM content_reports WHERE target_type = 'experience_review' "
                       "AND target_id = $1 AND source = 'auto_filter'", review_id)


# ---------------------------------------------------------------- reading

async def test_visitor_reads_reviews_and_averages(client):
    trial_id = await trial("A study")
    empty = await listed(client, trial_id)
    assert empty == {"reviews": [], "count": 0, "averages": dict.fromkeys(
        ("communication", "burden", "travel", "support", "overall"))}

    await post(client, trial_id, email="a@example.com", overall_rating=5, communication_rating=4, review_text="First")
    await post(client, trial_id, email="b@example.com", overall_rating=4, communication_rating=5)
    await post(client, trial_id, email="c@example.com", overall_rating=4)
    hidden = await post(client, trial_id, email="d@example.com", overall_rating=1, burden_rating=1)
    await run("UPDATE experience_reviews SET moderation_status = 'hidden' WHERE id = $1", hidden["id"])

    body = await listed(client, trial_id)
    assert body["count"] == 3
    assert body["averages"] == {
        "communication": 4.5, "burden": None, "travel": None, "support": None, "overall": 4.3}
    assert [r["overall_rating"] for r in body["reviews"]] == [4, 4, 5]  # newest first
    assert body["reviews"][2]["review_text"] == "First"
    assert "author_id" not in body["reviews"][0]

    page = await listed(client, trial_id, limit=1, offset=2)
    assert [r["review_text"] for r in page["reviews"]] == ["First"] and page["count"] == 3
    assert (await client.get(url(trial_id), params={"limit": 51})).status_code == 422


async def test_reviews_of_a_draft_or_missing_trial_are_404(client):
    draft = await trial("Not yet", status="Draft")
    headers, _ = await member(client)
    for trial_id in (draft, "00000000-0000-0000-0000-000000000000"):
        assert (await client.get(url(trial_id))).status_code == 404
        assert (await client.post(url(trial_id), headers=headers, json=review())).status_code == 404
    admin, _ = await member(client, "admin@example.com", "admin")
    assert (await client.post(url(draft), headers=admin, json=review())).status_code == 404
    assert await run("SELECT COUNT(*) FROM user_consents") == 0


# ---------------------------------------------------------------- posting

async def test_member_posts_review_with_consent_record(client):
    trial_id = await trial("A study")
    assert (await client.post(url(trial_id), json=review())).status_code in (401, 403)
    headers, user_id = await member(client)
    body = await post(client, trial_id, headers, review_text="  Staff explained each visit.  ",
                      travel_rating=2, language="fr")
    assert body["review_text"] == "Staff explained each visit." and body["travel_rating"] == 2
    assert body["author_name"] == await run("SELECT display_name FROM users WHERE id = $1", user_id)
    assert body["trust_label"] == "lived_experience" and body["participation_date"] == "2025-03-01"
    assert body["enrolled_via_voche"] is False and body["side_effect_flagged"] is False
    stored = (await fetch(
        "SELECT r.language, c.user_id, c.consent_type, c.version, c.granted "
        "FROM experience_reviews r JOIN user_consents c ON c.id = r.consent_id"))[0]
    assert str(stored.pop("user_id")) == user_id
    assert stored == {"language": "fr", "consent_type": "experience_review", "version": "v1", "granted": True}
    assert await auto_reports(body["id"]) == []


async def test_second_review_is_409(client):
    trial_id = await trial("A study")
    headers, _ = await member(client)
    await post(client, trial_id, headers)
    res = await client.post(url(trial_id), headers=headers, json=review(overall_rating=1))
    assert res.status_code == 409, res.text
    assert res.json()["detail"]["error"]["code"] == "ALREADY_REVIEWED"
    assert await run("SELECT COUNT(*) FROM experience_reviews") == 1
    assert await run("SELECT COUNT(*) FROM user_consents") == 1


@pytest.mark.parametrize("change", [
    {"consent": False}, {"consent": None}, {"about_trial_conduct": False}, {"about_trial_conduct": None},
    {"overall_rating": None}, {"overall_rating": 6}, {"support_rating": 0}, {"review_text": "x" * 2001},
    {"participation_date": None}, {"language": "sw"},
])
async def test_invalid_review_is_422(client, change):
    trial_id = await trial("A study")
    headers, _ = await member(client)
    body = {k: v for k, v in review(**change).items() if v is not None}
    res = await client.post(url(trial_id), headers=headers, json=body)
    assert res.status_code == 422, res.text
    assert await run("SELECT COUNT(*) FROM user_consents") == 0


async def test_future_participation_date_is_422(client):
    trial_id = await trial("A study")
    headers, _ = await member(client)
    later = (date.today() + timedelta(days=2)).isoformat()
    res = await client.post(url(trial_id), headers=headers, json=review(participation_date=later))
    assert res.status_code == 422, res.text


async def test_efficacy_claim_is_flagged_as_medical_advice(client):
    trial_id = await trial("A study")
    body = await post(client, trial_id, review_text="this drug cured my HIV, stop your pills")
    [report] = await auto_reports(body["id"])
    assert report["reason"] == "medical_advice" and report["escalation"] == "legal"
    assert report["status"] == "pending" and body["side_effect_flagged"] is False
    assert (await listed(client, trial_id))["count"] == 1  # flagged, never held


@pytest.mark.parametrize("text", [
    "I had a seizure after the second visit",
    # Also advice to others: the side effect must not be lost
    "I had a seizure after the second visit. You should stop your medication. Double your dose.",
])
async def test_side_effect_text_reaches_security_queue(client, text):
    trial_id = await trial("A study")
    body = await post(client, trial_id, review_text=text)
    assert body["side_effect_flagged"] is True
    [report] = await auto_reports(body["id"])
    assert report["escalation"] == "pharmacovigilance" and report["priority"] == "high"
    assert (await listed(client, trial_id))["reviews"][0]["side_effect_flagged"] is True


async def test_advice_not_to_stop_treatment_is_not_flagged(client):
    trial_id = await trial("A study")
    body = await post(client, trial_id,
                      review_text="The nurse told me: never stop your medication. Do not stop your pills.")
    assert await auto_reports(body["id"]) == []


async def test_enrolled_via_voche_mark(client):
    trial_id, other = await trial("A study"), await trial("Another")
    by_id, user_id = await member(client, "id@example.com")
    by_email, _ = await member(client, "mail@example.com")
    referred, referred_id = await member(client, "sent@example.com")
    insert = ("INSERT INTO trial_referrals (trial_id, patient_user_id, patient_email, status) "
              "VALUES ($1, $2, $3, $4)")
    await run(insert, trial_id, user_id, None, "enrolled")
    await run(insert, trial_id, None, "Mail@Example.com", "enrolled")
    await run(insert, trial_id, referred_id, None, "sent")
    assert (await post(client, trial_id, by_id))["enrolled_via_voche"] is True
    # An email address alone does not show who took part
    assert (await post(client, trial_id, by_email))["enrolled_via_voche"] is False
    assert (await post(client, trial_id, referred))["enrolled_via_voche"] is False
    assert (await post(client, other, by_id))["enrolled_via_voche"] is False


async def test_anonymous_review_hides_name(client):
    trial_id = await trial("A study")
    headers, user_id = await member(client)
    body = await post(client, trial_id, headers, is_anonymous_public=True)
    assert body["author_name"] == "Anonymous participant"
    assert (await listed(client, trial_id))["reviews"][0]["author_name"] == "Anonymous participant"

    await run("UPDATE experience_reviews SET is_anonymous_public = FALSE")
    await run("UPDATE users SET display_name = 'Deleted User' WHERE id = $1", user_id)
    assert (await listed(client, trial_id))["reviews"][0]["author_name"] == "Deleted User"


# ---------------------------------------------------------------- topic hub

async def test_hub_shows_reviews_through_their_trial(client):
    topic_id = await topic()
    trial_id, draft = await trial("A study"), await trial("Not yet")
    await link(topic_id, "trial", trial_id)
    await link(topic_id, "trial", draft)
    body = await post(client, trial_id, overall_rating=3, review_text="Clear. " * 100)
    hidden = await post(client, trial_id, email="b@example.com")
    await post(client, draft, email="c@example.com")
    await run("UPDATE experience_reviews SET moderation_status = 'removed' WHERE id = $1", hidden["id"])
    await run("UPDATE clinical_trials SET status = 'Draft' WHERE trial_id = $1", draft)

    section = (await hub(client))["sections"]["reviews"]
    assert section["total"] == 1
    [item] = section["items"]
    assert item["id"] == body["id"] and item["block_type"] == "experience_review"
    assert item["title"] == "Review of A study" and item["url"] == f"/trials/{trial_id}#reviews"
    assert item["summary"] == ("Clear. " * 100)[:200] and item["meta"] == {"overall_rating": 3}
    assert item["trust_label"] == "lived_experience"


# ---------------------------------------------------------------- moderator decisions

async def reported(client, target_type, target_id):
    headers, _ = await member(client, "reporter@example.com")
    res = await client.post("/api/v1/moderation/reports", headers=headers,
                            json={"target_type": target_type, "target_id": target_id, "reason": "other"})
    assert res.status_code == 201, res.text
    report = res.json()
    return str(report.get("data", report)["report_id"])


async def decide(client, report_id, action, **values):
    admin, _ = await member(client, "admin@example.com", "admin")
    return await client.post(f"/api/v1/moderation/reports/{report_id}/decide", headers=admin,
                             json={"action": action, **values})


@pytest.mark.parametrize("action,status", [
    ("hide_content", "hidden"), ("delete_content", "removed"), ("approve_content", "published"),
    ("resolve_report", "published"),
])
async def test_moderator_decides_on_a_review(client, action, status):
    trial_id = await trial("A study")
    body = await post(client, trial_id)
    res = await decide(client, await reported(client, "experience_review", body["id"]), action, reason="Checked")
    assert res.status_code == 200, res.text
    assert res.json()["data"]["content_status"] == status
    assert await run("SELECT moderation_status FROM experience_reviews") == status
    assert (await listed(client, trial_id))["count"] == (1 if status == "published" else 0)
    logged = await fetch("SELECT target_type FROM audit_logs WHERE action = $1", f"moderation.{action}")
    assert [row["target_type"] for row in logged] == ["experience_review"]
    if status != "published":
        notice = await fetch("SELECT title FROM notifications WHERE title LIKE 'Your review%'")
        assert len(notice) == 1


async def test_warning_can_remove_a_review(client):
    trial_id = await trial("A study")
    body = await post(client, trial_id)
    res = await decide(client, await reported(client, "experience_review", body["id"]), "warn_user",
                       reason="Be careful", remove_content=True)
    assert res.status_code == 200, res.text
    assert await run("SELECT moderation_status FROM experience_reviews") == "removed"


@pytest.mark.parametrize("action,status", [
    ("hide_content", "archived"), ("delete_content", "archived"), ("approve_content", "published"),
])
async def test_moderator_decides_on_a_guide(client, action, status):
    guide_id = str(await run(
        "INSERT INTO guides (title, slug, body_markdown) VALUES ('Consent', 'consent-x', 'Words.') RETURNING id"))
    res = await decide(client, await reported(client, "guide", guide_id), action)
    assert res.status_code == 200, res.text
    assert await run("SELECT status FROM guides WHERE id = $1", guide_id) == status


@pytest.mark.parametrize("hidden_as", ["draft", "archived"])
async def test_dismissing_a_report_does_not_publish_a_guide(client, hidden_as):
    guide_id = str(await run(
        "INSERT INTO guides (title, slug, body_markdown) VALUES ('Consent', 'consent-x', 'Words.') RETURNING id"))
    report_id = await reported(client, "guide", guide_id)
    await run("UPDATE guides SET status = $2 WHERE id = $1", guide_id, hidden_as)
    assert (await decide(client, report_id, "approve_content")).status_code == 200
    assert await run("SELECT status FROM guides WHERE id = $1", guide_id) == hidden_as
    assert await fetch("SELECT 1 FROM notifications WHERE title LIKE 'Your guide%'") == []


@pytest.mark.parametrize("text", [
    "I had a great time after the first visit",
    "I had my travel repaid after the second visit",
])
def test_an_ordinary_visit_is_not_a_side_effect(text):
    assert score_content(text).matches == []


@pytest.mark.parametrize("text", [
    "You will not be asked to stop your treatment",
    "The form says you do not have to stop your treatment",
    "They never ask you to stop your medication",
    "I had no headaches after the first visit",
    "I had my blood taken for the fever study after the first visit",
    "I had a great time at the clinic",
    "the nurse explained the side effects clearly",
])
def test_ordinary_trial_wording_is_not_flagged(text):
    assert score_content(text).matches == []


@pytest.mark.parametrize("text,category", [
    ("this drug cured my HIV, stop your pills", "medical_advice"),
    ("Stop your medication. It is not needed.", "medical_advice"),
    ("Please stop your pills", "medical_advice"),
    ("I had a seizure after the second visit", "side_effect"),
    ("I had a really bad headache after the first visit", "side_effect"),
    ("I had a high fever after the second visit", "side_effect"),
    ("I had two seizures after the second visit", "side_effect"),
    ("I got a very bad skin rash after the first injection", "side_effect"),
    ("I had terrible stomach pain and vomiting after the first dose", "side_effect"),
    ("I had constant headaches after the first visit", "side_effect"),
    ("I had such bad dizziness after the first visit", "side_effect"),
    ("I've had a seizure after the second visit", "side_effect"),
    ("this cured me stop your pills", "medical_advice"),
    ("My advice is stop your pills", "medical_advice"),
    ("I say stop your ARVs", "medical_advice"),
    ("so stop your pills", "medical_advice"),
    ("and stop your pills", "medical_advice"),
    ("- stop your pills", "medical_advice"),
    ('"stop your pills"', "medical_advice"),
    ("Do not listen to them - stop your pills", "medical_advice"),
    ("You should stop your pills", "medical_advice"),
    ("stop taking your ARVs and try this instead", "medical_advice"),
    ("Don't take your medication, it is poison", "medical_advice"),
])
def test_advice_and_side_effects_are_still_flagged(text, category):
    assert score_content(text).category == category


async def test_review_is_kept_when_flagging_fails(client, monkeypatch, caplog):
    async def broken(*args, **kwargs):
        raise RuntimeError("queue unavailable")

    monkeypatch.setattr("app.api.v1.clinical.flag_text", broken)
    trial_id = await trial("A study")
    with caplog.at_level(logging.ERROR):
        body = await post(client, trial_id, review_text="I had a seizure after the second visit")
    assert await run("SELECT COUNT(*) FROM experience_reviews") == 1
    assert body["id"] in caplog.text


async def test_concurrent_submits_save_one_review(client):
    trial_id = await trial("A study")
    headers, _ = await member(client)
    answers = await asyncio.gather(*(client.post(url(trial_id), headers=headers, json=review()) for _ in range(4)))
    assert sorted(res.status_code for res in answers) == [201, 409, 409, 409]
    assert await run("SELECT COUNT(*) FROM experience_reviews") == 1
    assert await run("SELECT COUNT(*) FROM user_consents") == 1
