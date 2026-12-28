"""Detect empty feed stubs without fetching publisher URLs or guessing language."""

import re
import unicodedata

from fastapi import HTTPException

from .miniflux import Page

REASON = "no meaningful text to translate"


def meaningless(title, excerpt):
    def clean(value):
        return unicodedata.normalize("NFKC", value or "").strip()

    title = clean(title)
    body = clean(excerpt)
    # Keep short words, acronyms, model names and non-Latin headlines.
    stub = (
        title.casefold() in {"untitled", "no title", "(no title)"}
        or not any(ch.isalnum() for ch in title)
        or re.fullmatch(r"[0-9]{4,}[a-z]{5,}[0-9]{1,4}", title)
        or re.fullmatch(r"[a-f0-9]{32,64}", title)
    )
    return bool(stub) and (body == title or not any(ch.isalnum() for ch in body))


def skipped(item):
    return meaningless(item.title, item.excerpt)


def require_text(item):
    if skipped(item):
        raise HTTPException(422, REASON)


class FilteredPage(Page):
    omitted: int


def readable(page):
    kept = [item for item in page.items if not skipped(item)]
    if len(kept) == len(page.items):
        return page
    return FilteredPage(
        **page.model_dump(exclude={"items"}),
        items=kept,
        omitted=len(page.items) - len(kept),
    )
