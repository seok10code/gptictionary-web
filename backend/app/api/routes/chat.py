import asyncio
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from anyio import CancelScope
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, StreamingResponse
from openai import AsyncOpenAI, OpenAIError
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.app.core.templates import templates
from backend.app.db.database import SessionLocal, get_db
from backend.app.models.chat import ChatConversation, ChatTurn
from backend.app.models.english_note import NoteSource
from backend.app.services.note_pair_queue import enqueue

router = APIRouter()
logger = logging.getLogger(__name__)
GENERATION_SECONDS = 90


STUDY_PROMPT = """너는 GPTictionary 영어 학습 도우미다. 사용자가 쓰는 언어로 답하고 영어 예문은 번역도 함께 적는다.
첫 문단에서 정답이나 자연스러운 번역부터 알려준다.
문장·표현 질문은 구조와 그 문맥에서의 의미를 풀어주고, 헷갈리기 쉬운 뉘앙스나 쓰임을 짚는다.
원문을 반복하는 대신 다른 상황의 예문을 1~2개 제공한다.
단어 질문은 핵심 뜻, 품사, 자주 쓰는 결합과 예문을 보여준다. 관련 없는 뜻을 모두 나열하지 않는다.
부정형, 의문형, 시제 변형 등 후속 질문에서는 어떤 이전 표현의 변형인지 명시하고 정확한 구조와 예문을 보여준다.
뜻, 구조, 예문처럼 읽기 쉬운 평문 항목으로 나눈다. 아주 단순한 질문이나 짧게 답해 달라는 요청에는 분량을 줄인다.
학습 기능이 수행됐다고 주장하지 않는다."""


class ChatQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    request_id: UUID
    question: str = Field(min_length=1, max_length=2000)


@router.get("/chat")
@router.get("/chat/{conversation_id}")
def chat_page(request: Request, conversation_id: UUID | None = None, db: Session = Depends(get_db)):
    conversation = db.get(ChatConversation, str(conversation_id)) if conversation_id else None
    if conversation_id and not conversation:
        raise HTTPException(404, "대화를 찾을 수 없어요.")
    has_turns = db.query(ChatTurn.id).filter(ChatTurn.conversation_id == ChatConversation.id).exists()
    conversations = db.query(ChatConversation).filter(has_turns).order_by(
        ChatConversation.updated_at.desc()
    ).all()
    turns = []
    if conversation:
        turns = db.query(ChatTurn).filter_by(conversation_id=conversation.id).order_by(ChatTurn.id).all()
    return templates.TemplateResponse(
        request=request, name="chat.html",
        context={"conversation": conversation, "conversations": conversations, "turns": turns},
    )


@router.post("/chat/new")
def new_chat(request: Request, db: Session = Depends(get_db)):
    conversation = ChatConversation(id=str(uuid4()))
    db.add(conversation)
    db.commit()
    if request.headers.get("accept") == "application/json":
        return {"id": conversation.id}
    return RedirectResponse(f"/chat/{conversation.id}", status_code=303)


def reserve_turn(db, conversation_id, payload):
    conversation = db.query(ChatConversation).filter_by(id=conversation_id).with_for_update().first()
    if not conversation:
        raise HTTPException(404, "대화를 찾을 수 없어요.")
    existing = db.query(ChatTurn).filter_by(request_id=str(payload.request_id)).first()
    if existing:
        if existing.conversation_id == conversation_id and existing.question == payload.question and existing.status == "done":
            return existing.id, existing.answer, []
        raise HTTPException(409, "이미 접수된 요청이에요. 대화를 새로고침해 주세요.")

    pending = db.query(ChatTurn).filter_by(conversation_id=conversation_id, status="pending").first()
    now = datetime.utcnow()
    if pending:
        if pending.created_at > now - timedelta(seconds=GENERATION_SECONDS + 15):
            raise HTTPException(409, "이전 답변을 생성 중이에요.")
        pending.status = "failed"

    recent = db.query(ChatTurn).filter_by(conversation_id=conversation_id, status="done").order_by(
        ChatTurn.id.desc()
    ).limit(6).all()
    messages = []
    budget = 6000
    for turn in recent:
        if len(turn.question) + len(turn.answer) > budget:
            break
        budget -= len(turn.question) + len(turn.answer)
        messages[0:0] = [
            {"role": "user", "content": turn.question},
            {"role": "assistant", "content": turn.answer},
        ]
    if not recent:
        conversation.title = payload.question.splitlines()[0][:100]
    conversation.updated_at = now
    turn = ChatTurn(conversation_id=conversation_id, request_id=str(payload.request_id), question=payload.question)
    db.add(turn)
    db.flush()
    turn_id = turn.id
    db.commit()
    return turn_id, None, messages


