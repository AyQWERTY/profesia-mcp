import json

from .models import (
    SALARY_PERIODS,
    LocationSuggestion,
    Offer,
    OfferDetail,
    SearchResults,
)


def format_suggestions(suggestions: list[LocationSuggestion]) -> str:
    payload = [s.model_dump() for s in suggestions]
    return json.dumps(payload, ensure_ascii=False, indent=2)


def format_search(
    results: SearchResults,
    keyword: str | None,
    where: str | None,
    radius_km: int,
    page: int,
    min_salary: int | None,
    salary_period: str,
    work_mode: str | None,
) -> str:
    offers, total = results.offers, results.total
    if total is None:
        # No count rendered (typically zero results): the page itself is
        # all we know.
        count = f"Found {len(offers)} offer(s)"
        tail = f", page {page}.\n"
    else:
        count = (
            f"Found {total:,} offer(s) matching the search "
            f"(page {page} lists {len(offers)})"
        )
        tail = ".\n"

    salary = (
        ""
        if min_salary is None
        else f", min salary {min_salary} EUR/{SALARY_PERIODS[salary_period]}"
    )
    work = "" if work_mode is None else f", work mode {work_mode}"
    term = "" if not keyword else f" for {keyword!r}"
    if where is None:
        head = f"{count}{term} (site-wide){salary}{work}{tail}"
    else:
        head = f"{count}{term} near {where}, radius={radius_km}km{salary}{work}{tail}"
    return head + _offer_table(offers)


def format_offer(offer: OfferDetail) -> str:
    lines = [f"# {offer.title}", ""]
    meta = [
        f"- **Employer:** {offer.employer}",
        f"- **Location:** {offer.location}",
    ]
    if offer.employment_type:
        meta.append(f"- **Employment type:** {offer.employment_type}")
    if offer.salary:
        meta.append(f"- **Salary:** {offer.salary}")
    if offer.posted:
        meta.append(f"- **Published:** {offer.posted}")
    if offer.badges:
        meta.append(f"- **Badges:** {'; '.join(offer.badges)}")
    lines += meta + [""]
    if offer.description:
        lines += ["## Description", "", offer.description, ""]
    if offer.company:
        lines += ["## Company", "", offer.company, ""]
    return "\n".join(lines).rstrip()


def _offer_table(offers: list[Offer]) -> str:
    if not offers:
        return "No matching jobs found."
    lines = [
        "| Title | Employer | Location | Salary | URL | Posted | Extra |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for o in offers:
        lines.append(
            f"| {_md_cell(o.title)} | {_md_cell(o.employer)} | {_md_cell(o.location)} "
            f"| {_md_cell(o.salary)} | {_md_cell(o.url)} "
            f"| {_md_cell(o.posted)} | {_md_cell('; '.join(o.extra))} |"
        )
    return "\n".join(lines)


def _md_cell(text: str | None) -> str:
    """Make a value safe to place in a markdown table cell."""
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()
