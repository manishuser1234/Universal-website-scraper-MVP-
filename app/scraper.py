from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.models import (
    ErrorsItem,
    ImageItem,
    Interactions,
    LinkItem,
    MetaInfo,
    ScrapeResult,
    Section,
    SectionContent,
    iso_now,
)


OVERLAY_SELECTORS = [
    "[id*='cookie' i]",
    "[class*='cookie' i]",
    "[id*='consent' i]",
    "[class*='consent' i]",
    "[class*='modal' i]",
    "[role='dialog']",
    "[aria-modal='true']",
    "[class*='newsletter' i]",
    "[id*='newsletter' i]",
]


def _is_http_url(url: str) -> bool:
    try:
        p = urlparse(url)
        return p.scheme in ("http", "https") and bool(p.netloc)
    except Exception:
        return False


def _same_origin(a: str, b: str) -> bool:
    pa, pb = urlparse(a), urlparse(b)
    return pa.scheme == pb.scheme and pa.netloc == pb.netloc


def _abs_url(base: str, href: str) -> str:
    return urljoin(base, href)


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _text_of(el: Tag) -> str:
    return _norm_ws(el.get_text(" ", strip=True))


def _truncate_html(html: str, limit: int = 4000) -> tuple[str, bool]:
    if html is None:
        return "", False
    if len(html) <= limit:
        return html, False
    return html[:limit] + "…", True


def _meta_from_soup(url: str, soup: BeautifulSoup) -> MetaInfo:
    title = ""
    description = ""
    language = ""
    canonical: Optional[str] = None

    og_title = soup.select_one("meta[property='og:title']")
    if og_title and og_title.get("content"):
        title = _norm_ws(og_title["content"])
    if not title and soup.title and soup.title.string:
        title = _norm_ws(soup.title.string)

    desc = soup.select_one("meta[name='description']") or soup.select_one(
        "meta[property='og:description']"
    )
    if desc and desc.get("content"):
        description = _norm_ws(desc["content"])

    html = soup.select_one("html")
    if html and html.get("lang"):
        language = _norm_ws(html.get("lang", ""))[:16]
    if not language:
        language = "en"

    canon = soup.select_one("link[rel='canonical']")
    if canon and canon.get("href"):
        canonical = _abs_url(url, canon["href"])

    return MetaInfo(
        title=title or "",
        description=description or "",
        language=language or "en",
        canonical=canonical,
    )


def _section_type_for(el: Tag) -> str:
    name = (el.name or "").lower()
    if name in ("nav",):
        return "nav"
    if name in ("footer",):
        return "footer"
    if name in ("header",):
        return "hero"
    if name in ("ul", "ol"):
        return "list"
    if name in ("section", "main", "article"):
        return "section"
    return "unknown"


def _derive_label(headings: list[str], text: str, default: str = "Section") -> str:
    if headings:
        return headings[0][:80] or default
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if not words:
        return default
    return " ".join(words[:7])[:80]


def _extract_links(url: str, root: Tag) -> list[LinkItem]:
    links: list[LinkItem] = []
    for a in root.select("a[href]"):
        href = a.get("href") or ""
        if href.startswith("#") or href.lower().startswith("javascript:"):
            continue
        abs_href = _abs_url(url, href)
        links.append(LinkItem(text=_text_of(a)[:200], href=abs_href))
    # de-dupe
    seen = set()
    out: list[LinkItem] = []
    for l in links:
        key = (l.text, l.href)
        if key in seen:
            continue
        seen.add(key)
        out.append(l)
    return out


def _extract_images(url: str, root: Tag) -> list[ImageItem]:
    imgs: list[ImageItem] = []
    for img in root.select("img[src]"):
        src = img.get("src") or ""
        abs_src = _abs_url(url, src)
        alt = _norm_ws(img.get("alt", ""))[:200]
        imgs.append(ImageItem(src=abs_src, alt=alt))
    return imgs


def _extract_lists(root: Tag) -> list[list[str]]:
    out: list[list[str]] = []
    for ul in root.select("ul,ol"):
        items = [_text_of(li) for li in ul.select("li")]
        items = [i for i in items if i]
        if items:
            out.append(items[:50])
    return out


