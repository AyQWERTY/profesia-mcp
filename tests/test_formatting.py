from profesia_mcp.formatting import format_offer, format_search, format_suggestions
from profesia_mcp.models import (
    LocationSuggestion,
    Offer,
    OfferDetail,
    SearchResults,
)

HEADER = (
    "| Title | Employer | Location | Salary | URL | Posted | Extra |\n"
    "| --- | --- | --- | --- | --- | --- | --- |\n"
)


def test_search_with_every_filter():
    offer = Offer(
        title="Tester | kettles\n",
        employer="Example Firm",
        location="Exampleville",
        extra=["Home office", "Meals"],
    )
    results = SearchResults(offers=[offer], total=1234)

    text = format_search(
        results, "tester", "Exampleville", 20, 2, 900, "hour", "remote"
    )

    assert text == (
        "Found 1,234 offer(s) matching the search (page 2 lists 1) for 'tester' "
        "near Exampleville, radius=20km, min salary 900 EUR/hour, work mode remote.\n"
        + HEADER
        + "| Tester \\| kettles | Example Firm | Exampleville |  |  |  "
        "| Home office; Meals |"
    )


def test_search_without_matches():
    results = SearchResults(offers=[], total=None)

    text = format_search(results, None, None, 30, 1, 0, "month", "any")

    assert text == "Found 0 offer(s) (site-wide), page 1.\nNo matching jobs found."


def test_offer():
    offer = OfferDetail(
        title="Kettle tester",
        employer="Example Firm",
        location="Exampleville",
        salary="900 EUR",
        badges=["One", "Two"],
        description="Boil water",
        company="We make kettles.",
    )

    assert format_offer(offer) == (
        "# Kettle tester\n\n"
        "- **Employer:** Example Firm\n"
        "- **Location:** Exampleville\n"
        "- **Salary:** 900 EUR\n"
        "- **Badges:** One; Two\n\n"
        "## Description\n\nBoil water\n\n"
        "## Company\n\nWe make kettles."
    )


def test_suggestions():
    suggestion = LocationSuggestion(region_id="1", name="Žiar", region_type="district")

    assert format_suggestions([suggestion]) == (
        '[\n  {\n    "region_id": "1",\n    "name": "Žiar",\n'
        '    "region_type": "district"\n  }\n]'
    )
    assert format_suggestions([]) == "[]"
