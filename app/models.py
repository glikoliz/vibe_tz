from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    Date,
    Float,
    Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database import Base


class Geo(Base):
    __tablename__ = "geos"

    id = Column(Integer, primary_key=True, index=True)
    country = Column(String, unique=True, index=True, nullable=False)
    language = Column(String, nullable=False, default="ru")
    rss_sources = Column(Text, nullable=False, default="[]")  # JSON list of URLs
    target_offers = Column(Text, nullable=False, default="[]")  # JSON list of offers
    search_queries = Column(
        Text, nullable=False, default="[]"
    )  # JSON list of search queries
    is_active = Column(Boolean, default=True)

    issues = relationship("Issue", back_populates="geo", cascade="all, delete-orphan")


class Issue(Base):
    __tablename__ = "issues"

    id = Column(Integer, primary_key=True, index=True)
    geo_id = Column(Integer, ForeignKey("geos.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    period_start = Column(String, nullable=False)
    period_end = Column(String, nullable=False)
    responsible_lead = Column(String, nullable=False, default="Тимлид")
    prev_issue_id = Column(Integer, ForeignKey("issues.id"), nullable=True)
    status = Column(String, default="draft")  # draft, published

    geo = relationship("Geo", back_populates="issues")
    info_reasons = relationship(
        "InfoReason", back_populates="issue", cascade="all, delete-orphan"
    )
    feedbacks = relationship(
        "Feedback", back_populates="issue", cascade="all, delete-orphan"
    )

    # Self-referencing relationship for previous issue
    prev_issue = relationship("Issue", remote_side=[id], backref="next_issues")


class InfoReason(Base):
    __tablename__ = "info_reasons"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id"), nullable=False)
    title = Column(String, nullable=False)
    source_url = Column(String, nullable=True)
    source_type = Column(
        String, nullable=False
    )  # СМИ, таблоид, Twitter, TikTok, Telegram, форум
    news_date = Column(Date, nullable=True)
    category = Column(
        String, nullable=False
    )  # экономика, политика, соцсети, селеба, скандал, банки-налоги, страхи
    description = Column(Text, nullable=False)
    emotional_trigger = Column(
        String, nullable=False
    )  # деньги, кризис, возможность, страх, доверие
    urgency = Column(String, nullable=False)  # срочно 24-48ч, неделя, более
    relevance_score = Column(Float, default=5.0)

    issue = relationship("Issue", back_populates="info_reasons")
    angles = relationship(
        "Angle", back_populates="info_reason", cascade="all, delete-orphan"
    )
    risks = relationship(
        "Risk", back_populates="info_reason", cascade="all, delete-orphan"
    )


class Angle(Base):
    __tablename__ = "angles"

    id = Column(Integer, primary_key=True, index=True)
    info_reason_id = Column(Integer, ForeignKey("info_reasons.id"), nullable=False)
    idea_number = Column(Integer, nullable=False)
    formulation = Column(Text, nullable=False)
    offer_connection = Column(Text, nullable=False)
    target_pain = Column(Text, nullable=False)
    creative_type = Column(
        String, nullable=False
    )  # новостной, эмоциональный, разоблачение, личная история
    test_priority = Column(String, nullable=False)  # A, B, C
    is_top5 = Column(Boolean, default=False)
    top5_reasoning = Column(Text, nullable=True)

    info_reason = relationship("InfoReason", back_populates="angles")
    headlines = relationship(
        "Headline", back_populates="angle", cascade="all, delete-orphan"
    )
    feedbacks = relationship("Feedback", back_populates="angle")


class Headline(Base):
    __tablename__ = "headlines"

    id = Column(Integer, primary_key=True, index=True)
    angle_id = Column(Integer, ForeignKey("angles.id"), nullable=False)
    text = Column(String, nullable=False)
    format = Column(String, nullable=False)  # вопрос, шок, цифра, цитата, интрига
    char_length = Column(Integer, nullable=False)

    angle = relationship("Angle", back_populates="headlines")


class Risk(Base):
    __tablename__ = "risks"

    id = Column(Integer, primary_key=True, index=True)
    info_reason_id = Column(Integer, ForeignKey("info_reasons.id"), nullable=False)
    legal_risk = Column(Text, nullable=True)
    platform_ban_risk = Column(Text, nullable=True)
    audience_negative_risk = Column(Text, nullable=True)
    reputation_risk = Column(Text, nullable=True)
    expiry_note = Column(String, nullable=True)  # Срок протухания

    info_reason = relationship("InfoReason", back_populates="risks")


class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id"), nullable=False)
    angle_id = Column(Integer, ForeignKey("angles.id"), nullable=True)
    result = Column(String, nullable=False)  # converted, failed, neutral
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    issue = relationship("Issue", back_populates="feedbacks")
    angle = relationship("Angle", back_populates="feedbacks")
