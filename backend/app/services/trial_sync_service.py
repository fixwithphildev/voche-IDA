"""
Trial sync and alert matching.

- run_sync(): reads the open studies of every source for the configured conditions, stores them in
  clinical_trials (+ trial_sites) by nct_id, follows up the ones that are no longer open, and records
  the run in trial_sync_logs.
- TrialSource: where trials come from. Today that is ClinicalTrials.gov; another one is a new entry in
  active_sources().
- notify_matches(): when trials are new or become Recruiting, notifies users whose trial_alerts or profile
  interests match. Each user hears about a trial once, and gets one notification per run.
"""
import json
import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

import httpx

from app.core.config import settings
from app.db.postgres import PostgresDB
from app.models.clinical_model import COUNTRY_NAMES, area_matches
from app.schemas.notification import NotificationType
from app.services.email import EmailService
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

CT_API_URL = "https://clinicaltrials.gov/api/v2/studies"
PAGE_SIZE = 200
# Only what normalize() reads: whole records are many times larger, and the server has little memory
FIELDS = ",".join([
    "NCTId", "BriefTitle", "OverallStatus", "StartDate", "CompletionDate", "BriefSummary", "Condition", "Phase",
    "EnrollmentCount", "LeadSponsorName", "EligibilityCriteria", "MinimumAge", "MaximumAge", "Sex",
    "LocationFacility", "LocationCity", "LocationCountry", "LocationStatus",
])
IDS_PER_REQUEST = 100
MAX_SITES_PER_TRIAL = 25
SYNC_LOCK_ID = 74210301  # pg advisory lock: only one sync at a time across all API processes

STATUS_MAP = {
    "NOT_YET_RECRUITING": "Not yet recruiting",
    "RECRUITING": "Recruiting",
    "ENROLLING_BY_INVITATION": "Active",
    "ACTIVE_NOT_RECRUITING": "Active",
    "COMPLETED": "Completed",
    "SUSPENDED": "Suspended",
    "TERMINATED": "Terminated",
    "WITHDRAWN": "Terminated",
    "UNKNOWN": "Completed",  # past its end date, and nobody has updated the register for two years
}
PHASE_MAP = {"EARLY_PHASE1": "Phase 1", "PHASE1": "Phase 1", "PHASE2": "Phase 2", "PHASE3": "Phase 3", "PHASE4": "Phase 4"}

Record = Dict[str, Any]  # what normalize() returns


@dataclass(frozen=True)
class TrialSource:
    """
    Somewhere VOCHE reads trials from. Both functions return the record that normalize() describes, or None
    for a study that does not fit. When two sources have the same study number, the first source is used.
    """
    name: str  # stored in clinical_trials.sync_source and registry_source. The database knows the names (check_trial_registry_source)
    open_trials: Callable[[str], Awaitable[List[Optional[Record]]]]  # for one condition, such as "HIV"
    by_ids: Callable[[List[str]], Awaitable[List[Optional[Record]]]]  # study numbers, whatever their status


# ---------------------------------------------------------------- normalization

def parse_age(text: Optional[str]) -> Optional[int]:
    """'18 Years' -> 18, '6 Months' -> 0, 'N/A' or None -> None."""
    m = re.match(r"\s*(\d+)\s*(\w+)", text or "")
    if not m:
        return None
    value, unit = int(m.group(1)), m.group(2).lower()
    return value if unit.startswith("year") else 0


def parse_date(text: Optional[str]) -> Optional[date]:
    """ClinicalTrials.gov dates are 'YYYY-MM' or 'YYYY-MM-DD'."""
    if not text:
        return None
    parts = text.split("-")
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]) if len(parts) > 2 else 1)
    except (ValueError, IndexError):
        return None


def tidy(text: Optional[str]) -> Optional[str]:
    """The register writes "\\>= 18" and "* " for a list; people read ">= 18" and a bullet."""
    if not text:
        return text
    return re.sub(r"^(\s*)\* +", r"\1• ", re.sub(r"\\([^\w\s])", r"\1", text), flags=re.M)


