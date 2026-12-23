import asyncio
import json

import pytest
from fastmcp import Client
from mcp.types import TextContent

from profesia_mcp import client
from profesia_mcp.server import mcp

OFFER_URL = "https://www.profesia.sk/praca/example-firm/O100"
LISTING = '<div region-api-token="made-up-token"></div>'
NO_MATCH = '<div class="search-card no-result"></div>'
OFFER = '<main id="detail"><h1>Kettle tester</h1><h2>Example Firm</h2></main>'


def call(tool, arguments):
    async def run():
        async with Client(mcp) as session:
            return await session.call_tool(tool, arguments, raise_on_error=False)

    return asyncio.run(run())


def only_text(result):
    [content] = result.content
    assert isinstance(content, TextContent)
    return content.text


def error_text(tool, arguments):
    result = call(tool, arguments)
    assert result.is_error
    return only_text(result)


def output_text(tool, arguments):
    result = call(tool, arguments)
    assert not result.is_error
    text = only_text(result)
    assert result.structured_content is None
    return text


def site(network, *suggestions):
    """Answer like the site, with the given (region_id, name, type) suggestions."""
    data = [
        {"region_id": i, "region_name": name, "region_type": kind}
        for i, name, kind in suggestions
    ]

    def handler(request):
        if request.url == client.SUGGEST_URL:
            return network.response(json.dumps({"data": data}))
        params = request.options.get("params")
        if params is None:
            return network.response(LISTING)
        response = network.response(NO_MATCH)
        if "region_id" in params:
            response.url = f"{client.LISTING_URL}exampleville/"
        return response

    network.handler = handler


def test_tool_list():
    async def run():
        async with Client(mcp) as session:
            return await session.list_tools()

    tools = asyncio.run(run())

    assert [tool.name for tool in tools] == [
        "suggest_location",
        "search_jobs",
        "read_job",
    ]
    for tool in tools:
        assert tool.annotations
        assert tool.annotations.title
        assert tool.annotations.read_only_hint
        assert tool.annotations.open_world_hint
        assert tool.output_schema is None


def test_token_and_suggest_in_one_session(network, monkeypatch):
    opened = []
    new_session = client.http.new_session
    monkeypatch.setattr(
        client.http, "new_session", lambda: opened.append(1) or new_session()
    )
    site(network, (7, "Exampleville", "municipality"))

    text = output_text("suggest_location", {"city": "Example"})

    assert text == (
        "1 locations shown for 'Example'\n\nLocations\n"
        "region_id\tname\tregion_type\n7\tExampleville\tmunicipality"
    )
    assert len(opened) == 1
    assert network.requests == [
        ("GET", client.LISTING_URL, {}),
        (
            "GET",
            client.SUGGEST_URL,
            {"params": {"q": "Example", "limit": 10, "token": "made-up-token"}},
        ),
    ]


def test_suggest_refused(network):
    network.handler = lambda request: network.response(
        LISTING, status=401 if request.url == client.SUGGEST_URL else 200
    )

    assert "HTTP 401" in error_text("suggest_location", {"city": "Example"})
    assert len(network.requests) == 2


@pytest.mark.parametrize(
    ("city", "region_id", "name"),
    [("exampleville ", "2", "Exampleville"), ("Example", "1", "Exampleville district")],
    ids=["exact municipality", "top suggestion"],
)
def test_city_resolution(network, city, region_id, name):
    site(
        network,
        (1, "Exampleville district", "district"),
        (2, "Exampleville", "municipality"),
    )

    text = output_text("search_jobs", {"city": city, "region_id": "99"})

    assert f"near {name}, radius 30 km" in text
    assert network.requests[-1].options["params"]["region_id"] == region_id


def test_unknown_city(network):
    site(network)

    assert "could not locate" in error_text("search_jobs", {"city": "Nowhere"})


def test_blank_city(network):
    assert "could not locate" in error_text("search_jobs", {"city": "  "})
    assert network.requests == []


def test_radius_as_string(network):
    site(network)

    text = output_text("search_jobs", {"region_id": "5", "radius_km": "30"})

    assert "radius 30 km" in text
    assert network.requests[-1].options["params"]["radius"] == "radius30"


@pytest.mark.parametrize("region_id", ["999", ""])
def test_unknown_region_id(network, region_id):
    def handler(request):
        response = network.response(NO_MATCH)
        response.url = f"{client.LISTING_URL}?region_id={region_id}&page_num=1"
        return response

    network.handler = handler

    assert error_text("search_jobs", {"region_id": region_id}) == (
        f"profesia.sk does not know region_id {region_id!r}. Get a valid one from "
        "suggest_location, or pass city."
    )


def test_site_wide_search(network):
    site(network)

    text = output_text("search_jobs", {"salary_period": "hour"})

    assert text == (
        "0 offers shown, total not given by the site, page 1, site-wide\n"
        "No matching offers."
    )
    assert network.requests == [
        ("GET", client.LISTING_URL, {"params": {"page_num": 1}})
    ]