def _extract_tables(root: Tag) -> list[Any]:
    tables: list[Any] = []
    for t in root.select("table"):
        rows = []
        for tr in t.select("tr"):
            cells = [_text_of(c) for c in tr.select("th,td")]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows[:50])
    return tables


def _strip_noise(soup: BeautifulSoup) -> None:
    # Remove obvious overlays/modals/banners where possible.
    for sel in OVERLAY_SELECTORS:
        for node in soup.select(sel):
            try:
                node.decompose()
            except Exception:
                pass


def _split_into_sections(url: str, html: str) -> tuple[MetaInfo, list[Section]]:
    soup = BeautifulSoup(html or "", "lxml")
    _strip_noise(soup)
    meta = _meta_from_soup(url, soup)

    # Prefer landmarks, then fallback to heading-based chunks.
    landmarks: list[Tag] = []
    for sel in ("nav", "header", "main", "section", "footer", "article"):
        landmarks.extend(soup.select(sel))
    # keep unique and in document order
    seen_ids = set()
    ordered: list[Tag] = []
    for el in landmarks:
        key = id(el)
        if key in seen_ids:
            continue
        seen_ids.add(key)
        ordered.append(el)

    sections: list[Section] = []
    if ordered:
        for idx, el in enumerate(ordered):
            headings = [_text_of(h) for h in el.select("h1,h2,h3") if _text_of(h)]
            text = _text_of(el)
            content = SectionContent(
                headings=headings[:10],
                text=text[:20000],
                links=_extract_links(url, el)[:200],
                images=_extract_images(url, el)[:100],
                lists=_extract_lists(el)[:50],
                tables=_extract_tables(el)[:20],
            )
            raw_html, truncated = _truncate_html(str(el), 4000)
            stype = _section_type_for(el)
            label = _derive_label(content.headings, content.text, default=stype.title())
            sections.append(
                Section(
                    id=f"{stype}-{idx}",
                    type=stype,  # type: ignore[arg-type]
                    label=label,
                    sourceUrl=url,
                    content=content,
                    rawHtml=raw_html,
                    truncated=truncated,
                )
            )
    else:
        # Heading-based fallback: chunk by h1-h3
        body = soup.body or soup
        hs = body.select("h1,h2,h3")
        if hs:
            for idx, h in enumerate(hs[:30]):
                chunk_nodes: list[Tag] = [h]
                for sib in h.next_siblings:
                    if isinstance(sib, Tag) and sib.name in ("h1", "h2", "h3"):
                        break
                    if isinstance(sib, Tag):
                        chunk_nodes.append(sib)
                wrapper = soup.new_tag("section")
                for n in chunk_nodes:
                    wrapper.append(n)
                text = _text_of(wrapper)
                headings = [_text_of(h)]
                content = SectionContent(
                    headings=headings[:10],
                    text=text[:20000],
                    links=_extract_links(url, wrapper)[:200],
                    images=_extract_images(url, wrapper)[:100],
                    lists=_extract_lists(wrapper)[:50],
                    tables=_extract_tables(wrapper)[:20],
                )
                raw_html, truncated = _truncate_html(str(wrapper), 4000)
                label = _derive_label(content.headings, content.text, default="Section")
                sections.append(
                    Section(
                        id=f"section-{idx}",
                        type="section",
                        label=label,
                        sourceUrl=url,
                        content=content,
                        rawHtml=raw_html,
                        truncated=truncated,
                    )
                )

    if not sections:
        # Ensure non-empty sections array.
        text = _text_of(soup)
        content = SectionContent(
            headings=[],
            text=text[:20000],
            links=_extract_links(url, soup)[:200],
            images=_extract_images(url, soup)[:100],
            lists=_extract_lists(soup)[:50],
            tables=_extract_tables(soup)[:20],
        )
        raw_html, truncated = _truncate_html(html or "", 4000)
        sections = [
            Section(
                id="unknown-0",
                type="unknown",
                label=_derive_label([], content.text, default="Page"),
                sourceUrl=url,
                content=content,
                rawHtml=raw_html,
                truncated=truncated,
            )
        ]
    return meta, sections


