from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from database.models.user import TELEGRAM_ID_TYPE, Base


class Feedback(Base):
    __tablename__ = "feedback"

    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        TELEGRAM_ID_TYPE, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
