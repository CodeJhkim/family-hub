from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select, text

from .auth import CurrentMember, Db
from .db import database_path
from .knowledge_extract import DEFAULT_PRIORITIES, FORMATS, MAX_FILE, MAX_TEXT, ExtractionError, local_provider, sources_for, summarize
from .models import KnowledgeAttachment, KnowledgeChunk, KnowledgeDocument, KnowledgeSettings

router = APIRouter(prefix="/api/v1/knowledge")
uploads = database_path.parent / "uploads"
CATEGORIES = ("생활", "집 관리", "가전", "가족 일정 참고", "기타")
Priority = Literal["ollama", "lm_studio", "markdown", "unused"]
FILE = Annotated[UploadFile, File()]


class Priorities(BaseModel):
    priorities: list[Priority] = Field(min_length=3, max_length=3)

    @field_validator("priorities")
    @classmethod
    def distinct(cls, values):
        assigned = [value for value in values if value != "unused"]
        if not assigned or len(assigned) != len(set(assigned)):
            raise ValueError("처리 방식을 하나 이상 선택하고 중복을 제거해 주세요.")
        return values


class DocumentInput(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    body: str = Field("", max_length=100_000)
    summary: str = Field("", max_length=8_000)
    category: Literal["생활", "집 관리", "가전", "가족 일정 참고", "기타"] = "기타"
    tags: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(default_factory=list, max_length=20)
    published: bool = False

    @field_validator("title")
    @classmethod
    def title_required(cls, value):
        if not value.strip():
            raise ValueError("제목을 입력해 주세요.")
        return value.strip()


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def check_admin(actor):
    if actor.role != "admin":
        raise HTTPException(403, "관리자만 추출 방식을 변경할 수 있습니다.")


def priorities(db):
    config = db.get(KnowledgeSettings, 1)
    return config.priorities if config else list(DEFAULT_PRIORITIES)


@router.get("/settings")
def read_settings(actor: CurrentMember, db: Db):
    check_admin(actor)
    available = {}
    for provider in ("ollama", "lm_studio"):
        try:
            local_provider(provider)
        except ExtractionError:
            available[provider] = False
        else:
            available[provider] = True
    return {"priorities": priorities(db), "model_configured": available}


@router.put("/settings")
def update_settings(data: Priorities, actor: CurrentMember, db: Db):
    check_admin(actor)
    db.merge(KnowledgeSettings(id=1, priorities=data.priorities))
    db.commit()
    return read_settings(actor, db)


def can_edit(document, actor):
    return actor.role == "admin" or document.created_by == actor.id


def document_for(db, document_id, actor, *, edit=False):
    document = db.get(KnowledgeDocument, document_id)
    if not document or (not document.published and not can_edit(document, actor)):
        raise HTTPException(404, "기록을 찾을 수 없습니다.")
    if edit and not can_edit(document, actor):
        raise HTTPException(403, "기록을 수정할 권한이 없습니다.")
    return document


def attachments_for(db, document_id):
    return db.scalars(
        select(KnowledgeAttachment).where(KnowledgeAttachment.document_id == document_id).order_by(KnowledgeAttachment.id)
    ).all()


def chunks_for(db, document_id):
    return db.execute(select(KnowledgeChunk, KnowledgeAttachment).join(
        KnowledgeAttachment, KnowledgeAttachment.id == KnowledgeChunk.attachment_id
    ).where(KnowledgeAttachment.document_id == document_id).order_by(
        KnowledgeAttachment.id, KnowledgeChunk.page, KnowledgeChunk.id
    )).all()


def view(document, actor):
    return {
        "id": document.id, "title": document.title, "body": document.body, "summary": document.summary,
        "category": document.category, "tags": document.tags, "published": document.published,
        "updated_at": document.updated_at.isoformat(), "created_by": document.created_by,
        "can_edit": can_edit(document, actor),
    }


def attachment_view(attachment):
    return {"id": attachment.id, "filename": attachment.filename, "status": attachment.status}


def index_document(db, document):
    db.execute(text("DELETE FROM knowledge_fts WHERE document_id = :id"), {"id": document.id})
    if document.published:
        entries = [document.title, document.summary, document.body, *document.tags]
        entries.extend(row.content for row, _ in chunks_for(db, document.id))
        db.execute(text("INSERT INTO knowledge_fts(document_id, content) VALUES (:id, :content)"), {
            "id": document.id, "content": "\n".join(entries),
        })


def preview(rows, query):
    if not query:
        return []
    needle = query.casefold()
    matches = []
    for row, attachment in rows:
        offset = row.content.casefold().find(needle)
        if offset >= 0:
            matches.append({
                "attachment_id": attachment.id, "filename": attachment.filename, "page": row.page,
                "excerpt": row.content[max(offset - 45, 0):offset + len(query) + 80],
            })
        if len(matches) == 3:
            break
    return matches


@router.get("")
def list_documents(actor: CurrentMember, db: Db, q: str = Query("", max_length=120),
                   category: str = Query("", max_length=40), tag: str = Query("", max_length=40)):
    q = q.strip()
    statement = select(KnowledgeDocument).order_by(KnowledgeDocument.updated_at.desc()).where(
        KnowledgeDocument.published | (KnowledgeDocument.created_by == actor.id) | (actor.role == "admin")
    )
    if category:
        statement = statement.where(KnowledgeDocument.category == category)
    if q:
        phrase = '"' + q.replace('"', '""') + '"'
        needle = q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        statement = statement.where(text(
            "knowledge_documents.id IN (SELECT document_id FROM knowledge_fts WHERE knowledge_fts MATCH :phrase) "
            "OR knowledge_documents.id IN (SELECT document_id FROM knowledge_fts "
            "WHERE lower(content) LIKE :needle ESCAPE '\\')"
        )).params(phrase=phrase, needle=f"%{needle}%")
    result = []
    for document in db.scalars(statement):
        if tag and tag.casefold() not in {item.casefold() for item in document.tags}:
            continue
        results = preview(chunks_for(db, document.id), q) if q else []
        result.append({
            "id": document.id, "title": document.title, "summary": document.summary or document.body[:240],
            "category": document.category, "tags": document.tags, "published": document.published,
            "matches": results,
        })
        if len(result) == 100:
            break
    return result


@router.post("", status_code=201)
def create_document(body: DocumentInput, actor: CurrentMember, db: Db):
    document = KnowledgeDocument(**body.model_dump(), created_by=actor.id, updated_at=now())
    db.add(document)
    db.flush()
    index_document(db, document)
    db.commit()
    return view(document, actor)


@router.get("/{document_id}")
def read_document(document_id: int, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor)
    return {**view(document, actor), "attachments": [attachment_view(row) for row in attachments_for(db, document_id)]}


@router.put("/{document_id}")
def update_document(document_id: int, body: DocumentInput, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor, edit=True)
    for name, value in body.model_dump().items():
        setattr(document, name, value)
    document.updated_at = now()
    index_document(db, document)
    db.commit()
    return view(document, actor)


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: int, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor, edit=True)
    db.execute(text("DELETE FROM knowledge_fts WHERE document_id = :id"), {"id": document.id})
    paths = [uploads / row.storage_key for row in attachments_for(db, document_id)]
    db.delete(document)
    db.commit()
    for path in paths:
        path.unlink(missing_ok=True)


