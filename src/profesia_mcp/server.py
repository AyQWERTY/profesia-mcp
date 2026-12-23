from importlib.metadata import version

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import client, formatting, parsing
from .models import (
    DEFAULT_RADIUS_KM,
    DEFAULT_SALARY_PERIOD,
    MAX_RADIUS_KM,
    SALARY_PERIODS,
    WORK_MODES,
    LocationSuggestion,
)

mcp = FastMCP(
    name="profesia-mcp",
    version=version("profesia-mcp"),
    instructions=(
        "Search jobs on profesia.sk (Slovak job board). Usually pass keyword "
        "plus a Slovak city to search_jobs directly; it resolves the city "
        "automatically and reports which location it used. Only call "
        "suggest_location when a place name is ambiguous, then pass the exact "
        "name (or its region_id) back to search_jobs. Use read_job with an "
        "offer's URL (from search_jobs) to get its full details."
    ),
    on_duplicate="error",
)


def _read_only(title: str) -> ToolAnnotations:
    return ToolAnnotations(
        title=title,
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    )


async def _suggest(city: str) -> list[LocationSuggestion]:
    if not city.strip():
        return []
    return parsing.parse_suggestions(await client.fetch_suggestions(city))


async def _resolve_region_id(city: str) -> tuple[str, str]:
    """Resolve a place name to (region_id, resolved_name).

    Prefers an exact municipality match; otherwise returns the top suggestion.
    """
    suggestions = await _suggest(city)
    if not suggestions:
        raise ToolError(
            f"could not locate any place named {city!r}. Check the spelling or pass "
            "a nearby town."
        )

    lowered = city.strip().lower()
    for s in suggestions:
        if s.region_type == "municipality" and s.name.lower() == lowered:
            return s.region_id, s.name

    chosen = suggestions[0]
    return chosen.region_id, chosen.name


@mcp.tool(
    description=(
        "Resolve a place name into the locations profesia.sk understands. "
        "Returns a JSON array of {region_id, name, region_type}. Pass a "
        "place name to search_jobs.city, or a region_id from here to "
        "search_jobs.region_id, to pin the exact location."
    ),
    annotations=_read_only("Suggest a location"),
)
async def suggest_location(city: str) -> str:
    return formatting.format_suggestions(await _suggest(city))


@mcp.tool(
    description=(
        "Search profesia.sk jobs. Keyword is optional -- omit it to list "
        "offers matching the other filters. Keyword accepts space or comma for "
        "matches. Location is optional: pass a Slovak place `city` "
        "(resolved automatically) or a `region_id` from suggest_location "
        "to pin the exact spot; omit both for a site-wide search. "
        "`radius_km` only applies with a location and snaps to "
        "0/10/20/30/60/100 (max 100). `min_salary` keeps only offers paying at "
        "least that much, per `salary_period` (`m` = per month, `h` = per hour, "
        "default `m`); `salary_period` requires `min_salary`. `work_mode` limits "
        "the offers by where the work is done: `remote` (from home only), "
        "`onsite` (at the workplace only) or `hybrid` (possibly partly from "
        "home); omit it for no filter. Returns a markdown "
        "table preceded by the total number of offers matching the search."
    ),
    annotations=_read_only("Search job offers"),
)
async def search_jobs(
    keyword: str | None = None,
    city: str | None = None,
    region_id: str | None = None,
    radius_km: int = DEFAULT_RADIUS_KM,
    page: int = 1,
    min_salary: int | None = None,
    salary_period: str | None = None,
    work_mode: str | None = None,
) -> str:
    if page < 1:
        raise ToolError("page must be a positive integer. Pass 1 or higher.")
    if not 0 <= radius_km <= MAX_RADIUS_KM:
        raise ToolError(
            f"radius_km must be between 0 and {MAX_RADIUS_KM}. Pass a value in "
            "this range."
        )
    period = DEFAULT_SALARY_PERIOD
    if min_salary is not None:
        if min_salary < 1:
            raise ToolError(
                "min_salary must be a positive integer. Pass 1 or higher, or omit it."
            )
        if salary_period is not None:
            period = salary_period
            if period not in SALARY_PERIODS:
                raise ToolError(
                    f"salary_period must be one of {', '.join(SALARY_PERIODS)}. "
                    "Pass one of these, or omit it."
                )
    elif salary_period is not None:
        raise ToolError(
            "salary_period requires min_salary. Pass min_salary, or omit salary_period."
        )
    if work_mode is not None and work_mode not in WORK_MODES:
        raise ToolError(
            f"work_mode must be one of {', '.join(WORK_MODES)}. Pass one of these, "
            "or omit it."
        )

    rid, where = region_id, None
    if city is not None:
        # A place name takes precedence over an explicit region_id.
        rid, where = await _resolve_region_id(city)
    elif rid is not None:
        where = f"region_id {rid}"

    html = await client.fetch_search(
        keyword, rid, radius_km, page, min_salary, period, work_mode
    )
    return formatting.format_search(
        parsing.parse_search(html, page),
        keyword,
        where,
        radius_km,
        page,
        min_salary,
        period,
        work_mode,
    )


@mcp.tool(
    description=(
        "Read full details of a single job offer from its URL (the URL "
        "column from search_jobs). Returns a markdown document: header "
        "fields (employer, location, employment type, salary, published "
        "date), badges, the full description/requirements text and the "
        "company info block."
    ),
    annotations=_read_only("Read one job offer"),
)
async def read_job(url: str) -> str:
    return formatting.format_offer(parsing.parse_offer(await client.fetch_offer(url)))
