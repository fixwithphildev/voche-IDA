"""Machine translation of the text on a block's page. Public: only rows anyone may see."""
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from app.db.postgres import PostgresDB
from app.models.clinical_model import ClinicalModel
from app.models.guide_model import GuideModel
from app.models.review_model import ReviewModel
from app.models.topic_model import TopicModel
from app.schemas.translations import TranslatableTable, TranslatedList, Translation
from app.services.translation_service import translate_fields

router = APIRouter(tags=["Translation"])

_FIELDS = {
    TranslatableTable.TOPICS: ("plain_summary", "key_facts"),
    TranslatableTable.CLINICAL_TRIALS: (
        "plain_summary", "visits_and_time", "costs_and_compensation", "lay_results_summary",
    ),
    TranslatableTable.GUIDES: ("title", "body_markdown"),
    TranslatableTable.EXPERIENCE_REVIEWS: ("review_text",),
}


async def _public_row(conn, table: TranslatableTable, source_id: UUID) -> Optional[Dict[str, Any]]:
    """The row as the public pages read it, or None if they would not show it."""
    if table is TranslatableTable.TOPICS:
        return await TopicModel(conn).by_id(source_id)
    if table is TranslatableTable.CLINICAL_TRIALS:
        return await ClinicalModel(conn).get_trial_by_id(str(source_id))
    if table is TranslatableTable.GUIDES:
        return await GuideModel(conn).detail(guide_id=source_id)
    review = await ReviewModel(conn).published_one(source_id)
    # As on the trial's reviews list: a draft trial shows nothing
    if review and await ClinicalModel(conn).get_trial_status(str(review["trial_id"])) != "Draft":
        return review
    return None


@router.get("/translate", response_model=Translation)
async def translate(
    source_table: TranslatableTable,
    source_id: UUID,
    lang: str = Query(..., pattern="^(en|fr|es|ar)$"),
):
    """The block's text in `lang`. Fields that could not be translated hold the original text."""
    # Not get_connection: that would hold a connection for the whole request, DeepL call included
    pool = PostgresDB.get_pool()
    async with pool.acquire() as conn:
        row = await _public_row(conn, source_table, source_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")

    texts: Dict[str, str] = {}
    lists: Dict[str, list] = {}  # field name -> the names its items are cached under
    for name in _FIELDS[source_table]:
        value = row.get(name)
        if isinstance(value, list):
            items = {f"{name}.{i}": item for i, item in enumerate(value)}
            texts.update(items)
            if items:
                lists[name] = list(items)
        elif value:
            texts[name] = value

    fields = await translate_fields(pool, source_table.value, source_id, texts, lang)

    for name, item_names in lists.items():
        items = [fields.pop(item_name) for item_name in item_names]
        done = all(item.translated for item in items)
        fields[name] = TranslatedList(
            text=[item.text if done else texts[item_name] for item, item_name in zip(items, item_names)],
            translated=done, source_lang=items[0].source_lang,
        )
    return Translation(source_table=source_table, source_id=source_id, lang=lang, fields=fields)