def normalize(study: Dict[str, Any]) -> Optional[Record]:
    """Map one API v2 study to our columns. None when it cannot fit our schema (no phase, unknown status)."""
    p = study.get("protocolSection", {})
    ident, status_mod = p.get("identificationModule", {}), p.get("statusModule", {})
    design, elig = p.get("designModule", {}), p.get("eligibilityModule", {})
    conditions = p.get("conditionsModule", {}).get("conditions") or []

    nct_id, title = ident.get("nctId"), ident.get("briefTitle")
    status = STATUS_MAP.get(status_mod.get("overallStatus"))
    phases = [PHASE_MAP[ph] for ph in design.get("phases") or [] if ph in PHASE_MAP]
    if not (nct_id and title and status and phases and conditions):
        return None

    locations = p.get("contactsLocationsModule", {}).get("locations") or []
    sites = []
    for loc in locations:
        if loc.get("city") and loc.get("country"):
            sites.append({
                "site_name": (loc.get("facility") or loc["city"])[:255],
                "city": loc["city"][:100],
                "country": loc["country"][:100],
                "is_recruiting": loc.get("status", "RECRUITING") == "RECRUITING",
            })
        if len(sites) == MAX_SITES_PER_TRIAL:
            break

    rules = {
        "min_age": parse_age(elig.get("minimumAge")),
        "max_age": parse_age(elig.get("maximumAge")),
        "gender": (elig.get("sex") or "ALL").lower(),
        "conditions": conditions,
        "inclusion_list": [],
        "exclusion_list": [],
    }
    return {
        "nct_id": nct_id,
        "title": title[:500],
        "summary": tidy(p.get("descriptionModule", {}).get("briefSummary")),
        "disease_area": conditions[0][:255],
        "phase": max(phases),  # combined phases such as PHASE1/PHASE2 are filed under the later one
        "status": status,
        "sponsor": (p.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name") or "Unknown")[:255],
        "countries": sorted({loc["country"][:100] for loc in locations if loc.get("country")}),  # of all sites, not only the first ones
        "eligibility_criteria": tidy(elig.get("eligibilityCriteria")),
        "eligibility_rules": {k: v for k, v in rules.items() if v is not None},
        "start_date": parse_date(status_mod.get("startDateStruct", {}).get("date")),
        "estimated_completion": parse_date(status_mod.get("completionDateStruct", {}).get("date")),
        "max_enrollment": design.get("enrollmentInfo", {}).get("count"),
        "metadata": {"source_name": "ClinicalTrials.gov", "source_url": f"https://clinicaltrials.gov/study/{nct_id}"},
        "sites": sites,
    }


# ---------------------------------------------------------------- fetching

async def fetch_from_clinicaltrials_gov(condition: str) -> List[Dict[str, Any]]:
    """Recruiting / not-yet-recruiting studies for one condition, up to the configured cap."""
    studies: List[Dict[str, Any]] = []
    params = {
        "query.cond": condition,
        "filter.overallStatus": "RECRUITING,NOT_YET_RECRUITING",
        "fields": FIELDS,
        "pageSize": PAGE_SIZE,
        "format": "json",
    }
    async with httpx.AsyncClient(timeout=60) as client:
        while len(studies) < settings.trial_sync_max_per_condition:
            res = await client.get(CT_API_URL, params=params)
            res.raise_for_status()
            data = res.json()
            studies.extend(data.get("studies", []))
            if not data.get("nextPageToken"):
                break
            params["pageToken"] = data["nextPageToken"]
        else:
            logger.warning(f"Trial sync: more than {settings.trial_sync_max_per_condition} studies for {condition}, the rest is left out")
    return studies[: settings.trial_sync_max_per_condition]


async def fetch_by_nct_ids(nct_ids: List[str]) -> List[Dict[str, Any]]:
    """The same studies whatever their status, to see what became of the ones that are no longer open."""
    studies: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=60) as client:
        for start in range(0, len(nct_ids), IDS_PER_REQUEST):
            batch = nct_ids[start:start + IDS_PER_REQUEST]
            res = await client.get(CT_API_URL, params={
                "filter.ids": ",".join(batch), "fields": FIELDS, "pageSize": IDS_PER_REQUEST, "format": "json",
            })
            res.raise_for_status()
            studies.extend(res.json().get("studies", []))
    return studies


