from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Integer, String, Table, false, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


TELEGRAM_ID_TYPE = BigInteger().with_variant(Integer(), "sqlite")


registration_alerts = Table(
    "registration_alerts",
    Base.metadata,
    Column("admin_id", TELEGRAM_ID_TYPE, primary_key=True, autoincrement=False),
)


class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(
        TELEGRAM_ID_TYPE, primary_key=True, autoincrement=False
    )
    username: Mapped[str | None] = mapped_column(String)
    first_name: Mapped[str] = mapped_column(String)
    language: Mapped[str] = mapped_column(String, index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    is_blocked: Mapped[bool] = mapped_column(Boolean, server_default=false())
