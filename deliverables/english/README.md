# English deliverables (HUST template)

The slides and the report in English, laid out like the HUST course template:
navy title bar, red rule and HUST logo on the slides; a title page with the BK
logo, an abstract, a table of contents, numbered chapters, references and
appendices in the report. They replaced the earlier Vietnamese report and
slides on 2026-12-19.

| File | What it is |
|---|---|
| [slides/AI_Research_Trends_Slides.pptx](slides/AI_Research_Trends_Slides.pptx), [.pdf](slides/AI_Research_Trends_Slides.pdf) | 28 slides |
| [report/main.tex](report/main.tex), [main.pdf](report/main.pdf) | The report in LaTeX (XeLaTeX) and the compiled PDF, 45 pages |
| [report/figures/](report/figures/) | Figures the report uses, copied from `reports/` by `build.py` |
| [template/](template/) | Slide backgrounds and the BK logo |
| [build.py](build.py) | Rebuilds the slides and copies the report figures |

The team (names, student IDs, class ID, group, instructor) appears on slide 1,
set by `MEMBERS` and the constants next to it in `build.py`, and on the title
page of `report/main.tex`. Change both together. Who took which role is on
the Task Allocation slide (`TASKS` in `build.py`) and in Appendix C of the
report; keep those two in step with `deliverables/PHAN_CONG_CONG_VIEC.docx`.

## Build

```bash
python deliverables/english/build.py           # slides (PPTX, PDF with LibreOffice) and report figures
python deliverables/english/build.py --latex   # also compiles report/main.tex (needs xelatex or tectonic)
```

On Overleaf, upload the `report/` folder, set *Menu → Compiler* to XeLaTeX and
compile. Locally, run `xelatex main.tex` twice inside `report/`, so the table of
contents and the references resolve.

The committed `main.pdf` was compiled with Tectonic 0.15 (a self-contained
XeTeX) on 2026-12-19; recompile it after editing `main.tex`.