async def _open_in_register(condition: str) -> List[Optional[Record]]:
    return [normalize(study) for study in await fetch_from_clinicaltrials_gov(condition)]


async def _register_by_ids(nct_ids: List[str]) -> List[Optional[Record]]:
    return [normalize(study) for study in await fetch_by_nct_ids(nct_ids)]


def active_sources() -> List[TrialSource]:
    return [TrialSource("clinicaltrials_gov", _open_in_register, _register_by_ids)]


# ---------------------------------------------------------------- storing

async def upsert_trial(conn, t: Record, source: str) -> Dict[str, Any]:
    """Insert or update by nct_id and replace its sites. Returns {trial_id, inserted, became_recruiting}."""
    async with conn.transaction():
        previous = await conn.fetchval("SELECT status FROM clinical_trials WHERE nct_id = $1", t["nct_id"])
        row = await conn.fetchrow(
            """
            INSERT INTO clinical_trials (
                nct_id, title, summary, disease_area, phase, status, sponsor, countries,
                eligibility_criteria, eligibility_rules, start_date, estimated_completion,
                max_enrollment, metadata, sync_source, registry_source, last_synced_at, last_updated
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $10::jsonb, $11, $12, $13, $14::jsonb,
                    $15, $15, NOW(), NOW())
            ON CONFLICT (nct_id) DO UPDATE SET
                title = EXCLUDED.title, summary = EXCLUDED.summary, disease_area = EXCLUDED.disease_area,
                phase = EXCLUDED.phase, status = EXCLUDED.status, sponsor = EXCLUDED.sponsor,
                countries = EXCLUDED.countries, eligibility_criteria = EXCLUDED.eligibility_criteria,
                eligibility_rules = EXCLUDED.eligibility_rules, start_date = EXCLUDED.start_date,
                estimated_completion = EXCLUDED.estimated_completion, max_enrollment = EXCLUDED.max_enrollment,
                metadata = clinical_trials.metadata || EXCLUDED.metadata,
                sync_source = EXCLUDED.sync_source, registry_source = EXCLUDED.registry_source,
                last_synced_at = NOW(), last_updated = NOW()
            RETURNING trial_id
            """,
            t["nct_id"], t["title"], t["summary"], t["disease_area"], t["phase"], t["status"], t["sponsor"],
            json.dumps(t["countries"]), t["eligibility_criteria"], json.dumps(t["eligibility_rules"]),
            t["start_date"], t["estimated_completion"], t["max_enrollment"], json.dumps(t["metadata"]),
            source,
        )
        trial_id = row["trial_id"]
        await conn.execute("DELETE FROM trial_sites WHERE trial_id = $1", trial_id)
        if t["sites"]:
            await conn.executemany(
                "INSERT INTO trial_sites (trial_id, site_name, city, country, is_recruiting) VALUES ($1, $2, $3, $4, $5)",
                [(trial_id, s["site_name"], s["city"], s["country"], s["is_recruiting"]) for s in t["sites"]],
            )
        if previous is None:  # only once, so that a topic an admin takes off stays off
            await conn.execute(
                "INSERT INTO block_topics (block_type, block_id, topic_id) "
                "SELECT 'trial', $1, id FROM topics WHERE lower(name) = ANY($2::text[]) ON CONFLICT DO NOTHING",
                trial_id, [area.lower() for area in (t["disease_area"], *t["metadata"].get("areas", []))],
            )
    return {
        "trial_id": trial_id,
        "inserted": previous is None,
        "became_recruiting": t["status"] == "Recruiting" and previous != "Recruiting",
    }


async def follow_up(conn, source: TrialSource, still_open: Iterable[str]) -> int:
    """
    Trials we show as open that the source no longer lists as open: ask what became of them. Without this a
    closed trial would say "Recruiting" for ever. Returns how many were updated.
    """
    missing = await conn.fetch(
        "SELECT nct_id FROM clinical_trials WHERE sync_source = $1 AND status IN ('Recruiting', 'Not yet recruiting') "
        "AND nct_id IS NOT NULL AND NOT nct_id = ANY($2::text[])",
        source.name, list(still_open),
    )
    if not missing:
        return 0
    updated = 0
    for t in await source.by_ids([r["nct_id"] for r in missing]):
        if t is None:
            continue
        async with conn.transaction():
            trial_id = await conn.fetchval(
                "UPDATE clinical_trials SET status = $2, estimated_completion = $3, last_synced_at = NOW(), last_updated = NOW() "
                "WHERE nct_id = $1 RETURNING trial_id",
                t["nct_id"], t["status"], t["estimated_completion"],
            )
            if t["status"] != "Recruiting":
                await conn.execute("UPDATE trial_sites SET is_recruiting = FALSE WHERE trial_id = $1", trial_id)
        updated += 1
    return updated


