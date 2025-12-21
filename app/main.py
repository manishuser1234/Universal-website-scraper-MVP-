from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.models import ScrapeRequest, ScrapeResponse
from app.scraper import scrape_universal


app = FastAPI(title="Universal Scraper MVP", version="0.1.0")

templates = Jinja2Templates(directory="app/templates")
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/scrape", response_model=ScrapeResponse)
async def scrape(req: ScrapeRequest):
    result = await scrape_universal(req.url)
    return ScrapeResponse(result=result)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    # Always return JSON for server errors, but don't crash the process.
    return JSONResponse(
        status_code=500,
        content={"error": {"message": str(exc)}},
    )


