"""The daily backup (backup_service, backup_store) and bringing one back (backup_restore, scripts/restore_backup.py)."""
import io
import secrets
import zipfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest

from app.core import cron_manager
from app.core.config import settings
from app.db.migrate import load_migrations
from app.db.postgres import PostgresDB
from app.db.seed import seed_db
from app.models.user_model import UserModel
from app.scripts import restore_backup
from app.services import backup_service as backups
from app.services import backup_store, storage_service
from app.services.backup_restore import restore_database, restore_files
from app.services.backup_store import BackupError
from app.tests.test_live_notifications import make_user, notifications_for

pytestmark = pytest.mark.anyio

SYSTEM = "/api/v1/system"
NOW = datetime(2026, 12, 30, 6, 3, 12, tzinfo=timezone.utc)
DAY = timedelta(days=1)


@pytest.fixture
def switched_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "backup_storage", "local")
    monkeypatch.setattr(settings, "backup_key", "a key of more than 32 characters, for the tests")
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path / "backups"))
    monkeypatch.setattr(settings, "private_uploads_dir", str(tmp_path / "uploads"))
    backup_store.get_store.cache_clear()
    storage_service.get_private_storage.cache_clear()
    yield tmp_path / "backups"
    backup_store.get_store.cache_clear()
    storage_service.get_private_storage.cache_clear()


@pytest.fixture
async def conn(setup_test_db):
    async with PostgresDB.get_pool().acquire() as one:
        yield one


@pytest.fixture
async def new_database(conn):
    """The address of an empty database, which is gone after the test."""
    name = f"{urlsplit(settings.database_url).path[1:]}_{secrets.token_hex(4)}"
    await conn.execute(f"CREATE DATABASE {name}")
    yield urlunsplit(urlsplit(settings.database_url)._replace(path=f"/{name}"))
    await conn.execute(f"DROP DATABASE {name} WITH (FORCE)")


def names(folder, start=""):
    return sorted(path.relative_to(folder).as_posix() for path in (folder / start).rglob("*") if path.is_file())


async def content(conn):
    """All rows of all tables, and what holds them together."""
    async with conn.transaction():
        await backups.same_text(conn)
        tables = {name: await backups.read_table(conn, name, columns) for name, columns in (await backups.tables_of(conn)).items()}
    rules = await conn.fetch(
        "SELECT conrelid::regclass::text, conname::text, convalidated, pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE connamespace = 'public'::regnamespace ORDER BY 1, 2")
    indexes = await conn.fetch("SELECT indexname::text, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1")
    triggers = await conn.fetch("SELECT tgrelid::regclass::text, tgname::text, tgenabled FROM pg_trigger WHERE NOT tgisinternal ORDER BY 1, 2")
    return tables, [tuple(r) for r in rules], [tuple(r) for r in indexes], [tuple(r) for r in triggers]


