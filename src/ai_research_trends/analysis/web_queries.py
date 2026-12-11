"""Read-only local query interface; never confuses sample and population scopes."""

from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path

import pandas as pd

from ai_research_trends.analysis.paper_query import full_topic_id, matching_papers, page_of

SAMPLE_SCOPE = "original_12000_detailed_sample_not_population"


class ResearchData:
    def __init__(self, run_dir: Path):
        from ai_research_trends.analysis.web_data import verify
        verify(run_dir)
        self.run_dir=run_dir

    def get_research_overview(self) -> dict:
        return json.loads((self.run_dir/"overview.json").read_text())

    def get_publication_trends(self, series: str="study_population_primary_non_retracted") -> list[dict]:
        frame=pd.read_csv(self.run_dir/"publication_trends.csv")
        if series not in set(frame.series): raise ValueError("Unknown population series")
        return frame.loc[frame.series.eq(series)].to_dict("records")

    def get_topics(self) -> list[dict]:
        return [{"topic_id":p.stem,"official_name":json.loads(p.read_text())["official_name"]}
                for p in sorted((self.run_dir/"topic_briefs").glob("*.json"))]

    def get_topic_brief(self, topic_id: str) -> dict:
        if not topic_id.startswith("T") or not topic_id[1:].isdigit(): raise ValueError("Invalid topic ID")
        path=self.run_dir/"topic_briefs"/f"{topic_id}.json"
        if not path.is_file(): raise KeyError(topic_id)
        return json.loads(path.read_text())

    @cached_property
    def _papers(self) -> pd.DataFrame:
        """The sample's display table; the package is immutable, so one read is enough."""
        return pd.read_parquet(self.run_dir/"paper_index.parquet")

    def match_papers(self, *, keyword: str|None=None, topic_id: str|None=None,
                     year: int|None=None, work_type: str|None=None, oa_status: str|None=None,
                     sort: str="publication_date_desc") -> pd.DataFrame:
        """Every matching sample work in display order; a topic matches any of a work's topics."""
        frame=self._papers
        if topic_id:
            full=full_topic_id(topic_id)
            frame=frame.loc[frame.topic_ids.fillna("").str.split("|").map(lambda ids:full in ids)]
        return matching_papers(frame,keyword=keyword,sort=sort,equal={
            "publication_year":year,"work_type":work_type,"oa_status":oa_status})

    def search_papers(self, *, page: int=1, page_size: int=20, **filters) -> dict:
        """One page of ``match_papers``, which documents the filters."""
        return page_of(self.match_papers(**filters),scope=SAMPLE_SCOPE,page=page,page_size=page_size)

    def get_citation_summary(self) -> list[dict]:
        return pd.read_csv(self.run_dir/"citation_descriptives.csv").to_dict("records")

    def get_oa_summary(self) -> list[dict]:
        return pd.read_csv(self.run_dir/"oa_descriptives.csv").to_dict("records")

    def get_collaboration_summary(self) -> dict:
        return {name:pd.read_csv(self.run_dir/f"{name}.csv").to_dict("records") for name in
                ("collaboration_descriptives","country_collaboration_edges","institution_collaboration_edges")}
