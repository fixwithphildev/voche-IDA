"""
DeepL translation of block text, cached until the source text changes.

A visitor never sees an error from here: with no key, or when DeepL fails or the monthly
quota is used up, the original text comes back with translated=False.
"""
import hashlib
import logging
from typing import Dict, List, Optional
from uuid import UUID

import httpx

from app.core.config import settings
from app.schemas.translations import TranslatedField

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5.0

# The tables that can be translated, and their key column. Each has a `language` tag column.
SOURCES = {
    "topics": "id",
    "clinical_trials": "trial_id",
    "guides": "id",
    "experience_reviews": "id",
}

# DeepL wants a regional variant when English is the target
_TARGETS = {"en": "EN-GB"}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def translate_fields(
    conn, source_table: str, source_id: UUID, fields: Dict[str, str], target_lang: str,
) -> Dict[str, TranslatedField]:
    """Each field in target_lang, or its original text with translated=False.
    The caller must have checked that the reader may see this row."""
    source_lang = await conn.fetchval(
        f"SELECT language FROM {source_table} WHERE {SOURCES[source_table]} = $1", source_id,
    ) or "en"
    result = {
        name: TranslatedField(text=text, translated=False, source_lang=source_lang)
        for name, text in fields.items()
    }
    if source_lang == target_lang or not settings.deepl_api_key or not fields:
        return result

    cached = {
        row["field_name"]: row
        for row in await conn.fetch(
            "SELECT field_name, translated_text, source_hash FROM translations_cache "
            "WHERE source_table = $1 AND source_id = $2 AND target_lang = $3",
            source_table, source_id, target_lang,
        )
    }
    missing = []
    for name, text in fields.items():
        row = cached.get(name)
        if row and row["source_hash"] == _hash(text):
            result[name] = TranslatedField(text=row["translated_text"], translated=True, source_lang=source_lang)
        else:
            missing.append(name)
    if not missing:
        return result

    texts = await _deepl([fields[name] for name in missing], source_lang, target_lang)
    if texts is None:
        return result

    await conn.executemany(
        """
        INSERT INTO translations_cache
            (source_table, source_id, field_name, target_lang, translated_text, source_hash)
        VALUES ($1, $2, $3, $4, $5, $6)
        ON CONFLICT (source_table, source_id, field_name, target_lang)
        DO UPDATE SET translated_text = EXCLUDED.translated_text, source_hash = EXCLUDED.source_hash,
                      updated_at = NOW()
        """,
        [(source_table, source_id, name, target_lang, text, _hash(fields[name]))
         for name, text in zip(missing, texts)],
    )
    for name, text in zip(missing, texts):
        result[name] = TranslatedField(text=text, translated=True, source_lang=source_lang)
    return result


async def _deepl(texts: List[str], source_lang: str, target_lang: str) -> Optional[List[str]]:
    """The translations in the same order, from one request. None if DeepL could not give them all."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(
                settings.deepl_api_url,
                headers={"Authorization": f"DeepL-Auth-Key {settings.deepl_api_key}"},
                data={
                    "text": texts,
                    "source_lang": source_lang.upper(),
                    "target_lang": _TARGETS.get(target_lang, target_lang.upper()),
                },
            )
        response.raise_for_status()
        translations = [str(item["text"]) for item in response.json()["translations"]]
        if len(translations) != len(texts):
            raise ValueError("wrong number of translations")
        return translations
    except Exception as e:
        # Only the kind of error: a message could repeat the request headers, which hold the key
        status_code = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
        logger.warning("DeepL translation failed (%s %s)", type(e).__name__, status_code or "")
        return None