# ----------------------------------------------------------------------
# A real restore
# ----------------------------------------------------------------------
async def test_everything_comes_back_in_a_new_database(client, conn, switched_on, new_database):
    await seed_db(conn)
    storage = storage_service.get_private_storage()
    await storage.save("licenses/u1/a.pdf", b"%PDF licence", "application/pdf")
    await storage.save("avatars/gone.png", b"a picture", "image/png")
    ada, bo = await make_user(client, "ada@example.com"), await make_user(client, "bo@example.com")
    odd = "Tab\t, line\nand \r\n, back\\slash \\N \\. 'quotes' \"too\", Zoë العربية 😀 "
    await conn.execute("UPDATE users SET first_name = 'Ada', avatar = '/static/avatars/gone.png' WHERE id = $1", ada["id"])
    await conn.execute("UPDATE users SET first_name = $2, last_name = '', country = NULL WHERE id = $1", bo["id"], odd)
    await conn.execute("INSERT INTO audit_logs (user_id, action, metadata) VALUES ($1, 'account.made_admin', $2)", ada["id"], '{"note": "a\\nb \\u00eb"}')
    await conn.execute("UPDATE organizations SET org_name = '\\N', description = $1 WHERE org_id = (SELECT org_id FROM organizations LIMIT 1)", odd)
    before = await content(conn)
    await backups.back_up_now(conn, NOW)
    rows = {name: table["rows"] for name, table in before[0].items()}
    assert rows["users"] >= 7 and rows["requests"] == 3 and rows["schema_migrations"] == len(load_migrations())

    # The next day Ada's account is deleted, and with it the picture. All other files get lost
    await UserModel(conn).anonymize_user(ada["id"])
    await storage.delete("avatars/gone.png")
    await backups.back_up_now(conn, NOW + DAY)
    await storage.delete("licenses/u1/a.pdf")

    other = await asyncpg.connect(new_database)
    try:
        said = []
        listed = await restore_database(other, NOW + DAY, said.append)
        assert sum(table["rows"] for table in listed["tables"].values()) == sum(
            table["rows"] for table in (await content(other))[0].values())
        assert await other.fetchval("SELECT display_name FROM users WHERE id = $1", ada["id"]) == "Deleted User"
        with pytest.raises(BackupError, match="isn't empty"):
            await restore_database(other, NOW, said.append)
        await other.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")

        # The older one: everything as it was, except that Ada stays deleted
        listed = await restore_database(other, NOW, said.append)
        assert "1 account(s) deleted again" in said and listed["deleted_files"] == {"avatars/gone.png"}
        after = await content(other)
        assert after[1:] == before[1:]  # rules, indexes and triggers
        assert {name for name in before[0] if after[0][name] != before[0][name]} <= {"users", *UserModel._PERSONAL_DATA_TABLES}
        same = "SELECT * FROM users WHERE id = $1"
        assert await other.fetchrow(same, bo["id"]) == await conn.fetchrow(same, bo["id"])
        assert tuple(await other.fetchrow("SELECT first_name, last_name, country FROM users WHERE id = $1", bo["id"])) == (odd, "", None)
        assert await other.fetchval("SELECT first_name FROM users WHERE id = $1", ada["id"]) is None
        assert await other.fetchval("SELECT description FROM organizations WHERE org_name = '\\N'") == odd
        with pytest.raises(asyncpg.PostgresError, match="can't be changed"):
            await other.execute("DELETE FROM audit_logs")
        with pytest.raises(asyncpg.ForeignKeyViolationError):
            await other.execute("INSERT INTO audit_logs (user_id, action) VALUES (uuid_generate_v4(), 'x')")
    finally:
        await other.close()

    assert await restore_files(set(listed["files"]) - listed["deleted_files"], said.append) == 1
    assert await storage.read("licenses/u1/a.pdf") == b"%PDF licence"
    assert await storage.read("avatars/gone.png") is None


async def test_the_command_tests_the_newest_and_leaves_nothing_behind(conn, switched_on, monkeypatch, capsys):
    monkeypatch.delenv("RESTORE_DATABASE_URL", raising=False)
    databases = "SELECT array_agg(datname::text ORDER BY datname) FROM pg_database WHERE datname NOT LIKE 'voce_test_part%'"
    before = await conn.fetchval(databases)
    with pytest.raises(BackupError, match="no backups"):
        await restore_backup.test(None)
    await backups.back_up_now(conn, NOW)
    await restore_backup.show_list()
    await restore_backup.test("20261230T060312Z")
    said = capsys.readouterr().out
    assert "20261230T060312Z  Wednesday 30 December 2026, 06:03 UTC" in said and "It worked" in said
    assert await conn.fetchval(databases) == before
    with pytest.raises(BackupError, match="no backup of 2025"):
        await restore_backup.test("2025")
    with pytest.raises(BackupError, match="RESTORE_DATABASE_URL"):
        await restore_backup.restore(None, False)


