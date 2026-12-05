import secrets
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.database import Base, utcnow


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)


class Vertical(TimestampMixin, Base):
    __tablename__ = "verticals"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    cpv_codes: Mapped[list] = mapped_column(JSON, default=list)
    positive_phrases: Mapped[list] = mapped_column(JSON, default=list)
    excluded_keywords: Mapped[list] = mapped_column(JSON, default=list)


class Tender(TimestampMixin, Base):
    __tablename__ = "tenders"
    __table_args__ = (UniqueConstraint("source", "ocid", "release_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30), index=True)
    source_notice_id: Mapped[str] = mapped_column(String(200))
    ocid: Mapped[str] = mapped_column(String(255), index=True)
    release_id: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    buyer_name: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), index=True)
    value_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    value_currency: Mapped[str | None] = mapped_column(String(12))
    min_value_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    procurement_method: Mapped[str | None] = mapped_column(String(100))
    main_procurement_category: Mapped[str | None] = mapped_column(String(100))
    cpv_codes: Mapped[list] = mapped_column(JSON, default=list)
    location_text: Mapped[str] = mapped_column(Text, default="")
    nuts_codes: Mapped[list] = mapped_column(JSON, default=list)
    sme_suitable: Mapped[bool | None] = mapped_column(Boolean)
    source_url: Mapped[str] = mapped_column(Text)
    raw_json: Mapped[dict] = mapped_column(JSON)

    @property
    def opportunity_key(self) -> str:
        return f"{self.source}:{self.ocid}"


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(250))
    contact_name: Mapped[str | None] = mapped_column(String(250))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    active: Mapped[bool] = mapped_column(default=True)
    vertical: Mapped[str] = mapped_column(ForeignKey("verticals.key"))
    regions: Mapped[list] = mapped_column(JSON, default=list)
    coverage_postcode_areas: Mapped[list] = mapped_column(JSON, default=list)
    service_categories: Mapped[list] = mapped_column(JSON, default=list)
    digest_frequency: Mapped[str] = mapped_column(String(20), default="daily")
    trial: Mapped[bool] = mapped_column(default=False)
    nuts_codes: Mapped[list] = mapped_column(JSON, default=list)
    include_keywords: Mapped[list] = mapped_column(JSON, default=list)
    exclude_keywords: Mapped[list] = mapped_column(JSON, default=list)
    cpv_codes: Mapped[list] = mapped_column(JSON, default=list)
    minimum_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    maximum_value: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    minimum_match_score: Mapped[int] = mapped_column(default=75)
    digest_enabled: Mapped[bool] = mapped_column(default=True)
    digest_hour: Mapped[int] = mapped_column(default=6)
    founding_customer: Mapped[bool] = mapped_column(default=True)
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=49)


class LegacyMatch(TimestampMixin, Base):
    __tablename__ = "matches"
    __table_args__ = (UniqueConstraint("customer_id", "tender_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"), index=True)
    score: Mapped[int]
    match_reasons: Mapped[list] = mapped_column(JSON)
    actionable: Mapped[bool]
    tender: Mapped[Tender] = relationship()
    customer: Mapped[Customer] = relationship()

    @property
    def score_band(self) -> str:
        bands = get_settings().score_bands
        return next(
            (
                name
                for name, threshold in sorted(bands.items(), key=lambda item: -item[1])
                if self.score >= threshold
            ),
            "LOW MATCH",
        )


class LegacyCustomerDelivery(Base):
    __tablename__ = "customer_deliveries"
    __table_args__ = (UniqueConstraint("customer_id", "opportunity_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    opportunity_key: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default="SENDING")
    sent_at: Mapped[datetime | None]
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    error: Mapped[str | None] = mapped_column(Text)


class Prospect(TimestampMixin, Base):
    __tablename__ = "prospects"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(250))
    company_number: Mapped[str | None] = mapped_column(String(30))
    website: Mapped[str] = mapped_column(Text, default="")
    email: Mapped[str] = mapped_column(String(254), unique=True)
    region: Mapped[str] = mapped_column(String(250), default="")
    coverage_regions: Mapped[list] = mapped_column(JSON, default=list)
    coverage_postcode_areas: Mapped[list] = mapped_column(JSON, default=list)
    coverage_notes: Mapped[str] = mapped_column(Text, default="")
    service_categories: Mapped[list] = mapped_column(JSON, default=list)
    minimum_match_score: Mapped[int] = mapped_column(default=75)
    verified_at: Mapped[datetime | None]
    verified_company_number: Mapped[str | None] = mapped_column(String(30))
    matched_opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"))
    match_score: Mapped[int] = mapped_column(default=0)
    match_reasons: Mapped[list] = mapped_column(JSON, default=list)
    matched_opportunity: Mapped["Opportunity | None"] = relationship()
    source_url: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    corporate_status: Mapped[str] = mapped_column(String(60), default="unknown")
    company_type: Mapped[str] = mapped_column(String(80), default="unknown")
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED")
    email_type: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    outreach_eligible: Mapped[bool] = mapped_column(default=False)
    manual_approved: Mapped[bool] = mapped_column(default=False)
    verification_evidence: Mapped[str] = mapped_column(Text, default="")
    unsubscribe_token: Mapped[str] = mapped_column(
        String(100), unique=True, default=lambda: secrets.token_urlsafe(32)
    )


class Suppression(Base):
    __tablename__ = "suppressions"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    company_name: Mapped[str | None] = mapped_column(String(250))
    reason: Mapped[str] = mapped_column(String(30))
    suppressed_at: Mapped[datetime] = mapped_column(default=utcnow)


class Campaign(TimestampMixin, Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(250))
    template: Mapped[str] = mapped_column(String(30), default="proof_first")


class OutreachMessage(TimestampMixin, Base):
    __tablename__ = "outreach_messages"
    __table_args__ = (
        UniqueConstraint("prospect_id", "campaign_id"),
        Index(
            "uq_outreach_opportunity_claim",
            "prospect_id",
            "opportunity_id",
            unique=True,
            postgresql_where=text("status IN ('SENDING','SENT','UNKNOWN','FAILED')"),
            sqlite_where=text("status IN ('SENDING','SENT','UNKNOWN','FAILED')"),
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    prospect_id: Mapped[int] = mapped_column(ForeignKey("prospects.id"))
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id"))
    subject: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"))
    evidence_fingerprint: Mapped[str | None] = mapped_column(String(64))
    match_score: Mapped[int] = mapped_column(default=0)
    match_reasons: Mapped[list] = mapped_column(JSON, default=list)
    opportunity: Mapped["Opportunity | None"] = relationship()
    approved: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    sent_at: Mapped[datetime | None]
    previewed_at: Mapped[datetime | None]
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    error: Mapped[str | None] = mapped_column(Text)
    prospect: Mapped[Prospect] = relationship()


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_name: Mapped[str] = mapped_column(String(100))
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20), default="RUNNING")
    records_seen: Mapped[int] = mapped_column(default=0)
    records_inserted: Mapped[int] = mapped_column(default=0)
    records_updated: Mapped[int] = mapped_column(default=0)
    matches_created: Mapped[int] = mapped_column(default=0)
    emails_sent: Mapped[int] = mapped_column(default=0)
    error_message: Mapped[str | None] = mapped_column(Text)


class Lead(TimestampMixin, Base):
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(250))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    areas_covered: Mapped[str] = mapped_column(Text)
    website: Mapped[str] = mapped_column(Text, default="")
    service_categories: Mapped[list] = mapped_column(JSON, default=list)
    contract_size: Mapped[str] = mapped_column(String(30), default="any")
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"))
    approved_match_ids: Mapped[list] = mapped_column(JSON, default=list)
    approval_fingerprint: Mapped[str | None] = mapped_column(String(64))
    free_status: Mapped[str] = mapped_column(String(30), default="REQUESTED")
    free_sent_at: Mapped[datetime | None]
    customer: Mapped["Customer | None"] = relationship()


