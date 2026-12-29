"""Build the English deliverables in the HUST template; no OpenAlex calls.

Run from the repository root:

    python deliverables/english/build.py           # slides (PPTX, and PDF if LibreOffice is installed)
                                                   # and the figures the LaTeX report needs
    python deliverables/english/build.py --latex   # also compile report/main.tex (needs xelatex or tectonic)

The LaTeX report in ``report/`` is self-contained: upload the folder to
Overleaf and compile with XeLaTeX.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TEMPLATE = HERE / "template"
SLIDES = HERE / "slides/AI_Research_Trends_Slides.pptx"
REPORT = HERE / "report"

NAVY = RGBColor(0x00, 0x30, 0x66)
RED = RGBColor(0xC3, 0x1A, 0x31)
INK = RGBColor(0x17, 0x2F, 0x46)
TEAL = RGBColor(0x00, 0x72, 0x86)
MUTED = RGBColor(0x2D, 0x57, 0x85)
GREY = RGBColor(0x5A, 0x6B, 0x7B)
FILL = RGBColor(0xEE, 0xF2, 0xF7)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "Calibri"  # LibreOffice renders it with the metric-compatible Carlito

# Title slide; keep in step with the title page of report/main.tex.
INSTRUCTOR = "Assoc. Prof. Than Quang Khoat"
CLASS_ID = "171134"
GROUP = "16"
MEMBERS = [
    ("Trần Nam Khánh", "20235956"),
    ("Nguyễn Anh Tuấn", "20236009"),
    ("Cao Trường Xuân", "20236016"),
    ("Đỗ Hải Đăng", "20235905"),
    ("Trần Huy Hoàng", "20235939"),
]
# Task allocation slide: (index in MEMBERS, role, main work, report sections); keep in step with Appendix C of
# report/main.tex and with deliverables/PHAN_CONG_CONG_VIEC.docx (TV1 to TV5 in this order).
TASKS = [
    (4, "Data collection and sampling", "Population counts, stratified sample, collection checks, sync of new "
     "works, sample representativeness", "2.1, 3.1–3.3"),
    (3, "Preprocessing and search", "Eight Parquet tables, data quality, data dictionary, paper search and its "
     "evaluation, app shell, CI, live demo", "3.4–3.5, Ch. 8"),
    (0, "Statistical analysis (RQ1–RQ4)", "Trends, citations, OA regression (HC3, Benjamini–Hochberg), "
     "collaboration network, sensitivity by work type, "
     "Home and RQ1–RQ4 app pages", "2.2–2.4, 4.1–4.4, 6.6"),
    (2, "References and topic labels (RQ5–RQ6)", "Reference coverage test (NO-GO), label reliability and "
     "drift, the 14-topic catalog", "2.5, 4.5–4.6"),
    (1, "Classification model", "Training expansion, time split, model comparison, reject option, 2025 test, "
     "quarterly refresh", "2.6–2.8, 4.7, Ch. 5, 6.1–6.5, 6.7"),
]

# Short name used by the slides and the LaTeX report -> tracked source figure.
FIGURES = {
    "population_counts": "reports/figures/phase4/rq1_population_counts.png",
    "topic_trends": "reports/figures/phase4/rq1_native_topic_trends.png",
    "citation_distribution": "reports/figures/phase4/rq2_citation_distribution.png",
    "citation_age": "reports/figures/phase4/rq2_citation_age.png",
    "oa_coefficients": "reports/figures/phase4/rq3_adjusted_coefficients.png",
    "affiliation_coverage": "reports/figures/phase4/rq4_affiliation_coverage.png",
    "pool_saturation": "reports/figures/phase5/pool_saturation_2023.png",
    "abstract_missingness": "reports/research/4_rq6_topic_labels/label_audit/figures/rq6_abstract_missingness.png",
    "topic_cooccurrence": "reports/research/4_rq6_topic_labels/label_audit/figures/rq6_topic_cooccurrence.png",
    "model_comparison": "reports/figures/topic_model/model_comparison.png",
    "confusion": "reports/figures/topic_model/confusion.png",
    "per_class_f1": "reports/figures/topic_model/per_class_f1.png",
    "open_set_roc": "reports/figures/topic_model/open_set_roc.png",
    "sample_representativeness": "reports/research/1_data_collection/figures/sample_representativeness.png",
    "sensitivity": "reports/research/2_rq1-rq4_landscape/figures/sensitivity_rq2_rq3.png",
    "app_home": "deliverables/presentation/figures/home_chrome.png",
    "app_topic": "deliverables/presentation/figures/thesis_topic_home_chrome.png",
    "app_papers": "deliverables/presentation/figures/papers_mri_chrome.png",
    "app_reading_list": "deliverables/presentation/figures/reading_list_chrome.png",
    "app_classify": "deliverables/presentation/figures/classify_example_chrome.png",
}
SIDEBAR = 0.205  # share of an app screenshot taken by the sidebar, cropped away


# Redrawn here rather than copied: the Phase 4 original puts the country labels on top of the nodes, and the
# files of that run are fixed by its manifest. Same data and the same selection as the original.
COUNTRY_EDGES = ROOT / "data/analysis/phase4_stratified_20261019T155909Z_v3/country_collaboration_edges.csv"
COUNTRY_NAMES = {
    "AU": "Australia", "CA": "Canada", "CN": "China", "DE": "Germany", "FR": "France", "GB": "United Kingdom",
    "HK": "Hong Kong", "IN": "India", "IT": "Italy", "JP": "Japan", "KR": "South Korea", "SA": "Saudi Arabia",
    "SG": "Singapore", "US": "United States",
}


def draw_country_network(out: Path) -> None:
    """Top 14 countries by pair links and the 35 strongest pairs (at least 3 works) among them."""
    import math

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    edges = pd.read_csv(COUNTRY_EDGES, keep_default_na=False)  # keep_default_na: "NA" is Namibia
    degree: dict[str, int] = {}
    for a, b, weight in zip(edges.country_a, edges.country_b, edges.weight_works):
        degree[a] = degree.get(a, 0) + int(weight)
        degree[b] = degree.get(b, 0) + int(weight)
    nodes = sorted(degree, key=lambda node: (-degree[node], node))[:14]
    shown = edges.loc[edges.country_a.isin(nodes) & edges.country_b.isin(nodes) & (edges.weight_works >= 3)]
    shown = shown.sort_values("weight_works", ascending=False).head(35)
    order = nodes[0::2] + nodes[1::2]  # puts the largest countries far apart, so their links cross the middle
    angle = {node: math.pi / 2 - 2 * math.pi * i / len(order) for i, node in enumerate(order)}
    xy = {node: (math.cos(a), math.sin(a)) for node, a in angle.items()}
    low, high = int(shown.weight_works.min()), int(shown.weight_works.max())

    fig_, ax = plt.subplots(figsize=(6.4, 6.4))
    for a, b, weight in sorted(zip(shown.country_a, shown.country_b, shown.weight_works), key=lambda r: r[2]):
        (x1, y1), (x2, y2) = xy[a], xy[b]
        ax.plot([x1, x2], [y1, y2], color="#003066", linewidth=0.6 + 5 * weight / high,
                alpha=0.2 + 0.5 * weight / high, solid_capstyle="round", zorder=1)
    largest = degree[nodes[0]]
    for node in nodes:
        x, y = xy[node]
        size = 150 + 1100 * degree[node] / largest
        ax.scatter(x, y, s=size, color="#007286", edgecolors="white", linewidths=1.5, zorder=2)
        gap = math.sqrt(size) / 2 + 5  # points from the node centre to its label
        cos, sin = math.cos(angle[node]), math.sin(angle[node])
        ax.annotate(COUNTRY_NAMES.get(node, node), (x, y), xytext=(cos * gap, sin * gap), textcoords="offset points",
                    ha="left" if cos > 0.2 else "right" if cos < -0.2 else "center",
                    va="bottom" if sin > 0.2 else "top" if sin < -0.2 else "center", fontsize=11, color="#172F46")
    ax.set_xlim(-1.2, 1.2)
    ax.set_ylim(-1.2, 1.2)
    ax.set_aspect("equal")
    ax.axis("off")
    fig_.subplots_adjust(left=0.02, right=0.98, bottom=0.08, top=0.98)
    fig_.text(0.5, 0.035, f"Line width: works shared by the two countries ({low} to {high}). "
              "Circle size: all pair links of the country.", ha="center", fontsize=9, color="#5A6B7B")
    fig_.savefig(out, dpi=300, bbox_inches="tight", facecolor="white", metadata={"Software": None})
    plt.close(fig_)


DRAWN = {"country_network": draw_country_network}

# Phase 4 figures end with a small "Source: ..." line in internal terms; the report and the slides say where the
# data come from in their own words, so the copies drop it.
NO_FOOTER = {"population_counts", "topic_trends", "citation_distribution", "citation_age", "oa_coefficients",
             "affiliation_coverage"}


def without_footer(path: Path) -> Image.Image:
    """Cut the last line of text off the bottom of a figure, halfway through the white gap above it."""
    import numpy as np

    image = Image.open(path)
    rows = np.flatnonzero((np.asarray(image.convert("L")) < 200).any(axis=1))
    gap = np.flatnonzero(np.diff(rows) > 3)[-1]  # the gap between the x-axis label and the footer
    return image.crop((0, 0, image.width, int(rows[gap] + rows[gap + 1]) // 2))


def fig(name: str) -> Path:
    """Path of a figure; the slides use the report's copy where that copy was changed."""
    changed = name in DRAWN or name in NO_FOOTER
    path = REPORT / "figures" / f"{name}.png" if changed else ROOT / FIGURES[name]
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


