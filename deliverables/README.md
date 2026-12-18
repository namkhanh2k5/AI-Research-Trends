# Deliverables

The final course submission.

| File | What it is |
|---|---|
| [report/FINAL_ACADEMIC_REPORT.md](report/FINAL_ACADEMIC_REPORT.md) | The academic report (source) |
| [report/FINAL_ACADEMIC_REPORT.pdf](report/FINAL_ACADEMIC_REPORT.pdf), [.docx](report/FINAL_ACADEMIC_REPORT.docx) | Rendered report |
| [presentation/FINAL_PRESENTATION.pptx](presentation/FINAL_PRESENTATION.pptx), [.pdf](presentation/FINAL_PRESENTATION.pdf) | Slide deck |
| [presentation/DEMO_SCRIPT.md](presentation/DEMO_SCRIPT.md) | Step-by-step script for the live app demo |
| [presentation/figures/](presentation/figures/) | App screenshots used in the slides |
| [generate.py](generate.py) | Rebuilds the DOCX and PPTX (and PDFs, if LibreOffice is installed) from the tracked sources |
| [PHAN_CONG_CONG_VIEC.docx](PHAN_CONG_CONG_VIEC.docx), [.pdf](PHAN_CONG_CONG_VIEC.pdf) | How the work is split among the five team members (in Vietnamese) |
| [english/](english/README.md) | The slides and the report in English, in the HUST template; the report is in LaTeX |

The report, the slides and the demo script follow one example: a thesis on
segmenting brain tumours in MRI scans, from reading about the topic to saving
three papers. All three were rewritten on 2026-12-18 to match the current app:
seven pages, a reading list kept on this computer, works synced from 2026
onward, the quarterly model refresh and the light theme. The slides use a light
background so they read on a projector, and the app screenshots in
[presentation/figures/](presentation/figures/) were retaken in Chrome on that
date. The version first submitted is in the Git history (commit `843a04f` and
earlier).

Rebuild from the repository root:

```bash
python deliverables/generate.py                 # everything
python deliverables/generate.py --only slides   # just the slides and their PDF
```
