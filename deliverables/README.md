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

Rebuild from the repository root:

```bash
python deliverables/generate.py
```

The PDF, DOCX and PPTX files were rendered at submission time, so their
reference lists cite the repository paths of that time. The Markdown report
uses the same reference numbers with the current paths.
