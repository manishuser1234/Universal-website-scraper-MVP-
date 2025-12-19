# Design Notes

## Static vs JS Fallback - Strategy: [describe when/how you decide to use JS rendering vs static]
- The scraper always **attempts static HTML first** using `httpx`.
- It falls back to **Playwright (JS rendering)** when either:
  - The extracted static text is likely insufficient (heuristic: at least one section with ~200+ chars and ~800+ chars total), or
  - The static HTML contains **interaction hints** (tabs / “load more” / rel=next / infinite scroll markers).

## Wait Strategy for JS - [ ] Network idle - [ ] Fixed sleep - [ ] Wait for selectors - Details: [1–3 sentences describing what you actually did]
- [x] Network idle
- [x] Fixed sleep
- [ ] Wait for selectors
- Details: Navigate with `domcontentloaded`, then attempt `networkidle` with a short timeout; for sites that never go idle, we proceed and use small fixed delays after clicks and scrolls.

## Click & Scroll Strategy - Click flows implemented (e.g., tab click, load more):
- Click flows implemented:
  - Tabs: click up to the first 4 elements matching `[role='tab']`.
  - Load-more style buttons: scan buttons and click those with text matching `load more|show more|see more|more results`.
- Scroll / pagination approach:
  - Scroll down up to 3 times using mouse wheel, waiting briefly for network/DOM to update.
  - Pagination: follow `a[rel='next']` or common “next/older/more/›” links up to 3 pages, same-origin only.
- Stop conditions (max depth / timeout):
  - Max pages: 3 total distinct pages.
  - Max scrolls: 3.
  - Navigation and waits have bounded timeouts so the request does not hang indefinitely.

## Section Grouping & Labels - How you group DOM into sections:
- Grouping:
  - Prefer landmark elements: `nav`, `header`, `main`, `section`, `footer`, `article` (in DOM order).
  - If no landmarks exist, fall back to heading-chunking by `h1–h3` and following siblings until the next heading.
- Deriving section `type` and `label`:
  - `type` is inferred from the tag name (e.g., `nav`→`nav`, `footer`→`footer`, `header`→`hero`, etc.; otherwise `unknown`).
  - `label` is the first heading if present; otherwise first 5–7 words of the section text.

## Noise Filtering & Truncation - What you filter out (e.g., cookie banners, overlays):
- Filtering:
  - Removes common cookie/consent/modal/newsletter overlays using simple CSS selectors in static parsing.
  - In Playwright mode, injects CSS to hide those overlays.
- Truncation:
  - `rawHtml` is truncated to a fixed character budget (currently 4000 chars) and `truncated` is set accordingly.


