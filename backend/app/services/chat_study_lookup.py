"""Read-only lookup for personal study records from the chat composer."""
import re
from urllib.parse import urlencode

from sqlalchemy import func, or_
from sqlalchemy.orm import aliased

from backend.app.models.english_note import EnglishNote, NoteSection, NoteSource
from backend.app.models.word import Word
from backend.app.models.word_sense import WordSense
from backend.app.services.note_scope import note_scope

_HISTORY = re.compile(r'질문\s*(?:한\s*적|했었|했나|했어|했는지)|(?:전에|예전에|지난번에).*?(?:물어|질문)|'
                      r'질문\s*(?:기록|내역)|(?:대화|학습)\s*(?:기록|히스토리)')
_CONTINUATION = re.compile(r'전체(?:에서|로)?|다른\s*(?:대화|채팅)|(?:여기|이\s*대화).*말고')
_RECORDS = re.compile(r'단어장|(?:영어\s*)?노트|저장한\s*단어')
_READ = re.compile(r'불러|보여|찾아|검색|있(?:어|나|었|는지|잖아|지|나요|습니까)|저장됐|저장했|정리해\s*둔|뭐\s*있')
_NOTE_APPEND = re.compile(r"노트.*(?:에|에다)\s*(?:도\s*)?(?:이어서\s*|같이\s*)?(?:추가|덧붙|합쳐)|/notes/[0-9]+.*(?:추가|덧붙|합쳐)")
_QUOTED = re.compile(r'[`"“]([^`"”\n]{1,80})[`"”]')
_KOREAN_TARGET = re.compile(r'([가-힣]{2,30}?)(?:이라는|라는|이란|란)\s*(?:단어|표현|구문)')
_ALIASES = {'토큰': 'token'}
_ENGLISH = re.compile(r"[A-Za-z]+(?:['’\-][A-Za-z]+)*(?:[ +]+[A-Za-z]+(?:['’\-][A-Za-z]+)*)*")


_COUNT = re.compile(r'몇\s*(?:개|건|단어)|(?:전체|총)\s*(?:개수|건수)|개수|갯수')
_COUNT_WORDS = re.compile(r'단어(?![가-힣]|\s*뜻)|단어장|저장된\s*단어|단어(?:랑|와|하고|는|가|를|들)')
_COUNT_NOTES = re.compile(r'노트')


def count_request(question):
    if not _COUNT.search(question):
        return None
    words = bool(_COUNT_WORDS.search(question))
    notes = bool(_COUNT_NOTES.search(question))
    return (words, notes) if words or notes else None


def count_answer(db, request):
    words, notes = request
    parts = []
    if words:
        parts.append(f"단어 {db.query(Word.id).count():,}개")
    if notes:
        parts.append(f"영어 노트 {db.query(EnglishNote.id).filter(note_scope(db)).count():,}개")
    return "지금 저장된 항목은 " + ", ".join(parts) + "예요."


def lookup_request(question, history):
    if _NOTE_APPEND.search(question):
        return None
    previous = next((item['content'] for item in reversed(history) if item['role'] == 'user'), '')
    if _CONTINUATION.search(question) and _HISTORY.search(previous):
        question = previous
    record_request = bool(_RECORDS.search(question) and _READ.search(question))
    historical = bool(_HISTORY.search(question))
    if not (record_request or historical):
        return None
    quoted = _QUOTED.search(question)
    term = quoted[1].strip() if quoted else max(_ENGLISH.findall(question), key=len, default='')[:80]
    if not term and (korean := _KOREAN_TARGET.search(question)):
        term = korean[1]
    words = '단어장' in question or '저장한 단어' in question
    notes = '노트' in question
    return term, historical, notes or not words, words or not notes, question


def excerpt(value, limit):
    value = (value or '').strip()
    return value if len(value) <= limit else value[:limit].rstrip() + '…'


def note_records(db, terms, question):
    revision = aliased(NoteSection)
    latest_section_id = db.query(revision.id).filter(
        revision.note_id == EnglishNote.id
    ).order_by(revision.version.desc()).limit(1).correlate(EnglishNote).scalar_subquery()
    notes = db.query(EnglishNote, NoteSection.body).outerjoin(
        NoteSection, NoteSection.id == latest_section_id
    ).filter(note_scope(db))
    ordered = notes.order_by(EnglishNote.updated_at.desc(), EnglishNote.id.desc())

    # Prefer a note explicitly named in the question, even if the phrase is absent.
    named = ordered.filter(
        func.length(EnglishNote.title) >= 4,
        func.instr(question.lower(), func.lower(EnglishNote.title)) > 0,
    ).limit(3).all()
    if named:
        rows = named
    elif terms:
        rows = ordered.filter(or_(*(
            func.lower(column).contains(term.lower(), autoescape=True)
            for term in terms for column in (EnglishNote.title, EnglishNote.keywords, NoteSection.body)
        ))).limit(3).all()
    else:
        rows = ordered.limit(3).all()

    entries = []
    for note, body in rows:
        body = body or ''
        match = next((match for term in terms
                      if (match := re.search(re.escape(term), body, re.IGNORECASE))), None)
        if match:
            start = max(0, match.start() - 160)
            end = min(len(body), match.end() + 200)
            context = ('…' if start else '') + body[start:end].strip() + ('…' if end < len(body) else '')
            evidence = f'최신 본문 일치 구절\n{context}'
        else:
            evidence = '최신 본문에서 검색어와 일치하는 구절을 찾지 못했어요.\n' if terms and body else ''
            evidence += excerpt(body, 450) if body else '조회할 수 있는 본문이 없어요.'
        entries.append(f'• {note.title}\n/notes/{note.id}\n{evidence}')
    return '영어 노트\n' + ('\n\n'.join(entries) or '일치하는 영어 노트가 없어요.')


def lookup_answer(db, request):
    term, historical, wants_notes, wants_words, question = request
    if historical and not term:
        return '이전 질문 조회 대상이 확인되지 않았습니다.'
    terms = list(dict.fromkeys([term, _ALIASES.get(term, term)])) if term else []
    result = [f'“{term}” 학습 기록' if term else '최근 학습 기록']
    if historical:
        questions = db.query(NoteSource.question).filter(NoteSource.question != '')
        if term:
            questions = questions.filter(or_(*(NoteSource.question.contains(value, autoescape=True) for value in terms)))
        rows = questions.order_by(NoteSource.id.desc()).limit(12).all()
        items = list(dict.fromkeys(excerpt(question, 180) for question, in rows))[:4]
        result.append('이전 질문\n' + ('\n'.join('• ' + item for item in items) or '일치하는 질문 기록이 없어요.'))

    if wants_notes:
        result.append(note_records(db, terms, question))

    if wants_words:
        words = db.query(Word)
        if term:
            words = words.filter(or_(*(Word.vocabulary.contains(value, autoescape=True) for value in terms),
                                     Word.senses.any(WordSense.korean_meaning.contains(term, autoescape=True))))
        entries = []
        for word in words.order_by(Word.updated_at.desc(), Word.id.desc()).limit(5):
            meanings = db.query(WordSense.korean_meaning).filter_by(word_id=word.id).order_by(
                WordSense.display_order, WordSense.id
            ).limit(3).all()
            meaning = ' / '.join(value for value, in meanings if value) or word.definition
            link = '/words?' + urlencode({'keyword': word.vocabulary})
            entries.append(f'• {word.vocabulary} — {excerpt(meaning, 200)}\n{link}')
        result.append('단어장\n' + ('\n'.join(entries) or '일치하는 단어가 없어요.'))

    return '\n\n'.join(result)
