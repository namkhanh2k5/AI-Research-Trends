"""Opt-in real-browser E2E against verified local artifacts and a real Streamlit server.

Run: AI_TRENDS_RUN_BROWSER_TESTS=1 pytest -q tests/browser/test_live_app.py
The suite starts its own server on a free port, with the reading list in a
temporary file that is emptied before each test, so it never touches the list
of an app you are using. It never reads the 2025 test table or sends an
OpenAlex request. CI runs it without synced works, so no test may depend on a
sync snapshot.
"""

from __future__ import annotations

import contextlib
import csv
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_research_trends.web.service import artifact_paths

playwright = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parents[2]
# The first search in a fresh server verifies the whole index, which takes far longer than the
# default 5 seconds once it includes a year of synced works.
playwright.expect.set_options(timeout=60_000)
TITLE = "Interpretable medical image segmentation with neural networks"
ABSTRACT = (
    "This synthetic demonstration draft studies convolutional neural networks for medical image "
    "segmentation and evaluates visual explanations of lesion boundaries. It is not a sampled "
    "OpenAlex paper or a real reviewer submission."
)
PAGES = ("", "landscape", "topics", "papers", "classify", "reading_list", "methodology")


@pytest.fixture(scope="module")
def browser():
    if os.environ.get("AI_TRENDS_RUN_BROWSER_TESTS") != "1":
        pytest.skip("Set AI_TRENDS_RUN_BROWSER_TESTS=1 for local Chrome E2E")
    web, model = artifact_paths()
    if not web.exists() or not model.exists():
        pytest.skip("Verified LFS web/model artifacts not downloaded")
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(
            executable_path=os.environ.get("AI_TRENDS_CHROME", "/usr/bin/google-chrome"),
            headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        yield browser
        browser.close()


@contextlib.contextmanager
def serve(log: Path, **settings: str):
    """This checkout's app on a free local port, with extra environment settings; yields its address."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env = {**os.environ, "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false", **settings}
    with log.open("w") as output:
        proc = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "dashboard/app.py", "--server.headless", "true",
             "--server.address", "127.0.0.1", "--server.port", str(port)],
            cwd=ROOT, env=env, stdout=output, stderr=subprocess.STDOUT,
        )
        try:
            health = f"http://127.0.0.1:{port}/_stcore/health"
            for _ in range(120):
                if proc.poll() is not None:
                    pytest.fail(f"Streamlit exited before its health check:\n{log.read_text()[-2000:]}")
                try:
                    if urllib.request.urlopen(health, timeout=1).status == 200:
                        break
                except (OSError, TimeoutError):
                    time.sleep(.25)
            else:
                pytest.fail(f"Streamlit did not become healthy:\n{log.read_text()[-2000:]}")
            yield f"http://127.0.0.1:{port}"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


@pytest.fixture(scope="module")
def app(browser, tmp_path_factory):
    """One server for the module, its reading list in a temporary file."""
    folder = tmp_path_factory.mktemp("app")
    reading_list = folder / "reading_list.json"
    with serve(folder / "streamlit.log", AI_TRENDS_READING_LIST=str(reading_list)) as url:
        yield SimpleNamespace(url=url, reading_list=reading_list)


@pytest.fixture
def url(app):
    """The app's address; every test starts with an empty reading list, as on a first visit."""
    app.reading_list.unlink(missing_ok=True)
    return app.url


def navigate(page, label: str) -> None:
    page.get_by_text(label, exact=True).first.click()
    playwright.expect(page.get_by_role("heading", name=label, exact=True)).to_be_visible()


def test_real_confirmation_stale_state_and_navigation(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    navigate(page, "Classify My Research")
    page.get_by_label("Research title").fill(TITLE)
    page.get_by_label("Abstract").fill(ABSTRACT)
    page.get_by_role("button", name="Suggest topics").click()
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_be_visible()
    rendered = page.locator("main").inner_text()
    assert len(re.findall(r"(?m)^\d\. .+ · margin -?\d\.\d{3}$", rendered)) == 3, rendered
    assert not re.search(r"\(T\d+\)", rendered), rendered
    assert not page.locator('[data-testid="stException"]').count()

    choice = page.get_by_label("Or choose a topic yourself")
    choice.click()
    # Streamlit can remount the selectbox immediately after an inference rerun.
    if not page.get_by_role("option", name="Topic Modeling", exact=True).count():
        choice.click()
    page.get_by_role("option", name="Topic Modeling", exact=True).click()
    page.get_by_role("button", name="Confirm my topic choice").click()
    playwright.expect(page.get_by_text("Your choice is confirmed", exact=False)).to_be_visible()
    playwright.expect(page.get_by_role("heading", name="Topic Modeling", exact=True)).to_be_visible()

    page.get_by_label("Research title").fill("Changed synthetic title")
    page.get_by_label("Research title").press("Enter")
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_have_count(0)
    playwright.expect(page.get_by_text("Your choice is confirmed", exact=False)).to_have_count(0)
    page.get_by_label("Research title").fill(TITLE)
    page.get_by_label("Research title").press("Enter")
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_have_count(0)
    page.get_by_role("button", name="Suggest topics").click()
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_be_visible()
    page.get_by_label("Abstract").fill(ABSTRACT + " An edited sentence.")
    page.get_by_label("Research title").click()
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_have_count(0)
    navigate(page, "Topic Explorer")
    navigate(page, "Classify My Research")
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_have_count(0)
    page.close()


def test_classify_fields_read_as_unused_and_similar_papers_can_be_saved(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    navigate(page, "Classify My Research")
    for name, unused in (("Or choose a topic yourself", "No selection"),
                         ("Work type", "All types"), ("Topic", "All topics")):
        field = page.get_by_role("combobox", name=name, exact=True)
        shown = field.input_value() or field.get_attribute("placeholder") or field.inner_text()
        assert shown == unused, (name, shown)
    page.get_by_label("Research title").fill(TITLE)
    page.get_by_label("Abstract").fill(ABSTRACT)
    page.get_by_role("button", name="Find similar papers").click()
    playwright.expect(page.get_by_text("Reading list (0)", exact=True)).to_be_visible()
    playwright.expect(page.get_by_text("Read the full abstract", exact=True).first).to_be_visible()
    page.get_by_role("button", name="Save", exact=True).first.click()
    playwright.expect(page.get_by_text("Reading list (1)", exact=True)).to_be_visible()
    playwright.expect(page.get_by_role("button", name="Remove", exact=True)).to_have_count(1)
    page.get_by_text("Reading list (1)", exact=True).click()
    playwright.expect(page.get_by_role("heading", name="Reading List", exact=True)).to_be_visible()
    playwright.expect(page.get_by_text("1 paper saved", exact=True)).to_be_visible()
    page.close()


def test_thesis_topic_to_reading_list(browser, url):
    """The main use: example topic on Home, its papers, three saved papers, CSV."""
    page = browser.new_page(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    page.goto(url)
    page.get_by_role("button", name="Open the example: Medical Image Segmentation").click()
    playwright.expect(page.get_by_role("heading", name="Medical Image Segmentation Techniques")).to_be_visible()
    page.get_by_role("button", name="Find papers on this topic").click()
    playwright.expect(page.get_by_role("heading", name="Paper Explorer", exact=True)).to_be_visible()
    playwright.expect(page.get_by_text("466 matching sampled works", exact=False)).to_be_visible()
    for name, unused in (("Year", "All years"), ("Work type", "All types"), ("OA status", "All statuses")):
        field = page.get_by_role("combobox", name=name, exact=True)
        shown = field.input_value() or field.get_attribute("placeholder") or field.inner_text()
        assert shown == unused, (name, shown)

    page.get_by_label("Title keyword").fill("MRI")
    page.get_by_label("Title keyword").press("Enter")
    playwright.expect(page.get_by_text("29 matching sampled works", exact=False)).to_be_visible()
    for count in range(1, 4):
        page.get_by_role("button", name="Save", exact=True).first.click()
        playwright.expect(page.get_by_text(f"Reading list ({count})", exact=True)).to_be_visible()
    navigate(page, "Topic Explorer")
    playwright.expect(page.get_by_role("heading", name="Medical Image Segmentation Techniques")).to_be_visible()
    navigate(page, "Reading List")
    playwright.expect(page.get_by_text("3 papers saved", exact=True)).to_be_visible()
    with page.expect_download() as download_info:
        page.get_by_role("button", name="Download CSV").click()
    assert download_info.value.suggested_filename == "reading_list.csv"
    with open(download_info.value.path(), encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len({row["link"] for row in rows}) == 3
    for row in rows:
        assert "mri" in row["title"].lower() and row["year"].isdigit()
        assert row["link"].startswith(("https://doi.org/", "https://openalex.org/W"))

    page.get_by_role("button", name="Remove").first.click()
    playwright.expect(page.get_by_text("2 papers saved", exact=True)).to_be_visible()
    navigate(page, "Paper Explorer")
    playwright.expect(page.get_by_text("29 matching sampled works", exact=False)).to_be_visible()
    page.get_by_role("button", name="Clear filters").click()
    playwright.expect(page.get_by_text("12,000 matching sampled works", exact=False)).to_be_visible()
    # A reload starts a new session: the filters are gone, the saved papers are not (they are in a file).
    page.reload()
    navigate(page, "Reading List")
    playwright.expect(page.get_by_text("2 papers saved", exact=True)).to_be_visible()
    assert not page.locator('[data-testid="stException"]').count()
    page.close()


def test_research_pages_paper_empty_and_real_download(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 800}, accept_downloads=True)
    page.goto(url)
    navigate(page, "Research Landscape")
    for tab in ("RQ5 · References", "RQ6 · Topic labels"):
        page.get_by_role("tab", name=tab).click()
    navigate(page, "Paper Explorer")
    page.get_by_label("Year", exact=True).click()
    page.get_by_text("2024", exact=True).last.click()
    playwright.expect(page.get_by_text("matching sampled works", exact=False)).to_be_visible()
    page.get_by_label("Title keyword").fill("zzzxxyy_no_match_987")
    page.get_by_label("Title keyword").press("Enter")
    playwright.expect(page.get_by_text("No sampled works match these filters", exact=False)).to_be_visible()
    navigate(page, "Methodology & Model Evaluation")
    playwright.expect(page.get_by_text("Closed-set model comparison", exact=False)).to_be_visible()
    with page.expect_download() as download_info:
        page.get_by_role("button", name="Download academic report (PDF)").click()
    assert download_info.value.suggested_filename == "AI_Research_Trends_Report.pdf"
    assert not page.locator('[data-testid="stException"]').count()
    page.close()


def test_no_confident_match_on_desktop(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    navigate(page, "Classify My Research")
    page.get_by_label("Research title").fill("A quantum archaeological anthropology study")
    page.get_by_label("Abstract").fill(
        "This synthetic draft discusses archaeological pottery, ancient temple inscriptions, "
        "and chemical composition of historical artifacts in distant settlement layers."
    )
    page.get_by_role("button", name="Suggest topics").click()
    playwright.expect(page.get_by_text("Model status: no_confident_match", exact=False)).to_be_visible()
    playwright.expect(page.get_by_label("Or choose a topic yourself")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 1440
    page.close()


def test_missing_model_reports_error_but_manual_topic_browsing_works(browser, tmp_path):
    """Run a second real Streamlit process with a deliberately absent model path."""
    with serve(tmp_path / "streamlit.log", AI_TRENDS_MODEL=str(tmp_path / "deliberately_absent_model"),
               AI_TRENDS_READING_LIST=str(tmp_path / "reading_list.json")) as address:
        page = browser.new_page()
        page.goto(address)
        navigate(page, "Classify My Research")
        page.get_by_label("Research title").fill(TITLE)
        page.get_by_label("Abstract").fill(ABSTRACT)
        page.get_by_role("button", name="Suggest topics").click()
        playwright.expect(page.get_by_text("Suggestion unavailable", exact=False)).to_be_visible()
        navigate(page, "Topic Explorer")
        playwright.expect(page.get_by_text("Sampled papers (main topic)", exact=False)).to_be_visible()
        assert not page.locator('[data-testid="stException"]').count()
        page.close()


def test_text_discovery_without_classifier_and_stale_result_reset(browser, url):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    navigate(page, "Classify My Research")
    page.get_by_label("Research title").fill("Neural machine translation across multilingual languages")
    page.get_by_label("Abstract").fill(ABSTRACT)
    page.get_by_role("button", name="Find similar papers").click()
    playwright.expect(page.get_by_text("positive-score matches", exact=False)).to_be_visible()
    playwright.expect(page.get_by_text(re.compile(r"similarity \d\.\d{3}")).first).to_be_visible()
    playwright.expect(page.locator('[class*="st-key-paper_row_discovery_"] a').first).to_be_visible()
    page.get_by_label("Research title").fill("Satellite image segmentation and forest monitoring")
    page.get_by_label("Research title").press("Enter")
    playwright.expect(page.get_by_text("positive-score matches", exact=False)).to_have_count(0)
    assert not page.locator('[data-testid="stException"]').count()
    page.close()


@pytest.mark.parametrize("width,height", [(1440, 900), (1280, 800)])
def test_desktop_viewports_have_no_document_overflow(browser, url, width, height):
    page = browser.new_page(viewport={"width": width, "height": height})
    page.goto(url)
    playwright.expect(page.get_by_text("Explore AI & Computer Vision Research")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.close()


# A phone's user agent too: Streamlit closes the page list after a choice only on a mobile one.
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True, "device_scale_factor": 2,
         "user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/120.0.0.0 Mobile Safari/537.36"}
# Content past the right edge is fine only inside its own sideways scroller (the RQ tab bar, a table).
# A slider's native range input is invisible and sits past the slider's end by design.
CUT_OFF = """() => {
  const width = document.documentElement.clientWidth;
  const scrolls = el => {
    for (let a = el.parentElement; a; a = a.parentElement) {
      const style = getComputedStyle(a);
      if (['auto', 'scroll'].includes(style.overflowX) && a.scrollWidth > a.clientWidth) return true;
    }
    return false;
  };
  return [...document.querySelectorAll('[data-testid="stMain"] *')]
    .filter(el => el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().right > width + 1)
    .filter(el => !(el.tagName === 'INPUT' && el.type === 'range') && !scrolls(el))
    .map(el => el.tagName + ' ' + (el.innerText || el.getAttribute('aria-label') || '').slice(0, 40));
}"""


def test_phone_screen_fits_and_the_reading_list_survives_a_reload(browser, url):
    context = browser.new_context(**PHONE)
    page = context.new_page()
    for path in PAGES:
        page.goto(f"{url}/{path}")
        playwright.expect(page.locator('[data-testid="stMain"] h1').first).to_be_visible()
        page.wait_for_timeout(1500)  # charts and images finish their layout after the heading
        assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), path
        assert page.evaluate(CUT_OFF) == [], path
    # On a phone the page list starts closed; its button opens it.
    page.goto(url)
    playwright.expect(page.get_by_text("Explore AI & Computer Vision Research")).to_be_visible()
    playwright.expect(page.locator('[data-testid="stSidebar"]')).not_to_be_in_viewport()
    page.locator('[data-testid="stExpandSidebarButton"]').tap()
    navigate(page, "Paper Explorer")
    playwright.expect(page.get_by_text("12,000 matching sampled works", exact=False)).to_be_visible()
    playwright.expect(page.locator('[data-testid="stSidebar"]')).to_have_attribute("data-collapsed", "true")
    page.get_by_role("button", name="Save", exact=True).first.tap()
    playwright.expect(page.get_by_text("Reading list (1)", exact=True)).to_be_visible()
    page.reload()
    playwright.expect(page.get_by_text("Reading list (1)", exact=True)).to_be_visible()
    assert not page.locator('[data-testid="stException"]').count()
    context.close()


# A focused element must show it: an outline or a ring, or a blue border around a text or number field.
FOCUS_SHOWN = """el => {
  const style = getComputedStyle(el);
  const field = el.closest('[data-testid$="RootElement"], [data-testid="stNumberInputContainer"]');
  return style.outlineStyle !== 'none' || style.boxShadow !== 'none'
      || (field !== null && getComputedStyle(field).borderColor === 'rgb(37, 99, 235)');
}"""


def tab_to(page, matches: str, limit: int = 80):
    """Press Tab until the focused element passes ``matches`` (a JavaScript test of the element)."""
    page.wait_for_timeout(1000)  # the Tab order settles once the page has finished drawing
    for _ in range(limit):
        page.keyboard.press("Tab")
        focused = page.evaluate_handle("document.activeElement")
        if focused.evaluate(matches):
            page.wait_for_timeout(400)  # a field's border fades to blue over 0.2 s
            assert focused.evaluate(FOCUS_SHOWN), focused.evaluate("el => el.outerHTML.slice(0, 300)")
            return
    pytest.fail(f"Tab never reached the element: {matches}")


def test_keyboard_alone_reaches_pages_fields_and_buttons(browser, url):
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    page.goto(url)
    playwright.expect(page.get_by_text("Explore AI & Computer Vision Research")).to_be_visible()
    tab_to(page, "el => el.closest('[data-testid=\"stSidebarNav\"]') && el.innerText.includes('Paper Explorer')")
    page.keyboard.press("Enter")
    playwright.expect(page.get_by_text("12,000 matching sampled works", exact=False)).to_be_visible()
    tab_to(page, "el => el.getAttribute('aria-label') === 'Title keyword'")
    page.keyboard.type("MRI")
    page.keyboard.press("Enter")
    playwright.expect(page.get_by_text("12,000 matching", exact=False)).to_have_count(0)
    tab_to(page, "el => el.tagName === 'BUTTON' && el.innerText.trim().endsWith('Save')")
    page.keyboard.press("Enter")
    playwright.expect(page.get_by_text("Reading list (1)", exact=True)).to_be_visible()

    page.goto(f"{url}/classify")
    playwright.expect(page.get_by_role("heading", name="Classify My Research", exact=True)).to_be_visible()
    tab_to(page, "el => el.getAttribute('aria-label') === 'Research title'")
    page.keyboard.type(TITLE)
    tab_to(page, "el => el.getAttribute('aria-label') === 'Abstract'")
    page.keyboard.type(ABSTRACT)
    tab_to(page, "el => el.tagName === 'BUTTON' && el.innerText.trim() === 'Suggest topics'")
    page.keyboard.press("Enter")
    playwright.expect(page.get_by_text("Model status:", exact=False)).to_be_visible()
    assert not page.locator('[data-testid="stException"]').count()
    page.close()
