# Universal Website Scraper (MVP)

FastAPI backend + minimal Jinja2 frontend that:
- Scrapes static HTML (httpx + BeautifulSoup/lxml)
- Falls back to JS rendering (Playwright) when needed
- Attempts basic click flows + scroll + pagination to depth ≥ 3
- Returns section-aware JSON in the required schema

## Requirements
- Python **3.10+**
- Bash shell to run `run.sh` (evaluation uses `./run.sh`)

## Run

```bash
chmod +x run.sh
./run.sh
```

Then open:
- UI: `http://localhost:8000/`
- Health: `http://localhost:8000/healthz`

## API

### GET /healthz
Returns:
```json
{ "status": "ok" }
```

### POST /scrape
Body:
```json
{ "url": "https://example.com" }
```

## Primary test URLs used
- `https://en.wikipedia.org/wiki/Artificial_intelligence` — mostly static content, good for section grouping.
- `https://vercel.com/` — JS-heavy marketing page, often includes dynamic content/tabs.
- `https://news.ycombinator.com/` — simple pagination (“more/next”) good for depth ≥ 3.

## Notes / limitations
- Only **http(s)** URLs are supported; other schemes return a safe error in `errors[]`.
- Same-origin pagination only (keeps navigation within the input domain).
- Some sites may block automation; in that case we return partial results with an error entry.
- `rawHtml` is intentionally truncated to keep responses bounded.