# ---------------------------------------------------------------- drawing helpers

PREFIX = {  # line prefix -> (size, colour, bold, space before)
    "# ": (21, NAVY, True, 12),
    "! ": (40, NAVY, True, 8),
    "~ ": (16, GREY, False, 8),
    "> ": (19, MUTED, False, 0),
}


def text(slide, x, y, w, h, lines, *, size=20, color=INK, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, gap=4):
    """Paragraphs; ``**x**`` is bold teal, a ``# `` line a heading, ``! `` a big number, ``~ `` a note."""
    frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = Inches(0.04)
    frame.margin_top = frame.margin_bottom = Inches(0.02)
    frame.vertical_anchor = anchor
    for i, line in enumerate([lines] if isinstance(lines, str) else lines):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        paragraph.alignment = align
        p_size, p_color, p_bold, before = size, color, bold, 0
        if line[:2] in PREFIX:
            p_size, p_color, p_bold, before = PREFIX[line[:2]]
            line = line[2:]
        paragraph.space_before = Pt(before if i else 0)
        paragraph.space_after = Pt(gap)
        for j, part in enumerate(re.split(r"\*\*(.+?)\*\*", line)):
            if not part:
                continue
            run = paragraph.add_run()
            run.text = part
            font = run.font
            font.name = FONT
            font.size = Pt(p_size)
            font.bold = p_bold or j % 2 == 1
            font.color.rgb = TEAL if j % 2 == 1 else p_color
    return frame


def box(slide, x, y, w, h, fill=FILL, rounded=True):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                   Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded:
        shape.adjustments[0] = 0.08
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.fill.background()
    style = shape._element.find(qn("p:style"))  # the theme style adds a shadow in LibreOffice
    if style is not None:
        shape._element.remove(style)
    return shape