async def test_a_backup_whose_tables_dont_fit_is_refused_as_a_whole(conn, switched_on, new_database, monkeypatch):
    read = backups.tables_of

    async def one_more_column(conn):
        tables = await read(conn)
        return {**tables, "users": [name for name in tables["users"] if name != "email"]}
    monkeypatch.setattr(backups, "tables_of", one_more_column)
    await backups.back_up_now(conn, NOW)
    other = await asyncpg.connect(new_database)
    try:
        with pytest.raises(BackupError, match="Different: users"):
            await restore_database(other, NOW, lambda text: None)
        assert await read(other) == {}
    finally:
        await other.close()


# ----------------------------------------------------------------------
# Locked
# ----------------------------------------------------------------------
def locked(data: bytes, name="database/x") -> bytes:
    target = io.BytesIO()
    backup_store.lock(io.BytesIO(data), target, name)
    return target.getvalue()


def unlocked(data: bytes, name="database/x") -> bytes:
    target = io.BytesIO()
    backup_store.unlock(io.BytesIO(data), target, name)
    return target.getvalue()


@pytest.mark.parametrize("size", [0, 1, backup_store._PIECE - 1, backup_store._PIECE, backup_store._PIECE + 1, 2 * backup_store._PIECE])
def test_what_is_locked_opens_again(switched_on, size):
    data = b"v" * size
    assert unlocked(locked(data)) == data
    assert locked(data) != locked(data)  # each with a key of its own


def test_a_changed_backup_does_not_open(switched_on, monkeypatch):
    piece, tag = backup_store._PIECE, backup_store._TAG
    whole = locked(b"a" * piece + b"b" * piece + b"c")
    start = 24
    first, second, last = whole[start:start + piece + tag], whole[start + piece + tag:start + 2 * (piece + tag)], whole[start + 2 * (piece + tag):]
    assert unlocked(whole[:start] + first + second + last)
    for changed in (
        whole[:-1], whole[:100] + b"x" + whole[101:], whole + b"x",
        whole[:start] + first + second,          # cut off between two pieces
        whole[:start] + second + first + last,   # in another order
        whole[:start], whole[:start] + b"short",
    ):
        with pytest.raises(BackupError, match="can't be opened"):
            unlocked(changed)
    with pytest.raises(BackupError, match="can't be opened"):
        unlocked(whole, "database/y")  # another file in its place
    with pytest.raises(BackupError, match="not a VOCHE backup"):
        unlocked(b"PK something else")
    monkeypatch.setattr(settings, "backup_key", "another key of more than 32 characters, for the tests")
    with pytest.raises(BackupError, match="BACKUP_KEY is another one"):
        unlocked(whole)


async def test_nobody_can_read_a_backup_or_the_names_of_the_files(client, conn, switched_on):
    await make_user(client, "ada@example.com")
    await storage_service.get_private_storage().save("licenses/ada-lovelace.pdf", b"licence of Ada", "application/pdf")
    await backups.back_up_now(conn, NOW)
    kept = names(switched_on)
    assert len(kept) == 3 and not any("ada" in name for name in kept)
    for name in kept:
        data = (switched_on / name).read_bytes()
        assert b"ada" not in data and b"Ada" not in data and b"users" not in data and b"PK" != data[24:26]


