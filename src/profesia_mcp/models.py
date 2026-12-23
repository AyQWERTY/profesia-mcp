from pydantic import BaseModel

SITE_URL = "https://www.profesia.sk"

# The fixed radius buckets the site understands (km).
AVAILABLE_RADIUS_KM = [0, 10, 20, 30, 60, 100]
DEFAULT_RADIUS_KM = 30
MAX_RADIUS_KM = max(AVAILABLE_RADIUS_KM)

# The salary filter is a minimum threshold expressed per period; the site only
# understands these two periods. The values double as the display labels.
SALARY_PERIODS = {"m": "month", "h": "hour"}
DEFAULT_SALARY_PERIOD = "m"

# The three work-location buckets the site offers, keyed by the name the caller
# uses; the values are the ``remote_work`` codes.
WORK_MODES = {"onsite": "0", "remote": "1", "hybrid": "2"}


class Offer(BaseModel):
    title: str
    employer: str
    location: str
    salary: str | None = None
    url: str | None = None
    # Relative posting time from the search results, e.g. "Pred 2 týždňami".
    posted: str | None = None
    extra: list[str] = []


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
