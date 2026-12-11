"""Filtering, ordering and paging shared by both Paper Explorer sources.

The research sample and the synced works are different tables with different
topic rules, so each source builds its own topic filter:

- sample (``ResearchData.match_papers``): any of a work's topics may match;
- synced works (``web.service.match_synced``): only its primary topic matches.

Everything else is the same and lives here. ``matching_papers`` returns every
match in display order once; ``page_of`` cuts pages out of that result, so a
page view filters the table only once.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

# Work ID breaks ties, so an order never depends on how the table was stored.
SORTS = {"publication_date_desc": (["publication_date", "work_id"], [False, True]),
         "citations_desc": (["cited_by_count", "work_id"], [False, True])}
MAX_PAGE_SIZE = 100


def full_topic_id(topic_id: str) -> str:
    return topic_id if topic_id.startswith("https://openalex.org/") else f"https://openalex.org/{topic_id}"


def matching_papers(frame: pd.DataFrame, *, keyword: str | None = None, equal: dict[str, Any] | None = None,
                    sort: str = "publication_date_desc") -> pd.DataFrame:
    """Rows whose title contains ``keyword`` literally and whose ``equal`` columns match, in display order.

    An ``equal`` value of ``None`` or ``""`` means "no filter on this column".
    """
    if sort not in SORTS:
        raise ValueError("Unsupported sort")
    if keyword:
        frame = frame.loc[frame.title.fillna("").str.contains(keyword, case=False, regex=False)]
    for column, value in (equal or {}).items():
        if value is not None and value != "":
            frame = frame.loc[frame[column].eq(value)]
    columns, ascending = SORTS[sort]
    return frame.sort_values(columns, ascending=ascending, kind="stable")


def page_count(total: int, page_size: int = 20) -> int:
    return max(1, (total + page_size - 1) // page_size)


def page_of(matches: pd.DataFrame, *, scope: str, page: int = 1, page_size: int = 20) -> dict[str, Any]:
    """One page of ``matching_papers`` output, with missing values as ``None``."""
    if page < 1 or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise ValueError("Invalid pagination")
    rows = matches.iloc[(page - 1) * page_size:page * page_size]
    return {"scope": scope, "total": len(matches), "page": page, "page_size": page_size,
            "items": rows.astype(object).where(pd.notna(rows), None).to_dict("records")}
