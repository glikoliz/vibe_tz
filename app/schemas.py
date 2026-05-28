from pydantic import BaseModel, Field
from datetime import datetime, date
from typing import List, Optional


# Feedback Schemas
class FeedbackCreate(BaseModel):
    issue_id: int
    angle_id: Optional[int] = None
    result: str = Field(..., description="converted, failed, neutral")
    comment: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: int
    issue_id: int
    angle_id: Optional[int]
    result: str
    comment: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


# Headline Schemas
class HeadlineResponse(BaseModel):
    id: int
    text: str
    format: str
    char_length: int

    class Config:
        from_attributes = True


# Angle Schemas
class AngleResponse(BaseModel):
    id: int
    idea_number: int
    formulation: str
    offer_connection: str
    target_pain: str
    creative_type: str
    test_priority: str
    is_top5: bool
    top5_reasoning: Optional[str]
    headlines: List[HeadlineResponse] = []

    class Config:
        from_attributes = True


# Risk Schemas
class RiskResponse(BaseModel):
    id: int
    legal_risk: Optional[str]
    platform_ban_risk: Optional[str]
    audience_negative_risk: Optional[str]
    reputation_risk: Optional[str]
    expiry_note: Optional[str]

    class Config:
        from_attributes = True


# InfoReason Schemas
class InfoReasonResponse(BaseModel):
    id: int
    title: str
    source_url: Optional[str]
    source_type: str
    news_date: Optional[date]
    category: str
    description: str
    emotional_trigger: str
    urgency: str
    relevance_score: float
    angles: List[AngleResponse] = []
    risks: List[RiskResponse] = []

    class Config:
        from_attributes = True


# Issue Schemas
class IssueResponse(BaseModel):
    id: int
    geo_id: int
    created_at: datetime
    period_start: str
    period_end: str
    responsible_lead: str
    prev_issue_id: Optional[int]
    status: str
    info_reasons: List[InfoReasonResponse] = []

    class Config:
        from_attributes = True


# Geo Schemas
class GeoBase(BaseModel):
    country: str
    language: str = "ru"
    rss_sources: str = "[]"
    target_offers: str = "[]"
    is_active: bool = True


class GeoCreate(GeoBase):
    pass


class GeoUpdate(BaseModel):
    country: Optional[str] = None
    language: Optional[str] = None
    rss_sources: Optional[str] = None
    target_offers: Optional[str] = None
    is_active: Optional[bool] = None


class GeoResponse(GeoBase):
    id: int
    issues: List[IssueResponse] = []

    class Config:
        from_attributes = True
