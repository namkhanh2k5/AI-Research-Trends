"""A reading list: papers a visitor keeps while browsing, and their CSV export.

The list is a plain ``{Work ID: paper}`` dictionary in the order papers were
saved. A work is stored once, whichever source it came from. The dashboard keeps
it in one local JSON file, so it survives a reload, a second tab and a restart.
The app serves one person on their own machine (it listens on 127.0.0.1), so
there is one list per installation; nothing is sent anywhere.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from pathlib import Path
from typing import Any

from ai_research_trends.web.service import doi_url

ReadingList = dict[str, dict[str, Any]]
DEFAULT_PATH = Path(__file__).resolve().parents[3] / "data/application/reading_list.json"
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


def storage_path() -> Path:
    """``AI_TRENDS_READING_LIST`` when set (tests use a temporary file), else the Git-ignored default."""
    return Path(os.environ.get("AI_TRENDS_READING_LIST") or DEFAULT_PATH)


def load(path: Path) -> ReadingList:
    """The stored list; no file is an empty list.

    An entry without a valid Work ID is skipped. A file that is not valid JSON is
    moved aside to ``*.unreadable.json`` rather than overwritten by the next save.
    """
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        path.replace(path.with_name(f"{path.stem}.unreadable.json"))
        return {}
    papers: ReadingList = {}
    for paper in stored.get("papers", []) if isinstance(stored, dict) else []:
        try:
            save(papers, paper)
        except (KeyError, TypeError, ValueError):
            continue
    return papers


def store(path: Path, papers: ReadingList) -> None:
    """Write the whole list at once: a crash leaves the previous file, never half of one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial")
    partial.write_text(json.dumps({"schema_version": 1, "papers": list(papers.values())}, ensure_ascii=False,
                                  indent=1) + "\n", encoding="utf-8")
    os.replace(partial, path)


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
