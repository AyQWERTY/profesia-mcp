from typing import Literal

from pydantic import BaseModel

SITE_URL = "https://www.profesia.sk"

RadiusKm = Literal[0, 10, 20, 30, 60, 100]
SalaryPeriod = Literal["month", "hour"]
WorkMode = Literal["any", "onsite", "remote", "hybrid"]


class Offer(BaseModel):
    title: str
    employer: str
    location: str
    salary: str | None = None
    url: str | None = None
    # Relative posting time from the search results, e.g. "Pred 2 týždňami".
    posted: str | None = None
    badges: list[str] = []


class SearchResults(BaseModel):
    offers: list[Offer]
    total: int | None


class OfferDetail(BaseModel):
    title: str
    employer: str
    location: str
    employment_type: str | None = None
    salary: str | None = None
    posted: str | None = None
    badges: list[str] = []
    # Rendered as whole blocks, not per-field data: unknown offer-specific sections
    # must survive.
    description: str = ""
    company: str = ""


class LocationSuggestion(BaseModel):
    region_id: str
    name: str
    region_type: str