@pytest.mark.parametrize(
    ("work_mode", "code", "radius_km", "period", "sent_period", "unit"),
    [
        ("onsite", "0", 0, None, "m", "month"),
        ("remote", "1", 10, "hour", "h", "hour"),
        ("hybrid", "2", 20, "month", "m", "month"),
        ("onsite", "0", 30, None, "m", "month"),
        ("remote", "1", 60, "hour", "h", "hour"),
        ("hybrid", "2", 100, "month", "m", "month"),
    ],
)
def test_search_request_and_text(
    network, work_mode, code, radius_km, period, sent_period, unit
):
    site(network)
    arguments = {
        "keyword": "tester",
        "region_id": "5",
        "radius_km": radius_km,
        "page": 500,
        "min_salary": 900,
        "work_mode": work_mode,
    }
    if period:
        arguments["salary_period"] = period

    text = output_text("search_jobs", arguments)

    assert text == (
        "0 offers shown, total not given by the site, page 500, keyword 'tester', "
        f"near region_id 5, radius {radius_km} km, min salary 900 EUR/{unit}, "
        f"work mode {work_mode}\nNo offers on this page."
    )
    params = {
        "page_num": 500,
        "search_anywhere": "tester",
        "region_id": "5",
        "radius": f"radius{radius_km}",
        "salary": 900,
        "salary_period": sent_period,
        "remote_work": code,
    }
    assert network.requests == [("GET", client.LISTING_URL, {"params": params})]


@pytest.mark.parametrize(
    ("tool", "arguments", "rejected"),
    [
        ("search_jobs", {"page": 0}, "page"),
        ("search_jobs", {"page": 501}, "page"),
        ("search_jobs", {"radius_km": 17}, "radius_km"),
        ("search_jobs", {"min_salary": -1}, "min_salary"),
        ("search_jobs", {"salary_period": "m"}, "salary_period"),
        ("search_jobs", {"work_mode": "moon"}, "work_mode"),
        ("search_jobs", {"radius_km": "17"}, "radius_km"),
        ("search_jobs", {"radius_km": 30.7}, "radius_km"),
        ("search_jobs", {"radius_km": "x"}, "radius_km"),
        ("suggest_location", {"city": "  "}, "city"),
    ],
)
def test_invalid_argument(network, tool, arguments, rejected):
    assert rejected in error_text(tool, arguments)
    assert network.requests == []


def test_read_job(network):
    network.handler = lambda request: network.response(OFFER)

    text = output_text("read_job", {"url": OFFER_URL})

    assert text.startswith(
        "Job offer on profesia.sk\ntitle: Kettle tester\nemployer: Example Firm\n"
    )
    assert network.requests == [("GET", OFFER_URL, {"allow_redirects": False})]


def redirect(network, location):
    def handler(request):
        if len(network.requests) == 1:
            return network.response(status=301, headers={"location": location})
        return network.response(OFFER)

    network.handler = handler


@pytest.mark.parametrize(
    ("location", "target"),
    [
        ("https://profesia.sk/praca/x/O1", "https://profesia.sk/praca/x/O1"),
        ("/praca/x/O1", "https://www.profesia.sk/praca/x/O1"),
    ],
)
def test_redirect_on_the_site(network, location, target):
    redirect(network, location)

    assert "Kettle tester" in output_text("read_job", {"url": OFFER_URL})
    assert [request.url for request in network.requests] == [OFFER_URL, target]


@pytest.mark.parametrize(
    "location",
    [
        "https://example.com/praca/x",
        "//example.com/praca/x",
        "http://www.profesia.sk/praca/x",
        "https://[example.com/",
    ],
)
def test_redirect_off_the_site(network, location):
    redirect(network, location)

    assert "only profesia.sk" in error_text("read_job", {"url": OFFER_URL})
    assert len(network.requests) == 1


def test_offer_that_does_not_exist(network):
    redirect(network, "/")

    assert error_text("read_job", {"url": OFFER_URL}) == (
        f"There is no offer at {OFFER_URL}. Take a URL from a search_jobs result."
    )
    assert len(network.requests) == 1


def test_redirect_loop(network):
    network.handler = lambda request: network.response(
        status=302, headers={"location": OFFER_URL}
    )

    assert "too many times" in error_text("read_job", {"url": OFFER_URL})
    assert len(network.requests) == client.MAX_REDIRECTS + 1


@pytest.mark.parametrize(
    "url",
    [
        "http://www.profesia.sk/praca/x",
        "https://example.com/praca/x",
        "https://www.profesia.sk.example.com/",
        "https://jobs.profesia.sk/",
        "https://www.profesia.sk@example.com/",
        "https://www.profesia.sk:8443/",
        "file:///etc/hosts",
        "O100",
    ],
)
def test_other_urls_are_not_requested(network, url):
    assert "only profesia.sk" in error_text("read_job", {"url": url})
    assert network.requests == []


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("suggest_location", {"city": "Example"}),
        ("search_jobs", {}),
        ("read_job", {"url": OFFER_URL}),
    ],
)
def test_error_status(network, tool, arguments):
    network.handler = lambda request: network.response(status=500)

    assert "HTTP 500" in error_text(tool, arguments)
