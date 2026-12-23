from .models import (
    LocationSuggestion,
    Offer,
    OfferDetail,
    SalaryPeriod,
    SearchResults,
    WorkMode,
)
from .text import Cell, fields, table


def format_suggestions(city: str, suggestions: list[LocationSuggestion]) -> str:
    lines = [f"{len(suggestions)} locations shown for {city!r}"]
    if not suggestions:
        lines.append("No place matches this name.")
    lines += table("Locations", [s.model_dump() for s in suggestions])
    return "\n".join(lines)


def format_search(
    results: SearchResults,
    keyword: str | None,
    where: str | None,
    radius_km: int,
    page: int,
    min_salary: int,
    salary_period: SalaryPeriod,
    work_mode: WorkMode,
) -> str:
    offers, total = results.offers, results.total
    if total is None:
        parts = [f"{len(offers)} offers shown, total not given by the site"]
    else:
        parts = [f"{len(offers)} of {total} offers"]
    parts.append(f"page {page}")
    if keyword:
        parts.append(f"keyword {keyword!r}")
    parts.append(
        "site-wide" if where is None else f"near {where}, radius {radius_km} km"
    )
    if min_salary:
        parts.append(f"min salary {min_salary} EUR/{salary_period}")
    if work_mode != "any":
        parts.append(f"work mode {work_mode}")

    lines = [", ".join(parts)]
    if not offers:
        lines.append("No matching offers." if page == 1 else "No offers on this page.")
    lines += table("Offers", [_offer_row(offer) for offer in offers])
    return "\n".join(lines)


def format_offer(offer: OfferDetail) -> str:
    lines = ["Job offer on profesia.sk"]
    lines += fields(
        {
            "title": offer.title,
            "employer": offer.employer,
            "location": offer.location,
            "employment_type": offer.employment_type,
            "salary": offer.salary,
            "posted": offer.posted,
            "badges": "; ".join(offer.badges),
        }
    )
    lines += table("Description", _text_rows(offer.description))
    lines += table("Company", _text_rows(offer.company))
    return "\n".join(lines)


def _offer_row(offer: Offer) -> dict[str, Cell]:
    return {
        "title": offer.title,
        "employer": offer.employer,
        "location": offer.location,
        "salary": offer.salary,
        "posted": offer.posted,
        "badges": "; ".join(offer.badges),
        "url": offer.url,
    }


def _text_rows(text: str) -> list[dict[str, Cell]]:
    return [{"text": line} for line in text.splitlines() if line.strip()]