class Opportunity(TimestampMixin, Base):
    """One current commercial opportunity (or distinct lot); releases remain immutable history."""

    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_key: Mapped[str] = mapped_column(String(300), unique=True)
    current_tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"))
    lot_id: Mapped[str] = mapped_column(String(200), default="")
    active: Mapped[bool] = mapped_column(default=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    buyer_name: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None]
    deadline_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20), index=True)
    value_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    value_currency: Mapped[str | None] = mapped_column(String(12))
    cpv_codes: Mapped[list] = mapped_column(JSON, default=list)
    location_text: Mapped[str] = mapped_column(Text, default="")
    raw_location_text: Mapped[str] = mapped_column(Text, default="")
    postcode: Mapped[str | None] = mapped_column(String(12))
    postcode_area: Mapped[str | None] = mapped_column(String(4))
    town_city: Mapped[str | None] = mapped_column(String(200))
    county: Mapped[str | None] = mapped_column(String(200))
    region: Mapped[str | None] = mapped_column(String(200))
    location_regions: Mapped[list] = mapped_column(JSON, default=list)
    location_postcode_areas: Mapped[list] = mapped_column(JSON, default=list)
    location_confidence: Mapped[str] = mapped_column(String(20), default="LOW")
    nuts_codes: Mapped[list] = mapped_column(JSON, default=list)
    sme_suitable: Mapped[bool | None]
    source_url: Mapped[str] = mapped_column(Text)
    current_tender: Mapped[Tender] = relationship()

    @property
    def opportunity_key(self) -> str:
        return self.canonical_key


class OpportunityIdentity(Base):
    __tablename__ = "opportunity_identities"
    key: Mapped[str] = mapped_column(String(500), primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True)
    opportunity: Mapped[Opportunity] = relationship()


class Match(TimestampMixin, Base):
    __tablename__ = "canonical_matches"
    __table_args__ = (UniqueConstraint("customer_id", "opportunity_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tenders.id"))
    score: Mapped[int]
    match_reasons: Mapped[list] = mapped_column(JSON)
    actionable: Mapped[bool]
    opportunity: Mapped[Opportunity] = relationship()
    tender: Mapped[Tender] = relationship()
    customer: Mapped[Customer] = relationship()

    @property
    def notice(self) -> Opportunity:
        return self.opportunity

    @property
    def score_band(self) -> str:
        return next(
            (
                name
                for name, threshold in sorted(
                    get_settings().score_bands.items(), key=lambda item: -item[1]
                )
                if self.score >= threshold
            ),
            "LOW MATCH",
        )


class CustomerDelivery(Base):
    __tablename__ = "canonical_deliveries"
    __table_args__ = (UniqueConstraint("customer_id", "opportunity_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    match_id: Mapped[int] = mapped_column(ForeignKey("canonical_matches.id"))
    opportunity_key: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(30), default="SENDING")
    sent_at: Mapped[datetime | None]
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    error: Mapped[str | None] = mapped_column(Text)


class EmailTest(Base):
    __tablename__ = "email_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    configuration_hash: Mapped[str] = mapped_column(String(64), unique=True)
    recipient: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(30), default="SENDING")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    error: Mapped[str | None] = mapped_column(Text)
    unsubscribe_token: Mapped[str] = mapped_column(
        String(100), unique=True, default=lambda: secrets.token_urlsafe(32)
    )
    unsubscribe_checked_at: Mapped[datetime | None]