def rule(slide, x, y, w, weight):
    return box(slide, x, y, w, weight / 72, fill=INK, rounded=False)


def arrow(slide, x1, y1, x2, y2, color=NAVY):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    line.line.color.rgb = color
    line.line.width = Pt(2.25)
    tail = etree.SubElement(line.line._get_or_add_ln(), qn("a:tailEnd"))
    tail.set("type", "triangle")


def picture(slide, name, x, y, w, h, *, border=False):
    path = fig(name)
    crop = SIDEBAR if name.startswith("app_") else 0.0
    with Image.open(path) as image:
        ratio = image.width * (1 - crop) / image.height
    width = min(w, h * ratio)
    height = width / ratio
    shape = slide.shapes.add_picture(str(path), Inches(x + (w - width) / 2), Inches(y + (h - height) / 2),
                                     Inches(width), Inches(height))
    shape.crop_left = crop
    if border:
        shape.line.color.rgb = RGBColor(0xC8, 0xD0, 0xDA)
        shape.line.width = Pt(0.75)
    return x + (w - width) / 2, y + (h - height) / 2, width, height


def table(slide, x, y, widths, rows, *, size=18, row_h=0.44, aligns=None):
    """A booktabs-style table: first row is the header; returns the y below it."""
    total = sum(widths)
    aligns = aligns or "l" + "r" * (len(widths) - 1)
    rule(slide, x, y, total, 1.5)
    y += 0.05
    for r, row in enumerate(rows):
        left = x
        for c, cell in enumerate(row):
            align = {"l": PP_ALIGN.LEFT, "r": PP_ALIGN.RIGHT, "c": PP_ALIGN.CENTER}[aligns[c]]
            text(slide, left, y, widths[c], row_h, cell, size=size, bold=r == 0, align=align,
                 anchor=MSO_ANCHOR.MIDDLE, gap=0)
            left += widths[c]
        y += row_h
        if r == 0:
            rule(slide, x, y + 0.01, total, 0.8)
            y += 0.04
    rule(slide, x, y + 0.03, total, 1.5)
    return y + 0.12


class Deck:
    def __init__(self) -> None:
        self.prs = Presentation()
        self.prs.slide_width = Inches(13.333)
        self.prs.slide_height = Inches(7.5)

    def slide(self, title: str | None = None, kind: str = "content"):
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        background = {"title": "hust_title.png", "content": "hust_content.png", "end": "hust_end.png"}[kind]
        slide.shapes.add_picture(str(TEMPLATE / background), 0, 0, self.prs.slide_width, self.prs.slide_height)
        if kind == "content":
            text(slide, 0.22, 0.0, 12.8, 0.69, title, size=28, color=WHITE, bold=True, anchor=MSO_ANCHOR.MIDDLE)
            number = len(self.prs.slides)
            text(slide, 11.96, 7.03, 1.0, 0.4, str(number), size=16, color=NAVY, bold=True, align=PP_ALIGN.RIGHT)
        return slide


# ---------------------------------------------------------------- the deck

LEFT, WIDE = 0.55, 12.25  # body area of a content slide
COLS3 = [(0.55 + i * 4.15, 3.9) for i in range(3)]
COLS2 = [(0.55, 5.9), (6.85, 5.95)]


