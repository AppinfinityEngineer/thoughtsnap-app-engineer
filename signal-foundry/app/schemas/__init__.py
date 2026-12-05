from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.services.matching.preferences import CATEGORIES


def string_list(value):
    if isinstance(value, str):
        return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]
    return value or []


def categories(value):
    values = string_list(value)
    if any(item not in CATEGORIES for item in values):
        raise ValueError("Unknown cleaning service category")
    return list(dict.fromkeys(values))


def normal_email(value: str) -> str:
    return str(value).strip().lower()


class CustomerInput(BaseModel):
    company_name: str = Field(min_length=1, max_length=250)
    contact_name: str | None = None
    email: EmailStr
    active: bool = True
    trial: bool = False
    vertical: str = "commercial_cleaning"
    regions: list[str] = []
    coverage_postcode_areas: list[str] = []
    service_categories: list[str] = []
    digest_frequency: Literal["daily", "weekly", "off"] = "daily"
    nuts_codes: list[str] = []
    include_keywords: list[str] = []
    exclude_keywords: list[str] = []
    cpv_codes: list[str] = []
    minimum_value: Decimal | None = Field(None, ge=0)
    maximum_value: Decimal | None = Field(None, ge=0)
    minimum_match_score: int = Field(75, ge=0, le=100)
    digest_enabled: bool = True
    digest_hour: int = Field(6, ge=0, le=23)
    founding_customer: bool = True
    monthly_price: Decimal = Field(49, ge=0)

    _categories = field_validator("service_categories", mode="before")(categories)

    @field_validator("email", mode="after")
    @classmethod
    def email_lower(cls, value: str) -> str:
        return normal_email(value)

    @model_validator(mode="after")
    def value_bounds(self) -> "CustomerInput":
        if (
            self.minimum_value is not None
            and self.maximum_value is not None
            and self.minimum_value > self.maximum_value
        ):
            raise ValueError("Minimum value must not exceed maximum value")
        return self


class ProspectInput(BaseModel):
    company_name: str = Field(min_length=1, max_length=250)
    company_number: str | None = None
    website: str = Field("", max_length=1000)
    email: EmailStr
    region: str = Field("", max_length=250)
    coverage_regions: list[str] = []
    coverage_postcode_areas: list[str] = []
    coverage_notes: str = Field("", max_length=4000)
    service_categories: list[str] = []
    source_url: str = Field("", max_length=2000)
    notes: str = Field("", max_length=10000)
    _regions = field_validator("coverage_regions", "coverage_postcode_areas", mode="before")(
        string_list
    )
    _categories = field_validator("service_categories", mode="before")(categories)

    @field_validator("source_url")
    @classmethod
    def source_valid(cls, value):
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("Source must be an HTTP(S) URL")
        return value

    @field_validator("email", mode="after")
    @classmethod
    def email_lower(cls, value: str) -> str:
        return normal_email(value)

    @field_validator("company_number", mode="before")
    @classmethod
    def company_number_format(cls, value: str | None) -> str | None:
        if not value:
            return None
        value = value.strip().upper()
        return value.zfill(8) if value.isdigit() else value


class LeadInput(BaseModel):
    company_name: str = Field(min_length=1, max_length=250)
    email: EmailStr
    areas_covered: str = Field(min_length=1, max_length=2000)
    website: str = Field("", max_length=1000)
    service_categories: list[str] = []
    contract_size: Literal["any", "under_100k", "100k_500k", "500k_1m", "1m_plus"] = "any"
    _categories = field_validator("service_categories", mode="before")(categories)
