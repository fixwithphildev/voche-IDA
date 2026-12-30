"""
The daily backup: a locked copy of the whole database and of the files of the members, in another place (backup_store).
backup_restore brings one back. docs/backups.md explains both to whoever looks after VOCHE.

One backup is two files with the same time in their name:
  database/<time>.data  every table, and the SQL files that make the tables: a backup needs nothing else to be opened
  database/<time>.list  what has to be in it: the tables with the number of rows and a checksum, the files of the
                        members, and which accounts were deleted. It is written last, so a backup without one isn't whole
The files of the members never change, so each is copied once, to files/, and stays as long as a backup names it.

After it is made, a backup is fetched again, opened and compared with its list. Kept are the newest of each of the last 7
days and the newest of each week, for up to 35 days: the privacy policy says so. Old ones only go after a new one worked.
"""
import asyncio
import hashlib
import io
import json
import logging
import os
import tempfile
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from app.schemas.notification import NotificationType
from app.services.backup_store import BackupError, get_store, lock, name_of_copy, place, unlock, why_off
from app.services.notification_service import NotificationService
from app.services.storage_service import get_private_storage

logger = logging.getLogger(__name__)

FORMAT = 1
EVERY_DAY, MOST_DAYS = 7, 35  # days
MOST_TRIES = 3    # a day: each one reads the whole database, and the free plan counts that
LATE_AFTER = 4    # days: the server is only woken on working days, and nothing changes while it sleeps
TIMEOUT = 600     # seconds for one table
LOCK_ID = 74210305  # one process at a time

STRUCTURE = Path(__file__).resolve().parent.parent / "db"
_STAMP = "%Y%m%dT%H%M%SZ"
_STAMP_LENGTH = len("20260101T000000Z")


class BackupRunning(BackupError):
    pass


# ----------------------------------------------------------------------
# Names
# ----------------------------------------------------------------------
def data_name(made_at: datetime) -> str:
    return f"database/{made_at.strftime(_STAMP)}.data"


def list_name(made_at: datetime) -> str:
    return f"database/{made_at.strftime(_STAMP)}.list"


async def all_backups() -> List[datetime]:
    """Every backup that is whole, the newest first."""
    names = await get_store().names("database/")
    return sorted((made_at for made_at in _times(names) if {data_name(made_at), list_name(made_at)} <= names.keys()), reverse=True)


def _times(names: Iterable[str]) -> Set[datetime]:
    found = set()
    for name in names:
        try:
            found.add(datetime.strptime(name.removeprefix("database/")[:_STAMP_LENGTH], _STAMP).replace(tzinfo=timezone.utc))
        except ValueError:
            continue  # not ours
    return found


# ----------------------------------------------------------------------
# Reading the database. The restore reads it in the same way, to compare
# ----------------------------------------------------------------------
async def same_text(conn) -> None:
    """The same values always become the same text, on every server. Until the end of the transaction."""
    await conn.execute(
        "SET LOCAL timezone = 'UTC'; SET LOCAL datestyle = 'ISO, MDY'; SET LOCAL extra_float_digits = 1; "
        "SET LOCAL bytea_output = 'hex'; SET LOCAL synchronize_seqscans = off"
    )


async def tables_of(conn) -> Dict[str, List[str]]:
    """Every table and its columns, without those the database works out by itself."""
    return {row["name"]: row["columns"] for row in await conn.fetch(
        """
        SELECT t.relname::text AS name, array_agg(c.attname::text ORDER BY c.attname) FILTER (WHERE c.attgenerated = '') AS columns
        FROM pg_class t JOIN pg_attribute c ON c.attrelid = t.oid AND c.attnum > 0 AND NOT c.attisdropped
        WHERE t.relnamespace = 'public'::regnamespace AND t.relkind = 'r'
        GROUP BY t.relname ORDER BY t.relname
        """
    )}


async def read_table(conn, name: str, columns: List[str], keep: Callable[[bytes], Any] = lambda piece: None) -> Dict[str, Any]:
    """Its rows as text, piece by piece. Returns how many there are, how many bytes, and their checksum."""
    checksum, size = hashlib.sha256(), 0

    async def take(piece: bytes) -> None:
        nonlocal size
        size += len(piece)
        checksum.update(piece)
        keep(piece)

    done = await conn.copy_from_table(name, schema_name="public", columns=columns, output=take, format="text", encoding="utf-8", timeout=TIMEOUT)
    return {"columns": columns, "rows": int(done.split()[-1]), "bytes": size, "sha256": checksum.hexdigest()}


