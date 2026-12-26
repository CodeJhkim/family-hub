from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    family_hub_database_path: Path = Path("data/family_hub.db")
    family_hub_session_secret: SecretStr | None = None
    family_hub_secure_cookie: bool = False
    telegram_bot_token: SecretStr | None = None
    family_hub_telegram_group_id: int | None = None


settings = Settings()
database_path = ROOT / settings.family_hub_database_path
database_path.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{database_path}")


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _record):
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


class Base(DeclarativeBase):
    pass


def get_db():
    with Session(engine) as session:
        yield session