def _static_sufficiency_heuristic(sections: list[Section]) -> bool:
    # "Sufficient" if we have some real text in at least one section and enough total text.
    total = sum(len((s.content.text or "").strip()) for s in sections)
    has_main = any(len((s.content.text or "").strip()) >= 200 for s in sections)
    return total >= 800 and has_main


def _static_detect_interactive_hints(html: str) -> bool:
    if not html:
        return False
    low = html.lower()
    # crude but effective: if there are obvious tabs/load-more hints, run JS mode.
    return any(
        k in low
        for k in (
            'role="tab"',
            "load more",
            "show more",
            "aria-controls",
            'rel="next"',
            "infinite-scroll",
        )
    )


async def _fetch_static(url: str, timeout_s: float = 15.0) -> str:
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=httpx.Timeout(timeout_s),
        headers={
            "User-Agent": "universal-scraper-mvp/1.0 (+https://localhost)",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    ) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.text


@dataclass
class JsExploreOutput:
    pages: list[str]
    clicks: list[str]
    scrolls: int
    page_html_by_url: dict[str, str]


async def _explore_with_playwright(url: str, max_pages: int = 3, max_scrolls: int = 3) -> JsExploreOutput:
    # Imported lazily so static-only environments still run.
    from playwright.async_api import async_playwright

    pages: list[str] = []
    clicks: list[str] = []
    scrolls = 0
    html_by_url: dict[str, str] = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        async def goto(u: str) -> None:
            await page.goto(u, wait_until="domcontentloaded", timeout=30000)
            try:
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                # Some pages never go fully idle; that's OK.
                pass

        await goto(url)
        cur = page.url
        pages.append(cur)

        # Noise filtering: try to hide common overlays quickly.
        try:
            await page.add_style_tag(
                content="""
                [id*='cookie' i],[class*='cookie' i],
                [id*='consent' i],[class*='consent' i],
                [class*='modal' i],[role='dialog'],[aria-modal='true'],
                [class*='newsletter' i],[id*='newsletter' i]
                { display:none !important; visibility:hidden !important; }
                """
            )
        except Exception:
            pass

        # Click flow 1: tabs
        try:
            tabs = await page.locator("[role='tab']").all()
            for i, tab in enumerate(tabs[:4]):
                try:
                    await tab.click(timeout=2000)
                    clicks.append("[role='tab']")
                    await page.wait_for_timeout(500)
                except Exception:
                    continue
        except Exception:
            pass

        # Click flow 2: load more / show more buttons
        load_more_patterns = re.compile(r"(load more|show more|more results|see more)", re.I)
        try:
            btns = await page.locator("button, a[role='button'], input[type='button']").all()
            for b in btns[:30]:
                try:
                    txt = (await b.inner_text()).strip()
                except Exception:
                    txt = ""
                if txt and load_more_patterns.search(txt):
                    try:
                        await b.click(timeout=2000)
                        clicks.append(f"click:{txt[:40]}")
                        await page.wait_for_timeout(800)
                    except Exception:
                        continue
        except Exception:
            pass

        # Scroll depth
        for _ in range(max_scrolls):
            try:
                await page.mouse.wheel(0, 2000)
                scrolls += 1
                try:
                    await page.wait_for_load_state("networkidle", timeout=5000)
                except Exception:
                    await page.wait_for_timeout(800)
            except Exception:
                break

        # Save current page HTML after interactions.
        try:
            html_by_url[page.url] = await page.content()
        except Exception:
            html_by_url[page.url] = ""

        # Pagination to reach max_pages (same-origin only)
        while len(pages) < max_pages:
            next_href = None
            # rel=next
            try:
                el = page.locator("a[rel='next']").first
                if await el.count() > 0:
                    href = await el.get_attribute("href")
                    if href:
                        next_href = href
            except Exception:
                pass
            # fallback: "next" link
            if not next_href:
                try:
                    candidates = await page.locator("a").all()
                    for a in candidates[:200]:
                        try:
                            t = (await a.inner_text()).strip().lower()
                        except Exception:
                            t = ""
                        if t in ("next", "next ›", "›", "older", "more"):
                            href = await a.get_attribute("href")
                            if href:
                                next_href = href
                                break
                except Exception:
                    pass

            if not next_href:
                break

            next_url = _abs_url(page.url, next_href)
            if not _same_origin(url, next_url):
                break

            try:
                await goto(next_url)
            except Exception:
                break
            if page.url not in pages:
                pages.append(page.url)
            try:
                html_by_url[page.url] = await page.content()
            except Exception:
                html_by_url[page.url] = ""

        await context.close()
        await browser.close()

    return JsExploreOutput(pages=pages, clicks=clicks, scrolls=scrolls, page_html_by_url=html_by_url)


