"""
Where the backups are kept (backup_service makes them, backup_restore brings the data back), and how they are locked.

On with BACKUP_STORAGE=s3, or local on a developer's computer, and a BACKUP_KEY. The bucket should belong to another
company than the database and the files of the members: a backup is of little use if both are lost together.

Everything is encrypted before it leaves the server, so whoever keeps the backups can't read them. Without BACKUP_KEY
nobody can, VOCHE neither: keep a copy of the key somewhere else than on the server.
"""
import asyncio
import hashlib
import hmac
import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO, Dict, Optional

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings

MIN_KEY_LENGTH = 32


class BackupError(Exception):
    """A backup that can't be made, read or brought back. The text is for the VOCHE Team."""


# ----------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------
def why_off() -> Optional[str]:
    """None when backups are switched on."""
    if not settings.backup_storage:
        return "BACKUP_STORAGE is not set"
    if settings.backup_storage not in ("s3", "local"):
        return "BACKUP_STORAGE must be s3 or local"
    if settings.backup_storage == "s3" and not settings.backup_s3_bucket:
        return "BACKUP_S3_BUCKET is not set"
    if len(settings.backup_key) < MIN_KEY_LENGTH:
        return f"BACKUP_KEY must have at least {MIN_KEY_LENGTH} characters"
    return None


def place() -> str:
    """Says where the backups go, without anything secret."""
    return f"s3:{settings.backup_s3_bucket}" if settings.backup_storage == "s3" else settings.backup_storage


# ----------------------------------------------------------------------
# Encryption
# ----------------------------------------------------------------------
# A file is: 8 bytes that say what it is, 16 random bytes, then pieces of 1 MB, each locked with AES-256-GCM.
# The random bytes give every file a key of its own. The number of a piece, and whether it is the last one, are part of
# its nonce, and the name of the file is checked with every piece: a file that was cut off, changed or swapped with
# another one doesn't open.
_MARK = b"VOCHEBK1"
_PIECE = 1024 * 1024
_TAG = 16


def _file_key(salt: bytes) -> AESGCM:
    return AESGCM(HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b"voche backup").derive(settings.backup_key.encode()))


def _nonce(number: int, is_last: bool) -> bytes:
    return number.to_bytes(11, "big") + (b"\x01" if is_last else b"\x00")


def lock(source: BinaryIO, target: BinaryIO, name: str) -> None:
    salt = os.urandom(16)
    key, number, piece = _file_key(salt), 0, source.read(_PIECE)
    target.write(_MARK + salt)
    while True:
        following = source.read(_PIECE)
        target.write(key.encrypt(_nonce(number, not following), piece, name.encode()))
        if not following:
            return
        number, piece = number + 1, following


def unlock(source: BinaryIO, target: BinaryIO, name: str) -> None:
    if source.read(len(_MARK)) != _MARK:
        raise BackupError(f"{name} is not a VOCHE backup")
    key, number, piece = _file_key(source.read(16)), 0, source.read(_PIECE + _TAG)
    while True:
        following = source.read(_PIECE + _TAG)
        try:
            target.write(key.decrypt(_nonce(number, not following), piece, name.encode()))
        except (InvalidTag, ValueError) as e:  # ValueError: shorter than a tag
            raise BackupError(f"{name} can't be opened: BACKUP_KEY is another one than it was made with, or the file is damaged") from e
        if not following:
            return
        number, piece = number + 1, following


def name_of_copy(key: str) -> str:
    """Where the copy of a member's file is kept. Its own name can say who it is from."""
    secret = hmac.new(settings.backup_key.encode(), b"voche backup names", hashlib.sha256).digest()
    return f"files/{hmac.new(secret, key.encode(), hashlib.sha256).hexdigest()}"


# ----------------------------------------------------------------------
# Places
# ----------------------------------------------------------------------
class LocalStore:
    def __init__(self, root: str):
        self.root = Path(root)

    async def put(self, name: str, source: Path) -> None:
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, source, target)

    async def get(self, name: str, target: Path) -> bool:
        if not (self.root / name).is_file():
            return False
        await asyncio.to_thread(shutil.copyfile, self.root / name, target)
        return True

    async def names(self, start: str) -> Dict[str, int]:
        """The names that begin with start, with their size."""
        return {path.relative_to(self.root).as_posix(): path.stat().st_size
                for path in sorted((self.root / start).rglob("*")) if path.is_file()}

    async def delete(self, name: str) -> None:
        (self.root / name).unlink(missing_ok=True)


class S3Store:
    def __init__(self, client, bucket: str):
        self.client = client
        self.bucket = bucket

    async def put(self, name: str, source: Path) -> None:
        await asyncio.to_thread(self.client.upload_file, str(source), self.bucket, name)

    async def get(self, name: str, target: Path) -> bool:
        def _get() -> bool:
            try:
                self.client.download_file(self.bucket, name, str(target))
            except self.client.exceptions.ClientError as e:
                if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                    return False
                raise
            return True
        return await asyncio.to_thread(_get)

    async def names(self, start: str) -> Dict[str, int]:
        def _names() -> Dict[str, int]:
            pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=start)
            return {one["Key"]: one["Size"] for page in pages for one in page.get("Contents", [])}
        return await asyncio.to_thread(_names)

    async def delete(self, name: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=name)


@lru_cache
def get_store() -> LocalStore | S3Store:
    if off := why_off():
        raise BackupError(f"Backups are switched off: {off}")
    if settings.backup_storage == "local":
        return LocalStore(settings.backup_dir)
    from app.services.storage_service import s3_client  # boto3 is only needed when it is switched on

    return S3Store(s3_client(
        settings.backup_s3_endpoint_url, settings.backup_s3_region,
        settings.backup_s3_access_key_id, settings.backup_s3_secret_access_key,
    ), settings.backup_s3_bucket)