def bounded_upload(file, limit):
    content = file.file.read(limit + 1)
    if not content or len(content) > limit:
        raise HTTPException(422, "파일이 비어 있거나 크기 제한을 초과했습니다.")
    return content


@router.post("/{document_id}/attachments", status_code=201)
def add_attachment(document_id: int, file: FILE, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor, edit=True)
    filename = Path((file.filename or "").replace("\\", "/")).name
    mime = FORMATS.get(Path(filename).suffix.lower())
    if not mime or len(filename) > 240:
        raise HTTPException(415, "지원 형식은 JPG·PNG·WebP, PDF, TXT·Markdown·DOCX입니다.")
    if len(attachments_for(db, document_id)) >= 12:
        raise HTTPException(422, "기록에 첨부는 최대 12개까지 추가할 수 있습니다.")
    content = bounded_upload(file, MAX_FILE)
    uploads.mkdir(parents=True, exist_ok=True)
    store_key = uuid4().hex
    path = uploads / store_key
    document.updated_at = now()
    record = KnowledgeAttachment(document_id=document_id, filename=filename, storage_key=store_key,
                                 mime_type=mime, size_bytes=len(content), status="pending")
    try:
        with path.open("xb") as output:
            output.write(content)
        db.add(record)
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return attachment_view(record)


