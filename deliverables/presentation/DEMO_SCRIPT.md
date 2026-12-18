# Kịch bản trình diễn 7–9 phút

**Câu chuyện:** một sinh viên vừa chọn đề tài khóa luận về **phân đoạn khối u não trên ảnh MRI**. Bạn ấy cần biết chủ đề này gồm những gì, tìm được bài liên quan và có một danh sách để đọc. Phần demo đi đúng ba việc đó; phần nghiên cứu phía sau trả lời "số liệu này từ đâu ra và tin được tới đâu".

**Chuẩn bị:** cài đặt và dựng chỉ mục theo `docs/08_reproducibility.md`, rồi chạy `streamlit run dashboard/app.py --server.address 127.0.0.1`. App cần ba file Git LFS nêu trong README. Không mở tập kiểm thử 2025. Danh sách đọc được lưu trên máy nên tải lại trang không xóa nó: trước buổi trình bày, mở Reading List và bấm **Remove** cho đến khi trống. Sau đó mở sẵn trang Home.

| Thời gian | Nội dung nói và thao tác | Thông điệp |
|---|---|---|
| 0:00–0:40 | Slide 2–4: bài toán, sáu câu hỏi nghiên cứu và ba phạm vi dữ liệu. | 937.493 là tổng thể trong khung AI/CV đã định nghĩa, 12.000 là mẫu, 2.515 bài mở rộng chỉ dùng cho học máy. |
| 0:40–1:40 | **Xem chủ đề.** Home → **Open the example: Medical Image Segmentation**. Đọc mô tả chủ đề (có nhắc *MRI segmentation*), chỉ đường xu hướng và bảng chủ đề liên quan. | Từ một đề tài cụ thể tới một chủ đề OpenAlex, không cần mô hình. Mỗi con số ghi rõ nguồn. |
| 1:40–2:40 | **Tìm bài.** Bấm **Find papers on this topic** ngay dưới phần mô tả. Paper Explorer mở với chủ đề đã chọn sẵn: 466 bài mẫu. Gõ `MRI` vào *Title keyword*: còn 29 bài. | Bộ lọc đi theo người dùng và đổi được tại chỗ. Tìm theo từ khóa là khớp chữ trong tiêu đề, không phải xếp hạng chất lượng. |
| 2:40–3:30 | **Lưu 3 bài để đọc.** Bấm **Save** ở ba bài về não, ví dụ: *Deep learning and multi-modal MRI for the segmentation of sub-acute and chronic stroke lesions* (2025), *BrainPixGAN…* (2024), *An Intuitionistic Fuzzy C-Means… Fast Brain MRI Segmentation* (2024). Mở **Reading list (3)** → **Download CSV**. | Mỗi bài chỉ lưu một lần theo OpenAlex Work ID. Danh sách được lưu trong một file trên máy nên tải lại trang vẫn còn; tải CSV (tiêu đề, năm, link DOI hoặc OpenAlex) để dùng ở nơi khác. |
| 3:30–4:00 | Quay lại Paper Explorer, chuyển **Synced works · 2026 onward**: chủ đề và từ khóa vẫn giữ nguyên. Nếu trang báo chưa có dữ liệu đồng bộ thì đọc đúng thông báo đó và đi tiếp. | Paper Explorer luôn có mẫu 2020–2025. Nguồn từ 2026 chỉ có khi máy này đã đồng bộ và dữ liệu qua được bước kiểm tra; số bài đổi theo từng lần đồng bộ. Đây không phải mẫu thống kê. |
| 4:00–5:00 | **Khi đã có bản thảo.** Classify My Research: dán tiêu đề `Deep learning for brain tumour segmentation on MRI` và một tóm tắt ngắn → **Suggest topics**; chọn và xác nhận *Medical Image Segmentation Techniques*. Sửa một từ và chỉ ra gợi ý cũ biến mất. | Mô hình chỉ gợi ý, người dùng xác nhận. Điểm SVM không phải xác suất. Dòng chữ dưới gợi ý cho biết trên dữ liệu 2025, 64% gợi ý được chấp nhận là đúng (95% nếu bài thuộc 14 chủ đề). |
| 5:00–6:20 | **Số liệu từ đâu ra.** Research Landscape → RQ1 (đường xu hướng), RQ2 (trung vị trích dẫn), RQ3 (hệ số điều chỉnh), RQ4 (bảng đồng liên kết). | 2025 có 232.476 bản ghi. β Gold 0,463 và Green 0,178 là liên hệ có điều kiện, không nhân quả. Mẫu số RQ4 là 7.970 bài đủ thông tin; thiếu quốc gia không có nghĩa là không hợp tác. |
| 6:20–6:50 | RQ5 và RQ6: vì sao không làm hệ gợi ý theo trích dẫn, vì sao nhãn chủ đề chỉ là nhãn bạc. | Quyết định NO-GO là một kết quả. Nhãn OpenAlex chưa được người thật thẩm định. |
| 6:50–7:40 | Methodology & Model Evaluation: bảng so sánh, F1 theo lớp, open-set; tải báo cáo PDF. | Macro-F1 0,8808 trên 681 bài 2024; kiểm thử 2025 chạy đúng một lần: 0,8698; chấp nhận nhầm ngoài danh mục 21,66% (2024) và 20,98% (2025). |
| 7:40–8:00 | Slide 25 (Conclusion). | Nguyên mẫu nghiên cứu chạy cục bộ; chưa có đánh giá với người dùng thật. |

**Nếu bị hỏi "sao không tìm thẳng *brain tumor*?"** Trong chủ đề này, mẫu 12.000 bài không có tiêu đề nào chứa đúng cụm *brain tumor* (cách viết *brain tumour* có 1 bài), nên demo lọc theo `MRI`. Nguồn đồng bộ từ 2026 có một số bài khớp. App là công cụ tìm điểm bắt đầu, không thay cho tìm kiếm tài liệu đầy đủ.

**Dự phòng:** nếu app không khởi động, dùng slide 24 (ảnh chụp thật của đúng luồng này) và các hình đã công bố. Không dùng dữ liệu giả và không nói là đã demo trực tiếp. Không đưa API key lên màn hình.

**Kiểm tra trước buổi trình bày:** luồng xem chủ đề → tìm bài → lưu 3 bài → tải CSV được kiểm thử tự động trong Chrome (`tests/browser/test_live_app.py`, chạy trong CI). Đây là kiểm thử kỹ thuật, không phải khảo sát người dùng.