async def _write_data(conn, target: Path) -> Dict[str, Any]:
    """The database as it is at one moment, also while people go on using VOCHE."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in [STRUCTURE / "schema.sql", STRUCTURE / "indexes.sql", *sorted((STRUCTURE / "migrations").glob("*.sql"))]:
            archive.writestr(f"structure/{path.relative_to(STRUCTURE).as_posix()}", path.read_text(encoding="utf-8"))
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            await same_text(conn)
            tables = {}
            for name, columns in (await tables_of(conn)).items():
                with archive.open(f"tables/{name}", "w", force_zip64=True) as entry:
                    tables[name] = await read_table(conn, name, columns, entry.write)
            return {
                "tables": tables,
                "sequences": {row["name"]: row["last_value"] for row in await conn.fetch(
                    "SELECT sequencename::text AS name, last_value FROM pg_sequences WHERE schemaname = 'public' AND last_value IS NOT NULL"
                )},
                "deleted_accounts": [str(row["id"]) for row in await conn.fetch("SELECT id FROM users WHERE status = 'deleted' ORDER BY id")],
            }


# ----------------------------------------------------------------------
# Opening a backup
# ----------------------------------------------------------------------
async def fetch(name: str, target: Path) -> None:
    """One file of the backups, unlocked."""
    locked = target.with_suffix(".locked")
    if not await get_store().get(name, locked):
        raise BackupError(f"{name} is not there any more")

    def _unlock() -> None:
        with locked.open("rb") as source, target.open("wb") as opened:
            unlock(source, opened, name)
        locked.unlink()
    await asyncio.to_thread(_unlock)


async def read_list(made_at: datetime) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="voche-backup-") as folder:
        path = Path(folder) / "list"
        await fetch(list_name(made_at), path)
        listed = json.loads(path.read_text(encoding="utf-8"))
    if listed["format"] != FORMAT:
        raise BackupError(f"The backup has format {listed['format']}. This version of VOCHE only knows {FORMAT}")
    return listed


def check_data(path: Path, listed: Dict[str, Any]) -> None:
    """Compares what is in a backup with its list."""
    with zipfile.ZipFile(path) as archive:
        for name, table in listed["tables"].items():
            checksum = hashlib.sha256()
            with archive.open(f"tables/{name}") as entry:
                while piece := entry.read(1024 * 1024):
                    checksum.update(piece)
            if checksum.hexdigest() != table["sha256"]:
                raise BackupError(f"The table {name} in the backup is not what was read from the database")


# ----------------------------------------------------------------------
# Making one
# ----------------------------------------------------------------------
async def _put(name: str, content: bytes | Path, folder: Path) -> int:
    locked = folder / "locked"

    def _lock() -> int:
        with (content.open("rb") if isinstance(content, Path) else io.BytesIO(content)) as source, locked.open("wb") as target:
            lock(source, target, name)
        return locked.stat().st_size
    size = await asyncio.to_thread(_lock)
    await get_store().put(name, locked)
    return size


async def _copy_files(folder: Path) -> List[str]:
    """Copies the files of the members that aren't there yet. Returns the keys of all of them."""
    storage, there = get_private_storage(), await get_store().names("files/")
    copied = []
    for key in sorted(await storage.names()):
        if name_of_copy(key) not in there:
            data = await storage.read(key)
            if data is None:  # deleted in the meantime
                continue
            await _put(name_of_copy(key), data, folder)
        copied.append(key)
    return copied


async def _make(conn, made_at: datetime) -> Dict[str, int]:
    with tempfile.TemporaryDirectory(prefix="voche-backup-") as name:
        folder = Path(name)
        data = folder / "data"
        listed = {
            "format": FORMAT, "made_at": made_at.isoformat(), "postgres": conn.get_server_version().major,
            "code": os.getenv("RENDER_GIT_COMMIT", ""), **await _write_data(conn, data), "files": await _copy_files(folder),
        }
        size = await _put(data_name(made_at), data, folder)
        data.unlink()
        await _put(list_name(made_at), json.dumps(listed).encode(), folder)

        await fetch(data_name(made_at), data)
        await asyncio.to_thread(check_data, data, await read_list(made_at))
    return {
        "size_bytes": size, "read_bytes": sum(table["bytes"] for table in listed["tables"].values()),
        "row_count": sum(table["rows"] for table in listed["tables"].values()), "file_count": len(listed["files"]),
    }


@asynccontextmanager
async def _alone(conn):
    if not await conn.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_ID):
        raise BackupRunning("A backup is being made right now")
    try:
        yield
    finally:
        await conn.execute("SELECT pg_advisory_unlock($1)", LOCK_ID)