# ----------------------------------------------------------------------
# Files of the members
# ----------------------------------------------------------------------
async def test_each_file_is_copied_once_and_goes_with_the_last_backup_that_names_it(conn, switched_on, monkeypatch):
    storage = storage_service.get_private_storage()
    await storage.save("licenses/a.pdf", b"one", "application/pdf")
    await backups.back_up_now(conn, NOW)
    reads, read = [], storage.read

    async def counted(key):
        reads.append(key)
        return await read(key)
    monkeypatch.setattr(storage, "read", counted)
    await storage.save("resources/b.pdf", b"two", "application/pdf")
    assert (await backups.back_up_now(conn, NOW + DAY))["file_count"] == 2
    assert reads == ["resources/b.pdf"]

    copy, sunday = backup_store.name_of_copy("licenses/a.pdf"), NOW + 4 * DAY  # the backup of that week that is kept
    await backups.back_up_now(conn, sunday)
    await storage.delete("licenses/a.pdf")
    await backups.back_up_now(conn, sunday + 34 * DAY)
    assert (switched_on / copy).is_file()  # the one of the Sunday still needs it
    await backups.back_up_now(conn, sunday + 35 * DAY)
    assert not (switched_on / copy).exists()
    assert (switched_on / backup_store.name_of_copy("resources/b.pdf")).is_file()


# ----------------------------------------------------------------------
# Which ones are kept
# ----------------------------------------------------------------------
def test_a_week_of_days_and_five_weeks():
    made = [NOW - timedelta(days=n) for n in range(60)] + [NOW - timedelta(hours=3), NOW - DAY - timedelta(hours=3)]
    kept = sorted((NOW - one).days for one in backups.to_keep(made, NOW))
    # NOW is a Wednesday: seven days, then the Sundays
    assert kept == [0, 1, 2, 3, 4, 5, 6, 10, 17, 24, 31]
    assert backups.to_keep([NOW - 34 * DAY, NOW - 35 * DAY], NOW) == {NOW - 34 * DAY}
    assert backups.to_keep([], NOW) == set()


async def test_old_and_unfinished_ones_go_but_nothing_else(conn, switched_on):
    await backups.back_up_now(conn, NOW - 40 * DAY)
    folder = switched_on / "database"
    (folder / "20261229T000000Z.data").write_bytes(b"the server stopped before it was finished")
    (folder / "notes.txt").write_bytes(b"not ours")
    assert await backups.all_backups() == [NOW - 40 * DAY]
    await backups.back_up_now(conn, NOW)
    assert names(folder) == ["20261230T060312Z.data", "20261230T060312Z.list", "notes.txt"]


async def test_old_ones_stay_when_the_new_one_fails(conn, switched_on, monkeypatch):
    await backups.back_up_now(conn, NOW - 40 * DAY)

    async def changed_on_the_way(self, name, source):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes()[:-1])
    monkeypatch.setattr(backup_store.LocalStore, "put", changed_on_the_way)
    with pytest.raises(BackupError, match="can't be opened"):
        await backups.back_up_now(conn, NOW)
    assert "20261120T060312Z.data" in names(switched_on / "database")
    row = await conn.fetchrow("SELECT * FROM backups ORDER BY made_at DESC LIMIT 1")
    assert "can't be opened" in row["error"] and row["size_bytes"] is None


def test_a_table_that_changed_is_noticed(tmp_path):
    with zipfile.ZipFile(tmp_path / "data", "w") as archive:
        archive.writestr("tables/users", "1\tAda\n")
    right = "2d7d1ef2a9f3a9b3d2a2b3c1"
    with pytest.raises(BackupError, match="table users"):
        backups.check_data(tmp_path / "data", {"tables": {"users": {"sha256": right}}})


# ----------------------------------------------------------------------
# Every day
# ----------------------------------------------------------------------
async def test_once_a_day(conn, switched_on):
    assert await backups.back_up_daily(conn, NOW)
    assert not await backups.back_up_daily(conn, NOW + timedelta(hours=17))
    assert await backups.back_up_daily(conn, NOW + timedelta(hours=18))  # 00:03 the next day
    assert await conn.fetchval("SELECT COUNT(*) FROM backups WHERE error IS NULL") == 2


async def test_only_one_at_a_time(conn, switched_on):
    async with PostgresDB.get_pool().acquire() as another:
        async with backups._alone(another):
            assert not await backups.back_up_daily(conn, NOW)
            with pytest.raises(backups.BackupRunning):
                await backups.back_up_now(conn, NOW)
    assert await conn.fetchval("SELECT COUNT(*) FROM backups") == 0
    assert await backups.back_up_daily(conn, NOW)


