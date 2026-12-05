"""Per-account token generation used to revoke every issued JWT at once."""
import datetime as dt
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from database.Base import Base
from models.UserWeb import PK, UserWeb


class UserSessionVersion(Base):
    __tablename__ = "user_session_version"

    user_web_id: Mapped[uuid.UUID] = mapped_column(
        PK(), ForeignKey(UserWeb.user_web_id, ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