async def scrape_universal(url: str) -> ScrapeResult:
    errors: list[ErrorsItem] = []
    interactions = Interactions(clicks=[], scrolls=0, pages=[url])

    if not _is_http_url(url):
        errors.append(ErrorsItem(message="Only http(s) URLs are supported.", phase="validate"))
        meta = MetaInfo(title="", description="", language="en", canonical=None)
        sections = [
            Section(
                id="unknown-0",
                type="unknown",
                label="Invalid URL",
                sourceUrl=url,
                content=SectionContent(
                    headings=[],
                    text="Invalid URL. Please provide an http(s) URL.",
                    links=[],
                    images=[],
                    lists=[],
                    tables=[],
                ),
                rawHtml="",
                truncated=False,
            )
        ]
        return ScrapeResult(
            url=url,
            scrapedAt=iso_now(),
            meta=meta,
            sections=sections,
            interactions=interactions,
            errors=errors,
            strategy="static",
        )

    # 1) Static first
    static_html = ""
    try:
        static_html = await _fetch_static(url)
        meta, sections = _split_into_sections(url, static_html)
        static_ok = _static_sufficiency_heuristic(sections)
        wants_interaction = _static_detect_interactive_hints(static_html)
    except Exception as e:
        errors.append(ErrorsItem(message=f"Static fetch/parse failed: {e}", phase="fetch"))
        meta = MetaInfo(title="", description="", language="en", canonical=None)
        sections = []
        static_ok = False
        wants_interaction = True

    # 2) JS fallback / interaction mode
    strategy = "static"
    if (not static_ok) or wants_interaction:
        try:
            js = await _explore_with_playwright(url, max_pages=3, max_scrolls=3)
            strategy = "js"
            interactions = Interactions(
                clicks=js.clicks,
                scrolls=js.scrolls,
                pages=js.pages,
            )

            # Parse all visited pages into sections; keep sourceUrl per page.
            merged_sections: list[Section] = []
            merged_meta: Optional[MetaInfo] = None
            for page_idx, page_url in enumerate(js.pages):
                html = js.page_html_by_url.get(page_url, "")
                if not html:
                    continue
                m, secs = _split_into_sections(page_url, html)
                if merged_meta is None:
                    merged_meta = m
                # rewrite ids to include page index for stability across pages
                for s in secs:
                    s.id = f"{s.id}-p{page_idx}"
                    s.sourceUrl = page_url
                merged_sections.extend(secs)

            if merged_meta is not None:
                meta = merged_meta
            if merged_sections:
                sections = merged_sections
        except Exception as e:
            errors.append(ErrorsItem(message=f"Playwright render failed: {e}", phase="render"))

    # Ensure required non-empty sections array.
    if not sections:
        meta = meta if "meta" in locals() else MetaInfo(title="", description="", language="en", canonical=None)
        sections = [
            Section(
                id="unknown-0",
                type="unknown",
                label="Page",
                sourceUrl=url,
                content=SectionContent(
                    headings=[],
                    text="No content extracted.",
                    links=[],
                    images=[],
                    lists=[],
                    tables=[],
                ),
                rawHtml="",
                truncated=False,
            )
        ]

    # Guarantee URL echo & interactions.pages absolute
    if interactions.pages:
        interactions.pages = [p if _is_http_url(p) else _abs_url(url, p) for p in interactions.pages]
    else:
        interactions.pages = [url]

    return ScrapeResult(
        url=url,
        scrapedAt=iso_now(),
        meta=meta,
        sections=sections,
        interactions=interactions,
        errors=errors,
        strategy=strategy,  # type: ignore[arg-type]
        debug={
            "static_ok": bool(locals().get("static_ok", False)),
            "wants_interaction": bool(locals().get("wants_interaction", False)),
        },
    )


