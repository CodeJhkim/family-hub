from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadData, URLSafeTimedSerializer
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db, settings
from .models import Member

router = APIRouter(prefix="/api/v1")
Db = Annotated[Session, Depends(get_db)]
password_hash = PasswordHash.recommended()
dummy_hash = password_hash.hash("unavailable-account")
COOKIE = "family_hub_session"
SESSION_SECONDS = 30 * 24 * 60 * 60


def serializer():
    secret = settings.family_hub_session_secret
    if not secret or len(secret.get_secret_value()) < 32:
        raise HTTPException(503, "세션 설정이 필요합니다.")
    return URLSafeTimedSerializer(secret.get_secret_value(), salt="family-hub-session")


def authenticated_member(request: Request, db: Db):
    token = request.cookies.get(COOKIE)
    if token:
        try:
            data = serializer().loads(token, max_age=SESSION_SECONDS)
        except BadData:
            data = None
        if data:
            member = db.get(Member, data["id"])
            if member and data["version"] == sha256(member.password_hash.encode()).hexdigest():
                return member
    raise HTTPException(401, "로그인이 필요합니다.")


CurrentMember = Annotated[Member, Depends(authenticated_member)]


class Credentials(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=256)


class MemberView(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    color_hex: str


class MemberDetails(MemberView):
    telegram_user_id: int | None


class MemberChanges(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=60)
    color_hex: str | None = Field(None, pattern=r"^#[a-fA-F0-9]{6}$")
    telegram_user_id: int | None = Field(None, gt=0)
    password: str | None = Field(None, min_length=8, max_length=256)


@router.post("/auth/login", response_model=MemberDetails)
def login(credentials: Credentials, response: Response, db: Db):
    member = db.scalar(select(Member).where(Member.username == credentials.username))
    valid = password_hash.verify(credentials.password, member.password_hash if member else dummy_hash)
    if not valid or member is None:
        raise HTTPException(401, "아이디 또는 비밀번호를 확인해 주세요.")
    token = serializer().dumps({"id": member.id, "version": sha256(member.password_hash.encode()).hexdigest()})
    response.set_cookie(
        COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
        secure=settings.family_hub_secure_cookie, samesite="lax",
    )
    return member


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE, secure=settings.family_hub_secure_cookie, httponly=True)


@router.get("/auth/me", response_model=MemberDetails)
def me(member: CurrentMember):
    return member


@router.get("/members", response_model=list[MemberView])
def members(_: CurrentMember, db: Db):
    return db.scalars(select(Member).order_by(Member.id)).all()


@router.get("/members/{member_id}", response_model=MemberDetails)
def member_details(member_id: int, actor: CurrentMember, db: Db):
    if actor.role != "admin" and actor.id != member_id:
        raise HTTPException(403, "구성원 설정에 접근할 수 없습니다.")
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "구성원을 찾을 수 없습니다.")
    return member


@router.patch("/members/{member_id}", response_model=MemberDetails)
def update_member(member_id: int, changes: MemberChanges, actor: CurrentMember, db: Db):
    member = member_details(member_id, actor, db)
    values = changes.model_dump(exclude_unset=True)
    if "telegram_user_id" in values and values["telegram_user_id"] is not None:
        duplicate = db.scalar(
            select(Member.id).where(
                Member.telegram_user_id == values["telegram_user_id"], Member.id != member.id,
            )
        )
        if duplicate:
            raise HTTPException(409, "이미 등록된 텔레그램 ID입니다.")
    for field in ("display_name", "color_hex", "telegram_user_id"):
        if field in values and (values[field] is not None or field == "telegram_user_id"):
            setattr(member, field, values[field])
    if changes.password:
        member.password_hash = password_hash.hash(changes.password)
    db.commit()
    return member