async def _back_up(conn, made_at: datetime) -> Dict[str, Any]:
    try:
        numbers = await _make(conn, made_at)
    except Exception as e:  # noqa: BLE001
        text = str(e) if isinstance(e, BackupError) else f"{type(e).__name__}: {e}"
        await conn.execute("INSERT INTO backups (made_at, place, error) VALUES ($1, $2, $3)", made_at, place(), text[:500])
        logger.error(f"The backup failed: {text}")
        raise BackupError(text) from e
    row = await conn.fetchrow(
        """
        INSERT INTO backups (made_at, place, size_bytes, read_bytes, row_count, file_count)
        VALUES ($1, $2, $3, $4, $5, $6) RETURNING made_at, size_bytes, row_count, file_count
        """,
        made_at, place(), *numbers.values(),
    )
    logger.info(f"Backup made and read back: {numbers['row_count']} rows, {numbers['file_count']} files, {numbers['size_bytes']} bytes")
    try:
        await tidy(made_at)
    except Exception as e:  # noqa: BLE001  the new one is fine
        logger.error(f"Old backups could not be deleted: {type(e).__name__}: {e}", exc_info=True)
    return dict(row)


async def back_up_now(conn, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Raises BackupError when it is switched off, one is being made, or it fails."""
    get_store()
    async with _alone(conn):
        return await _back_up(conn, _whole_seconds(now))


async def back_up_daily(conn, now: Optional[datetime] = None) -> bool:
    """The first time each day (UTC) that the server is awake. After three failures the admins are told."""
    if why_off():
        return False
    made_at = _whole_seconds(now)
    try:
        async with _alone(conn):
            today = await conn.fetchrow(
                """
                SELECT COUNT(*) FILTER (WHERE error IS NULL) AS made, COUNT(*) FILTER (WHERE error IS NOT NULL) AS failed
                FROM backups WHERE place = $1 AND made_at >= $2
                """,
                place(), made_at.replace(hour=0, minute=0, second=0),
            )
            if today["made"] or today["failed"] >= MOST_TRIES:
                return False
            try:
                await _back_up(conn, made_at)
                return True
            except BackupError:
                if today["failed"] + 1 == MOST_TRIES:
                    await NotificationService(conn).notify_admins(NotificationType.MODERATION_ACTION, {
                        "title": "Today's backup failed",
                        "message": f"VOCHE tried {MOST_TRIES} times. The reason is under System health.",
                        "link": "/admin?tab=audit",
                    })
    except BackupRunning:
        pass
    return False


def _whole_seconds(now: Optional[datetime]) -> datetime:
    return (now or datetime.now(timezone.utc)).replace(microsecond=0)


# ----------------------------------------------------------------------
# Old ones
# ----------------------------------------------------------------------
def to_keep(made: Iterable[datetime], now: datetime) -> Set[datetime]:
    keep, days, weeks = set(), set(), set()
    for one in sorted(made, reverse=True):
        age, week = (now.date() - one.date()).days, one.isocalendar()[:2]
        if age >= MOST_DAYS:
            continue
        if (age < EVERY_DAY and one.date() not in days) or week not in weeks:
            keep.add(one)
        days.add(one.date())
        weeks.add(week)
    return keep


async def tidy(now: datetime) -> None:
    """Deletes old backups, what is left of ones that weren't finished, and the copies of files that no backup names."""
    store = get_store()
    keep = to_keep(await all_backups(), now)
    for name in await store.names("database/"):
        if _times([name]) - keep:
            await store.delete(name)
    named = set()
    for made_at in keep:
        named.update(name_of_copy(key) for key in (await read_list(made_at))["files"])
    for name in (await store.names("files/")).keys() - named:
        await store.delete(name)


# ----------------------------------------------------------------------
# For the admin portal
# ----------------------------------------------------------------------
async def status(conn) -> Dict[str, Any]:
    off = why_off()
    last = await conn.fetchrow("SELECT made_at, size_bytes FROM backups WHERE error IS NULL ORDER BY made_at DESC LIMIT 1")
    newest = await conn.fetchrow("SELECT made_at, error FROM backups ORDER BY made_at DESC LIMIT 1")
    return {
        "is_on": off is None,
        "why_off": off,
        "last_at": last["made_at"] if last else None,
        "size_bytes": last["size_bytes"] if last else None,
        "error": newest["error"] if newest else None,  # of the newest try
        "is_late": off is None and (last is None or (datetime.now(timezone.utc) - last["made_at"]).days >= LATE_AFTER),
    }
