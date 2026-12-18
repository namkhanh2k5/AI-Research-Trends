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
| [PHAN_CONG_CONG_VIEC.docx](PHAN_CONG_CONG_VIEC.docx) | How the work is split among the five team members (in Vietnamese) |

The slides and the demo script follow one example: a thesis on segmenting brain
tumours in MRI scans, from reading about the topic to saving three papers. They
were updated on 2026-12-11.

Rebuild from the repository root:

```bash
python deliverables/generate.py                 # everything
python deliverables/generate.py --only slides   # leave the report as submitted
```

The report describes the project as submitted: the app then had six pages and no
reading list. Its PDF and DOCX were rendered at submission time, so their
reference lists cite the repository paths of that time. The Markdown report
uses the same reference numbers with the current paths. Since 2026-12-17 it also
has two more rows in Table 4 (how many accepted suggestions were correct, with
and without papers outside the 14 topics) and no longer calls the data and
model Git-ignored.
