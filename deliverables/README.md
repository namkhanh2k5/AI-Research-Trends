# Deliverables

The final course submission. The report and the slides are in English, in the
HUST course template; [english/README.md](english/README.md) explains how they
are built and which placeholders to fill in before submitting.

| File | What it is |
|---|---|
| [english/report/main.pdf](english/report/main.pdf), [main.tex](english/report/main.tex) | The academic report (PDF, 38 pages, and its LaTeX source) |
| [english/slides/AI_Research_Trends_Slides.pptx](english/slides/AI_Research_Trends_Slides.pptx), [.pdf](english/slides/AI_Research_Trends_Slides.pdf) | Slide deck, 27 slides |
| [presentation/DEMO_SCRIPT.md](presentation/DEMO_SCRIPT.md) | Step-by-step script for the live app demo (in Vietnamese) |
| [presentation/figures/](presentation/figures/) | App screenshots used in the slides and the report, taken in Chrome on 2026-12-18 |
| [PHAN_CONG_CONG_VIEC.docx](PHAN_CONG_CONG_VIEC.docx), [.pdf](PHAN_CONG_CONG_VIEC.pdf) | How the work is split among the five team members (in Vietnamese) |

The report, the slides and the demo script follow one example: a thesis on
segmenting brain tumors in MRI scans, from reading about the topic to saving
three papers. The earlier Vietnamese report (Markdown, DOCX, PDF), its slide
deck and their generator `generate.py` were removed on 2026-12-19; they are in
the Git history (commit `77a82d4` and earlier).

Rebuild from the repository root:

```bash
python deliverables/english/build.py           # slides and the report figures
python deliverables/english/build.py --latex   # also compiles the report (needs xelatex or tectonic)
```
