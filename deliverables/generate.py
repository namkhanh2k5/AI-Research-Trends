"""Rebuild editable report and slide deck from tracked sources; no OpenAlex calls.

Run ``python deliverables/generate.py`` from the repository root, or add
``--only slides`` or ``--only report`` to leave the other file untouched.
LibreOffice converts the editable files to PDFs when installed; output PDFs are
not faked.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt as PptPt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "deliverables/report/FINAL_ACADEMIC_REPORT.md"
REPORT = SOURCE.parent / "FINAL_ACADEMIC_REPORT.docx"
SLIDES_PATH = ROOT / "deliverables/presentation/FINAL_PRESENTATION.pptx"


def clean_markdown(text: str) -> str:
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|`|\*", "", text)


def add_rich(paragraph, text: str) -> None:
    """Markdown **bold**, *italic* and `code` as runs; links keep only their text."""
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", text)
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", text):
        if not part:
            continue
        if part.startswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("`"):
            run = paragraph.add_run(part[1:-1])
            run.font.name = "Liberation Mono"
            run.font.size = Pt(9.5)
        elif part.startswith("*"):
            paragraph.add_run(part[1:-1]).italic = True
        else:
            paragraph.add_run(part)


def report_docx() -> None:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(2.3)
    section.left_margin = section.right_margin = Cm(2.5)
    style = doc.styles["Normal"]
    style.font.name = "Liberation Serif"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(6)
    for heading in ("Heading 1", "Heading 2"):
        doc.styles[heading].paragraph_format.keep_with_next = True
    in_code = False
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    title = clean_markdown(lines[0].removeprefix("# "))
    cover = doc.add_paragraph()
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover.paragraph_format.space_before = Pt(120)
    run = cover.add_run(title)
    run.bold = True
    run.font.size = Pt(20)
    subtitle = doc.add_paragraph("DỰ ÁN NHẬP MÔN KHOA HỌC DỮ LIỆU\nBáo cáo nghiên cứu · 2026")
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.runs[0].font.size = Pt(14)
    doc.add_page_break()
    doc.add_heading("Mục lục", 0)
    for line in lines:
        if line.startswith("## "):
            doc.add_paragraph(clean_markdown(line[3:]), style="Normal")
    doc.add_page_break()
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("AI/CV Research Landscape · ")
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    i = 0
    figure_number = 0
    table_number = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        i += 1
        if line.startswith("```"):
            in_code = not in_code
            continue
        if not line:
            continue
        if in_code:
            # Raw monospace lines, kept together so a command block never splits across pages.
            code = doc.add_paragraph()
            code.paragraph_format.space_after = Pt(0)
            code.paragraph_format.keep_with_next = True
            code_run = code.add_run(lines[i - 1].rstrip())
            code_run.font.name = "Courier New"
            code_run.font.size = Pt(9)
            continue
        if line.startswith("!["):
            match = re.match(r"!\[([^]]*)\]\(([^)]+)\)", line)
            if match:
                path = (SOURCE.parent / match.group(2)).resolve()
                if not path.is_file():
                    raise FileNotFoundError(path)
                doc.add_picture(str(path), width=Cm(14.5))
                figure_number += 1
                caption = re.sub(r"^Hình\s+\d+\.\s*", "", match.group(1))
                doc.add_paragraph(f"Hình {figure_number}. {caption}", style="Caption")
            continue
        if line.startswith("# "):
            continue  # The title is on the separate cover.
        elif line.startswith("> "):
            doc.add_paragraph(clean_markdown(line[2:]), style="Quote")
        elif re.match(r"\s*- ", raw):
            nested = raw.startswith("  ")
            item = doc.add_paragraph(style="List Bullet 2" if nested else "List Bullet")
            item.paragraph_format.space_after = Pt(2)
            add_rich(item, line[2:])
        elif re.match(r"\d+\. ", line):
            item = doc.add_paragraph(style="List Number")
            item.paragraph_format.space_after = Pt(2)
            add_rich(item, line.split(". ", 1)[1])
        elif line.startswith("## "):
            doc.add_heading(clean_markdown(line[3:]), 1)
        elif line.startswith("### "):
            doc.add_heading(clean_markdown(line[4:]), 2)
        elif line.startswith("|") and i < len(lines) and lines[i].startswith("|---"):
            rows = [line]
            i += 1
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i]); i += 1
            matrix = [[clean_markdown(cell.strip()) for cell in row.strip("|").split("|")] for row in rows]
            table_number += 1
            first = matrix[0][0]
            caption_match = re.match(r"Bảng\s+\d+\.\s*(.*)", first)
            if caption_match:
                caption = doc.add_paragraph(f"Bảng {table_number}. {caption_match.group(1)}", style="Caption")
                caption.paragraph_format.keep_with_next = True
                matrix[0][0] = caption_match.group(1)
            table = doc.add_table(rows=0, cols=len(matrix[0]))
            table.style = "Table Grid"
            for row_number, row in enumerate(matrix):
                cells = table.add_row().cells
                for j, value in enumerate(row):
                    cells[j].text = value
                    if row_number == 0:
                        for run in cells[j].paragraphs[0].runs:
                            run.bold = True
                    if row_number < len(matrix) - 1:
                        for paragraph in cells[j].paragraphs:
                            paragraph.paragraph_format.keep_with_next = True
                tr_pr = table.rows[-1]._tr.get_or_add_trPr()
                tr_pr.append(OxmlElement("w:cantSplit"))
            # Columns as wide as their longest text needs, so topic names do not wrap word by word.
            need = [min(max(len(row[j]) for row in matrix), 45) + 6 for j in range(len(matrix[0]))]
            table.autofit = False
            for j, share in enumerate(need):
                width = Cm(16 * share / sum(need))
                table.columns[j].width = width  # the grid, which LibreOffice reads
                for row in table.rows:
                    row.cells[j].width = width  # the cells, which Word reads
        else:
            add_rich(doc.add_paragraph(style="Normal"), line)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(REPORT)


INK = RGBColor(15, 23, 42)        # slate-900, titles
TEXT = RGBColor(31, 41, 55)       # gray-800, body
MUTED = RGBColor(100, 116, 139)   # slate-500, footer and kickers
ACCENT = RGBColor(37, 99, 235)    # the app's primary blue
FRAME = RGBColor(226, 232, 240)   # light border around figures
PANEL = RGBColor(239, 246, 255)   # blue-50, title slide panel

# (kicker, title, bullets, figure). Light background so it reads on a projector.
SLIDES = [
    ("Nhập môn Khoa học dữ liệu · 2026", "AI/CV Research Landscape",
     ["Xu hướng nghiên cứu AI và thị giác máy tính 2020–2025 trên OpenAlex",
      "Câu chuyện xuyên suốt: một sinh viên chọn đề tài phân đoạn u não trên ảnh MRI",
      "Website giúp hiểu chủ đề, tìm bài liên quan và lưu danh sách cần đọc"],
     "deliverables/presentation/figures/home_chrome.png"),
    ("Thiết kế nghiên cứu", "Sáu câu hỏi, ba lớp dữ liệu",
     ["RQ1–RQ4: xu hướng, trích dẫn, truy cập mở, hợp tác",
      "RQ5: tài liệu tham khảo · RQ6: độ tin cậy nhãn chủ đề",
      "Tổng thể 937.493 công trình → xu hướng (RQ1)",
      "Mẫu phân tầng 12.000 bài → RQ2–RQ6",
      "2.515 bài mở rộng → chỉ để huấn luyện mô hình",
      "Bài từ 2026 (315.731) → chỉ để tìm bài mới, không thống kê"], None),
    ("Kết quả · RQ1", "Số công trình tăng mạnh từ 2023",
     ["2020: 125.506 → 2025: 232.476 công trình",
      "2025 cao hơn 2024 là 30,1%",
      "Đếm trên toàn khung AI/CV đã định nghĩa, không phải mọi nghiên cứu AI thế giới"],
     "reports/figures/phase4/rq1_population_counts.png"),
    ("Kết quả · RQ2", "Trích dẫn lệch phải mạnh",
     ["Mẫu 12.000: trung vị 2, trung bình 11,24",
      "37,75% bài chưa có trích dẫn nào",
      "Bài mới có ít thời gian để được trích dẫn",
      "FWCI thiếu ở mọi preprint trong mẫu"],
     "reports/figures/phase4/rq2_citation_distribution.png"),
    ("Kết quả · RQ3", "Truy cập mở: liên hệ, không phải nhân quả",
     ["Gộp mọi dạng OA, chưa điều chỉnh: β = −0,330",
      "Gold vs closed, đã điều chỉnh: β = +0,463 [0,396; 0,531]",
      "Green vs closed: β = +0,178 [0,087; 0,269]",
      "Đổi dấu vì nhóm Green có nhiều preprint"],
     "reports/figures/phase4/rq3_adjusted_coefficients.png"),
    ("Kết quả · RQ4", "Hợp tác quốc tế trên phần đủ dữ liệu",
     ["1.979 / 7.970 bài (24,8%) có hơn một quốc gia",
      "2.949 bài thiếu quốc gia: không tính là “không hợp tác”",
      "Quốc gia là nơi đặt cơ quan, không phải quốc tịch"],
     "reports/figures/phase4/rq4_country_network.png"),
    ("Kết quả · RQ5", "Gợi ý tài liệu tham khảo: NO-GO",
     ["289.110 cạnh tham khảo trong mẫu 12.000",
      "Tập ứng viên lịch sử chỉ trùng 12,1% (trung vị)",
      "Recall@20 trung bình 2,53%",
      "Bác bỏ có căn cứ cũng là một kết quả"],
     "reports/figures/phase5/pool_saturation_2023.png"),
    ("Kết quả · RQ6", "Nhãn chủ đề là nhãn bạc",
     ["14 chủ đề OpenAlex được chọn trước",
      "Chủ đề chồng lắp, nhất là NLP và Topic Modeling",
      "Thiếu tóm tắt khác nhau giữa các chủ đề",
      "Không có người chấm độc lập: chỉ đo mức khớp với OpenAlex"],
     "reports/research/4_rq6_topic_labels/label_audit/figures/rq6_topic_cooccurrence.png"),
    ("Mô hình", "Từ tiêu đề và tóm tắt tới ba gợi ý",
     ["Tiêu đề + tóm tắt → TF-IDF → Linear SVM → 3 chủ đề",
      "Chia theo thời gian: huấn luyện 2020–2023, phát triển 2024, kiểm thử 2025",
      "Các phiên bản của một bài luôn ở cùng một phía",
      "Điểm lề thấp → từ chối hoặc yêu cầu người dùng xác nhận"], None),
    ("Mô hình", "Chọn Linear SVM theo luật khai báo trước",
     ["Macro-F1 trên 681 bài 2024: SVM 0,881",
      "NB 0,858 · LR 0,858 · mô tả chủ đề 0,552 · đa số 0,025",
      "SVM hơn LR và NB, khoảng tin cậy không chứa 0",
      "Dữ liệu mở rộng giúp SVM: 0,851 → 0,881"],
     "reports/figures/topic_model/model_comparison.png"),
    ("Mô hình", "Kiểm thử 2025: chạy đúng một lần",
     ["Macro-F1 0,8698 trên 831 bài (2024: 0,8808)",
      "Chấp nhận nhầm bài ngoài danh mục: 21,66% (2024), 20,98% (2025)",
      "64% gợi ý được chấp nhận là đúng; 95% nếu bài thuộc 14 chủ đề",
      "Vì vậy mọi gợi ý đều cần người dùng xác nhận"],
     "reports/figures/topic_model/open_set_roc.png"),
    ("Demo 1", "Từ đề tài tới chủ đề",
     ["Home mở ví dụ: phân đoạn u não trên ảnh MRI",
      "Topic Explorer: chủ đề gồm những gì, tăng ra sao, gần chủ đề nào",
      "Nút “Find papers on this topic” ngay dưới phần mô tả"],
     "deliverables/presentation/figures/thesis_topic_home_chrome.png"),
    ("Demo 2", "Tìm bài và lưu để đọc",
     ["466 bài mẫu thuộc chủ đề; thêm từ khóa “MRI” còn 29",
      "Lưu 3 bài; danh sách vẫn còn sau khi tải lại trang",
      "Tải CSV: tiêu đề, năm, link DOI hoặc OpenAlex",
      "Thêm nguồn bài mới từ 2026, đồng bộ mỗi 14 ngày"],
     "deliverables/presentation/figures/papers_mri_chrome.png"),
    ("Demo 3", "Khi đã có bản thảo",
     ["Dán tiêu đề và tóm tắt để nhận 3 chủ đề gợi ý",
      "Ngay dưới gợi ý: độ đúng đã kiểm thử trên dữ liệu 2025",
      "Người dùng tự chọn và xác nhận; sửa bản thảo thì gợi ý cũ bị xóa"],
     "deliverables/presentation/figures/classify_example_chrome.png"),
    ("Vận hành", "Cập nhật, kiểm thử và tái lập",
     ["Bài mới từ 2026 đồng bộ mỗi 14 ngày",
      "Mô hình huấn luyện lại mỗi quý, chỉ thay khi qua mọi cổng kiểm tra",
      "427 kiểm thử tự động + 11 kiểm thử trên Chrome, chạy trong CI",
      "Checksum cho dữ liệu, kết quả và mô hình; dữ liệu công khai qua Git LFS"], None),
    ("Kết luận", "Nguyên mẫu hỗ trợ, có kiểm chứng",
     ["Nghiên cứu dữ liệu tách rõ tổng thể và mẫu, ghi rõ nguồn từng con số",
      "Website giúp đi từ đề tài tới danh sách cần đọc",
      "Mô hình gợi ý, người dùng quyết định",
      "Bước tiếp: từ chối bài ngoài danh mục tốt hơn, đánh giá với người dùng thật"], None),
]


def _text(frame, text: str, size: float, color: RGBColor, *, bold: bool = False) -> None:
    frame.word_wrap = True  # LibreOffice centres text in boxes that do not wrap
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.size = PptPt(size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color
    paragraph.font.name = "Arial"


def _picture(slide, path: Path, left: float, top: float, max_w: float, max_h: float) -> None:
    # App screenshots lose the sidebar on slides, so the page itself is large enough to read.
    crop = 0.205 if path.name.endswith("_chrome.png") else 0.0
    with Image.open(path) as image:
        ratio = image.width * (1 - crop) / image.height
    width = min(max_w, max_h * ratio)
    height = width / ratio
    x = left + (max_w - width) / 2
    y = top + (max_h - height) / 2
    picture = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(width), Inches(height))
    picture.crop_left = crop
    picture.line.color.rgb = FRAME
    picture.line.width = PptPt(1)


def presentation() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for number, (kicker, title, bullets, figure) in enumerate(SLIDES, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor(255, 255, 255)
        first = number == 1
        if first:
            panel = slide.shapes.add_shape(1, 0, 0, Inches(5.9), prs.slide_height)
            panel.fill.solid()
            panel.fill.fore_color.rgb = PANEL
            panel.line.fill.background()
        top = 1.6 if first else 0.45
        _text(slide.shapes.add_textbox(Inches(.7), Inches(top), Inches(12), Inches(.4)).text_frame,
              kicker, 14, ACCENT, bold=True)
        title_box = slide.shapes.add_textbox(Inches(.7), Inches(top + .4), Inches(5.0 if first else 12),
                                             Inches(1.4 if first else .8)).text_frame
        title_box.word_wrap = True
        _text(title_box, title, 36 if first else 30, INK, bold=True)
        bar = slide.shapes.add_shape(1, Inches(.72), Inches(top + (1.95 if first else 1.25)), Inches(.9), Inches(.07))
        bar.fill.solid()
        bar.fill.fore_color.rgb = ACCENT
        bar.line.fill.background()
        body_top = top + (2.3 if first else 1.6)
        text_width = 4.9 if first else (5.4 if figure else 11.8)
        body = slide.shapes.add_textbox(Inches(.7), Inches(body_top), Inches(text_width), Inches(7.0 - body_top)).text_frame
        body.word_wrap = True
        for j, item in enumerate(bullets):
            p = body.paragraphs[0] if j == 0 else body.add_paragraph()
            p.text = "• " + item
            p.font.size = PptPt(18 if first else (20 if figure else 24))
            p.font.color.rgb = TEXT
            p.font.name = "Arial"
            p.space_after = PptPt(14)
        if figure:
            path = ROOT / figure
            if not path.exists():
                raise FileNotFoundError(path)
            if first:
                _picture(slide, path, 6.3, 1.0, 6.6, 5.5)
            else:
                _picture(slide, path, 6.35, 1.55, 6.55, 5.2)
        footer = slide.shapes.add_textbox(Inches(.7), Inches(7.0), Inches(12), Inches(.3)).text_frame
        _text(footer, f"AI Research Trends · {number}/{len(SLIDES)} · số liệu theo nguồn gốc ghi trong báo cáo", 10, MUTED)
    SLIDES_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(SLIDES_PATH)


def pdf(path: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="lo_p4_") as profile:
        subprocess.run(["libreoffice", f"-env:UserInstallation=file://{profile}", "--headless",
                        "--convert-to", "pdf", "--outdir", str(path.parent), str(path)], check=True)
    if not path.with_suffix(".pdf").is_file():
        raise RuntimeError(f"PDF not generated for {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("report", "slides"), help="Rebuild just this file and its PDF")
    only = parser.parse_args().only
    for name, build, output in (("report", report_docx, REPORT), ("slides", presentation, SLIDES_PATH)):
        if only in (None, name):
            build()
            pdf(output)
            print(output, output.with_suffix(".pdf"), sep="\n")