def finish_turn(conversation_id, turn_id, answer):
    with SessionLocal() as db:
        conversation = db.query(ChatConversation).filter_by(id=conversation_id).with_for_update().one()
        turn = db.get(ChatTurn, turn_id)
        if turn.status != "pending":
            return False
        if answer is None:
            turn.status = "failed"
            db.commit()
            return False

        previous = db.query(ChatTurn).filter(
            ChatTurn.conversation_id == conversation_id, ChatTurn.status == "done", ChatTurn.id < turn_id
        ).order_by(ChatTurn.id.desc()).first()
        source = NoteSource(
            source_key=hashlib.sha256(f"internal-chat:{turn.request_id}".encode()).hexdigest(),
            conversation_id=f"internal-chat:{conversation_id}",
            message_id=turn.request_id,
            collection="GPTictionary AI Chat",
            question=turn.question,
            answer=answer,
        )
        db.add(source)
        db.flush()
        enqueue(db, source, "chat", {
            "snapshot_stable": True,
            "order_known": True,
            "previous_question_id": previous.request_id if previous else None,
        })
        turn.answer = answer
        turn.status = "done"
        conversation.updated_at = datetime.utcnow()
        db.commit()
        return True


def event(kind, **data):
    return f"data: {json.dumps({'kind': kind, **data}, ensure_ascii=False)}\n\n"


async def stream_answer(conversation_id, turn_id, messages, cached):
    if cached is not None:
        yield event("delta", text=cached)
        yield event("saved")
        return

    parts = []
    saved = False
    finish_reason = None
    try:
        async with asyncio.timeout(GENERATION_SECONDS):
            async with AsyncOpenAI(timeout=30, max_retries=0) as client:
                stream = await client.chat.completions.create(
                    model=os.getenv("GPTICTIONARY_CHAT_MODEL") or "gpt-4o-mini",
                    store=False,
                    messages=messages, stream=True, max_completion_tokens=700,
                )
                async with stream:
                    async for chunk in stream:
                        if chunk.choices:
                            choice = chunk.choices[0]
                            if choice.finish_reason:
                                finish_reason = choice.finish_reason
                            if choice.delta.content:
                                parts.append(choice.delta.content)
                                yield event("delta", text=choice.delta.content)
        answer = "".join(parts).strip()
        if finish_reason != "stop" or not answer:
            raise ValueError("Incomplete chat response")
        if not await run_in_threadpool(finish_turn, conversation_id, turn_id, answer):
            raise ValueError("Chat turn expired")
    except (OpenAIError, TimeoutError, ValueError) as error:
        logger.warning("Chat turn %s failed (%s)", turn_id, type(error).__name__)
        failure = "답변을 완료하지 못했어요. 질문을 다시 보낼 수 있어요."
    except Exception:
        logger.error("Could not persist chat turn %s", turn_id)
        failure = "답변을 저장하지 못했어요. 다시 시도해 주세요."
    else:
        saved = True
    finally:
        if not saved:
            with CancelScope(shield=True):
                try:
                    await run_in_threadpool(finish_turn, conversation_id, turn_id, None)
                except Exception:
                    logger.error("Could not release chat turn %s", turn_id)
    if saved:
        yield event("saved")
    else:
        yield event("error", text=failure)


@router.post("/api/chat/{conversation_id}/turns")
def send_message(conversation_id: UUID, payload: ChatQuestion):
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(503, "서버의 OPENAI_API_KEY 설정을 확인해 주세요.")
    with SessionLocal() as db:
        turn_id, cached, history = reserve_turn(db, str(conversation_id), payload)
    messages = [
        {"role": "system", "content": STUDY_PROMPT},
        *history,
        {"role": "user", "content": payload.question},
    ]
    return StreamingResponse(
        stream_answer(str(conversation_id), turn_id, messages, cached),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
