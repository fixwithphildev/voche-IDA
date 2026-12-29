"""Topics, topic links, place codes and the tags on trials and events (migration 009)."""
import json
import re

import asyncpg
import pytest

from app.core.places import COUNTRY_CODES, place_code_for
from app.db.migrate import MIGRATIONS_DIR
from app.db.postgres import PostgresDB
from app.tests.test_clinical_phase2 import trial

MIGRATION = MIGRATIONS_DIR / "009_topics_and_tags.sql"


def test_place_code_for_names_and_codes():
    assert place_code_for("Kenya") == "KE"
    assert place_code_for(" south africa ") == "ZA"
    assert place_code_for("ng") == "NG"
    assert place_code_for("Atlantis") is None and place_code_for(None) is None


def test_schema_and_migration_define_the_same_place_code_function():
    def definition(path):
        sql = path.read_text(encoding="utf-8")
        return re.search(r"CREATE OR REPLACE FUNCTION place_codes_from_countries.*?\$\$;", sql, re.S).group(0)

    assert definition(MIGRATION) == definition(MIGRATIONS_DIR.parent / "schema.sql")


async def test_sql_and_python_use_the_same_country_list(client):
    async with PostgresDB.get_pool().acquire() as conn:
        for name, code in COUNTRY_CODES.items():
            for value in (name, f" {name.upper() if name.isascii() else name} ", code.lower()):
                found = await conn.fetchval("SELECT place_codes_from_countries($1::jsonb)", json.dumps([value]))
                assert found == [code] and place_code_for(value) == code, value


@pytest.mark.parametrize("countries, codes", [
    ('["Uganda", "Atlantis", "Kenya", "uganda", "KE"]', ["UG", "KE"]),
    ('[]', []),
    ('null', []),
    ('{"country": "Kenya"}', []),
    (None, []),
])
async def test_place_codes_keep_order_and_drop_unknown_and_repeats(client, countries, codes):
    async with PostgresDB.get_pool().acquire() as conn:
        assert await conn.fetchval("SELECT place_codes_from_countries($1::jsonb)", countries) == codes


async def test_migration_backfills_trial_place_codes(client):
    trial_id = await trial("Backfill me", countries=("Kenya", "Uganda"))
    async with PostgresDB.get_pool().acquire() as conn:
        # Running the file again backfills the new row, and shows it is safe to run twice
        await conn.execute(MIGRATION.read_text(encoding="utf-8"))
        row = await conn.fetchrow(
            "SELECT place_codes, language, audience, trust_label FROM clinical_trials WHERE trial_id = $1", trial_id
        )
    assert row["place_codes"] == ["KE", "UG"]
    assert (row["language"], row["audience"], row["trust_label"]) == ("en", "patient", "automated_feed")


async def test_block_topics_rejects_unknown_block_type(client):
    async with PostgresDB.get_pool().acquire() as conn:
        topic_id = await conn.fetchval(
            "INSERT INTO topics (name, slug, topic_type, plain_summary) "
            "VALUES ('Malaria', 'malaria', 'condition', 'About malaria.') RETURNING id"
        )
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute(
                "INSERT INTO block_topics (block_type, block_id, topic_id) VALUES ('spaceship', gen_random_uuid(), $1)",
                topic_id,
            )


async def test_sample_data_has_topics_and_trial_place_codes(setup_test_db):
    from app.db.seed import seed_db

    async with PostgresDB.get_pool().acquire() as conn:
        await seed_db(conn)
        topics = await conn.fetch("SELECT slug, topic_type, is_featured, key_facts FROM topics ORDER BY slug")
        assert [t["slug"] for t in topics] == ["hiv", "malaria", "tuberculosis"]
        assert all(t["topic_type"] == "condition" and t["is_featured"] for t in topics)
        assert all(len(json.loads(t["key_facts"])) == 3 for t in topics)
        assert await conn.fetchval(
            "SELECT COUNT(*) FROM clinical_trials WHERE place_codes = '{US,FR,GB}'"
        ) == 5
        # Every trial whose disease area is a topic is linked to it
        assert await conn.fetchval("""
            SELECT COUNT(*) FROM clinical_trials c JOIN topics t ON lower(t.name) = lower(c.disease_area)
            WHERE NOT EXISTS (SELECT 1 FROM block_topics b
                              WHERE b.block_type = 'trial' AND b.block_id = c.trial_id AND b.topic_id = t.id)
        """) == 0
