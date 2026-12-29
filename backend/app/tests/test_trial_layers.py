"""Trial layer fields, guides, consent records and experience reviews (migration 010)."""
import asyncpg
import pytest

from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_clinical_phase2 import trial, user

MIGRATION = MIGRATIONS_DIR / "010_trial_layers_guides_reviews.sql"
RATINGS = ("communication_rating", "burden_rating", "travel_rating", "support_rating", "overall_rating")
HIV_TRIAL = "Sample: HIV Long-Acting Prevention Study"


async def review(conn, trial_id, author_id, **values):
    consent_id = await conn.fetchval(
        "INSERT INTO user_consents (user_id, consent_type, version, granted) "
        "VALUES ($1, 'experience_review', 'v1', TRUE) RETURNING id",
        author_id,
    )
    row = {"trial_id": trial_id, "author_id": author_id, "consent_id": consent_id, "overall_rating": 4,
           "review_text": "Visits started on time.", **values}
    marks = ", ".join(f"${n}" for n in range(1, len(row) + 1))
    return str(await conn.fetchval(
        f"INSERT INTO experience_reviews ({', '.join(row)}) VALUES ({marks}) RETURNING id", *row.values(),
    ))


async def guide(conn, slug, status="published", author_id=None):
    return str(await conn.fetchval(
        "INSERT INTO guides (title, slug, body_markdown, status, created_by) "
        "VALUES ('A guide', $1, 'Plain words.', $2, $3) RETURNING id",
        slug, status, author_id,
    ))


@pytest.mark.parametrize("column", RATINGS)
@pytest.mark.parametrize("rating", [0, 6])
async def test_review_ratings_must_be_1_to_5(client, column, rating):
    _, member = await user(client, "rater@example.com")
    trial_id = await trial("Rated")
    async with PostgresDB.get_pool().acquire() as conn:
        with pytest.raises(asyncpg.CheckViolationError):
            await review(conn, trial_id, member, **{column: rating})


async def test_one_review_per_member_per_trial(client):
    _, member = await user(client, "twice@example.com")
    first, second = await trial("First"), await trial("Second")
    async with PostgresDB.get_pool().acquire() as conn:
        await review(conn, first, member)
        await review(conn, second, member)
        with pytest.raises(asyncpg.UniqueViolationError):
            await review(conn, first, member)


async def test_migration_runs_twice_and_new_rows_get_defaults(client):
    _, member = await user(client, "defaults@example.com")
    trial_id = await trial("Defaults")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        assert await conn.fetchval(
            "SELECT registry_source FROM clinical_trials WHERE trial_id = $1", trial_id) == "manual"
        guide_id = await guide(conn, "defaults")
        await conn.execute("INSERT INTO trial_guides (trial_id, guide_id) VALUES ($1, $2)", trial_id, guide_id)
        g = await conn.fetchrow("SELECT * FROM guides WHERE id = $1", guide_id)
        assert (g["language"], g["audience"], g["trust_label"], g["place_codes"]) == (
            "en", "patient", "expert_reviewed", [])
        r = await conn.fetchrow("SELECT * FROM experience_reviews WHERE id = $1",
                                await review(conn, trial_id, member))
        assert (r["moderation_status"], r["trust_label"], r["audience"], r["enrolled_via_voche"]) == (
            "published", "lived_experience", "patient", False)


async def test_migration_adds_the_universal_guides_to_an_existing_database(client):
    async with PostgresDB.get_pool().acquire() as conn:
        for _ in range(2):
            await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        guides = await conn.fetch("SELECT * FROM guides ORDER BY slug")
    assert [g["slug"] for g in guides] == ["informed-consent", "participant-rights", "placebo", "questions-to-ask"]
    for g in guides:
        assert g["is_universal_trial_guide"] and g["status"] == "published" and g["last_reviewed_at"]
        assert (g["reading_time_mins"], g["language"], g["audience"], g["trust_label"]) == (
            3, "en", "patient", "expert_reviewed")


async def test_migration_marks_synced_trials_with_their_registry(client):
    synced, manual, chosen = await trial("Synced"), await trial("Manual"), await trial("Chosen")
    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(
            "UPDATE clinical_trials SET sync_source = 'clinicaltrials_gov' WHERE trial_id = ANY($1::uuid[])",
            [synced, chosen],
        )
        await conn.execute("UPDATE clinical_trials SET registry_source = 'ctis' WHERE trial_id = $1", chosen)
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        sources = [await conn.fetchval("SELECT registry_source FROM clinical_trials WHERE trial_id = $1", t)
                   for t in (synced, manual, chosen)]
    assert sources == ["clinicaltrials_gov", "manual", "ctis"]