def build_slides() -> None:
    deck = Deck()

    s = deck.slide(kind="title")
    text(s, 0.68, 1.55, 6.6, 0.95, "AI Research Trends", size=46, color=NAVY, bold=True)
    text(s, 0.68, 2.45, 6.3, 1.3, "Mapping AI and computer-vision research with OpenAlex, "
         "and suggesting topics for new manuscripts", size=23, color=NAVY)
    text(s, 0.68, 3.85, 6.4, 0.75, [f"Instructor {INSTRUCTOR}", f"Class ID {CLASS_ID} - Group {GROUP}"],
         size=17, color=MUTED, gap=1)
    for i, (name, student_id) in enumerate(MEMBERS):
        col, row = divmod(i, 3)
        x = 0.68 + col * 3.3
        text(s, x, 4.65 + row * 0.36, 2.0, 0.36, name, size=15)
        text(s, x + 2.0, 4.65 + row * 0.36, 1.3, 0.36, student_id, size=15)

    s = deck.slide("Learning Problem")
    columns = [
        ["# T: Task", "Given the title and abstract of an AI or computer-vision paper, suggest which of "
         "14 OpenAlex research topics it belongs to, or say that none fits.",
         "The app shows the top three topics; the user confirms one."],
        ["# P: Performance", "**Macro-F1** over the 14 topics: every topic counts the same, however rare.",
         "**False acceptance**: the share of papers outside the 14 topics that still get a topic. "
         "Target: at most 20%."],
        ["# E: Experience", "Titles and abstracts of 3,355 OpenAlex works from 2020–2023, each labeled with "
         "the topic OpenAlex assigned.",
         "Checked on 2024 (development) and on 2025 (test, run once)."],
    ]
    for (x, w), lines in zip(COLS3, columns):
        text(s, x, 1.15, w, 5.3, lines, gap=10)

    s = deck.slide("Introduction and Research Questions")
    rqs = [
        ("Growth (RQ1)", "How did the number of AI/CV works and their topics change from 2020 to 2025?"),
        ("Citations (RQ2)", "How do citations differ by year, work type and topic?"),
        ("Open access (RQ3)", "How is open access associated with citations once year, type and subfield are fixed?"),
        ("Collaboration (RQ4)", "What do institution and country affiliations show about international work?"),
        ("Reading list (RQ5)", "Are the sample's reference lists rich enough to recommend papers?"),
        ("Topic labels (RQ6)", "Can OpenAlex topic labels be the targets of a bounded text classifier?"),
    ]
    for i, (head, question) in enumerate(rqs):
        row, col = divmod(i, 3)
        x, w = COLS3[col]
        text(s, x, 1.05 + row * 2.05, w, 2.0, [f"# {head}", question], size=19)
    text(s, LEFT, 5.35, WIDE, 1.2,
         "> Scope: OpenAlex articles, reviews and preprints from 2020–2025 whose primary subfield is "
         "Artificial Intelligence (1702) or Computer Vision and Pattern Recognition (1707); retracted works excluded.",
         size=18)

    s = deck.slide("Data Collection")
    sources = [
        ("Population counts", "Group-by queries over the whole frame: works per year and per topic"),
        ("Stratified sample", "12,000 works, allocated to years in proportion to the population"),
        ("ML expansion", "2,515 extra works from 2020–2023, used only to train the model"),
    ]
    for i, (head, body) in enumerate(sources):
        y = 1.1 + i * 1.5
        box(s, 0.55, y, 4.2, 1.32)
        text(s, 0.7, y + 0.08, 3.95, 1.2, [f"# {head}", body], size=16, gap=1)
        arrow(s, 4.8, y + 0.66, 5.45, 3.21)
    box(s, 5.5, 2.4, 2.45, 1.62, fill=NAVY)
    text(s, 5.55, 2.5, 2.35, 0.6, "Collector", size=28, color=WHITE, bold=True, align=PP_ALIGN.CENTER)
    text(s, 5.6, 3.1, 2.25, 0.85, "API key · rate limit · paged requests · retries", size=15, color=WHITE,
         align=PP_ALIGN.CENTER)
    arrow(s, 7.98, 3.21, 8.55, 3.21)
    box(s, 8.6, 2.0, 4.2, 2.42)
    text(s, 8.75, 2.1, 3.95, 2.3, ["# Verified raw store", "123 response pages saved verbatim",
                                    "Manifest: filters, seed, time, pages",
                                    "SHA-256 for every file; finished runs are never overwritten"], size=16, gap=3)
    text(s, LEFT, 5.7, WIDE, 0.9,
         "~ A separate store syncs works published from 2026 every 14 days for the app's paper search "
         "(315,731 works on 18 Dec 2026). It is not a statistical sample and is not used in RQ1–RQ6.")

    s = deck.slide("Data Overview")
    text(s, LEFT, 1.0, 7.0, 0.45, "> Works per year: whole population and stratified sample")
    years = [("2020", "125,506", "1,607", "78.100"), ("2021", "128,893", "1,650", "78.117"),
             ("2022", "126,189", "1,615", "78.136"), ("2023", "145,735", "1,865", "78.142"),
             ("2024", "178,694", "2,287", "78.135"), ("2025", "232,476", "2,976", "78.117")]
    bottom = table(s, LEFT, 1.55, [1.2, 2.0, 1.7, 1.8], [("Year", "Population", "Sample", "Weight")] + years)
    text(s, LEFT, bottom + 0.05, 6.8, 1.2,
         "~ Weight = population ÷ sample. It is nominal: the API does not promise a random draw, "
         "so trend charts use the population counts.")
    text(s, 7.95, 1.05, 4.85, 5.5, ["! 937,493", "eligible works in the population",
                                    "! 12,000", "works in the stratified sample",
                                    "# Sample composition", "Articles 9,265 · preprints 2,678 · reviews 57",
                                    "OA: green 3,559 · closed 3,268 · gold 1,890 · diamond 1,841 · "
                                    "hybrid 954 · bronze 488"], size=18, gap=2)

    s = deck.slide("Data Preparation")
    text(s, *COLS2[0][:1], 1.05, COLS2[0][1], 5.5, [
        "# Flatten the JSON", "Each response becomes eight Parquet tables keyed by Work ID. "
        "Composite keys stop joins from counting a work twice.",
        "# Rebuild abstracts", "OpenAlex stores an abstract as word → positions. We rebuild the text only "
        "when that index is valid; otherwise it stays null.",
        "# Derive variables", "log(1 + citations), a zero-citation flag, a has-FWCI flag, and international "
        "collaboration only when a country is known."], size=19)
    x, w = COLS2[1]
    text(s, x, 1.05, w, 0.45, "# Keep missing values missing")
    bottom = table(s, x, 1.55, [2.9, 3.0], [("Field", "Missing of 12,000"), ("Abstract", "2,558"),
                                           ("FWCI", "2,678 (all preprints)"), ("Institution", "2,902"),
                                           ("Country", "2,949")], size=17, row_h=0.4)
    text(s, x, bottom, w, 0.4, "~ Zero citations are real values, not missing ones.")
    text(s, x, bottom + 0.45, w, 2.2, ["# Prevent leakage", "Train on 2020–2023, develop on 2024, test on 2025. "
                                       "Versions of one paper stay on one side. TF-IDF learns its vocabulary "
                                       "on training folds only."], size=19)

    s = deck.slide("Is the Sample Representative?")
    picture(s, "sample_representativeness", 0.45, 0.92, 6.1, 5.68)
    text(s, 6.85, 1.05, 5.95, 5.5, [
        "# 18 of 19 inside the interval", "For 18 of 19 topics and topic groups, the population share lies "
        "inside the 95% confidence interval of the sample estimate.",
        "# Every gap under 0.5 points", "The largest is Advanced Neural Network Applications, **+0.41** points.",
        "# One miss, as chance predicts", "Generative Adversarial Networks lies outside (+0.31 points). "
        "With 19 comparisons, about one miss is expected.",
        "# Year by year: 111 of 114", "The same check inside each year: 19/19 in 2020, 2022, 2023 and 2024, "
        "17/19 in 2021, 18/19 in 2025. About six misses are expected; we found three.",
        "~ Checks the topic mix only. Type, subfield and OA were not counted for the population."], size=17)

    s = deck.slide("EDA: Growth of the Field (RQ1)")
    picture(s, "population_counts", 0.35, 1.0, 7.5, 5.55)
    text(s, 8.1, 1.0, 4.7, 1.3, ["! +30.1%", "more works in 2025 than in 2024"], size=19, gap=0)
    growth = [("2020", "125,506", "—"), ("2021", "128,893", "+2.70%"), ("2022", "126,189", "−2.10%"),
              ("2023", "145,735", "+15.49%"), ("2024", "178,694", "+22.62%"), ("2025", "232,476", "+30.10%")]
    bottom = table(s, 8.15, 2.4, [1.15, 1.85, 1.65], [("Year", "Works", "Change")] + growth, size=17, row_h=0.38)
    text(s, 8.1, bottom, 4.75, 1.4, "~ OpenAlex records on 19 Oct 2026, not all AI research. Recounted on "
         "21 Dec: every year is lower (2025: 199,565), but 2025 is still +30.7%.", size=15)

    s = deck.slide("EDA: Citations (RQ2)")
    picture(s, "citation_distribution", 0.35, 1.0, 7.5, 5.55)
    text(s, 8.1, 1.0, 4.75, 5.55, ["! 2", "median citations per work (mean 11.24)",
                                   "! 37.75%", "of works have no citations yet",
                                   "# Age drives the counts", "Spearman ρ = 0.297 between age and citations: "
                                   "a 2025 paper is about a year old, a 2020 paper about six.",
                                   "~ 12,000-work sample; 90th percentile 23, maximum 4,199."], size=19, gap=2)

    s = deck.slide("EDA: Open Access and Citations (RQ3)")
    picture(s, "oa_coefficients", 0.35, 1.0, 6.9, 5.55)
    x = 7.5
    text(s, x, 1.0, 5.3, 0.45, "> Adjusted model, each status vs closed")
    oa = [("Gold", "+0.463", "[0.396, 0.531]"), ("Green", "+0.178", "[0.087, 0.269]"),
          ("Hybrid", "+0.113", "[0.018, 0.208]"), ("Bronze", "−0.423", "[−0.539, −0.306]"),
          ("Diamond", "−0.672", "[−0.735, −0.609]")]
    bottom = table(s, x, 1.5, [1.35, 1.25, 2.7], [("Status", "β", "95% CI")] + oa, size=17, row_h=0.38)
    text(s, x, bottom - 0.1, 5.3, 3.2, [
        "# Why the raw gap is negative", "Unadjusted, open vs closed gives β = −0.330: 2,506 of the 3,559 green "
        "works are preprints, which are cited less.",
        "~ Outcome ln(1 + citations). 14 parameters: intercept, 5 OA, 5 years, 2 types, 1 subfield, each against "
        "closed, 2020, article or AI. HC3 errors; R² = 0.223. An association, not a cause."],
        size=18)

    s = deck.slide("Robustness: Articles and Preprints Separately")
    picture(s, "sensitivity", LEFT, 0.92, WIDE, 3.75)
    text(s, *COLS2[0][:1], 4.72, COLS2[0][1], 1.9, ["# 16 of 23 estimates keep their direction",
                                                    "Gold and green stay above closed among articles "
                                                    "(+0.473, +0.116); green stays above closed among "
                                                    "preprints (+0.417)."], size=18)
    text(s, *COLS2[1][:1], 4.72, COLS2[1][1], 1.9, ["# One reversal",
                                                    "Unadjusted open vs closed: −0.330 pooled, −0.123 among "
                                                    "articles, **+0.366** among preprints. The mix of work types "
                                                    "drives part of the pooled sign."], size=18)

    s = deck.slide("EDA: Collaboration (RQ4)")
    picture(s, "country_network", 0.35, 1.0, 7.0, 5.55)
    text(s, 7.6, 1.0, 5.2, 5.55, ["! 24.83%", "of the 7,970 works whose country status is known list more than "
                                  "one country",
                                  "# Unknown is not “none”", "4,030 works have no country (2,949) or some authors "
                                  "without one (1,081). They leave the denominator instead of counting as domestic.",
                                  "# Full counting", "Each country on a work counts once. Country means where the "
                                  "institution is, not nationality."], size=19, gap=2)

    s = deck.slide("Reading Suggestions: a NO-GO (RQ5)")
    picture(s, "pool_saturation", 0.35, 1.0, 7.2, 5.55)
    text(s, 7.8, 1.0, 5.0, 5.55, ["! 12.1%", "median share of a 2023 paper's references found among works "
                                  "cited before 2023 (909 papers)",
                                  "! 2.53%", "Recall@20 of a metadata retriever",
                                  "# Decision: NO-GO", "Reference lists are too sparse to recommend reading, so "
                                  "this is not the main ML task."], size=19, gap=2)

    s = deck.slide("Topic Labels (RQ6)")
    picture(s, "abstract_missingness", 0.35, 1.0, 7.3, 4.6)
    text(s, 0.45, 5.4, 7.2, 1.1, "~ Share of works without an abstract, by topic, original sample 2020–2024.")
    text(s, 7.9, 1.0, 4.9, 5.55, ["# 14 topics fixed in advance", "3,355 training and 681 development examples.",
                                  "# Abstracts go missing unevenly", "Over 30% in two topics, so class sizes "
                                  "after filtering differ from the population.",
                                  "# Topics overlap", "Topic Modeling and NLP Techniques share many works.",
                                  "# One primary topic per work", "Papers between topics are forced into one "
                                  "class; only expert raters could settle disagreements."], size=18)

    s = deck.slide("From EDA to Modeling")
    decisions = [
        ("EDA finding", "Decision to test"),
        ("Topics overlap; one primary topic per work", "Show the top three topics; the user confirms one"),
        ("About 63% of eligible works fall outside the 14 topics", "Add a margin threshold that can refuse"),
        ("Output grows each year and topics drift", "Split by year: train 2020–23, develop 2024, test 2025"),
        ("Preprint and journal versions of one paper", "Keep version groups on one side of every split"),
        ("Some topics have few training examples", "Collect 2,515 extra works from 2020–2023"),
        ("Abstracts missing for 21% of works", "Require title and abstract; test each input alone"),
    ]
    table(s, LEFT, 1.2, [6.1, 6.15], decisions, size=19, row_h=0.64, aligns="ll")

    s = deck.slide("Modeling: Inputs and Preprocessing")
    text(s, *COLS2[0][:1], 1.05, COLS2[0][1], 5.5, [
        "# Input", "Title and abstract, cleaned. Nothing else: no year, citations, OA status, venue, "
        "Work ID or OpenAlex topic scores.",
        "# Target", "The work's OpenAlex primary topic, one of 14: silver labels from OpenAlex's own "
        "classifier, not expert judgments.",
        "# Training data", "1,717 sample works + 1,638 expansion works = 3,355 works from 2020–2023."], size=19)
    x, w = COLS2[1]
    text(s, x, 1.05, w, 0.45, "# TF-IDF features")
    bottom = table(s, x, 1.55, [3.0, 2.9], [("Setting", "Value"), ("Word n-grams", "1–2"), ("min_df", "2"),
                                           ("Max features", "50,000"), ("Term frequency", "sublinear"),
                                           ("Fitted on", "training folds")], size=17, row_h=0.36)
    text(s, x, bottom, w, 0.45, "# Which inputs help?")
    table(s, x, bottom + 0.5, [3.0, 2.9], [("Linear SVM input", "Macro-F1, 2024"), ("Title only", "0.7331"),
                                          ("Abstract only", "0.8769"), ("Title + abstract", "**0.8808**")],
          size=17, row_h=0.36)

    s = deck.slide("Modeling: Baselines and Algorithms")
    groups = [
        ["# Baselines", "**Majority class**", "Always predicts the most common topic.",
         "**Description match**", "TF-IDF similarity between the paper and each topic's description; no training."],
        ["# Probabilistic", "**Complement Naive Bayes**", "Word statistics estimated from the other classes, "
         "which suits unequal class sizes.", "alpha ∈ {0.5, 1, 2}"],
        ["# Linear", "**Logistic Regression**", "A linear boundary fitted with log loss. C ∈ {0.3, 1, 3}",
         "**Linear SVM**", "The linear boundary with the largest margin; the margin also drives the refusal rule. "
         "C ∈ {0.3, 1, 3}"],
    ]
    for (x, w), lines in zip(COLS3, groups):
        text(s, x, 1.05, w, 4.7, lines, size=19, gap=3)
    text(s, LEFT, 5.75, WIDE, 0.85, "~ Each learner was trained on the original sample and on the expanded data. "
         "Hyperparameters were chosen by 3-fold StratifiedGroupKFold on 2020–2023.")

    s = deck.slide("Evaluation: How the Model Is Selected")
    text(s, LEFT, 1.05, 6.4, 5.5, [
        "1. **Tune.** 3-fold grouped cross-validation on 2020–2023 picks alpha or C.",
        "2. **Select.** The highest macro-F1 on 681 development works from 2024 wins; the rule was fixed in advance.",
        "3. **Set the refusal threshold** on 738 of the 1,843 eligible 2024 works, aiming at no more than 20% "
        "false acceptance; check it on the other 1,105.",
        "4. **Freeze, then test once** on 2025: 831 in-catalog works, 2,318 in all."], size=19, gap=12)
    blocks = [("2020", NAVY), ("2021", NAVY), ("2022", NAVY), ("2023", NAVY), ("2024", TEAL), ("2025", RED)]
    for i, (year, colour) in enumerate(blocks):
        x = 7.25 + i * 0.92
        box(s, x, 1.35, 0.84, 0.8, fill=colour, rounded=False)
        text(s, x, 1.35, 0.84, 0.8, year, size=17, color=WHITE, bold=True, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
    for x, w, label in ((7.25, 3.6, "Train + tune"), (10.93, 0.84, "Develop"), (11.85, 0.84, "Test")):
        rule(s, x, 2.3, w, 1.5)
        text(s, x - 0.25, 2.38, w + 0.5, 0.45, label, size=17, bold=True, align=PP_ALIGN.CENTER)
    text(s, 7.25, 3.0, 5.55, 3.5, ["# Silver labels throughout", "Every score measures agreement with "
                                   "OpenAlex's primary topic.",
                                   "# Uncertainty", "95% intervals come from bootstrap resampling of works, "
                                   "paired when two models are compared."], size=19)

    s = deck.slide("Results: Comparing Algorithms")
    text(s, LEFT, 1.0, 8.0, 0.45, "> Macro-F1 and accuracy on 681 in-catalog works from 2024")
    results = [("Method", "Data", "Macro-F1", "Accuracy"),
               ("Majority class", "—", "0.0248", "0.2100"), ("Description match", "—", "0.5522", "0.5742"),
               ("Complement NB", "expanded", "0.8580", "0.8532"), ("Logistic Regression", "expanded", "0.8580", "0.8649"),
               ("Linear SVM", "original", "0.8506", "0.8546"), ("Linear SVM", "expanded", "**0.8808**", "**0.8796**")]
    bottom = table(s, LEFT, 1.55, [3.0, 1.75, 1.6, 1.65], results, row_h=0.46)
    text(s, LEFT, bottom, 8.0, 1.5, ["**Linear SVM** on the expanded data led on both measures.",
                                     "~ Its top-3 accuracy is 98.7%: the OpenAlex topic is nearly always among the "
                                     "three topics the app shows."], size=19)
    text(s, 9.0, 1.0, 3.8, 1.5, ["# Is the lead real?", "Paired bootstrap 95% intervals for the macro-F1 gap; "
                                 "none contains 0."], size=17)
    table(s, 9.05, 2.75, [2.0, 1.75], [("Gap", "95% CI"), ("SVM − LR", "[0.004, 0.042]"),
                                       ("SVM − NB", "[0.005, 0.041]"), ("Expanded − original", "[0.008, 0.053]")],
          size=16, row_h=0.44)

    s = deck.slide("Results: Errors by Topic")
    picture(s, "per_class_f1", LEFT, 0.9, WIDE, 3.65)
    notes = [["# Weakest topics", "NLP Techniques 0.704 (36 works), Topic Modeling 0.800 (84), "
              "Video Surveillance 0.818 (22)."],
             ["# A confused pair", "NLP Techniques and Topic Modeling: 7 errors in each direction."],
             ["# Near misses", "In 48 of 82 disagreements, the predicted topic is one of the work's secondary "
              "OpenAlex topics."]]
    for (x, w), lines in zip(COLS3, notes):
        text(s, x, 4.6, w, 2.0, lines, size=17)

    s = deck.slide("Can the Model Refuse Papers Outside the 14 Topics?")
    bar_w, bar_h = 9.0, 0.95  # one bar per group, both 100% long; segment lengths follow the shares
    for y, label, accepted, colour in [(1.0, "Inside the 14 topics (408 papers)", 339 / 408, TEAL),
                                       (2.7, "Outside the 14 topics (697 papers)", 151 / 697, RED)]:
        text(s, LEFT, y, bar_w, 0.45, label, size=20, bold=True)
        top, split = y + 0.5, bar_w * accepted
        for x, w, fill, ink, share, word in [
                (LEFT, split - 0.015, colour, WHITE, accepted, "accepted"),
                (LEFT + split + 0.015, bar_w - split - 0.015, RGBColor(0xD9, 0xDF, 0xE6), INK, 1 - accepted,
                 "not accepted")]:
            box(s, x, top, w, bar_h, fill=fill, rounded=False)
            frame = text(s, x, top, w, bar_h, [f"{share:.0%}", word], size=16, color=ink, align=PP_ALIGN.CENTER,
                         anchor=MSO_ANCHOR.MIDDLE, gap=0)
            frame.paragraphs[0].runs[0].font.size = Pt(30)
            frame.paragraphs[0].runs[0].font.bold = True
    text(s, LEFT + bar_w + 0.3, 2.9, WIDE - bar_w - 0.3, 1.55,
         ["# Target: at most 20% accepted", "22% is slightly above it."], size=18, anchor=MSO_ANCHOR.MIDDLE)
    text(s, LEFT, 4.5, WIDE, 1.3,
         ["Rule: accept if the highest of the 14 SVM scores is at least **−0.222**. Otherwise the suggestions "
          "are shown as uncertain.",
          "About 1 in 5 outside papers still gets through, so the user confirms every topic."], size=20, gap=8)
    text(s, LEFT, 5.8, WIDE, 0.75,
         "~ 1,105 evaluation works from 2024; the threshold was set on the other 738. An explicit OTHER class let "
         "through 17.5% of outside papers, but it was tried after the rule was frozen: future work.", gap=0)

    s = deck.slide("Temporal Test on 2025, Run Once")
    text(s, LEFT, 1.0, 8.2, 0.45, "> The frozen model on 2025; brackets: bootstrap 95% intervals")
    test = [("Measure", "2024 dev", "2025 test"), ("In-catalog works", "681", "831"),
            ("Macro-F1", "0.8808", "**0.8698** [0.844, 0.893]"), ("Accuracy", "0.8796", "0.8736"),
            ("Inside works accepted", "83.09%", "79.54%"),
            ("Outside works accepted", "21.66%", "20.98% [19.3, 22.9]"),
            ("Accepted suggestions that are correct", "63.88%", "64.44%")]
    table(s, LEFT, 1.55, [4.4, 1.3, 2.6], test, size=20, row_h=0.62)
    text(s, 9.1, 1.0, 3.7, 5.55, ["# No clear sign of decay", "The 2024 macro-F1 lies inside the 2025 interval.",
                                  "# Not safe to automate", "One in five papers outside the catalog still gets "
                                  "a topic, so the user confirms every suggestion.",
                                  "# Largest changes", "Domain Adaptation 0.841 → 0.716; Speech 0.870 → 0.939; "
                                  "classes under 40 works are noisy."], size=18)

    s = deck.slide("Search Quality and Model Updates")
    text(s, LEFT, 1.0, 6.7, 0.45, "> 500 random works; no human relevance labels")
    search = [("Measure", "Result"), ("Exact title: hit first (Hit@1)", "96.0%"),
              ("Exact title: in top 10 (Hit@10)", "99.6%"), ("Mean reciprocal rank, top 20", "0.974"),
              ("Title + abstract: same topic in top 10", "62.5%"), ("Same measure, random works", "1.8%"),
              ("Median search time", "156 ms")]
    table(s, LEFT, 1.55, [5.1, 1.5], search, row_h=0.5)
    text(s, 7.6, 1.0, 5.2, 5.55, ["# Refresh every quarter", "On 15 Jan, Apr, Jul and Oct the model is "
                                  "retrained and scored on the latest quarter it has not seen.",
                                  "# Four gates before release", "On a held-out half of the quarter: macro-F1 at "
                                  "most 0.02 below the current model; false acceptance ≤ 25% and ≤ 5 points above "
                                  "it; at least half of catalog works accepted; correct and accepted at most 0.02 "
                                  "below. Otherwise the current model stays.",
                                  "# New papers", "Works from 2026 sync every 14 days."], size=18)

    s = deck.slide("User Interface")
    shots = [("app_topic", "Topic Explorer", "A thesis on brain-tumor MRI segmentation opens its topic"),
             ("app_papers", "Paper Explorer", "Topic filter + keyword MRI: 29 works, three saved"),
             ("app_classify", "Classify My Research", "Three suggestions for a draft; the user confirms one")]
    for (x, w), (name, head, body) in zip(COLS3, shots):
        _, y, _, h = picture(s, name, x, 0.98, w, 3.2, border=True)
        text(s, x, y + h + 0.08, w, 1.4, [f"# {head}", body], size=17, gap=1)
    text(s, LEFT, 5.95, WIDE, 0.6, "~ Seven Streamlit pages run locally: Home, Research Landscape, Topic Explorer, "
         "Paper Explorer, Classify My Research, Reading List, Methodology.", size=15)

    s = deck.slide("Conclusion")
    text(s, *COLS2[0][:1], 1.05, COLS2[0][1], 5.5, [
        "# The field", "In our October 2026 snapshot, AI/CV output was flat in 2020–2022, then grew; 2025 is 30.1% above 2024.",
        "# Citations and open access", "Citations are skewed (median 2) and grow with age. After controls, gold "
        "and green OA works are cited more than closed ones, also among articles alone.",
        "# The model", "Linear SVM on TF-IDF: macro-F1 **0.8808** on 2024 and **0.8698** on 2025, run once."],
        size=19)
    text(s, *COLS2[1][:1], 1.05, COLS2[1][1], 5.5, [
        "# Limits", "Labels are OpenAlex's, not experts'. About 21% of papers outside the catalog are still "
        "accepted. Reference lists are too sparse for reading suggestions. No study with real users yet.",
        "# Next steps", "Test an explicit OTHER class on a new year; check what topic-taxonomy changes do; "
        "run a study with independent raters."], size=19)

    s = deck.slide("Task Allocation")
    rows = [("Member", "Role", "Main work", "Report")]
    for index, role, work, sections in TASKS:
        name, student_id = MEMBERS[index]
        rows.append(([name, student_id], role, work, sections))
    bottom = table(s, LEFT, 1.0, [2.45, 2.75, 5.15, 1.9], rows, size=15, row_h=0.74, aligns="llll")
    text(s, LEFT, bottom + 0.02, WIDE, 0.4, "~ Shared by all: chapters 1 and 7, editing and reviewing the report and "
         "slides. Each role is about 20% of the work.", size=15)

    deck.slide(kind="end")

    s = deck.slide("Appendix: Settings and Implementation")
    appendix = [["# Model", "TF-IDF: 1–2 grams, min_df 2, 50,000 features, sublinear tf", "LinearSVC, C = 1",
                 "Refusal: margin threshold set on 738 works from 2024"],
                ["# Statistics", "OLS on log(1 + citations) with HC3 standard errors",
                 "Benjamini–Hochberg q-values within each family", "Bootstrap intervals over works"],
                ["# Software", "Python 3.11 and 3.12; pandas, PyArrow, NumPy, SciPy", "scikit-learn; matplotlib, "
                 "seaborn", "Streamlit, Plotly", "pytest, Playwright; GitHub Actions; Git LFS"]]
    for (x, w), lines in zip(COLS3, appendix):
        text(s, x, 1.05, w, 4.5, lines, size=17, gap=5)
    text(s, LEFT, 4.3, WIDE, 0.9, ["# Code and data", "github.com/namkhanh2k5/AI-Research-Trends"], size=17)

    SLIDES.parent.mkdir(parents=True, exist_ok=True)
    deck.prs.save(SLIDES)


# ---------------------------------------------------------------- report figures and PDFs

def copy_report_figures() -> None:
    """The LaTeX folder must stand alone (e.g. on Overleaf), so it gets its own copies."""
    target = REPORT / "figures"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TEMPLATE / "bk_logo.png", target / "bk_logo.png")
    for name, source in FIGURES.items():
        path = ROOT / source
        if name.startswith("app_"):
            with Image.open(path) as image:
                image.crop((round(image.width * SIDEBAR), 0, image.width, image.height)).save(target / f"{name}.png")
        elif name in NO_FOOTER:
            without_footer(path).save(target / f"{name}.png")
        else:
            shutil.copyfile(path, target / f"{name}.png")
    for name, draw in DRAWN.items():
        draw(target / f"{name}.png")


