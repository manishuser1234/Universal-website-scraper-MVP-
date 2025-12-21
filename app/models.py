from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


SectionType = Literal[
    "hero",
    "section",
    "nav",
    "footer",
    "list",
    "grid",
    "faq",
    "pricing",
    "unknown",
]


class ScrapeRequest(BaseModel):
    url: str = Field(..., description="http(s) URL to scrape")


class LinkItem(BaseModel):
    text: str
    href: str


class ImageItem(BaseModel):
    src: str
    alt: str


class SectionContent(BaseModel):
    headings: list[str]
    text: str
    links: list[LinkItem]
    images: list[ImageItem]
    lists: list[list[str]]
    tables: list[Any]


class Section(BaseModel):
    id: str
    type: SectionType
    label: str
    sourceUrl: str
    content: SectionContent
    rawHtml: str
    truncated: bool


class MetaInfo(BaseModel):
    title: str
    description: str
    language: str
    canonical: Optional[str] = None


class ErrorsItem(BaseModel):
    message: str
    phase: str


class Interactions(BaseModel):
    clicks: list[str]
    scrolls: int
    pages: list[str]


class ScrapeResult(BaseModel):
    url: str
    scrapedAt: str
    meta: MetaInfo
    sections: list[Section]
    interactions: Interactions
    errors: list[ErrorsItem]
    strategy: Literal["static", "js"] = "static"
    debug: dict[str, Any] = Field(default_factory=dict)


class ScrapeResponse(BaseModel):
    result: ScrapeResult


def iso_now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


