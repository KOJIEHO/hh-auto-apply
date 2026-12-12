# db/models.py
from datetime import datetime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import Integer, String, Text, Float, DateTime, func

class Base(DeclarativeBase):
    pass

class ApplyLog(Base):
    __tablename__ = "apply_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    url: Mapped[str] = mapped_column(String(512))
    title: Mapped[str] = mapped_column(String(512))
    relevance: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32))   # success / fail / skip
    letter: Mapped[str] = mapped_column(Text)         # текст письма (может быть пустым)
    created_at: Mapped[datetime] = mapped_column(     # <-- вот тут важная правка
        DateTime, server_default=func.now()
    )
