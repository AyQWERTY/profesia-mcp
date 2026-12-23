import pytest
from fastmcp.exceptions import ToolError

from profesia_mcp.parsing import (
    parse_offer,
    parse_search,
    parse_suggestions,
    parse_token,
)

ROW = """
<li class="list-row">
  <a href="/praca/example-firm/C1"><img src="logo.png"></a>
  <h2><a id="offer100" href="/praca/example-firm/O100?search_id=abc&page_num=2">
    <span class="title">Kettle tester</span></a></h2>
  <span class="employer">Example Firm</span>
  <span class="job-location">Exampleville</span>
  <div class="label-group">
    <span class="label"><svg class="icon home"></svg> Home office</span>
    <span class="label"><svg class="icon money"></svg> 1 000 EUR/mesiac</span>
    <span class="label"> </span>
  </div>
  <div class="list-footer-right">
    <span class="info"><strong>Pred 2 dňami</strong></span>
  </div>
</li>
<li class="list-row">Send these offers by e-mail</li>
"""
TOTAL = """
<div class="context-links-list">
  <a href="/praca/?count_days=1">1 deň <span>3</span></a>
  <a href="/praca/?count_days=31">1 mesiac <span>1 234</span></a>
</div>
"""
NO_MATCH = '<div class="card search-card no-result"><h1>Nothing</h1></div>'
LIST = '<div id="offer-list-search"></div>'


def test_result_row():
    [offer] = parse_search(ROW, page=1).offers

    assert offer.model_dump() == {
        "title": "Kettle tester",
        "employer": "Example Firm",
        "location": "Exampleville",
        "salary": "1 000 EUR/mesiac",
        "url": "https://www.profesia.sk/praca/example-firm/O100?page_num=2",
        "posted": "Pred 2 dňami",
        "badges": ["Home office"],
    }


def test_total():
    assert parse_search(ROW + TOTAL, page=1).total == 1234
    assert parse_search(ROW, page=1).total is None


@pytest.mark.parametrize(
    ("html", "page", "total"),
    [
        (NO_MATCH, 1, None),
        (NO_MATCH, 2, None),
        (LIST + TOTAL, 63, 1234),
        (LIST, 3, None),
    ],
    ids=[
        "no matches",
        "no matches on page 2",
        "past the end",
        "past the end without total",
    ],
)
def test_empty_result(html, page, total):
    results = parse_search(html, page)

    assert results.offers == []
    assert results.total == total


@pytest.mark.parametrize(
    ("html", "page"),
    [("<h1>New design</h1>", 1), (TOTAL, 2), (LIST + TOTAL, 1)],
    ids=["unknown page", "later page without the list", "no rows on page 1"],
)
def test_changed_layout(html, page):
    with pytest.raises(ToolError, match="no offers and no 'no matches' notice"):
        parse_search(html, page)


OFFER = """
<div id="content">
  <span class="label-bordered">Suitable for graduates</span>
  <main id="detail">
    <h1 itemprop="title">Kettle tester</h1>
    <h2 itemprop="hiringOrganization">Example Firm</h2>
    <span itemprop="jobLocation">Exampleville</span>
    <span itemprop="employmentType">full-time</span>
    <span class="salary-range">1 000 EUR/mesiac</span>
    <span itemprop="datePosted">2026-01-01</span>
    <div class="details-section">
      <h4>Duties</h4>
      <ul><li>Boil water</li><li>Take notes</li></ul>
      <script>track()</script>
    </div>
    <div class="details-section company-info"><p>We make<br>kettles.</p></div>
  </main>
</div>
"""


def test_offer():
    assert parse_offer(OFFER).model_dump() == {
        "title": "Kettle tester",
        "employer": "Example Firm",
        "location": "Exampleville",
        "employment_type": "full-time",
        "salary": "1 000 EUR/mesiac",
        "posted": "2026-01-01",
        "badges": ["Suitable for graduates"],
        "description": "**Duties**\n\n- Boil water\n- Take notes",
        "company": "We make\nkettles.",
    }


def test_offer_with_custom_template():
    offer = parse_offer("""
    <main id="detail">
      <h1>Kettle tester</h1>
      <div class="overall-info">
        <strong>Spoločnosť:</strong> <span>Example Firm</span>
        <strong>Miesto práce, lokalita:</strong> <span>ignored</span>
        <strong>lokalita:</strong> <span>Exampleville</span>
        <strong>Základná zložka mzdy (brutto):</strong> <span>900 EUR</span>
      </div>
      <div class="maintextearea"><p>Own design</p></div>
      <div class="details-section">Not repeated</div>
    </main>
    """)

    assert offer.employer == "Example Firm"
    assert offer.location == "Exampleville"
    assert offer.salary == "900 EUR"
    assert offer.description == "Own design"


def test_expired_offer():
    page = """
    <main id="detail"><div class="alert alert-danger">
      <button>×</button>The offer 100 is not in the database.<a href="/">Späť</a>
    </div></main>
    """

    with pytest.raises(ToolError) as error:
        parse_offer(page)

    assert str(error.value) == (
        "The offer 100 is not in the database. "
        "Take another URL from a search_jobs result."
    )


def test_page_that_is_not_an_offer():
    with pytest.raises(ToolError, match="main#detail missing"):
        parse_offer("<h1>Home</h1>")


def test_page_without_token():
    with pytest.raises(ToolError, match="location token"):
        parse_token("<h1>New design</h1>")


@pytest.mark.parametrize(
    "content", ["<html>", "[]", "{}", '{"data": null}', '{"data": ["x"]}']
)
def test_unknown_suggest_response(content):
    with pytest.raises(ToolError, match="unknown structure"):
        parse_suggestions(content)
