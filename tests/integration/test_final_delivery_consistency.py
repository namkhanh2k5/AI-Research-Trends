"""Public deliverables have resolvable figures and honest science boundaries."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGLISH = ROOT / "deliverables/english"
REPORT = ENGLISH / "report/main.tex"


def test_english_deliverables_are_complete():
    from pptx import Presentation

    tex = REPORT.read_text()
    figures = re.findall(r"\\includegraphics(?:\[[^]]*\])?\{([^}]+)\}", tex)
    assert len(figures) >= 20
    assert all((REPORT.parent / name).is_file() for name in figures)
    for number in ("937,493", "0.8808", "0.8698", "21.66", "20.98"):
        assert number in tex
    assert len(Presentation(ENGLISH / "slides/AI_Research_Trends_Slides.pptx").slides) == 27
    assert (ENGLISH / "slides/AI_Research_Trends_Slides.pdf").stat().st_size > 1000
    assert REPORT.with_suffix(".pdf").stat().st_size > 1000


def test_slides_and_demo_script_follow_the_thesis_topic_example():
    from pptx import Presentation

    slides = Presentation(ENGLISH / "slides/AI_Research_Trends_Slides.pptx").slides
    text = "\n".join(shape.text_frame.text for slide in slides for shape in slide.shapes if shape.has_text_frame)
    assert "MRI" in text and "29 works" in text
    script = (ROOT / "deliverables/presentation/DEMO_SCRIPT.md").read_text()
    assert "u não" in script and "MRI" in script and "2026" in script
    assert "466" in script and "29" in script and "CSV" in script


def test_report_development_metrics_and_test_status():
    text = REPORT.read_text()
    assert "0.8808" in text
    assert "21.66\\%" in text
    assert "0.8698" in text and "20.98\\%" in text and "once" in text
    assert "raters" in text
    assert "not" in text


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
    assert f"{macro:.4f}" in text
    assert f"{outside * 100:.2f}\\%" in text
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
