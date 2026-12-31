"""The invented trials say that they are samples, and no real trial is taken for one (migration 057)."""
from pathlib import Path

import pytest

from app.db import seed
from app.db.postgres import PostgresDB

pytestmark = pytest.mark.anyio

TRIALS = "/api/v1/trials"
MIGRATION = Path(__file__).resolve().parents[1] / "db" / "migrations" / "057_sample_trials.sql"
INVENTED = {
    "NCT00000001": "Breast Cancer Advanced Study",
    "NCT00000002": "Type 2 Diabetes Insulin Trial",
    "NCT00000003": "Lung Cancer Early Detection",
    "NCT00000004": "Alzheimer's Prevention Study",
    "NCT00000005": "Cardiovascular Risk Reduction",
}


async def sql(query, *args, fetch="execute"):
    async with PostgresDB.get_pool().acquire() as conn:
        return await getattr(conn, fetch)(query, *args)


async def add(nct_id, title, source="manual"):
    await sql(
        """INSERT INTO clinical_trials (nct_id, title, summary, disease_area, phase, status, sponsor, contact, sync_source, metadata)
           VALUES ($1, $2, 'About the trial.', 'Malaria', 'Phase 3', 'Recruiting', 'Sponsor', 'team@example.com', $3, '{"tags": ["a"]}')""",
        nct_id, title, source,
    )


async def test_the_invented_trials_are_marked_once_and_the_others_are_left_alone(client):
    for nct_id, title in INVENTED.items():
        await add(nct_id, title)
    await add("NCT04999999", "Lung Cancer Early Detection", "clinicaltrials_gov")
    await add(None, "Breast Cancer Advanced Study")  # a trial of VOCHE itself with the same name

    for _ in range(2):  # a second run changes nothing
        await sql(MIGRATION.read_text(encoding="utf-8"))

    marked = await sql("SELECT * FROM clinical_trials WHERE title LIKE 'Sample: %' ORDER BY nct_id", fetch="fetch")
    assert {r["nct_id"]: r["title"] for r in marked} == {n: f"Sample: {t}" for n, t in INVENTED.items()}
    for r in marked:
        assert r["summary"] == "This is not a real trial. It is an example for trying out VOCHE. About the trial."
        assert r["contact"] is None
        assert '"sample": true' in r["metadata"] and '"tags"' in r["metadata"]
    others = await sql("SELECT summary, contact FROM clinical_trials WHERE title NOT LIKE 'Sample: %'", fetch="fetch")
    assert [tuple(r) for r in others] == [("About the trial.", "team@example.com")] * 2

    # What visitors see
    found = (await client.get(TRIALS, params={"keyword": "sample"})).json()
    assert found["total"] == 5
    assert all(t["title"].startswith("Sample: ") and t["summary"].startswith("This is not a real trial.") for t in found["items"])


def test_the_sample_data_for_new_databases_is_marked_too():
    text = Path(seed.__file__).read_text(encoding="utf-8")
    for nct_id, title in INVENTED.items():
        trial = text[text.index(f'"{nct_id}"'):].split('"nct_id"')[0].split("trial_ids = []")[0]
        assert f'"title": "Sample: {title}"' in trial
        assert '"summary": SAMPLE + ' in trial and '"sample": True' in trial and '"contact"' not in trial
