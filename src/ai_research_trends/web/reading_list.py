"""A reading list: papers a visitor keeps while browsing, and their CSV export.

The list is a plain ``{Work ID: paper}`` dictionary in the order papers were
saved. The dashboard keeps it in the browser session only; nothing is written to
disk or sent anywhere. A work is stored once, whichever source it came from.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from ai_research_trends.web.service import doi_url

ReadingList = dict[str, dict[str, Any]]
CSV_COLUMNS = ("title", "year", "link")
_WORK_ID = re.compile(r"(?:https?://(?:api\.)?openalex\.org/(?:works/)?)?([Ww][1-9][0-9]*)/?\Z")


def work_key(work_id: object) -> str:
    """``W123``, ``w123`` and ``https://openalex.org/W123`` are the same work."""
    match = _WORK_ID.fullmatch(work_id.strip()) if isinstance(work_id, str) else None
    if match is None:
        raise ValueError(f"Not an OpenAlex Work ID: {work_id!r}")
    return f"https://openalex.org/{match.group(1).upper()}"


def is_saved(papers: ReadingList, work_id: str) -> bool:
    return work_key(work_id) in papers


def save(papers: ReadingList, paper: dict[str, Any]) -> bool:
    """Add a paper; return ``False`` and change nothing when it is already there."""
    key = work_key(paper["work_id"])
    if key in papers:
        return False
    year = paper.get("publication_year")
    papers[key] = {"work_id": key, "title": paper.get("title") or "[Title unavailable]",
                   "publication_year": None if year is None else int(year), "doi": paper.get("doi"),
                   "work_type": paper.get("work_type")}
    return True


def remove(papers: ReadingList, work_id: str) -> bool:
    return papers.pop(work_key(work_id), None) is not None


def paper_link(paper: dict[str, Any]) -> str:
    """The DOI link when the work has a usable DOI, otherwise its OpenAlex page."""
    return doi_url(paper.get("doi")) or paper["work_id"]


def _cell(text: str) -> str:
    """Titles are external text: keep a spreadsheet from running one as a formula."""
    return f"'{text}" if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


def to_csv(papers: ReadingList) -> bytes:
    """``title,year,link`` in UTF-8 with a byte-order mark, so Excel shows accents correctly."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    for paper in papers.values():
        year = paper["publication_year"]
        writer.writerow([_cell(paper["title"]), "" if year is None else year, paper_link(paper)])
    return buffer.getvalue().encode("utf-8-sig")