async def _sync_source(conn, source: TrialSource, earlier: List[str], log: Dict[str, Any]) -> None:
    """Store the open trials of one source and follow up the ones it no longer lists. `log` collects the numbers."""
    # A trial an earlier source gave us stays with that one, also when this source describes it differently
    taken = {r["nct_id"] for r in await conn.fetch("SELECT nct_id FROM clinical_trials WHERE sync_source = ANY($1::text[])", earlier)}
    found: Dict[str, Record] = {}
    for condition in [c.strip() for c in settings.trial_sync_conditions.split(",") if c.strip()]:
        records = await source.open_trials(condition)
        log["fetched"] += len(records)
        for t in records:
            if t is None or t["nct_id"] in taken:
                continue
            # Filed under the name people search for: the study itself may say "Retroviral Infection"
            t = found.setdefault(t["nct_id"], t)
            t["metadata"].setdefault("areas", []).append(condition)
            t["disease_area"] = t["metadata"]["areas"][0]
    for t in found.values():
        try:
            result = await upsert_trial(conn, t, source.name)
        except Exception as e:  # one bad record must not stop the run
            log["problems"].append(f"{t['nct_id']}: {e}")
            continue
        log["inserted" if result["inserted"] else "updated"] += 1
        if result["inserted"] or result["became_recruiting"]:
            log["to_notify"].append(result["trial_id"])
    log["updated"] += await follow_up(conn, source, found)


async def run_sync(conn, sources: Optional[List[TrialSource]] = None, log_id=None) -> Dict[str, Any]:
    """One sync run. Uses an existing trial_sync_logs row when log_id is given (admin trigger)."""
    if log_id is None:
        log_id = await conn.fetchval("INSERT INTO trial_sync_logs DEFAULT VALUES RETURNING id")
    log: Dict[str, Any] = {"fetched": 0, "inserted": 0, "updated": 0, "problems": [], "to_notify": []}
    failed = []
    earlier: List[str] = []
    for source in active_sources() if sources is None else sources:
        try:
            await _sync_source(conn, source, earlier, log)
        except Exception as e:  # the other sources still get their turn
            logger.error(f"Trial sync from {source.name} failed: {e}")
            failed.append(f"{source.name}: {e or type(e).__name__}")
        earlier.append(source.name)
    status = "failed" if failed else "success"

    await conn.execute(
        """
        UPDATE trial_sync_logs SET sync_completed_at = NOW(), records_fetched = $2, records_inserted = $3,
            records_updated = $4, status = $5, error_details = $6
        WHERE id = $1
        """,
        log_id, log["fetched"], log["inserted"], log["updated"], status, "\n".join((failed + log["problems"])[:50]) or None,
    )
    await notify_matches(conn, log["to_notify"])
    logger.info(f"Trial sync {status}: fetched={log['fetched']} inserted={log['inserted']} updated={log['updated']}")
    return dict(await conn.fetchrow("SELECT * FROM trial_sync_logs WHERE id = $1", log_id))


async def scheduled_sync():
    """Cron entry point. Off unless TRIAL_SYNC_ENABLED=true; one process at a time via advisory lock."""
    if not settings.trial_sync_enabled:
        return
    pool = PostgresDB.get_pool()
    async with pool.acquire() as conn:
        if not await conn.fetchval("SELECT pg_try_advisory_lock($1)", SYNC_LOCK_ID):
            return
        try:
            # The free server stops when nobody visits and runs its daily jobs again at every start
            if await conn.fetchval(
                "SELECT EXISTS (SELECT 1 FROM trial_sync_logs WHERE status = 'success' AND sync_started_at > NOW() - INTERVAL '20 hours')"
            ):
                return
            await run_sync(conn)
        finally:
            await conn.execute("SELECT pg_advisory_unlock($1)", SYNC_LOCK_ID)