async def test_after_three_failures_the_admins_hear_it_once(client, conn, switched_on, monkeypatch):
    admin, member = await make_user(client, "admin@example.com", "admin"), await make_user(client, "ada@example.com")

    async def broken(self, name, source):
        raise ConnectionError("the bucket does not answer")
    works = backup_store.LocalStore.put
    monkeypatch.setattr(backup_store.LocalStore, "put", broken)
    for hour in range(5):
        assert not await backups.back_up_daily(conn, NOW + timedelta(hours=hour))
        told = [n["title"] for n in await notifications_for(admin, "moderation_action")]
        assert told == (["Today's backup failed"] if hour >= 2 else [])
    assert await conn.fetchval("SELECT COUNT(*) FROM backups") == 3  # then it waits for the next day
    assert not await notifications_for(member, "moderation_action")
    assert (await backups.status(conn))["error"] == "ConnectionError: the bucket does not answer"

    monkeypatch.setattr(backup_store.LocalStore, "put", works)
    assert await backups.back_up_daily(conn, NOW + DAY)
    assert (await backups.status(conn))["error"] is None


async def test_the_job_is_off_until_it_is_set_up(setup_test_db, monkeypatch):
    assert "backup" in [job.name for job in cron_manager.cron_manager.jobs]

    def no_database():
        raise AssertionError("nothing to do, but it used the database")
    monkeypatch.setattr(PostgresDB, "get_pool", lambda: SimpleNamespace(acquire=no_database))
    await cron_manager.backup()


@pytest.mark.parametrize("changes, reason", [
    ({"backup_storage": ""}, "BACKUP_STORAGE is not set"),
    ({"backup_storage": "ftp"}, "must be s3 or local"),
    ({"backup_storage": "s3"}, "BACKUP_S3_BUCKET is not set"),
    ({"backup_key": "too short"}, "at least 32 characters"),
])
def test_why_it_is_off(switched_on, monkeypatch, changes, reason):
    assert backup_store.why_off() is None
    for name, value in changes.items():
        monkeypatch.setattr(settings, name, value)
    assert reason in backup_store.why_off()
    with pytest.raises(BackupError, match=reason):
        backup_store.get_store()


# ----------------------------------------------------------------------
# The admin portal
# ----------------------------------------------------------------------
async def test_admins_make_one_and_the_team_sees_when_it_was(client, conn, switched_on):
    admin, member = await make_user(client, "admin@example.com", "admin"), await make_user(client, "ada@example.com")
    security = await make_user(client, "security@example.com")
    await conn.execute("UPDATE users SET platform_role = 'security' WHERE id = $1", security["id"])

    async def overview():
        return (await client.get(f"{SYSTEM}/admin/overview", headers=security["headers"])).json()["backups"]
    assert await overview() == {"is_on": True, "why_off": None, "last_at": None, "size_bytes": None, "error": None, "is_late": True}
    for who in ({}, member["headers"], security["headers"]):
        assert (await client.post(f"{SYSTEM}/backups", headers=who)).status_code in (401, 403)
    assert names(switched_on) == []

    made = await client.post(f"{SYSTEM}/backups", headers=admin["headers"])
    assert made.status_code == 201 and made.json()["row_count"] > 0
    shown = await overview()
    assert shown["last_at"] == made.json()["made_at"] and shown["size_bytes"] == made.json()["size_bytes"] and not shown["is_late"]
    assert await conn.fetchval("SELECT user_id::text FROM audit_logs WHERE action = 'system.backup_made'") == admin["id"]

    await conn.execute("UPDATE backups SET made_at = NOW() - INTERVAL '3 days 23 hours'")
    assert not (await overview())["is_late"]
    await conn.execute("UPDATE backups SET made_at = NOW() - INTERVAL '4 days 1 minute'")
    assert (await overview())["is_late"]


