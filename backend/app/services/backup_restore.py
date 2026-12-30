"""
Brings a backup (backup_service) back, always into a new, empty database: nothing that exists is ever overwritten.
Used by scripts/restore_backup.py. docs/backups.md says what to do when VOCHE's database is lost.

1. The tables are made with the SQL files in the backup, so they are the ones of that day.
2. The rows go in, and every table is read again and compared with the list of the backup. The links between the tables
   are taken off for that, because the order of the tables would matter, and put back after: the database then checks them.
3. The migrations that came after that day run.
4. Accounts that were deleted after that day are deleted again: the newest backup knows which.
All of 1 and 2 happens or nothing.
"""
import mimetypes
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Set

from app.db.migrate import load_migrations, run_migrations
from app.models.user_model import UserModel
from app.services.avatar_service import KEY_PREFIX, URL_PREFIX
from app.services.backup_service import TIMEOUT, all_backups, data_name, fetch, read_list, read_table, same_text, tables_of
from app.services.backup_store import BackupError, name_of_copy
from app.services.storage_service import get_private_storage

Say = Callable[[str], None]


async def restore_database(conn, made_at: datetime, say: Say = print) -> Dict[str, Any]:
    """Returns the list of the backup, and which files belong to accounts that were deleted again (deleted_files)."""
    if await conn.fetchval("SELECT EXISTS (SELECT 1 FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r')"):
        raise BackupError("This database isn't empty. A backup only goes into a new one")
    listed = await read_list(made_at)
    with tempfile.TemporaryDirectory(prefix="voche-restore-") as name:
        data = Path(name) / "data"
        await fetch(data_name(made_at), data)
        with zipfile.ZipFile(data) as archive:
            archive.extractall(name, [entry for entry in archive.namelist() if entry.startswith("structure/")])
            async with conn.transaction():
                await _make_tables(conn, Path(name) / "structure", listed)
                say(f"{len(listed['tables'])} tables made")
                await _load(conn, archive, listed)
    say(f"{sum(table['rows'] for table in listed['tables'].values())} rows are back, and every table is the same as in the backup")

    if newer := await run_migrations(conn):
        say(f"{len(newer)} newer migration(s) applied")
    listed["deleted_files"] = await _delete_again(conn, listed, say)
    await conn.execute("ANALYZE", timeout=TIMEOUT)
    return listed


async def _make_tables(conn, structure: Path, listed: Dict[str, Any]) -> None:
    for file in ("schema.sql", "indexes.sql"):
        await conn.execute((structure / file).read_text(encoding="utf-8"), timeout=TIMEOUT)
    await run_migrations(conn, load_migrations(structure / "migrations"))
    made, wanted = await tables_of(conn), {name: table["columns"] for name, table in listed["tables"].items()}
    if made != wanted:
        different = sorted(name for name in made.keys() | wanted.keys() if made.get(name) != wanted.get(name))
        raise BackupError(f"The SQL files in the backup don't make the tables it was read from. Different: {', '.join(different)}")


async def _load(conn, archive: zipfile.ZipFile, listed: Dict[str, Any]) -> None:
    await same_text(conn)
    links = await conn.fetch(
        """
        SELECT conrelid::regclass::text AS on_table, quote_ident(conname) AS name, pg_get_constraintdef(oid) AS rule
        FROM pg_constraint WHERE contype = 'f' AND connamespace = 'public'::regnamespace
        """
    )
    names = [row["name"] for row in await conn.fetch(
        "SELECT oid::regclass::text AS name FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'"
    )]
    for link in links:
        await conn.execute(f"ALTER TABLE {link['on_table']} DROP CONSTRAINT {link['name']}")
    for name in names:
        await conn.execute(f"ALTER TABLE {name} DISABLE TRIGGER USER")
    await conn.execute(f"TRUNCATE {', '.join(names)}")  # what the migrations put in

    for name, table in listed["tables"].items():
        with archive.open(f"tables/{name}") as rows:
            await conn.copy_to_table(name, schema_name="public", columns=table["columns"], source=rows, format="text", encoding="utf-8", timeout=TIMEOUT)
        if await read_table(conn, name, table["columns"]) != table:
            raise BackupError(f"The table {name} is not the same as in the backup")
    for name, last_value in listed["sequences"].items():
        await conn.execute("SELECT setval(format('public.%I', $1::text)::regclass, $2)", name, last_value)

    for name in names:
        await conn.execute(f"ALTER TABLE {name} ENABLE TRIGGER USER")
    for link in links:
        await conn.execute(f"ALTER TABLE {link['on_table']} ADD CONSTRAINT {link['name']} {link['rule']}", timeout=TIMEOUT)


async def _delete_again(conn, listed: Dict[str, Any], say: Say) -> Set[str]:
    newest = await read_list((await all_backups())[0])
    again = set(newest["deleted_accounts"]) - set(listed["deleted_accounts"])
    files: Set[str] = set()
    for user_id in sorted(again):
        removed = await UserModel(conn).anonymize_user(user_id)
        files.update(key for key in removed["documents"] if key)
        if (removed["avatar"] or "").startswith(URL_PREFIX):
            files.add(KEY_PREFIX + removed["avatar"].removeprefix(URL_PREFIX))
    if again:
        say(f"{len(again)} account(s) deleted again")
    return files


async def restore_files(keys: Iterable[str], say: Say = print) -> int:
    """Puts back the files of the members that are missing in the file storage. The others stay as they are."""
    storage, back = get_private_storage(), 0
    missing = sorted(set(keys) - await storage.names())
    with tempfile.TemporaryDirectory(prefix="voche-restore-") as name:
        path = Path(name) / "file"
        for key in missing:
            await fetch(name_of_copy(key), path)
            await storage.save(key, path.read_bytes(), mimetypes.guess_type(key)[0] or "application/octet-stream")
            back += 1
    say(f"{back} file(s) are back")
    return back
