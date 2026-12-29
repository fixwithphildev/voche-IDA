"""
Files people attach to an answer or to a chat message: which ones are allowed, and keeping them in the private storage.
Who may open one is decided where it belongs: request_response_service, chat_service, moderation_service.
"""
import io
import logging
import os
import re
import uuid
import zipfile
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Sequence

from fastapi import HTTPException, UploadFile

from app.services import storage_service
from app.services.verification_service import CONTENT_TYPES, detect_licence_type

logger = logging.getLogger(__name__)

MAX_FILES = 3
MAX_FILE_BYTES = 5 * 1024 * 1024
PDF_AND_PICTURES = tuple(CONTENT_TYPES)

_OFFICE = "application/vnd.openxmlformats-officedocument."
_OFFICE_TYPES = {
    "docx": f"{_OFFICE}wordprocessingml.document",
    "xlsx": f"{_OFFICE}spreadsheetml.sheet",
    "pptx": f"{_OFFICE}presentationml.presentation",
}
# The main part inside each kind. Word sometimes calls it document2.xml
_OFFICE_PARTS = {
    "docx": re.compile(r"word/document\d*\.xml"),
    "xlsx": re.compile(r"xl/workbook\d*\.xml"),
    "pptx": re.compile(r"ppt/presentation\d*\.xml"),
}
_RUNS_CODE = re.compile(r"vbaproject|/macrosheets/|/activex/", re.IGNORECASE)
WITH_OFFICE = (*PDF_AND_PICTURES, *_OFFICE_TYPES)
_TYPES = {**CONTENT_TYPES, **_OFFICE_TYPES}

NOT_ALLOWED = {
    PDF_AND_PICTURES: "Files must be PDF, JPG, PNG or WEBP.",
    WITH_OFFICE: "Files must be PDF, JPG, PNG, WEBP, or Word, Excel or PowerPoint (.docx, .xlsx, .pptx) without macros.",
}


@dataclass(frozen=True)
class Attachment:
    data: bytes
    kind: str
    name: str

    @property
    def content_type(self) -> str:
        return _TYPES[self.kind]


def _office_kind(data: bytes) -> Optional[str]:
    """Word, Excel and PowerPoint files are ZIP files. None for one that can run code (macros), whatever its name says."""
    if not data.startswith(b"PK\x03\x04"):
        return None
    try:
        parts = zipfile.ZipFile(io.BytesIO(data)).namelist()  # only the list of what is in it: nothing is unpacked
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
        return None
    if "[Content_Types].xml" not in parts or any(_RUNS_CODE.search(part) for part in parts):
        return None
    return next((kind for kind, main in _OFFICE_PARTS.items() if any(main.fullmatch(part) for part in parts)), None)


def file_name(original: Optional[str], kind: str) -> str:
    """A safe name to show and download under: no folders, no odd characters, the real extension."""
    base = os.path.basename((original or "").replace("\\", "/")).strip()
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = "".join(ch for ch in stem if ch.isprintable() and ch not in '<>:"/\\|?*').strip()[:100]
    return f"{stem or 'attachment'}.{kind}"


async def read(files: Optional[Sequence[UploadFile]], allowed: tuple = PDF_AND_PICTURES) -> List[Attachment]:
    """Check every file before anything is saved. What a file is comes from what is in it: its name can be faked."""
    uploads = [f for f in (files or []) if f is not None and (f.filename or "").strip()]
    if len(uploads) > MAX_FILES:
        raise HTTPException(status_code=400, detail=f"Attach at most {MAX_FILES} files.")
    checked = []
    for upload in uploads:
        data = await upload.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status_code=400, detail="Each file must be 5 MB or less.")
        kind = detect_licence_type(data) or _office_kind(data)
        if kind not in allowed:
            raise HTTPException(status_code=400, detail=NOT_ALLOWED[allowed])
        checked.append(Attachment(data, kind, file_name(upload.filename, kind)))
    return checked


async def store(folder: str, files: Sequence[Attachment]) -> List[str]:
    """Save them. Returns their keys, in the same order. If one fails, none is kept."""
    keys: List[str] = []
    try:
        for file in files:
            keys.append(await storage_service.get_private_storage().save(
                f"{folder}/{uuid.uuid4().hex}.{file.kind}", file.data, file.content_type,
            ))
    except Exception:
        await delete(keys)
        raise
    return keys


async def delete(keys: Sequence[str]) -> None:
    """A failure is logged and never stops what the caller is doing."""
    for key in keys:
        try:
            await storage_service.get_private_storage().delete(key)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Could not delete attached file {key}: {e}")


async def link(item: Dict[str, Any], download: bool = False) -> Dict[str, Any]:
    """An expiring link to a stored file. Check who is asking before calling this. A browser can't show Office files."""
    found = await storage_service.private_link(
        item["file_key"], file_name=item["file_name"], content_type=item["content_type"],
        download=download or item["content_type"] in _OFFICE_TYPES.values(),
    )
    if found is None:
        raise HTTPException(status_code=404, detail="This file is no longer there.")
    return asdict(found)
