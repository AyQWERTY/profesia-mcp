from profesia_mcp.formatting import format_offer, format_search, format_suggestions
from profesia_mcp.models import (
    LocationSuggestion,
    Offer,
    OfferDetail,
    SearchResults,
)

HEADER = "title\temployer\tlocation\tsalary\tposted\tbadges\turl"


def test_search_with_every_filter():
    full = Offer(
        title="Tester\tof\nkettles\n",
        employer="Example Firm",
        location="Exampleville",
        salary="900 EUR/hod.",
        posted="Pred 2 dňami",
        badges=["Home office", "Meals"],
        url="https://www.profesia.sk/praca/example-firm/O100",
    )
    bare = Offer(title="Taster", employer="Example Firm", location="Exampleville")
    results = SearchResults(offers=[full, bare], total=1234)

    text = format_search(
        results, "tester", "Exampleville", 20, 2, 900, "hour", "remote"
    )

    assert text.split("\n") == [
        (
            "2 of 1234 offers, page 2, keyword 'tester', near Exampleville, "
            "radius 20 km, min salary 900 EUR/hour, work mode remote"
        ),
        "",
        "Offers",
        HEADER,
        (
            "Tester of kettles\tExample Firm\tExampleville\t900 EUR/hod.\t"
            "Pred 2 dňami\tHome office; Meals\t"
            "https://www.profesia.sk/praca/example-firm/O100"
        ),
        "Taster\tExample Firm\tExampleville\t\t\t\t",
    ]


def test_search_without_total():
    offer = Offer(title="Taster", employer="Example Firm", location="Exampleville")
    results = SearchResults(offers=[offer], total=None)

    text = format_search(results, None, None, 30, 1, 0, "month", "any")

    assert text.split("\n")[0] == (
        "1 offers shown, total not given by the site, page 1, site-wide"
    )


def test_search_with_a_total_of_zero():
    results = SearchResults(offers=[], total=0)

    text = format_search(results, None, None, 30, 1, 0, "month", "any")

    assert text == "0 of 0 offers, page 1, site-wide\nNo matching offers."


def test_search_past_the_end():
    results = SearchResults(offers=[], total=1234)

    text = format_search(results, None, None, 30, 63, 0, "month", "any")

    assert text == "0 of 1234 offers, page 63, site-wide\nNo offers on this page."


def test_offer():
    offer = OfferDetail(
        title="Kettle tester",
        employer="Example Firm",
        location="Exampleville",
        employment_type="full-time",
        salary="900 EUR",
        posted="2026-01-01",
        badges=["One", "Two"],
        description="**Duties**\n\n- Boil\twater\n- Take notes",
        company="We make\nkettles.",
    )

    assert format_offer(offer).split("\n") == [
        "Job offer on profesia.sk",
        "title: Kettle tester",
        "employer: Example Firm",
        "location: Exampleville",
        "employment_type: full-time",
        "salary: 900 EUR",
        "posted: 2026-01-01",
        "badges: One; Two",
        "",
        "Description",
        "text",
        "**Duties**",
        "- Boil water",
        "- Take notes",
        "",
        "Company",
        "text",
        "We make",
        "kettles.",
    ]


def test_offer_without_optional_parts():
    offer = OfferDetail(title="Kettle tester", employer="", location="")

    assert format_offer(offer).split("\n") == [
        "Job offer on profesia.sk",
        "title: Kettle tester",
        "employer:",
        "location:",
        "employment_type:",
        "salary:",
        "posted:",
        "badges:",
    ]


def test_suggestions():
    suggestion = LocationSuggestion(region_id="1", name="Žiar", region_type="district")

    assert format_suggestions("Žiar", [suggestion]) == (
        "1 locations shown for 'Žiar'\n\nLocations\n"
        "region_id\tname\tregion_type\n1\tŽiar\tdistrict"
    )


def test_no_suggestions():
    assert format_suggestions("Nowhere", []) == (
        "0 locations shown for 'Nowhere'\nNo place matches this name."
    )
