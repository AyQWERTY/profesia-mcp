import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastmcp.exceptions import ToolError
from selectolax.lexbor import LexborHTMLParser, LexborNode

from .models import SITE_URL, LocationSuggestion, Offer, OfferDetail, SearchResults

BLOCK_TAGS = {"div", "p", "ul", "ol", "table"}


def parse_token(html: str) -> str:
    node = LexborHTMLParser(html).css_first("[region-api-token]")
    token = node.attributes.get("region-api-token") if node is not None else None
    if not token:
        raise ToolError(
            "Found no location token on the listing page, so the site probably "
            "changed. Do not retry. Use search_jobs without city."
        )
    return token


def parse_suggestions(content: str) -> list[LocationSuggestion]:
    try:
        return [
            LocationSuggestion(
                region_id=str(item["region_id"]),
                name=item.get("region_name", ""),
                region_type=item.get("region_type", ""),
            )
            for item in json.loads(content)["data"]
            if item.get("region_id") is not None
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ToolError(
            "The location response has an unknown structure, so the site probably "
            "changed. Do not retry. Use search_jobs without city."
        ) from error


def parse_search(html: str, page: int) -> SearchResults:
    doc = LexborHTMLParser(html)
    offers = [
        offer
        for row in doc.css("li.list-row")
        if (offer := _parse_row(row)) is not None
    ]
    # A search without matches has its own container. A page past the end has only
    # the list container of a listing page, because the site can leave out the total
    # and the pagination. Page 1 of a search with matches always has offers.
    if (
        not offers
        and doc.css_first(".search-card.no-result") is None
        and (page == 1 or doc.css_first("#offer-list-search") is None)
    ):
        raise ToolError(
            f"Found no offers and no 'no matches' notice on result page {page}, so "
            "the site probably changed. Try page 1. If that fails too, do not retry."
        )
    return SearchResults(offers=offers, total=_search_total(doc))


def parse_offer(html: str) -> OfferDetail:
    doc = LexborHTMLParser(html)
    main = doc.css_first("main#detail")
    if main is None:
        raise ToolError(
            "offer detail page not found (main#detail missing). Take a URL from a "
            "search_jobs result."
        )

    # Removed/expired offers are served with HTTP 200 and a banner instead of
    # content; forward the site's own message rather than an empty offer.
    notice = main.css_first(".alert-danger")
    if notice is not None:
        # Keep only the banner's own sentence, not the close button or the
        # "Späť" link that sit inside it.
        raw = notice.text() or ""
        for chrome in (notice.css_first("button"), notice.css_first("a")):
            if chrome is not None:
                raw = raw.replace(chrome.text() or "", "")
        message = " ".join(raw.split()) or "offer is no longer available"
        raise ToolError(f"{message} Take another URL from a search_jobs result.")

    # The site serves multiple templates (plain, itemprop-less, and
    # employer custom designs), so each field lists fallbacks below.
    def text_of(*selectors: str) -> str | None:
        for css in selectors:
            node = main.css_first(css)
            if node is not None:
                text = (node.text() or "").strip()
                if text:
                    return text
        return None

    badges = [
        text
        for label in doc.css("#content .label-bordered")
        if (text := (label.text() or "").strip())
    ]

    # The company block is a sibling of the description container.
    company_sections: list[LexborNode] = []
    description_sections: list[LexborNode] = []
    for section in main.css(".details-section"):
        if "company-info" in (section.attributes.get("class") or ""):
            company_sections.append(section)
        else:
            description_sections.append(section)

    # ``.maintextearea`` wraps the detail content on employer custom templates
    # (and mixed pages). Plain offers have no such wrapper, so their description
    # lives directly in the ``.details-section`` blocks, which carry only the text,
    # not the location / employment-type / salary meta read from other fields.
    custom = main.css_first(".maintextearea")
    if custom is not None:
        description_sections = [custom]

    return OfferDetail(
        title=text_of("h1[itemprop='title']", "h1") or "",
        employer=(
            text_of("h2[itemprop='hiringOrganization']")
            or _overall_info_value(main, "Spoločnosť:")
            or text_of("h2")
        )
        or "",
        location=(
            text_of("span[itemprop='jobLocation']", "span[itemprop='address']")
            or _overall_info_value(main, "lokalita:")
        )
        or "",
        employment_type=text_of("span[itemprop='employmentType']"),
        salary=text_of("span.salary-range")
        or _overall_info_value(main, "Základná zložka mzdy (brutto):"),
        posted=text_of("span[itemprop='datePosted']"),
        badges=badges,
        description="\n\n".join(_render_section(s) for s in description_sections),
        company="\n\n".join(_render_section(s) for s in company_sections),
    )


def _parse_row(row: LexborNode) -> Offer | None:
    # Prefer the offer anchor (id="offer{digits}"): a row's first /praca/ link can
    # be the employer's logo link. Rows without an offer link are the "email
    # subscription / search recap" footer, not a real job.
    link = row.css_first("a[id^='offer']") or row.css_first("a[href*='/praca/']")
    if link is None:
        return None
    href = link.attributes.get("href")

    # Only the money badge is a salary; every other badge (accommodation,
    # languages, perks, ...) is a generic extra tag.
    salary: str | None = None
    extra: list[str] = []
    for label in row.css(".label"):
        svg = label.css_first("svg.icon")
        is_salary = (
            svg is not None and "money" in (svg.attributes.get("class") or "").split()
        )
        text = (label.text() or "").strip()
        if is_salary:
            salary = text
        elif text:
            extra.append(text)

    title = row.css_first(".title")
    employer = row.css_first(".employer")
    location = row.css_first(".job-location")
    posted = row.css_first(".list-footer-right .info strong")
    return Offer(
        title=title.text() if title is not None else "",
        employer=employer.text() if employer is not None else "",
        location=location.text() if location is not None else "",
        salary=salary,
        url=_strip_search_id(f"{SITE_URL}{href}") if href else None,
        posted=posted.text() if posted is not None else None,
        extra=extra,
    )


def _strip_search_id(url: str) -> str:
    """Drop the ``search_id`` tracking param profesia.sk appends to links."""
    scheme, netloc, path, query, fragment = urlsplit(url)
    clean = [
        (k, v) for k, v in parse_qsl(query, keep_blank_values=True) if k != "search_id"
    ]
    return urlunsplit((scheme, netloc, path, urlencode(clean), fragment))


def _search_total(doc: LexborHTMLParser) -> int | None:
    """Read the total offer count from the "Pracovne ponuky za" filter panel.

    The panel lists the offers matching the query per recency bucket, e.g.
    ``1 mesiac <span>5 283</span>`` (``count_days=31``). This equals the real
    number of result rows, apart from live churn. Returns ``None`` when the panel
    is not rendered.
    """
    for link in doc.css(".context-links-list a"):
        href = link.attributes.get("href") or ""
        if "count_days=31" not in href:
            continue
        span = link.css_first("span")
        if span is None:
            return None
        digits = re.sub(r"\D", "", span.text(strip=True) or "")
        return int(digits) if digits else None
    return None


def _overall_info_value(main: LexborNode, label: str) -> str | None:
    """Read a value from the Slovak meta block ``.overall-info``.

    That block is always rendered in Slovak, so ``label`` (e.g.
    ``"Spoločnosť:"``) is stable even when the offer page is served in
    another language.
    """
    overall = main.css_first(".overall-info")
    if overall is None:
        return None
    for strong in overall.css("strong"):
        if not (strong.text() or "").startswith(label):
            continue
        nxt = strong.next
        while nxt is not None and nxt.is_text_node and not (nxt.text() or "").strip():
            nxt = nxt.next
        if nxt is not None:
            return (nxt.text() or "").strip() or None
    return None


def _render_section(node: LexborNode) -> str:
    """Render one ``details-section`` subtree into clean plain text."""
    out: list[str] = []
    _render_children(node, out)
    text = "".join(out)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _render_children(node: LexborNode, out: list[str]) -> None:
    """Flatten one element subtree into readable text (in place into ``out``).

    h3/h4 become bold labels, ``li`` items become bullets, ``br`` becomes a
    line break, and every block-level element ends with a newline; anything
    else is recursed, so offer-specific sections we don't know about are kept
    intact.
    """
    child = node.first_child
    while child is not None:
        if child.is_text_node:
            out.append(child.text() or "")
        elif child.tag == "br":
            out.append("\n")
        elif child.tag in ("h3", "h4"):
            out.append(f"\n\n**{(child.text() or '').strip()}**\n")
        elif child.tag == "li":
            out.append(f"- {(child.text() or '').strip()}\n")
        elif child.tag in ("script", "style"):
            pass
        else:
            _render_children(child, out)
            if child.tag in BLOCK_TAGS:
                out.append("\n")
        child = child.next