@router.get("/{document_id}/attachments/{attachment_id}")
def download_attachment(document_id: int, attachment_id: int, actor: CurrentMember, db: Db):
    document_for(db, document_id, actor)
    row = db.get(KnowledgeAttachment, attachment_id)
    if not row or row.document_id != document_id or not (uploads / row.storage_key).is_file():
        raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
    return FileResponse(
        uploads / row.storage_key, filename=row.filename, media_type=row.mime_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.get("/{document_id}/attachments/{attachment_id}/text")
def attachment_text(document_id: int, attachment_id: int, actor: CurrentMember, db: Db):
    document_for(db, document_id, actor)
    row = db.get(KnowledgeAttachment, attachment_id)
    if not row or row.document_id != document_id:
        raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.attachment_id == attachment_id).order_by(
        KnowledgeChunk.page, KnowledgeChunk.id
    ))
    return [{"page": chunk.page, "content": chunk.content} for chunk in chunks]


@router.delete("/{document_id}/attachments/{attachment_id}", status_code=204)
def remove_attachment(document_id: int, attachment_id: int, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor, edit=True)
    row = db.get(KnowledgeAttachment, attachment_id)
    if not row or row.document_id != document_id:
        raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
    path = uploads / row.storage_key
    db.delete(row)
    db.flush()
    document.updated_at = now()
    index_document(db, document)
    db.commit()
    path.unlink(missing_ok=True)


@router.post("/{document_id}/markdown")
def import_markdown(document_id: int, file: FILE, actor: CurrentMember, db: Db):
    document_for(db, document_id, actor, edit=True)
    if Path(file.filename or "").suffix.lower() != ".md":
        raise HTTPException(415, "Markdown(.md) 파일을 선택해 주세요.")
    try:
        body = bounded_upload(file, 400_000).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "UTF-8로 저장한 Markdown을 올려 주세요.") from None
    if not body.strip() or len(body) > 100_000:
        raise HTTPException(422, "Markdown은 1~100,000자까지 입력할 수 있습니다.")
    return {"body": body}


@router.post("/{document_id}/extract")
def extract(document_id: int, actor: CurrentMember, db: Db):
    document = document_for(db, document_id, actor, edit=True)
    order = priorities(db)
    body = document.body
    revision = document.updated_at
    files = [(row.id, uploads / row.storage_key, row.mime_type) for row in attachments_for(db, document_id)]
    db.rollback()

    sources, broken = [], set()
    available_text = 0
    for attachment_id, path, mime in files:
        try:
            pages = sources_for(path, mime)
            available_text += sum(len(page.text) for page in pages)
            if available_text > MAX_TEXT or sum(page.image is not None for _, page in sources) + sum(
                page.image is not None for page in pages
            ) > 16:
                raise HTTPException(422, "자동 처리 범위를 초과했습니다. 첨부를 나누거나 Markdown을 올려 주세요.")
            sources.extend((attachment_id, page) for page in pages)
        except HTTPException:
            raise
        except Exception:
            broken.add(attachment_id)

    chunks = [(key, page.page, page.text.strip()) for key, page in sources if page.text.strip()]
    hints = []
    provider_used = None
    draft = ""
    for provider in order:
        if provider == "unused":
            continue
        if provider == "markdown":
            break
        try:
            chunks, draft = summarize(provider, body, sources)
        except ExtractionError as error:
            hints.append({"provider": provider, "message": str(error)})
        else:
            provider_used = provider
            break

    # An editor may have updated the document while a model was responding.
    db.execute(text("BEGIN IMMEDIATE"))
    current = db.get(KnowledgeDocument, document_id)
    if not current or current.updated_at != revision:
        raise HTTPException(409, "처리 중 기록이 바뀌었습니다. 다시 시도해 주세요.")
    for row in attachments_for(db, document_id):
        if row.id in broken:
            if row.status != "indexed":
                row.status = "needs_markdown"
        elif provider_used or row.status != "indexed":
            db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.attachment_id == row.id))
            found = [(page, value) for key, page, value in chunks if key == row.id]
            row.status = "indexed" if found and (provider_used or all(
                page.image is None for key, page in sources if key == row.id
            )) else "needs_markdown"
            db.add_all(KnowledgeChunk(attachment_id=row.id, page=page, content=value) for page, value in found)
    if current.published:
        index_document(db, current)
    current.updated_at = now()
    db.commit()
    return {
        "status": "ready" if provider_used and not broken else "needs_markdown",
        "provider": provider_used,
        "summary_draft": draft,
        "attempts": hints,
    }
