"""
Look at the backups, test one, or bring one back. docs/backups.md explains it step by step. From the backend folder:

    python -m app.scripts.restore_backup list
    python -m app.scripts.restore_backup test [time]
    python -m app.scripts.restore_backup restore [time] [--files]

time is one from the list, as 20261230T060312Z. Without it, the newest one is taken.

test     brings it back into a new database next to the one in DATABASE_URL, compares everything, and deletes that new
         database again. Nothing else is touched.
restore  brings it back into the database in RESTORE_DATABASE_URL, which has to be empty. With --files, the files of the
         members that are missing in the file storage (STORAGE_BACKEND) come back too.

It needs the BACKUP_ settings of the server, with the same BACKUP_KEY.
"""
import argparse
import asyncio
import logging
import os
import secrets
import sys
from datetime import datetime
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

import asyncpg

from app.core.config import settings
from app.services.backup_restore import restore_database, restore_files
from app.services.backup_service import all_backups, data_name
from app.services.backup_store import BackupError, get_store, place


async def _choose(time: Optional[str]) -> datetime:
    made = await all_backups()
    if not made:
        raise BackupError(f"There are no backups in {place()}")
    for one in made:
        if time is None or time in data_name(one):
            return one
    raise BackupError(f"There is no backup of {time}")


async def show_list() -> None:
    sizes = await get_store().names("database/")
    for one in await all_backups():
        print(f"{one:%Y%m%dT%H%M%SZ}  {one:%A %d %B %Y, %H:%M} UTC  {sizes[data_name(one)] / 1024:,.0f} KB")


async def test(time: Optional[str]) -> None:
    made_at, name = await _choose(time), f"voche_restore_test_{secrets.token_hex(4)}"
    print(f"Testing the backup of {made_at:%d %B %Y, %H:%M} UTC in a new database, {name}")
    server = await asyncpg.connect(settings.database_url)
    try:
        await server.execute(f"CREATE DATABASE {name}", timeout=120)
        try:
            conn = await asyncpg.connect(urlunsplit(urlsplit(settings.database_url)._replace(path=f"/{name}")))
            try:
                await restore_database(conn, made_at)
            finally:
                await conn.close()
        finally:
            await server.execute(f"DROP DATABASE {name} WITH (FORCE)", timeout=120)
    finally:
        await server.close()
    print("It worked. The new database is deleted again.")


async def restore(time: Optional[str], with_files: bool) -> None:
    address = os.environ.get("RESTORE_DATABASE_URL", "")
    if not address:
        raise BackupError("RESTORE_DATABASE_URL is not set: the address of a new, empty database")
    made_at = await _choose(time)
    print(f"Bringing back the backup of {made_at:%d %B %Y, %H:%M} UTC into {urlsplit(address).hostname}")
    conn = await asyncpg.connect(address)
    try:
        listed = await restore_database(conn, made_at)
    finally:
        await conn.close()
    if with_files:
        await restore_files(set(listed["files"]) - listed["deleted_files"])
    print("Done. Now give the server this database: change DATABASE_URL and start it again.")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scripts.restore_backup", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["list", "test", "restore"])
    parser.add_argument("time", nargs="?")
    parser.add_argument("--files", action="store_true")
    asked = parser.parse_args()
    logging.disable(logging.INFO)
    try:
        asyncio.run({"list": show_list, "test": lambda: test(asked.time), "restore": lambda: restore(asked.time, asked.files)}[asked.what]())
    except BackupError as e:
        print(f"It did not work: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
