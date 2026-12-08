"""Visibility shared by the English note list and chat lookups."""
from sqlalchemy import or_

from backend.app.models.english_note import EnglishNote
from backend.app.models.note_auto import AutoTopic, AutoConversation
from backend.app.models.note_pair_queue import NotePairDocument


def note_scope(db):
    managed = db.query(AutoTopic.key).filter(AutoTopic.note_id == EnglishNote.id).exists()
    current = db.query(AutoTopic.key).join(
        AutoConversation, AutoConversation.key == AutoTopic.conversation_key
    ).filter(AutoTopic.note_id == EnglishNote.id, AutoTopic.active.is_(True)).exists()
    paired = db.query(NotePairDocument.note_id).filter(NotePairDocument.note_id == EnglishNote.id).exists()
    return or_(paired, current, ~managed)
