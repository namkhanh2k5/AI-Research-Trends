# English deliverables (HUST template)

The slides and the report in English, laid out like the HUST course template:
navy title bar, red rule and HUST logo on the slides; a title page with the BK
logo, an abstract, a table of contents, numbered chapters, references and
appendices in the report. The content matches the Vietnamese report in
[../report/](../report/) as of 2026-12-18.

| File | What it is |
|---|---|
| [slides/AI_Research_Trends_Slides.pptx](slides/AI_Research_Trends_Slides.pptx), [.pdf](slides/AI_Research_Trends_Slides.pdf) | 27 slides |
| [report/main.tex](report/main.tex), [main.pdf](report/main.pdf) | The report in LaTeX (XeLaTeX) and the compiled PDF, 38 pages |
| [report/figures/](report/figures/) | Figures the report uses, copied from `reports/` by `build.py` |
| [template/](template/) | Slide backgrounds and the BK logo |
| [build.py](build.py) | Rebuilds the slides and copies the report figures |

Before submitting, fill in the placeholders in square brackets (member names,
student IDs, class ID, group, instructor) on slide 1 and on the title page of
`report/main.tex`.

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
