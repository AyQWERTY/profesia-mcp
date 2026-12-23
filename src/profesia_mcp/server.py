from importlib.metadata import version
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BeforeValidator, Field, TypeAdapter

from . import client, formatting, parsing
from .models import LocationSuggestion, RadiusKm, SalaryPeriod, WorkMode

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


@mcp.tool(annotations=_read_only("Suggest a location"), output_schema=None)
async def suggest_location(
    city: Annotated[
        str,
        Field(pattern=r"\S", description="Place name to look up in Slovakia."),
    ],
) -> str:
    """Resolve a place name into the locations profesia.sk understands.

    Returns a JSON array of {region_id, name, region_type}, empty when no place
    matches. Pass a name to search_jobs.city, or a region_id to
    search_jobs.region_id, to pin the exact location.
    """
    return formatting.format_suggestions(await _suggest(city))


@mcp.tool(annotations=_read_only("Search job offers"), output_schema=None)
async def search_jobs(
    keyword: Annotated[
        str | None,
        Field(
            description="Words to search for. An offer must match all words "
            "separated by spaces, or by commas without a space. A comma followed by "
            "a space separates alternatives, for example 'java developer, python "
            "developer'. Omit to list all offers that match the other filters."
        ),
    ] = None,
    city: Annotated[
        str | None,
        Field(
            description="Slovak place name, resolved automatically. Takes "
            "precedence over region_id. Omit both for a site-wide search."
        ),
    ] = None,
    region_id: Annotated[
        str | None,
        Field(
            description="Location id from suggest_location, to pin the exact spot. "
            "Ignored when city is given."
        ),
    ] = None,
    radius_km: Annotated[
        RadiusKm,
        # Pydantic does not convert a string such as "30" to a Literal value.
        BeforeValidator(TypeAdapter(int).validate_python),
        Field(
            description="Distance around city or region_id in km. No effect without "
            "a location."
        ),
    ] = 30,
    page: Annotated[
        int,
        Field(
            ge=1,
            le=500,
            description="Result page, from 1. profesia.sk has no pages above 500, "
            "so narrow the filters to reach other offers.",
        ),
    ] = 1,
    min_salary: Annotated[
        int,
        Field(
            ge=0,
            description="Keep offers whose pay can reach this many EUR per "
            "salary_period. The lower end of a salary range can be below it, and so "
            "can the amount of an offer that states only a 'from' amount. 0 means "
            "no salary filter.",
        ),
    ] = 0,
    salary_period: Annotated[
        SalaryPeriod,
        Field(description="Period of min_salary. No effect without min_salary."),
    ] = "month",
    work_mode: Annotated[
        WorkMode,
        Field(
            description="Where the work is done. remote: from home only. onsite: at "
            "the workplace only. hybrid: possibly partly from home. any: no filter."
        ),
    ] = "any",
) -> str:
    """Search job offers on profesia.sk.

    Returns a summary line with the total number of offers matching the search,
    the filters and the page, then a markdown table with one row per offer. An
    empty cell means that the search results do not show the value. The URL column
    is the input of read_job.
    """
    rid, where = region_id, None
    if city is not None:
        # A place name takes precedence over an explicit region_id.
        rid, where = await _resolve_region_id(city)
    elif rid is not None:
        where = f"region_id {rid}"

    html = await client.fetch_search(
        keyword, rid, radius_km, page, min_salary, salary_period, work_mode
    )
    return formatting.format_search(
        parsing.parse_search(html, page),
        keyword,
        where,
        radius_km,
        page,
        min_salary,
        salary_period,
        work_mode,
    )


@mcp.tool(annotations=_read_only("Read one job offer"), output_schema=None)
async def read_job(
    url: Annotated[
        str,
        Field(
            description="Offer URL on profesia.sk, from the URL column of search_jobs."
        ),
    ],
) -> str:
    """Read the full details of one job offer.

    Returns a markdown document: header fields (employer, location, employment
    type, salary, published date), badges, the full description and requirements
    text and the company info block. Employer and location are always shown and
    can be empty. Any other part that the offer does not have is left out.
    """
    return formatting.format_offer(parsing.parse_offer(await client.fetch_offer(url)))
