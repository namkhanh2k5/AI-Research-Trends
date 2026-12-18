"""Public deliverables have resolvable figures and honest science boundaries."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "deliverables/report/FINAL_ACADEMIC_REPORT.md"


def test_report_figures_resolve_and_generated_files_exist():
    text = REPORT.read_text()
    figures = re.findall(r"!\[[^]]+\]\(([^)]+)\)", text)
    assert len(figures) >= 5
    assert all((REPORT.parent / name).resolve().is_file() for name in figures)
    for name in ("FINAL_ACADEMIC_REPORT.docx", "FINAL_ACADEMIC_REPORT.pdf"):
        assert (REPORT.parent / name).stat().st_size > 1000
    for name in ("FINAL_PRESENTATION.pptx", "FINAL_PRESENTATION.pdf"):
        assert (ROOT / "deliverables/presentation" / name).stat().st_size > 1000


def test_expanded_editable_deliverables_have_numbered_evidence():
    from docx import Document
    from pptx import Presentation

    document = Document(REPORT.with_suffix(".docx"))
    captions = [paragraph.text for paragraph in document.paragraphs if paragraph.style.name == "Caption"]
    figure_captions = [caption for caption in captions if caption.startswith("Hình ")]
    table_captions = [caption for caption in captions if caption.startswith("Bảng ")]
    source_figures = re.findall(r"!\[[^]]+\]\(([^)]+)\)", REPORT.read_text())
    assert len(figure_captions) == len(source_figures) >= 12
    assert [int(re.match(r"Hình (\d+)", caption).group(1)) for caption in figure_captions] == list(range(1, len(source_figures) + 1))
    assert len(table_captions) >= 4
    assert len(Presentation(ROOT / "deliverables/presentation/FINAL_PRESENTATION.pptx").slides) == 16


def test_english_deliverables_are_complete():
    from pptx import Presentation

    english = ROOT / "deliverables/english"
    tex = (english / "report/main.tex").read_text()
    figures = re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}", tex)
    assert len(figures) >= 20
    assert all((english / "report" / name).is_file() for name in figures)
    for number in ("937,493", "0.8808", "0.8698", "21.66", "20.98"):
        assert number in tex
    assert len(Presentation(english / "slides/AI_Research_Trends_Slides.pptx").slides) == 27
    assert (english / "slides/AI_Research_Trends_Slides.pdf").stat().st_size > 1000
    assert (english / "report/main.pdf").stat().st_size > 1000


def test_slides_and_demo_script_follow_the_thesis_topic_example():
    from pptx import Presentation

    slides = Presentation(ROOT / "deliverables/presentation/FINAL_PRESENTATION.pptx").slides
    text = "\n".join(shape.text_frame.text for slide in slides for shape in slide.shapes if shape.has_text_frame)
    script = (ROOT / "deliverables/presentation/DEMO_SCRIPT.md").read_text()
    for content in (text, script):
        assert "u não" in content and "MRI" in content and "2026" in content
        assert "466" in content and "29" in content and "CSV" in content


def test_report_development_metrics_and_test_status():
    text = REPORT.read_text()
    assert "0,8808" in text
    assert "21,66%" in text
    assert "0,8698" in text and "20,98%" in text and "một lần" in text
    assert "người chấm" in text
    assert "không phải" in text


def test_report_values_match_verified_local_results_when_available():
    import json

    closed = ROOT / "data/analysis/finalization_p3_models_20261101_v1/results.json"
    opened = ROOT / "data/analysis/finalization_p3_open_set_20261101_v1/results.json"
    if not closed.exists() or not opened.exists():
        import pytest
        pytest.skip("Private development results absent from clean clone")
    primary = json.loads(closed.read_text())
    open_set = json.loads(opened.read_text())
    text = REPORT.read_text()
    macro = primary["metrics"]["expanded_linear_svm"]["macro_f1"]
    outside = open_set["methods"]["svm_margin"]["evaluation"]["out_false_acceptance_rate"]
    assert f"{macro:.4f}".replace(".", ",") in text
    assert f"{outside * 100:.2f}%".replace(".", ",") in text
    assert primary["validation_selected"] == 681


def test_no_credentials_or_environment_files_tracked():
    import subprocess

    files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
    assert not any(
        name in {".env", ".env.save"}
        or name.startswith((".venv/", "venv/", "node_modules/", "site-packages/"))
        or name.endswith(".pyc")
        for name in files
    )