# ---------------------------------------------------------------- alert matching

ALERT_MATCH_SQL = f"""
    SELECT t.trial_id, t.title, a.alert_id, a.user_id, a.alert_frequency, u.email
    FROM trial_alerts a
    JOIN users u ON u.id = a.user_id AND u.is_active
    JOIN clinical_trials t ON t.trial_id = ANY($1::uuid[]) AND t.status <> 'Draft'
    WHERE a.is_active
      AND (
        a.trial_id = t.trial_id
        OR (a.trial_id IS NULL
            AND (a.disease_area IS NULL OR {area_matches('a.disease_area')})
            AND (a.phase IS NULL OR a.phase = t.phase)
            AND (a.location IS NULL
                 OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(COALESCE(t.countries, '[]'::jsonb)) AS c(country)
                            WHERE country ILIKE a.location OR country = $2::jsonb ->> lower(trim(a.location)))
                 OR EXISTS (SELECT 1 FROM trial_sites s WHERE s.trial_id = t.trial_id
                            AND (s.country ILIKE a.location OR s.city ILIKE a.location))))
      )
    ORDER BY t.title, t.trial_id
"""

PROFILE_MATCH_SQL = f"""
    SELECT t.trial_id, t.title, u.id AS user_id
    FROM users u
    JOIN user_profiles p ON p.user_id = u.id
    JOIN clinical_trials t ON t.trial_id = ANY($1::uuid[]) AND t.status <> 'Draft'
    WHERE u.is_active AND u.user_type IN ('patient', 'caregiver')
      AND ({area_matches('p.condition')}
           OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(COALESCE(p.interests, '[]'::jsonb)) AS x(i)
                      WHERE {area_matches('i')}))
    ORDER BY t.title, t.trial_id
"""


async def notify_matches(conn, trial_ids: List[Any]) -> int:
    """
    Tell alert subscribers and profile matches about new or newly recruiting trials. One notification each,
    however many trials match: the first import brings in hundreds. Returns how many people were told.
    """
    if not trial_ids:
        return 0
    told = {
        (r["user_id"], r["link"]) for r in await conn.fetch(
            "SELECT user_id, link FROM notifications WHERE link = ANY($1::text[]) AND type IN ('trial_alert', 'trial_match')",
            [f"/trials/{trial_id}" for trial_id in trial_ids],
        )
    }
    people: Dict[Any, Dict[str, Any]] = {}

    def add(row, notif_type):
        if (row["user_id"], f"/trials/{row['trial_id']}") in told:
            return None
        person = people.setdefault(row["user_id"], {"type": notif_type, "trials": {}, "alerts": set(), "email": None})
        person["trials"][row["trial_id"]] = row["title"]
        return person

    for alert in await conn.fetch(ALERT_MATCH_SQL, trial_ids, json.dumps(COUNTRY_NAMES)):
        person = add(alert, NotificationType.TRIAL_ALERT)
        if person:
            person["alerts"].add(alert["alert_id"])
            if alert["alert_frequency"] == "instant":
                person["email"] = alert["email"]
    for match in await conn.fetch(PROFILE_MATCH_SQL, trial_ids):
        add(match, NotificationType.TRIAL_MATCH)

    service = NotificationService(conn)
    notified = 0
    for user_id, person in people.items():
        trial_id, title = next(iter(person["trials"].items()))
        count = len(person["trials"])
        data = {"trial_id": str(trial_id), "trial_title": title, "reason": "it matches one of your trial alerts", "count": count}
        if not await service.notify_user(str(user_id), person["type"], data):
            continue
        notified += 1
        await conn.execute("UPDATE trial_alerts SET last_notified = NOW() WHERE alert_id = ANY($1::uuid[])", list(person["alerts"]))
        if person["email"]:
            # shortcut: daily/weekly alerts get the in-app notification only; email digests are not built yet
            try:
                await EmailService.send_trial_alert(person["email"], title, str(trial_id), count)
            except Exception as e:
                logger.warning(f"Trial alert email to user {user_id} failed: {e}")
    return notified