async def test_what_admins_read_when_it_does_not_work(client, conn, switched_on, monkeypatch):
    admin = await make_user(client, "admin@example.com", "admin")

    async def broken(self, name, source):
        raise ConnectionError("the bucket does not answer")
    monkeypatch.setattr(backup_store.LocalStore, "put", broken)
    failed = await client.post(f"{SYSTEM}/backups", headers=admin["headers"])
    assert failed.status_code == 502 and "the bucket does not answer" in failed.text
    async with PostgresDB.get_pool().acquire() as another:
        async with backups._alone(another):
            assert (await client.post(f"{SYSTEM}/backups", headers=admin["headers"])).status_code == 409
    monkeypatch.setattr(settings, "backup_storage", "")
    off = await client.post(f"{SYSTEM}/backups", headers=admin["headers"])
    assert off.status_code == 409 and "switched off" in off.text
    assert await conn.fetchval("SELECT COUNT(*) FROM audit_logs WHERE action = 'system.backup_made'") == 0


# ----------------------------------------------------------------------
# A bucket
# ----------------------------------------------------------------------
class FakeBucket:
    class exceptions:
        class ClientError(Exception):
            def __init__(self, code):
                self.response = {"Error": {"Code": code}}

    def __init__(self):
        self.kept = {}

    def upload_file(self, source, bucket, name):
        with open(source, "rb") as file:
            self.kept[bucket, name] = file.read()

    def download_file(self, bucket, name, target):
        if (bucket, name) not in self.kept:
            raise self.exceptions.ClientError("404")
        with open(target, "wb") as file:
            file.write(self.kept[bucket, name])

    def delete_object(self, Bucket, Key):
        self.kept.pop((Bucket, Key), None)

    def get_paginator(self, what):
        assert what == "list_objects_v2"

        def paginate(Bucket, Prefix=""):  # two names on each page
            found = [{"Key": name, "Size": len(data)} for (bucket, name), data in sorted(self.kept.items()) if bucket == Bucket and name.startswith(Prefix)]
            return [{"Contents": found[n:n + 2]} for n in range(0, len(found), 2)] or [{}]
        return SimpleNamespace(paginate=paginate)


async def test_the_same_in_a_bucket(conn, switched_on, monkeypatch):
    fake, asked = FakeBucket(), []
    monkeypatch.setattr(settings, "backup_storage", "s3")
    monkeypatch.setattr(settings, "backup_s3_bucket", "voche-backups")
    monkeypatch.setattr(settings, "backup_s3_endpoint_url", "https://s3.example.com")
    monkeypatch.setattr(storage_service, "s3_client", lambda *given: asked.append(given) or fake)
    storage = storage_service.get_private_storage()
    for n in range(3):
        await storage.save(f"licenses/{n}.pdf", b"%d" % n, "application/pdf")
    for days in (40, 1, 0):
        await backups.back_up_now(conn, NOW - days * DAY)
    assert asked == [("https://s3.example.com", "", "", "")]
    assert await backups.all_backups() == [NOW, NOW - DAY]
    assert len(fake.kept) == 2 * 2 + 3 and {bucket for bucket, _ in fake.kept} == {"voche-backups"}
    assert len((await backups.read_list(NOW))["files"]) == 3
    assert await conn.fetchval("SELECT DISTINCT place FROM backups") == "s3:voche-backups"
    with pytest.raises(BackupError, match="not there any more"):
        await backups.read_list(NOW - 40 * DAY)


async def test_the_files_of_a_bucket_are_listed(monkeypatch):
    fake = FakeBucket()
    fake.kept = {("files", f"licenses/{n}.pdf"): b"" for n in range(5)} | {("another", "x"): b""}
    assert await storage_service.S3Storage(fake, "files").names() == {f"licenses/{n}.pdf" for n in range(5)}
