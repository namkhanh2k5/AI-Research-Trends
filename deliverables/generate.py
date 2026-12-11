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
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt as PptPt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "deliverables/report/FINAL_ACADEMIC_REPORT.md"
REPORT = SOURCE.parent / "FINAL_ACADEMIC_REPORT.docx"
SLIDES = ROOT / "deliverables/presentation/FINAL_PRESENTATION.pptx"


def clean_markdown(text: str) -> str:
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\*\*|`|\*", "", text)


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
        line = lines[i].strip()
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
                    if row_number < len(matrix) - 1:
                        for paragraph in cells[j].paragraphs:
                            paragraph.paragraph_format.keep_with_next = True
                tr_pr = table.rows[-1]._tr.get_or_add_trPr()
                tr_pr.append(OxmlElement("w:cantSplit"))
        else:
            doc.add_paragraph(clean_markdown(line), style="Normal")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(REPORT)


def presentation() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    spec = [
        ("AI/CV Research Landscape", ["OpenAlex · 2020–2025 · Nhập môn Khoa học dữ liệu", "Câu chuyện xuyên suốt: sinh viên chọn đề tài phân đoạn u não trên ảnh MRI", "Website giúp hiểu chủ đề, tìm bài liên quan và lưu danh sách cần đọc"], None),
        ("Câu hỏi & dữ liệu", ["RQ1–RQ4: xu hướng, trích dẫn, OA, hợp tác", "RQ5: bối cảnh tham khảo; RQ6: độ tin cậy nhãn chủ đề", "Tổng thể chính: 937.493 · mẫu gốc: 12.000 · mở rộng ML: 2.515"], None),
        ("RQ1 · Xu hướng xuất bản", ["Khung AI/CV định nghĩa chặt, không phải toàn bộ AI thế giới", "2020: 125.506; 2025: 232.476 (ảnh chụp OpenAlex)"], "reports/figures/phase4/rq1_population_counts.png"),
        ("RQ2 · Trích dẫn", ["Mẫu 12.000: trung vị 2, trung bình 11,24", "37,75% có 0 trích dẫn; trích dẫn phụ thuộc tuổi bài", "FWCI thiếu ở mọi preprint trong mẫu"], "reports/figures/phase4/rq2_citation_distribution.png"),
        ("RQ3 · Open Access", ["β nhị phân chưa điều chỉnh = −0,330 trên ln(1 + trích dẫn)", "Gold vs closed, đã điều chỉnh: β = +0,463; HC3 CI [0,396; 0,531]", "Green vs closed: β = +0,178; HC3 CI [0,087; 0,269]", "Liên hệ có điều kiện, không phải hiệu ứng nhân quả"], "reports/figures/phase4/rq3_adjusted_coefficients.png"),
        ("RQ4 · Hợp tác", ["Đồng liên kết quốc gia trong mẫu, không phải quốc tịch", "1.979/7.970 bài đủ thông tin có hợp tác quốc tế", "2.949 bài thiếu quốc gia liên kết"], "reports/figures/phase4/rq4_country_network.png"),
        ("RQ5 · Tài liệu tham khảo", ["289.110 cạnh tham khảo trong mẫu 12.000", "Pool lịch sử ≥2 bài dẫn: median ID overlap 12,1%", "NO-GO cho hệ gợi ý tài liệu là ML chính"], "reports/figures/phase5/pool_saturation_2023.png"),
        ("RQ6 · Nhãn chủ đề", ["14 chủ đề OpenAlex được chọn trước", "Nhãn bạc và chủ đề chồng lắp; không chấm người (đã rút khỏi phạm vi)", "Mô hình học sự tương hợp với nhãn OpenAlex, không đo chân lý ngữ nghĩa"], "reports/research/4_rq6_topic_labels/label_audit/figures/rq6_topic_cooccurrence.png"),
        ("Từ dữ liệu tới mô hình", ["12.000 bài gốc cho EDA; 2.515 bài bổ sung chỉ cho ML", "Title + abstract → TF-IDF → Linear SVM → top 3", "Train 2020–2023; dev 2024; test 2025 chạy đúng một lần"], None),
        ("So sánh mô hình", ["681 bài 2024 trong danh mục: SVM macro-F1 0,8808", "SVM chỉ mẫu gốc: 0,8506; NB/LR mở rộng: 0,8580", "Kiểm thử 2025 (một lần): macro-F1 0,8698 trên 831 bài"], "reports/figures/topic_model/model_comparison.png"),
        ("Open-set & giới hạn", ["Chấp nhận nhầm ngoài danh mục: 21,66% (2024), 20,98% (2025)", "Ngưỡng margin, không phải xác suất", "Top 3 + từ chối + xác nhận thủ công"], "reports/figures/topic_model/open_set_roc.png"),
        ("Demo 1 · Từ đề tài tới chủ đề", ["Home mở ví dụ: phân đoạn u não trên MRI", "Topic Brief: chủ đề gồm những gì, tăng ra sao, gần chủ đề nào", "Nút “Find papers on this topic” ngay dưới phần tóm tắt"], "deliverables/presentation/figures/thesis_topic_home_chrome.png"),
        ("Demo 2 · Tìm bài và lưu để đọc", ["466 bài mẫu thuộc chủ đề; thêm từ khóa “MRI” còn 29", "Lưu 3 bài, tải CSV: tiêu đề, năm, link DOI hoặc OpenAlex", "Nguồn: mẫu 2020–2025; thêm bài từ 2026 khi có dữ liệu đồng bộ hợp lệ"], "deliverables/presentation/figures/reading_list_chrome.png"),
        ("Demo 3 · Khi đã có bản thảo", ["Dán tiêu đề và tóm tắt để nhận 3 chủ đề gợi ý", "Người dùng tự chọn và xác nhận; sửa bản thảo thì gợi ý cũ bị xóa", "Topic Brief có nguồn gốc và giới hạn"], "deliverables/presentation/figures/classify_example_chrome.png"),
        ("Tái lập & giới hạn", ["Raw, manifest, checksum và kiểm tra số mẫu", "Dữ liệu/mô hình công khai qua Git LFS; chưa thẩm định quyền tái phân phối", "Chỉ số = mức khớp nhãn bạc; không suy luận nhân quả OA"], None),
        ("Kết luận", ["Nghiên cứu dữ liệu và giao diện khám phá có thể kiểm chứng", "Nguyên mẫu hỗ trợ, không gán nhãn tự động", "Bước tiếp: cải thiện từ chối ngoài danh mục, đánh giá trên năm mới"], None),
    ]
    for number, (title, bullets, figure) in enumerate(spec, 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        bg = slide.background.fill
        bg.solid(); bg.fore_color.rgb = RGBColor(13, 27, 49)
        box = slide.shapes.add_textbox(Inches(.65), Inches(.5), Inches(12), Inches(.8))
        p = box.text_frame.paragraphs[0]
        p.text = title; p.font.size = PptPt(30); p.font.bold = True; p.font.color.rgb = RGBColor(112, 224, 209)
        text_width = 5.3 if figure else 11.8
        body = slide.shapes.add_textbox(Inches(.7), Inches(1.6), Inches(text_width), Inches(5.1)).text_frame
        body.word_wrap = True
        for j, item in enumerate(bullets):
            p = body.paragraphs[0] if j == 0 else body.add_paragraph()
            p.text = "• " + item; p.font.size = PptPt(20 if figure else 23)
            p.font.color.rgb = RGBColor(239, 245, 249)
            p.space_after = PptPt(18)
        if figure:
            path = ROOT / figure
            if not path.exists():
                raise FileNotFoundError(path)
            slide.shapes.add_picture(str(path), Inches(6.2), Inches(1.6), width=Inches(6.5))
        footer = slide.shapes.add_textbox(Inches(.7), Inches(7.05), Inches(12), Inches(.25)).text_frame.paragraphs[0]
        footer.text = f"AI Research Trends · {number}/{len(spec)} · số liệu theo nguồn gốc ghi trong báo cáo"
        footer.font.size = PptPt(10); footer.font.color.rgb = RGBColor(161, 174, 190)
    SLIDES.parent.mkdir(parents=True, exist_ok=True)
    prs.save(SLIDES)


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
    for name, build, output in (("report", report_docx, REPORT), ("slides", presentation, SLIDES)):
        if only in (None, name):
            build()
            pdf(output)
            print(output, output.with_suffix(".pdf"), sep="\n")