async def test_guide_and_review_are_reportable(client):
    author_headers, author = await user(client, "author@example.com")
    reader, _ = await user(client, "reader@example.com")
    admin, _ = await user(client, "admin@example.com", user_type="admin")
    trial_id = await trial("Reviewed trial")
    async with PostgresDB.get_pool().acquire() as conn:
        guide_id = await guide(conn, "a-guide", author_id=author)
        review_id = await review(conn, trial_id, author)

    for target_type, target_id in (("guide", guide_id), ("experience_review", review_id)):
        res = await client.post("/api/v1/moderation/reports", headers=reader,
                                json={"target_type": target_type, "target_id": target_id, "reason": "spam"})
        assert res.status_code == 201, res.text

    res = await client.get("/api/v1/moderation/queue", headers=admin)
    found = {i["target_type"]: (i["target_title"], i["target_link"], i["current_content"])
             for i in res.json()["data"]}
    assert found == {
        "guide": ("A guide", "/guides/a-guide", "Plain words."),
        "experience_review": ("Review of Reviewed trial", f"/trials/{trial_id}#reviews", "Visits started on time."),
    }


async def test_unpublished_guides_and_hidden_reviews_cannot_be_reported(client):
    _, author = await user(client, "writer@example.com")
    reader, _ = await user(client, "visitor@example.com")
    trial_id = await trial("Hidden review")
    async with PostgresDB.get_pool().acquire() as conn:
        targets = [("guide", await guide(conn, "draft", "draft")),
                   ("guide", await guide(conn, "old", "archived")),
                   ("experience_review", await review(conn, trial_id, author, moderation_status="hidden"))]
    for target_type, target_id in targets:
        res = await client.post("/api/v1/moderation/reports", headers=reader,
                                json={"target_type": target_type, "target_id": target_id, "reason": "spam"})
        assert res.status_code == 404, res.text


async def test_sample_data_has_universal_guides_and_hiv_reviews(setup_test_db):
    from app.db.seed import seed_db

    async with PostgresDB.get_pool().acquire() as conn:
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))  # as on a new database: migrations, then seed
        await seed_db(conn)
        guides = await conn.fetch("SELECT * FROM guides ORDER BY slug")
        assert [g["slug"] for g in guides] == [
            "informed-consent", "participant-rights", "placebo", "questions-to-ask"]
        for g in guides:
            assert g["is_universal_trial_guide"] and g["status"] == "published" and g["last_reviewed_at"]
            assert (g["language"], g["audience"], g["trust_label"]) == ("en", "patient", "expert_reviewed")
            assert 3 <= g["reading_time_mins"] <= 5
            assert 250 <= len(g["body_markdown"].split()) <= 450, g["slug"]
            assert "health worker" in g["body_markdown"].strip().splitlines()[-1]
        assert await conn.fetchval("""
            SELECT COUNT(*) FROM guide_reviewers r JOIN users u ON u.id = r.user_id
            WHERE u.is_verified AND u.user_type = 'healthcare_professional'
        """) == 4
        assert await conn.fetchval("SELECT COUNT(*) FROM trial_guides") == 0

        reviews = await conn.fetch("""
            SELECT r.*, c.title, u.user_type, uc.user_id AS consenter, uc.consent_type, uc.version, uc.granted
            FROM experience_reviews r
            JOIN clinical_trials c USING (trial_id)
            JOIN users u ON u.id = r.author_id
            JOIN user_consents uc ON uc.id = r.consent_id
        """)
        assert len(reviews) == 3 and len({r["author_id"] for r in reviews}) == 3
        for r in reviews:
            assert (r["title"], r["user_type"], r["moderation_status"]) == (HIV_TRIAL, "patient", "published")
            assert (r["consenter"], r["consent_type"], r["version"], r["granted"]) == (
                r["author_id"], "experience_review", "v1", True)
            assert r["participation_date"] < r["created_at"].date() and r["review_text"]
        assert sum(r["is_anonymous_public"] for r in reviews) == 1
