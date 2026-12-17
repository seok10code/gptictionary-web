import hmac
import math
import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session, selectinload

from backend.app.core.templates import templates
from backend.app.db.database import get_db
from backend.app.models.note_auto_word_scope import AutoWordScope
from backend.app.models.word import Word
from backend.app.models.word_sense import WordSense
from backend.app.models.word_sense_exclusion import WordSenseExclusion
from backend.app.schemas.word import WordCreate
from backend.app.services.word_service import save_extracted_word


router = APIRouter()


def get_words_with_senses_paginated(
    db: Session,
    page: int,
    per_page: int,
    keyword: str,
    sort: str,
):
    clean_keyword = keyword.strip()

    query = (
        db.query(Word)
        .options(selectinload(Word.senses))
    )

    if clean_keyword:
        like_keyword = f"%{clean_keyword}%"

        query = (
            query
            .outerjoin(
                WordSense,
                WordSense.word_id == Word.id,
            )
            .filter(
                or_(
                    Word.vocabulary.ilike(like_keyword),
                    Word.definition.ilike(like_keyword),
                    WordSense.korean_meaning.ilike(like_keyword),
                    WordSense.search_keywords_json.ilike(like_keyword),
                )
            )
            .distinct()
        )

    from backend.app.services.note_auto_word_scope import visible_words
    query = visible_words(query, db)

    total_count = query.count()

    if sort == "abc":
        query = query.order_by(
            Word.vocabulary.asc(),
            Word.id.asc(),
        )
    elif sort == "id":
        query = query.order_by(Word.id.asc())
    elif sort == "priority":
        query = query.order_by(
            Word.priority.desc(),
            Word.updated_at.desc(),
            Word.id.desc(),
        )
    elif sort == "memorize":
        query = query.order_by(
            Word.memorize_count.asc(),
            Word.updated_at.desc(),
            Word.id.desc(),
        )
    else:
        query = query.order_by(
            Word.created_at.desc(),
            Word.id.desc(),
        )

    words = (
        query
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return words, total_count


@router.get("/words")
def words_page(
    request: Request,
    page: int = Query(1, ge=1),
    keyword: str = "",
    sort: str = "latest",
    db: Session = Depends(get_db),
):
    per_page = 12

    words, total_count = get_words_with_senses_paginated(
        db=db,
        page=page,
        per_page=per_page,
        keyword=keyword,
        sort=sort,
    )

    total_pages = max(
        1,
        math.ceil(total_count / per_page),
    )

    if page > total_pages:
        page = total_pages
        words, _ = get_words_with_senses_paginated(db, page, per_page, keyword, sort)

    return templates.TemplateResponse(
        request=request,
        name="words.html",
        context={
            "words": words,
            "page": page,
            "per_page": per_page,
            "total_count": total_count,
            "total_pages": total_pages,
            "keyword": keyword,
            "sort": sort,
            "delete_csrf": request.session.setdefault("word_delete_csrf", secrets.token_urlsafe(32)),
        },
    )


@router.post("/words/{word_id:int}/delete")
def delete_word(
    word_id: int,
    request: Request,
    csrf: str = Form(...),
    page: int = Form(1, ge=1),
    keyword: str = Form(""),
    sort: str = Form("latest"),
    db: Session = Depends(get_db),
):
    expected = request.session.get("word_delete_csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), csrf.encode()):
        raise HTTPException(403, "단어장을 새로고침한 뒤 다시 실행해 주세요.")

    word = db.query(Word.id).filter(Word.id == word_id).with_for_update().first()
    if word:
        sense_ids = select(WordSense.id).where(WordSense.word_id == word_id)
        db.execute(delete(WordSenseExclusion).where(WordSenseExclusion.sense_id.in_(sense_ids)))
        db.execute(delete(AutoWordScope).where(AutoWordScope.word_id == word_id))
        # Database cascades remove senses and their dependent quiz/study rows.
        db.execute(delete(Word).where(Word.id == word_id))
        db.commit()

    query = urlencode({"page": page, "keyword": keyword, "sort": sort})
    return RedirectResponse(url=f"/words?{query}", status_code=303)


@router.post("/api/words/save")
def save_word(
    word: WordCreate,
    db: Session = Depends(get_db),
):
    return save_extracted_word(
        db=db,
        word=word,
    )
