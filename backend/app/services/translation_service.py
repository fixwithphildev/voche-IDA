"""
DeepL translation of block text, cached until the source text changes.

A visitor never sees an error from here: with no key, or when DeepL fails or the monthly
quota is used up, the original text comes back with translated=False.
"""
import hashlib
import logging
from typing import Dict, List, Optional, Tuple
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

# Their `language` tag is not reliable (the review form does not send one), so DeepL detects it
_DETECTED = {"experience_reviews"}

# DeepL wants a regional variant when English is the target
_TARGETS = {"en": "EN-GB"}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def translate_fields(
    pool, source_table: str, source_id: UUID, fields: Dict[str, str], target_lang: str,
) -> Dict[str, TranslatedField]:
    """Each field in target_lang, or its original text with translated=False.
    The caller must have checked that the reader may see this row.

    Takes the pool, not a connection: none is held while DeepL is called, so a slow DeepL
    cannot use up the pool and stall the rest of the API.

    For tables in _DETECTED the source language is DeepL's answer, and the cache keeps it
    on a first line above the translation."""
    detect = source_table in _DETECTED
    async with pool.acquire() as conn:
        tag = await conn.fetchval(
            f"SELECT language FROM {source_table} WHERE {SOURCES[source_table]} = $1", source_id,
        ) or "en"
        result = {
            name: TranslatedField(text=text, translated=False, source_lang=tag)
            for name, text in fields.items()
        }
        if (tag == target_lang and not detect) or not settings.deepl_api_key or not fields:
            return result
        cached = {
            row["field_name"]: row
            for row in await conn.fetch(
                "SELECT field_name, translated_text, source_hash FROM translations_cache "
                "WHERE source_table = $1 AND source_id = $2 AND target_lang = $3",
                source_table, source_id, target_lang,
            )
        }

    def done(name: str, source_lang: str, text: str) -> TranslatedField:
        if source_lang == target_lang:  # nothing to translate: keep the writer's own words
            return TranslatedField(text=fields[name], translated=False, source_lang=source_lang)
        return TranslatedField(text=text, translated=True, source_lang=source_lang)

    missing = []
    for name, text in fields.items():
        row = cached.get(name)
        if row and row["source_hash"] == _hash(text):
            stored = row["translated_text"]
            source_lang, stored = stored.split("\n", 1) if detect else (tag, stored)
            result[name] = done(name, source_lang, stored)
        else:
            missing.append(name)
    if not missing:
        return result

    answers = await _deepl([fields[name] for name in missing], None if detect else tag, target_lang)
    if answers is None:
        return result

    rows = []
    for name, (text, detected) in zip(missing, answers):
        source_lang = detected if detect else tag
        result[name] = done(name, source_lang, text)
        stored = f"{source_lang}\n{text}" if detect else text
        rows.append((source_table, source_id, name, target_lang, stored, _hash(fields[name])))

    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO translations_cache
                (source_table, source_id, field_name, target_lang, translated_text, source_hash)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (source_table, source_id, field_name, target_lang)
            DO UPDATE SET translated_text = EXCLUDED.translated_text, source_hash = EXCLUDED.source_hash,
                          updated_at = NOW()
            """,
            rows,
        )
    return result


async def _deepl(
    texts: List[str], source_lang: Optional[str], target_lang: str,
) -> Optional[List[Tuple[str, Optional[str]]]]:
    """(translation, detected source language) for each text, in order, from one request.
    With no source_lang DeepL detects it. None if DeepL could not give a usable answer for all."""
    data = {"text": texts, "target_lang": _TARGETS.get(target_lang, target_lang.upper())}
    if source_lang:
        data["source_lang"] = source_lang.upper()
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(
                settings.deepl_api_url,
                headers={"Authorization": f"DeepL-Auth-Key {settings.deepl_api_key}"},
                data=data,
            )
        response.raise_for_status()
        answers = []
        for item in response.json()["translations"]:
            text, detected = item["text"], item.get("detected_source_language")
            if not isinstance(text, str) or not (source_lang or (isinstance(detected, str) and detected.isalpha())):
                raise ValueError("unusable translation")
            answers.append((text, None if source_lang else detected.lower()))
        if len(answers) != len(texts):
            raise ValueError("wrong number of translations")
        return answers
    except Exception as e:
        # Only the kind of error: a message could repeat the request headers, which hold the key
        status_code = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else None
        logger.warning("DeepL translation failed (%s %s)", type(e).__name__, status_code or "")
        return None