def pdf(path: Path) -> None:
    office = shutil.which("libreoffice") or shutil.which("soffice")
    if not office:
        print("LibreOffice not found; skipped", path.with_suffix(".pdf"))
        return
    with tempfile.TemporaryDirectory(prefix="lo_en_") as profile:
        subprocess.run([office, f"-env:UserInstallation=file://{profile}", "--headless", "--convert-to", "pdf",
                        "--outdir", str(path.parent), str(path)], check=True, capture_output=True)
    print(path.with_suffix(".pdf"))


def latex() -> None:
    main = REPORT / "main.tex"
    if shutil.which("xelatex"):
        for _ in range(2):  # the second run fills in the table of contents and references
            subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", main.name], cwd=REPORT, check=True)
    elif shutil.which("tectonic"):
        subprocess.run(["tectonic", main.name], cwd=REPORT, check=True)
    else:
        raise SystemExit("Neither xelatex nor tectonic is installed; compile report/main.tex on Overleaf (XeLaTeX).")
    print(main.with_suffix(".pdf"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--latex", action="store_true", help="also compile the LaTeX report")
    args = parser.parse_args()
    copy_report_figures()  # first: the slides use the figures drawn here
    build_slides()
    print(SLIDES)
    pdf(SLIDES)
    if args.latex:
        latex()
