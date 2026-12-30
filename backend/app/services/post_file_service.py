"""Adding files to a post or a reply. Who can read the text can open them, and they are deleted with it."""
from contextlib import asynccontextmanager
from typing import Any, Optional, Sequence

from fastapi import HTTPException, UploadFile

from app.models.content_file_model import ContentFileModel
from app.services import attachment_service as attachments

MAX_FILES_PER_DAY = 20


@asynccontextmanager
async def saved(conn, writer_id: Any, folder: str, uploads: Optional[Sequence[UploadFile]]):
    """Checks and saves the files of a new text. They are deleted again if the text can't be saved."""
    checked = await attachments.read(uploads, attachments.WITH_OFFICE)
    if checked and await ContentFileModel(conn).added_today(writer_id) + len(checked) > MAX_FILES_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You can add {MAX_FILES_PER_DAY} files a day. Try again tomorrow.")
    keys = await attachments.store(folder, checked)
    try:
        yield [(key, file.name, file.content_type, len(file.data)) for key, file in zip(keys, checked)]
    except Exception:
        await attachments.delete(keys)
        raise


async def clean_up(conn, post_id: Any) -> None:
    """After a post or a reply to it was deleted."""
    await attachments.delete(await ContentFileModel(conn).drop(post_id=post_id))
