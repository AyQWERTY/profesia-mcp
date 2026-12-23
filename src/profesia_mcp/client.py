"""Requests to https://www.profesia.sk/.

The site renders everything server-side. There is no public JSON API for listings
and no JSON-LD, so the only reliable transport is the server-rendered HTML.

Search model:
  * Basic search is served by ``GET /praca/``.
  * Location is selected with ``region_id`` (a numeric id). The server resolves it
    to the region slug, so names are never slugified here.
  * Free-text matching uses the scalar ``search_anywhere`` param. Words separated by
    spaces, or by a comma without a space, must all match. A comma followed by a
    space separates alternatives. It must NOT be sent as an array, because that
    answers with HTTP 500.
  * Radius is one of the fixed tokens ``radius0/10/20/30/60/100``.
  * A minimum salary is ``salary`` together with ``salary_period``. Without the
    period the site silently ignores the salary.
  * The work-location filter is ``remote_work``: ``0`` on site only, ``1`` from
    home only, ``2`` possibly partly from home.
"""

from urllib.parse import urljoin, urlsplit

from fastmcp.exceptions import ToolError

from . import http, parsing
from .models import SITE_URL, RadiusKm, SalaryPeriod, WorkMode

LISTING_URL = f"{SITE_URL}/praca/"
SUGGEST_URL = f"{SITE_URL}/sk/regions/suggest"
ALLOWED_HOSTS = frozenset({"www.profesia.sk", "profesia.sk"})
MAX_REDIRECTS = 5
# The docstring of the suggest_location tool names this number.
SUGGEST_LIMIT = 10
SALARY_PERIODS: dict[SalaryPeriod, str] = {"month": "m", "hour": "h"}
WORK_MODES: dict[WorkMode, str] = {"onsite": "0", "remote": "1", "hybrid": "2"}


async def fetch_search(
    keyword: str | None,
    region_id: str | None,
    radius_km: RadiusKm,
    page: int,
    min_salary: int,
    salary_period: SalaryPeriod,
    work_mode: WorkMode,
) -> str:
    params: dict[str, str | int] = {"page_num": page}
    if keyword:
        params["search_anywhere"] = keyword
    if region_id is not None:
        params["region_id"] = region_id
        params["radius"] = f"radius{radius_km}"
    if min_salary:
        params["salary"] = min_salary
        params["salary_period"] = SALARY_PERIODS[salary_period]
    if work_mode != "any":
        params["remote_work"] = WORK_MODES[work_mode]
    async with http.new_session() as session:
        # The site redirects each search to a normalised URL. The requested URL is
        # fixed here, so curl can follow the redirect.
        response = await http.send(session, "GET", LISTING_URL, params=params)
    http.check_status(response)
    # A region that the site knows redirects to its own path, such as /praca/kosice/.
    # An unknown one stays on the plain path and lists offers from the whole site.
    path = urlsplit(response.url).path
    if region_id is not None and path == urlsplit(LISTING_URL).path:
        raise ToolError(
            f"profesia.sk does not know region_id {region_id!r}. Get a valid one "
            "from suggest_location, or pass city."
        )
    return response.text


async def fetch_suggestions(query: str) -> str:
    # The token works only with the cookies of the session that loaded it. Any other
    # session gets HTTP 401.
    async with http.new_session() as session:
        page = await http.send(session, "GET", LISTING_URL)
        http.check_status(page)
        token = parsing.parse_token(page.text)
        response = await http.send(
            session,
            "GET",
            SUGGEST_URL,
            params={"q": query, "limit": SUGGEST_LIMIT, "token": token},
        )
    http.check_status(response)
    return response.text


def _offer_url(url: str, base: str = "") -> str:
    """Return the URL to request, or raise when it is not on the site.

    Without this check, read_job can be used to make the server request any URL.
    """
    rejected = (
        f"only profesia.sk offer URLs are allowed (got {url!r}). "
        "Take a URL from a search_jobs result."
    )
    try:
        parts = urlsplit(urljoin(base, url))
    except ValueError as error:
        raise ToolError(rejected) from error
    if parts.scheme != "https" or parts.netloc.lower() not in ALLOWED_HOSTS:
        raise ToolError(rejected)
    # urlsplit drops tabs and line breaks, so request the rebuilt URL to give curl
    # exactly what is checked here.
    return parts.geturl()


async def fetch_offer(url: str) -> str:
    target = _offer_url(url)
    async with http.new_session() as session:
        for _ in range(MAX_REDIRECTS + 1):
            # curl must not follow a redirect, because its target is not checked yet.
            response = await http.send(session, "GET", target, allow_redirects=False)
            if not response.is_redirect:
                break
            target = _offer_url(response.headers["location"] or "", base=target)
            # The site redirects an offer that does not exist to its home page.
            if urlsplit(target).path == "/":
                raise ToolError(
                    f"There is no offer at {url}. Take a URL from a search_jobs result."
                )
        else:
            raise ToolError(
                f"{url} redirected too many times. Take another URL from a "
                "search_jobs result."
            )
    http.check_status(response)
    return response.text
