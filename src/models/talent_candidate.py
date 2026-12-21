"""Agentes que se postulan a Talent Call desde la landing de call centers."""
from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from extensions import db


class TalentCandidate(db.Model):
    __tablename__ = 'talent_candidates'

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120))
    whatsapp: Mapped[str] = mapped_column(String(30))
    email: Mapped[str] = mapped_column(String(254), default='')
    city: Mapped[str] = mapped_column(String(80), index=True)
    country: Mapped[str] = mapped_column(String(2), default='AR', index=True)
    experience_years: Mapped[int] = mapped_column(Integer, default=0, index=True)
    campaign_types: Mapped[str] = mapped_column(String(120))
    availability: Mapped[str] = mapped_column(String(20), index=True)
    profile_url: Mapped[str] = mapped_column(String(500), default='')
    notes: Mapped[str] = mapped_column(Text, default='')
    source: Mapped[str] = mapped_column(String(40), default='landing')
    privacy_version: Mapped[str] = mapped_column(String(20), default='2026-12-21')
