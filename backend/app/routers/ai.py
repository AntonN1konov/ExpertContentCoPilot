from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import AIRequestLog, Material, MaterialType, Release, User
from app.schemas import AIChatBody, AIChatResponse, AIRequestLogOut

router = APIRouter(prefix="/releases", tags=["ai"])


def _get_owned_release(db: Session, release_id: str, user: User) -> Release:
    r = db.get(Release, release_id)
    if not r or r.owner_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Release not found")
    return r


def _build_materials_context(db: Session, release_id: str) -> str:
    parts: list[str] = []
    for m in db.query(Material).filter(Material.release_id == release_id).order_by(Material.created_at.asc()).all():
        if m.type == MaterialType.LINK.value and m.link_url:
            parts.append(f"[Ссылка] {m.link_url}")
        elif m.type == MaterialType.NOTE.value and m.note_text:
            parts.append(f"[Заметка]\n{m.note_text}")
        elif m.type == MaterialType.FILE.value and m.file_original_name:
            parts.append(f"[Файл] {m.file_original_name}")
    if not parts:
        return ""
    return "\n\n--- Материалы выпуска ---\n" + "\n\n".join(parts)


@router.post("/{release_id}/ai/chat", response_model=AIChatResponse)
def ai_chat_stub(
    release_id: str,
    body: AIChatBody,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """
    Заглушка: интеграция с OpenAI будет добавлена позже.
    Запрос и ответ логируются; при include_materials в контекст подставляются материалы выпуска.
    """
    _get_owned_release(db, release_id, user)
    context = ""
    if body.include_materials:
        context = _build_materials_context(db, release_id)

    # Имитация ответа модели (без вызова внешнего API)
    stub_lines = [
        "[Демо-режим] Интеграция с языковой моделью ещё не подключена.",
        "Ниже показан ваш запрос и, при необходимости, контекст материалов выпуска.",
        "",
        "Запрос пользователя:",
        body.prompt.strip(),
    ]
    if context:
        stub_lines.extend(["", "Контекст (фрагмент):", context[:4000] + ("..." if len(context) > 4000 else "")])
    response_text = "\n".join(stub_lines)

    log = AIRequestLog(
        release_id=release_id,
        user_id=user.id,
        prompt=body.prompt,
        response=response_text,
        model_name=None,
        materials_context_included=body.include_materials,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return AIChatResponse(response=response_text, request_id=log.id)


@router.get("/{release_id}/ai/history", response_model=list[AIRequestLogOut])
def ai_history(
    release_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _get_owned_release(db, release_id, user)
    rows = (
        db.query(AIRequestLog)
        .filter(AIRequestLog.release_id == release_id)
        .order_by(AIRequestLog.created_at.desc())
        .all()
    )
    return rows
