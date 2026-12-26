from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import password_hash
from .db import engine
from .models import Member

FAMILY = (
    ("dad", "아빠", "admin", "#245c51"),
    ("mom", "엄마", "admin", "#b14c72"),
    ("son", "아들", "member", "#3059a7"),
    ("daughter", "딸", "member", "#8154a1"),
)


def main():
    with Session(engine) as session:
        existing = set(session.scalars(select(Member.username)))
        for username, name, role, color in FAMILY:
            if username in existing:
                continue
            password = getpass(f"{name} ({username}) 비밀번호: ")
            if len(password) < 8 or password != getpass("비밀번호 확인: "):
                raise SystemExit("비밀번호는 8자 이상이며 두 입력이 같아야 합니다.")
            session.add(Member(
                username=username, display_name=name, role=role, color_hex=color,
                password_hash=password_hash.hash(password),
            ))
        session.commit()


if __name__ == "__main__":
    main()
