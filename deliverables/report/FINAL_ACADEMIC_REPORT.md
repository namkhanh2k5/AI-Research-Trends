# PHÂN TÍCH XU HƯỚNG NGHIÊN CỨU AI/CV VÀ HỆ THỐNG HỖ TRỢ KHÁM PHÁ CHỦ ĐỀ DỰA TRÊN OPENALEX

**Báo cáo dự án Nhập môn Khoa học dữ liệu · cập nhật 18/12/2026**

> Mọi chỉ số của mô hình trong báo cáo đo mức khớp với nhãn chủ đề do OpenAlex gán tự động (nhãn bạc), không phải độ đúng do chuyên gia xác nhận. Việc chấm nhãn bởi người chấm độc lập đã được rút khỏi phạm vi dự án. Tập kiểm thử 2025 được chạy đúng một lần trên mô hình đã đóng băng.

## Tóm tắt

Dự án nghiên cứu các công trình AI và thị giác máy tính (AI/CV) công bố từ 2020 đến 2025 trên OpenAlex. Khung nghiên cứu gồm bài báo, bài tổng quan và preprint có *primary subfield* là Artificial Intelligence (1702) hoặc Computer Vision and Pattern Recognition (1707), không tính bài đã bị rút. Nhóm dùng hai lớp dữ liệu. Số đếm toàn bộ khung (937.493 công trình) trả lời câu hỏi về xu hướng. Một mẫu phân tầng 12.000 công trình phục vụ phân tích trích dẫn, truy cập mở, hợp tác và tài liệu tham khảo.

Kết quả chính:
- Số công trình tăng từ 125.506 (2020) lên 232.476 (2025).
- Trích dẫn lệch phải mạnh: trung vị 2 và 37,75% bài chưa có trích dẫn nào.
- Sau khi điều chỉnh, truy cập mở Gold và Green liên hệ dương với trích dẫn. Đây là liên hệ có điều kiện, không phải quan hệ nhân quả.
- Dữ liệu tham khảo không đủ để làm hệ gợi ý tài liệu, nên hướng này bị loại (NO-GO).

Thành phần học máy gợi ý một trong 14 chủ đề OpenAlex từ tiêu đề và tóm tắt, dùng TF-IDF và Linear SVM.
- **Phát triển 2024:** macro-F1 0,8808 trên 681 công trình, chấp nhận nhầm 21,66% bài ngoài danh mục.
- **Kiểm thử 2025 (chạy một lần):** macro-F1 0,8698 trên 831 công trình, chấp nhận nhầm 20,98%.

Sản phẩm cuối là một website chạy cục bộ gồm bảy trang. Website giúp sinh viên đi từ một đề tài tới chủ đề liên quan, tìm bài, lưu danh sách đọc và nhận gợi ý chủ đề cho bản thảo. Mọi gợi ý đều cần người dùng xác nhận.

**Từ khóa:** OpenAlex; thư mục học; trí tuệ nhân tạo; thị giác máy tính; truy cập mở; TF-IDF; Linear SVM; nhãn bạc.

## 1. Giới thiệu

### 1.1 Bối cảnh và mục tiêu

Người mới bắt đầu nghiên cứu AI/CV gặp ba khó khăn:
- Số lượng bài rất lớn và tăng nhanh.
- Thuật ngữ thay đổi liên tục.
- Các con số trên trang tìm kiếm học thuật hiếm khi cho biết chúng được đếm trên tập nào.

Dự án có hai mục tiêu:
- Thực hiện một nghiên cứu khoa học dữ liệu tái lập được về lĩnh vực này.
- Xây một công cụ tra cứu nói rõ mỗi con số lấy từ đâu và tin được tới mức nào.

### 1.2 Câu hỏi nghiên cứu

- **RQ1.** Số công trình và các chủ đề trong khung AI/CV thay đổi thế nào giai đoạn 2020–2025?
- **RQ2.** Chỉ báo trích dẫn khác nhau ra sao giữa các năm, loại công trình và phân ngành?
- **RQ3.** Truy cập mở (OA) liên hệ với trích dẫn thế nào sau khi xét năm, loại bài và phân ngành?
- **RQ4.** Dữ liệu liên kết cơ quan và quốc gia cho thấy hợp tác ra sao?
- **RQ5.** Mạng tài liệu tham khảo trong mẫu có đủ để xây hệ gợi ý tài liệu hay không?
- **RQ6.** Nhãn chủ đề của OpenAlex có dùng được làm nhãn cho một bài toán phân loại văn bản có giới hạn không?

Sáu câu hỏi tạo thành một mạch:
- RQ1 dùng số đếm toàn bộ khung.
- RQ2–RQ4 dùng mẫu chi tiết, có tính đến dữ liệu thiếu.
- RQ5 thử một ý tưởng học máy và bác bỏ nó khi bằng chứng không đủ.
- RQ6 xác định giới hạn của nhãn chủ đề trước khi dùng chúng để huấn luyện mô hình.

Cách tách này ngăn hai kiểu suy diễn sai. Mô hình phân loại tốt không có nghĩa các kết luận thư mục học cũng đúng, và ngược lại.

### 1.3 Đóng góp

- Bộ dữ liệu có nhật ký truy xuất, manifest và checksum SHA-256 cho từng trang phản hồi.
- Tám bảng Parquet có khóa rõ ràng, cùng báo cáo dữ liệu thiếu.
- Kết quả RQ1–RQ6, mỗi kết quả ghi rõ mẫu số.
- Mô hình phân loại chủ đề được so sánh với hai mô hình cơ sở và hai thuật toán khác. Mô hình có quy tắc từ chối bài ngoài danh mục và được kiểm thử theo thời gian.
- Website bảy trang dùng dữ liệu đã xác minh. Website có danh sách đọc lưu trên máy, dữ liệu bài mới từ 2026 được đồng bộ định kỳ, và quy trình huấn luyện lại mô hình hằng quý có cổng kiểm tra.

### 1.4 Báo cáo không khẳng định điều gì

Dự án không bao phủ mọi nghiên cứu AI trên thế giới. Báo cáo không xác định quan hệ nhân quả giữa OA và trích dẫn. Báo cáo cũng không khẳng định độ đúng ngữ nghĩa của nhãn chủ đề, vì chưa có người chấm độc lập. Website là nguyên mẫu nghiên cứu, chưa được đánh giá với người dùng thật.

## 2. Cơ sở lý thuyết

### 2.1 OpenAlex và nhãn chủ đề

OpenAlex là chỉ mục học thuật mở, chứa công trình, tác giả, tổ chức và chủ đề [1], [2]. Chủ đề được sắp theo bốn cấp: domain, field, subfield và topic. Một công trình có thể mang nhiều topic, nhưng chỉ có một *primary topic*. Primary topic do mô hình của OpenAlex gán, không phải chuyên gia [3]. Vì vậy số bài theo từng topic có thể chồng lắp, và tổng các topic không bằng tổng số công trình. Ba nhãn LLM, RAG và Multimodal AI trong phân tích được tạo bằng quy tắc từ khóa trên tiêu đề và tóm tắt. Chúng là một tầng đo riêng, không so trực tiếp với topic của OpenAlex được.

### 2.2 Chỉ số trích dẫn và giới hạn

`cited_by_count` là số trích dẫn OpenAlex ghi nhận tại thời điểm truy xuất và sẽ thay đổi khi chỉ mục được cập nhật. Bài cũ có nhiều thời gian tích lũy trích dẫn hơn, nên so sánh giữa các năm mà không chuẩn hóa sẽ nghiêng về bài cũ. FWCI là chỉ báo tương đối theo ngành và năm do OpenAlex cung cấp. Trong mẫu, mọi preprint đều thiếu FWCI. Số trích dẫn không đồng nghĩa với chất lượng khoa học. OA cũng không được phân ngẫu nhiên cho các bài, nên hồi quy chỉ mô tả liên hệ có điều kiện.

### 2.3 Phân loại văn bản và quyền từ chối

TF-IDF biểu diễn văn bản bằng trọng số của từ và cụm hai từ: từ xuất hiện ở quá nhiều văn bản bị giảm trọng số [4], [5]. Ba thuật toán được so sánh, mỗi thuật toán dựa trên một giả định khác nhau:
- **Complement Naive Bayes:** quy tắc xác suất đơn giản.
- **Logistic Regression:** ranh giới tuyến tính.
- **Linear SVM:** ranh giới có lề lớn nhất [6].

Mô hình chỉ học mối liên hệ giữa văn bản và nhãn OpenAlex, nên có thể lặp lại sai lệch của nguồn nhãn. Một mô hình chỉ biết 14 lớp không tự nhận ra bài thuộc chủ đề khác. Vì vậy cần một quy tắc *open-set*: khi điểm lề quá thấp, mô hình từ chối hoặc yêu cầu người dùng xác nhận. Điểm lề của SVM không phải xác suất.

## 3. Dữ liệu và thiết kế mẫu

### 3.1 Khung nghiên cứu

Một công trình thuộc khung khi thỏa đồng thời các điều kiện sau:
- `publication_date` từ 2020-01-01 đến 2025-12-31.
- Loại `article`, `review` hoặc `preprint`.
- Primary subfield là 1702 hoặc 1707.
- `is_retracted = false`.

Một chuỗi phụ có tính cả bài bị rút, chỉ dùng cho phân tích độ nhạy. Tổng thể chính có **937.493** công trình; nếu tính cả bài bị rút là **942.825** [8]. Đây là ảnh chụp tại thời điểm thu thập, không phải hằng số.

### 3.2 Tổng thể và mẫu

Số đếm theo năm lấy từ truy vấn tổng hợp của OpenAlex trên toàn khung, không ước lượng từ mẫu. Mẫu chi tiết gồm 12.000 công trình, phân tầng theo năm. Số bài mỗi năm tỷ lệ với tổng thể năm đó, chia theo phương pháp số dư lớn nhất.

| Bảng 1. Năm | Tổng thể chính N_h | Mẫu chi tiết n_h | Trọng số danh nghĩa N_h/n_h |
|---|---:|---:|---:|
| 2020 | 125.506 | 1.607 | 78,100 |
| 2021 | 128.893 | 1.650 | 78,117 |
| 2022 | 126.189 | 1.615 | 78,136 |
| 2023 | 145.735 | 1.865 | 78,142 |
| 2024 | 178.694 | 2.287 | 78,135 |
| 2025 | 232.476 | 2.976 | 78,117 |

Năm 2025 có nhiều bài nhất trong mẫu vì tổng thể năm đó lớn nhất. Trọng số được gọi là *danh nghĩa*: OpenAlex không cam kết trả về mẫu ngẫu nhiên, nên không thể chứng minh mọi công trình trong một năm có cùng xác suất được chọn. Vì lý do này, đồ thị xu hướng dùng số đếm tổng thể chứ không dùng ước lượng có trọng số từ mẫu.

Mẫu chỉ phân tầng theo năm, nên nhóm kiểm tra thêm xem mẫu có giữ đúng cơ cấu chủ đề của tổng thể không. Phép so sánh dùng hai loại số đếm tổng thể đã thu:
- 14 chủ đề trong danh mục, đếm theo primary topic.
- 5 nhóm chủ đề OpenAlex, đếm theo mọi chủ đề của bài.

Với 18 trên 19 chủ đề và nhóm, tỷ lệ trong tổng thể nằm trong khoảng tin cậy 95% của ước lượng từ mẫu. Mọi chênh lệch đều dưới 0,5 điểm phần trăm, lớn nhất là Advanced Neural Network Applications (+0,41 điểm). Chủ đề duy nhất nằm ngoài khoảng là Generative Adversarial Networks and Image Synthesis (+0,31 điểm); với 19 phép so sánh, khoảng một lần lệch như vậy là có thể do ngẫu nhiên [13].

Kết quả này cho thấy mẫu không lệch đáng kể về chủ đề. Nó không chứng minh mẫu đại diện trên các biến khác như loại công trình, phân ngành hay OA, vì số đếm tổng thể của các biến đó chưa được thu.

![Ước lượng từ mẫu (khoảng tin cậy 95%) so với tỷ lệ trong tổng thể, theo chủ đề và nhóm chủ đề, 2020–2025.](../../reports/research/1_data_collection/figures/sample_representativeness.png)

### 3.3 Thu thập và kiểm tra

Quy trình thu thập:
- Gọi API OpenAlex có khóa, giới hạn tốc độ và phân trang bằng cursor.
- Lưu nguyên văn từng trang phản hồi, kèm manifest ghi bộ lọc, seed, thời điểm và số trang.
- Tính SHA-256 cho mọi tệp.

Kết quả: 123 trang được xác minh, 12.000 Work ID không trùng, và tệp raw khớp checksum [8]. Gói dữ liệu đã hoàn thành không bao giờ bị ghi đè. Mỗi lần thu thập sau được lưu ở thư mục riêng, để không làm sai nguồn gốc của mẫu ban đầu.

### 3.4 Dữ liệu mở rộng cho học máy

Một số chủ đề có ít ví dụ huấn luyện, nên nhóm thu thêm có chủ đích 2.515 công trình giai đoạn 2020–2023 [9]. Tập này chỉ dùng để huấn luyện mô hình. Nó không được đưa vào số liệu xu hướng, trích dẫn, OA hay hợp tác, và không làm mẫu đại diện hơn cho tổng thể. Từ bản ghi trang đã xác minh, lệnh `openalex-verify-ml-expansion --restore-interim` dựng lại tệp trung gian, nhờ đó bước tích hợp dữ liệu chạy lại được và cho kết quả giống từng byte.

### 3.5 Dữ liệu mới từ 2026

Ngoài mẫu nghiên cứu cố định, website có một kho ứng dụng riêng cho các bài công bố từ 2026 trở đi:
- Một bộ hẹn giờ kiểm tra hằng ngày và chạy đồng bộ khi dữ liệu đã cũ 14 ngày.
- Mỗi lần chạy quét lại 14 ngày gần nhất để bắt các bài OpenAlex lập chỉ mục muộn, và kiểm tra lại bài bị rút hoặc ra khỏi phạm vi.
- Chỉ mục mới chỉ được công bố khi cả lần chạy thành công.

Ngày 18/12/2026, kho có 315.731 công trình, phủ các bài công bố tới ngày 9/12/2026. Kho này không phải mẫu thống kê. Nó không được dùng cho RQ1–RQ6 hay cho tập kiểm thử 2025; nó chỉ giúp người dùng tìm bài mới.

## 4. Tiền xử lý

### 4.1 Tám bảng Parquet

Phản hồi OpenAlex là JSON lồng nhau. Nhóm chuẩn hóa thành tám bảng [10]:
- `works`: mỗi Work ID một dòng.
- Bảng quan hệ nhiều-nhiều: `work_topics`, `authorships`, `work_institutions`, `work_countries`, `references`, `category_membership`. Khóa ghép giúp phép nối không làm nhân số bài.
- `population_year_counts`: lấy từ truy vấn tổng hợp đã xác minh, không suy ra từ mẫu.

Tóm tắt trong OpenAlex được lưu dưới dạng chỉ mục đảo (từ → vị trí). Chương trình dựng lại tóm tắt chỉ khi cấu trúc hợp lệ. Trường thiếu được giữ null, không thay bằng chuỗi giả.

### 4.2 Dữ liệu thiếu

| Bảng 2. Trường | Số bài thiếu trong mẫu 12.000 | Cách xử lý |
|---|---:|---|
| Tóm tắt | 2.558 | Giữ null; bài vẫn có trong phân tích không cần văn bản |
| FWCI | 2.678 (toàn bộ preprint) | Không điền 0; so sánh FWCI chỉ trên bài có giá trị |
| Tổ chức liên kết | 2.902 | Trạng thái hợp tác là "không xác định", không phải "không hợp tác" |
| Quốc gia liên kết | 2.949 | Loại khỏi mẫu số khi tính tỷ lệ hợp tác quốc tế |

Trích dẫn bằng 0 là giá trị thật, không phải dữ liệu thiếu. Các bài có trích dẫn rất cao không bị xóa. Quốc gia là nơi đặt cơ quan của tác giả, không phải quốc tịch.

### 4.3 Biến dẫn xuất

- `log1p_citations = ln(1 + cited_by_count)`: xác định được cả khi số trích dẫn bằng 0.
- `zero_citation_flag`: đánh dấu bài có 0 trích dẫn.
- `has_fwci`: tách bài không có FWCI khỏi bài có giá trị.
- `international_collaboration`: chỉ xác định khi biết quốc gia liên kết.

Số tác giả, cơ quan và quốc gia của mỗi bài được đếm sau khi bỏ trùng.

### 4.4 Chống rò rỉ dữ liệu cho học máy

Dữ liệu học máy chia theo thời gian:
- **Huấn luyện:** 2020–2023.
- **Phát triển:** 2024.
- **Kiểm thử:** 2025.

Các phiên bản của cùng một bài (ví dụ preprint và bản đăng tạp chí) được gom thành một nhóm và luôn nằm cùng một phía của phép chia. `TfidfVectorizer` chỉ học từ vựng trên phần huấn luyện của từng fold. Đầu vào của mô hình chỉ gồm tiêu đề và tóm tắt, không dùng năm, trích dẫn, OA, Work ID hay điểm chủ đề của OpenAlex. Trong suốt giai đoạn phát triển, tập 2025 chỉ được kiểm tra toàn vẹn bằng checksum; không ai đọc nhãn của nó.

## 5. Kết quả phân tích

### 5.1 RQ1 — Xu hướng công bố

| Bảng 3. Năm | Số công trình trong tổng thể chính | Thay đổi so với năm trước |
|---|---:|---:|
| 2020 | 125.506 | — |
| 2021 | 128.893 | +2,70% |
| 2022 | 126.189 | −2,10% |
| 2023 | 145.735 | +15,49% |
| 2024 | 178.694 | +22,62% |
| 2025 | 232.476 | +30,10% |

Số công trình gần như đi ngang giai đoạn 2020–2022, rồi tăng mạnh từ 2023. Năm 2025 cao hơn 2024 là 30,10% [11]. Các con số mô tả số bản ghi OpenAlex trong khung đã định nghĩa. Chúng không đo toàn bộ sản lượng nghiên cứu AI thế giới, và có thể đổi nếu OpenAlex lập chỉ mục muộn hoặc sửa nhãn.

![Số công trình theo năm trong tổng thể AI/CV chính; dữ liệu tổng hợp OpenAlex.](../../reports/figures/phase4/rq1_population_counts.png)

Ở cấp chủ đề, các topic của OpenAlex chồng lắp nhau và không cộng lại thành tổng thể được. Các nhãn LLM, RAG và đa phương thức dựa trên từ khóa, nên bỏ sót các bài thiếu tóm tắt.

![Xu hướng các chủ đề OpenAlex; chủ đề có thể chồng lắp và không được cộng thành tổng thể.](../../reports/figures/phase4/rq1_native_topic_trends.png)

### 5.2 RQ2 — Trích dẫn

Trên mẫu 12.000 công trình [11]:
- Trung vị trích dẫn là 2, trung bình 11,24.
- Phân vị 90 là 23, giá trị lớn nhất 4.199.
- 37,75% bài chưa có trích dẫn nào.

Phân phối lệch phải mạnh, nên trung vị và phân vị phản ánh tình hình tốt hơn trung bình. Bài 2025 mới có vài tháng để được trích dẫn, còn bài 2020 có năm năm. Vì vậy số trích dẫn thô theo năm chủ yếu phản ánh tuổi của bài. FWCI thiếu ở toàn bộ 2.678 preprint, nên không so sánh FWCI giữa preprint và bài báo được.

![Phân phối trích dẫn của mẫu 12.000 công trình, không phải tổng thể.](../../reports/figures/phase4/rq2_citation_distribution.png)

![Tuổi công bố và số trích dẫn trong mẫu 12.000; không đo chất lượng khoa học.](../../reports/figures/phase4/rq2_citation_age.png)

### 5.3 RQ3 — Truy cập mở và trích dẫn

Biến phụ thuộc của hai mô hình hồi quy là `ln(1 + trích dẫn)`.
- **Mô hình chưa điều chỉnh** gộp mọi dạng OA thành một biến nhị phân. Hệ số OA so với closed là β = −0,330.
- **Mô hình chính** tách sáu trạng thái OA và kiểm soát năm, loại bài và phân ngành, với sai số chuẩn HC3.
  - Gold so với closed: β = +0,463, khoảng tin cậy 95% [0,396; 0,531].
  - Green so với closed: β = +0,178, khoảng tin cậy 95% [0,087; 0,269] [11].

Hai mô hình cho dấu khác nhau vì chúng so sánh các nhóm khác nhau. Nhóm Green có 3.559 bài, trong đó 2.506 là preprint. Gộp mọi dạng OA lại thì che mất sự khác biệt về loại bài. Hệ số Gold +0,463 tương ứng chênh lệch khoảng 58,9% của *(1 + trích dẫn)* theo trung bình hình học, trong điều kiện mô hình. Con số này không có nghĩa bài Gold được trích dẫn nhiều hơn 58,9%, và không chứng minh OA làm tăng trích dẫn.

![Hệ số hồi quy OA đã điều chỉnh trên thang log(1 + trích dẫn), mẫu chi tiết.](../../reports/figures/phase4/rq3_adjusted_coefficients.png)

**Độ nhạy theo loại công trình (RQ2–RQ3).** Các kết quả trên gộp article, preprint và review. Preprint chiếm 22% mẫu, không có FWCI và chiếm phần lớn nhóm Green, nên kết quả gộp có thể đến từ cơ cấu loại bài. Nhóm chạy lại các ước lượng chính riêng cho 9.265 article và 2.678 preprint; 57 review quá ít để tách riêng [15]. Kiểm tra này được thêm sau phân tích chính, không nằm trong kế hoạch ban đầu.
- Trích dẫn vẫn lệch phải và tăng theo tuổi bài ở cả hai loại (Spearman ρ = 0,243 với article, 0,508 với preprint).
- Sau khi điều chỉnh năm và phân ngành, Explainable AI, đa phương thức và học tăng cường vẫn được trích dẫn nhiều hơn các bài cùng loại khác, ở cả article lẫn preprint. NLP thì ngược chiều: thấp hơn trong article (β = −0,110), cao hơn trong preprint (β = +0,203). Kết quả gộp "không chênh lệch" của NLP là hai xu hướng ngược nhau triệt tiêu.
- Gold và Green vẫn cao hơn closed trong article (β = +0,473 và +0,116), Diamond và Bronze vẫn thấp hơn. Trong preprint, Green vẫn cao hơn closed (β = +0,417); Gold không rõ vì chỉ có 41 preprint là closed.
- So sánh thô OA với closed âm khi gộp (β = −0,330) và trong article (−0,123), nhưng dương trong preprint (+0,366). Như vậy dấu âm khi gộp một phần đến từ cơ cấu loại bài. Kết quả vẫn chỉ là tương quan quan sát.

Phương án tính cả bài bị rút không làm được: truy vấn lấy mẫu đã loại các bài này (0/12.000 bài trong mẫu), và trong tổng thể chúng chỉ chiếm 0,57%.

![Hệ số theo loại công trình: chênh lệch trích dẫn theo nhóm chủ đề (RQ2) và OA so với closed (RQ3), khoảng tin cậy 95%, mẫu chi tiết.](../../reports/research/2_rq1-rq4_landscape/figures/sensitivity_rq2_rq3.png)

### 5.4 RQ4 — Hợp tác

Mạng hợp tác được dựng từ đồng liên kết cơ quan trong mẫu: hai quốc gia được nối với nhau khi cùng xuất hiện trên một bài. Có 2.902 bài không có thông tin tổ chức và 2.949 bài không có quốc gia. Những bài này không được tính là "không hợp tác". Trong 7.970 bài đủ thông tin, 1.979 bài (24,83%) có hơn một quốc gia liên kết [11]. Tỷ lệ này chỉ đúng trên 7.970 bài đó, không đại diện cho cả 12.000 bài hay cho tổng thể. Phân tích dùng cách đếm đầy đủ: mỗi quốc gia trên một bài được tính một lần, kèm một phép kiểm tra độ nhạy trên các bài có đủ thông tin. Cách đếm phân số không được tính.

![Mạng đồng liên kết quốc gia trong mẫu chi tiết.](../../reports/figures/phase4/rq4_country_network.png)

![Mức sẵn có của thông tin liên kết; tỷ lệ hợp tác chỉ có nghĩa trên các bài đủ dữ liệu.](../../reports/figures/phase4/rq4_affiliation_coverage.png)

### 5.5 RQ5 — Tài liệu tham khảo

12.000 bài mẫu có 289.110 cạnh tham khảo, trỏ tới 207.102 công trình khác nhau. 7.529 bài có danh sách tham khảo; 4.471 bài có danh sách rỗng trong OpenAlex [7]. Để thử ý tưởng gợi ý tài liệu, nhóm lấy các công trình được bài trước 2023 trích dẫn làm tập ứng viên, rồi xem tập này phủ được bao nhiêu tài liệu tham khảo của các bài 2023.

Kết quả:
- Trên 909 bài 2023, trung vị phần trùng chỉ đạt 12,1%.
- Một hệ truy hồi dựa trên metadata đạt Recall@20 trung bình 2,53%.

Vì vậy nhóm quyết định **NO-GO**: không chọn gợi ý tài liệu trích dẫn làm nhiệm vụ học máy chính. Đây là một kết quả có giá trị, không phải thất bại. Nó cho biết dữ liệu mẫu không đủ cho bài toán này.

![Tăng trưởng tập ứng viên lịch sử và mức trùng với tài liệu tham khảo của bài 2023.](../../reports/figures/phase5/pool_saturation_2023.png)

### 5.6 RQ6 — Độ tin cậy của nhãn chủ đề

Nhóm chọn trước 14 chủ đề OpenAlex. Có 3.355 ví dụ huấn luyện đủ điều kiện và 681 ví dụ phát triển năm 2024 [12]. Ba phát hiện chính:
- **Các chủ đề chồng lắp nhau**, rõ nhất là cặp Topic Modeling (T10028) và Natural Language Processing Techniques (T10181).
- **Tỷ lệ thiếu tóm tắt khác nhau giữa các chủ đề**, có chủ đề trên 30%. Vì vậy số ví dụ của mỗi lớp sau khi lọc không phản ánh tỷ lệ của nó trong tổng thể.
- **Mỗi bài chỉ có một primary topic**, nên các bài giao thoa bị ép vào một lớp.

Khi mô hình và OpenAlex bất đồng, ta không biết bên nào đúng. Muốn biết cần người chấm độc lập, mà việc này nằm ngoài phạm vi dự án.

![Tỷ lệ thiếu tóm tắt theo chủ đề OpenAlex được chọn.](../../reports/research/4_rq6_topic_labels/label_audit/figures/rq6_abstract_missingness.png)

![Mức chồng lắp nhãn giữa các chủ đề OpenAlex; không phải mức đồng thuận của chuyên gia.](../../reports/research/4_rq6_topic_labels/label_audit/figures/rq6_topic_cooccurrence.png)

## 6. Mô hình phân loại chủ đề

### 6.1 Bài toán

Đầu vào của mô hình là tiêu đề và tóm tắt. Đầu ra là ba chủ đề có điểm cao nhất trong 14 chủ đề (Phụ lục D). Nhãn đúng là primary topic do OpenAlex gán. Dữ liệu gồm:
- **Huấn luyện:** 3.355 bài thuộc danh mục giai đoạn 2020–2023, trong đó 1.717 bài từ mẫu gốc và 1.638 bài từ tập mở rộng.
- **Phát triển:** 681 bài năm 2024 thuộc danh mục, trong tổng số 1.843 bài 2024 đủ điều kiện.
- **Kiểm thử:** 2.318 bài năm 2025 đủ điều kiện.

### 6.2 Các mô hình được so sánh

Hai mô hình cơ sở cho mức sàn:
- **Lớp đa số:** luôn đoán lớp phổ biến nhất.
- **Khớp mô tả chủ đề:** so TF-IDF của bài với mô tả chủ đề, không cần học.

Ba thuật toán có giám sát (Complement NB, Logistic Regression, Linear SVM) được huấn luyện trên dữ liệu gốc và trên dữ liệu mở rộng. Tham số được chọn bằng 3-fold `StratifiedGroupKFold` trên dữ liệu 2020–2023, giữ các nhóm phiên bản trong cùng fold:
- NB thử `alpha` ∈ {0,5; 1; 2}.
- LR và SVM thử `C` ∈ {0,3; 1; 3}.

Quy tắc chọn được khai báo trước: lấy mô hình có macro-F1 cao nhất trên 681 bài phát triển 2024. Mô hình được chọn là TF-IDF (từ đơn và cặp từ, `min_df=2`, tối đa 50.000 đặc trưng, `sublinear_tf`) kết hợp Linear SVM với `C=1`.

### 6.3 Quy tắc từ chối và xác nhận

Bài ngoài 14 chủ đề sẽ bị ép vào một lớp sai nếu mô hình không được phép từ chối. Ngưỡng điểm lề được chọn trên 738 bài hiệu chỉnh năm 2024 để nhắm tỷ lệ chấp nhận nhầm ngoài danh mục không quá 20%. Mỗi gợi ý nhận một trong ba trạng thái:
- `confident_suggestion`
- `needs_user_confirmation`
- `no_confident_match`

Người dùng luôn phải tự chọn và xác nhận chủ đề. Khi người dùng sửa văn bản, xác nhận cũ bị xóa.

## 7. Kết quả thực nghiệm

### 7.1 So sánh mô hình trên dữ liệu phát triển 2024

| Bảng 4. Phương pháp | Macro-F1 trên 681 bài 2024 | Accuracy |
|---|---:|---:|
| Lớp đa số | 0,0248 | 0,2100 |
| Khớp mô tả chủ đề | 0,5522 | 0,5742 |
| Complement NB, dữ liệu mở rộng | 0,8580 | 0,8532 |
| Logistic Regression, dữ liệu mở rộng | 0,8580 | 0,8649 |
| Linear SVM, chỉ dữ liệu gốc | 0,8506 | 0,8546 |
| Linear SVM, dữ liệu mở rộng | **0,8808** | **0,8796** |

SVM vượt hai thuật toán còn lại với khoảng tin cậy bootstrap ghép cặp không chứa 0:
- SVM − LR: [0,0042; 0,0419].
- SVM − NB: [0,0051; 0,0408].

Dữ liệu mở rộng cũng giúp SVM: chênh lệch so với chỉ dùng dữ liệu gốc có khoảng [0,0084; 0,0527] [9]. Các khoảng này chỉ phản ánh dao động trên 681 bài 2024. Chúng không tính sai số của nhãn bạc hay biến động khi thu thập dữ liệu mới.

![So sánh mô hình trên tập phát triển 2024; nhãn mục tiêu do OpenAlex gán.](../../reports/figures/topic_model/model_comparison.png)

### 7.2 Sai số theo lớp

Macro-F1 0,8808 không có nghĩa mọi lớp đều tốt như nhau. Ba lớp thấp nhất:
- Natural Language Processing Techniques: 36 bài, F1 0,704.
- Topic Modeling: 84 bài, F1 0,800.
- Video Surveillance and Tracking Methods: 22 bài, F1 0,818.

Cặp NLP–Topic Modeling nhầm lẫn theo cả hai chiều (7 bài mỗi chiều). Trong 82 bài mô hình đoán khác OpenAlex, có 48 bài mà nhãn mô hình đoán nằm trong danh sách chủ đề phụ của bài. Điều này gợi ý ranh giới chủ đề mờ, nhưng không chứng minh mô hình đúng.

![Ma trận nhầm lẫn của Linear SVM trên 681 bài năm 2024.](../../reports/figures/topic_model/confusion.png)

![F1 theo lớp của SVM trên tập phát triển 2024; các lớp ít bài cần đọc thận trọng.](../../reports/figures/topic_model/per_class_f1.png)

### 7.3 Từ chối bài ngoài danh mục (open-set)

Ngưỡng được cố định sau khi chọn trên 738 bài hiệu chỉnh, rồi áp dụng cho 1.105 bài đánh giá năm 2024 (408 bài trong danh mục, 697 bài ngoài) [9]:
- Mô hình chấp nhận 83,09% bài trong danh mục.
- Mô hình chấp nhận nhầm **21,66%** bài ngoài danh mục, vượt mục tiêu 20%.
- AUROC đạt 0,8919. AUROC đo khả năng xếp hạng bài trong và ngoài danh mục qua mọi ngưỡng; nó không bảo đảm ngưỡng đang dùng là an toàn.

Một bộ phân loại có lớp OTHER tường minh cho tỷ lệ chấp nhận nhầm thấp hơn (17,5%). Nhưng nó chỉ được thử sau khi quy tắc chọn đã đóng băng, nên đổi sang nó lúc này là chọn mô hình sau khi đã xem kết quả. Nhóm giữ mô hình đã chọn và ghi nhận đây là hướng cải tiến.

![Đường ROC open-set trên dữ liệu phát triển 2024.](../../reports/figures/topic_model/open_set_roc.png)

### 7.4 Kiểm thử theo thời gian trên dữ liệu 2025 (chạy một lần)

Giao thức ban đầu chỉ cho mở tập 2025 sau khi hai người chấm độc lập ký duyệt. Không có phiếu chấm nào được nộp, và việc chấm người được rút khỏi phạm vi. Một văn bản sửa đổi giao thức (`config/final_test_2025_amendment.yaml`) ghi lại quyết định mở tập 2025 mà không đổi mô hình, danh sách lớp, ngưỡng hay mẫu số. Lịch sử git cho thấy mô hình được commit ngày 01/11/2026, trước khi bảng 2025 được đưa lên kho ngày 04/11/2026. Lệnh `openalex-final-test` kiểm tra checksum, ghi biên nhận vào registry rồi mới đọc nhãn. Registry chặn mọi lần chạy thứ hai [9].

| Bảng 5. Chỉ số | Phát triển 2024 | Kiểm thử 2025 (một lần) |
|---|---:|---:|
| Số bài trong danh mục | 681 | 831 |
| Macro-F1 | 0,8808 | 0,8698 [0,8440; 0,8931] |
| Accuracy | 0,8796 | 0,8736 |
| Số bài open-set (trong / ngoài) | 1.105 (408 / 697) | 2.318 (831 / 1.487) |
| Chấp nhận bài trong danh mục | 83,09% | 79,54% |
| Chấp nhận nhầm bài ngoài danh mục (mục tiêu ≤20%) | 21,66% | 20,98% [19,27%; 22,91%] |
| AUROC trong/ngoài danh mục | 0,8919 | 0,8781 |
| Đúng / mọi gợi ý được chấp nhận | 63,88% | 64,44% |
| Đúng / gợi ý được chấp nhận cho bài trong danh mục | 92,33% | 94,86% |
| Chấp nhận và đúng / mọi bài đủ điều kiện | 28,33% | 27,05% |

Khoảng trong ngoặc là bootstrap 500 lần. Macro-F1 năm 2024 nằm trong khoảng tin cậy của năm 2025. Như vậy không có bằng chứng mô hình kém đi đáng kể sau một năm, và con số 2024 không chỉ là hệ quả của việc chọn mô hình. Tỷ lệ chấp nhận nhầm vẫn hơi trên 20%, dù khoảng tin cậy có chứa 20%.

Thay đổi theo lớp:
- Giảm mạnh nhất: Domain Adaptation and Few-Shot Learning (F1 0,841 → 0,716).
- Tăng mạnh nhất: Speech Recognition and Synthesis (0,870 → 0,939).

Nhiều lớp có dưới 40 bài, nên các thay đổi theo lớp còn nhiễu.

### 7.5 Đọc ba con số 64%, 95% và 27% thế nào

Ba con số trả lời ba câu hỏi khác nhau, cùng trên 2.318 bài 2025:
- **64%** là tỷ lệ đúng trong 973 gợi ý mô hình chấp nhận (627 gợi ý đúng). 312 gợi ý còn lại là bài ngoài danh mục bị nhận nhầm. Với một bản thảo chưa biết chủ đề, đây là con số nên dùng. Trang Classify hiển thị con số này ngay dưới các gợi ý.
- **95%** là tỷ lệ đúng khi chỉ tính 661 bài đã biết thuộc một trong 14 chủ đề.
- **27%** là tỷ lệ bài vừa được chấp nhận vừa được gán đúng, trên toàn bộ bài đủ điều kiện. Con số thấp vì khoảng 64% bài 2025 nằm ngoài 14 chủ đề.

## 8. Hệ thống web

### 8.1 Bảy trang

| Bảng 6. Trang | Chức năng | Dữ liệu dùng |
|---|---|---|
| Home | Ví dụ đề tài khóa luận và tổng quan lĩnh vực | Số đếm tổng thể |
| Research Landscape | Sáu tab RQ1–RQ6 với biểu đồ và bảng | Gói phân tích đã xác minh |
| Topic Explorer | Mô tả 14 chủ đề, xu hướng, chủ đề gần nhau, so sánh hai chủ đề | Danh mục chủ đề và Topic Brief |
| Paper Explorer | Tìm bài theo từ khóa, năm, chủ đề, loại, OA; lưu bài | Mẫu 12.000 bài và kho đồng bộ từ 2026 |
| Classify My Research | Gợi ý 3 chủ đề cho bản thảo; tìm bài có văn bản tương tự | Mô hình SVM và chỉ mục TF-IDF |
| Reading List | Danh sách bài đã lưu, xóa bài, tải CSV | Tệp lưu trên máy |
| Methodology & Model Evaluation | Phương pháp, kết quả mô hình, tải báo cáo | Kết quả đã công bố |

Website dùng Streamlit và Plotly, chạy cục bộ và không gọi OpenAlex khi người dùng duyệt. Giao diện dùng nền sáng để dễ đọc khi chiếu.

### 8.2 Một lượt sử dụng mẫu

Một sinh viên chọn đề tài khóa luận về **phân đoạn khối u não trên ảnh MRI**:
1. Trang Home có nút mở ví dụ này, dẫn tới chủ đề Medical Image Segmentation Techniques trong Topic Explorer.
2. Nút *Find papers on this topic* mở Paper Explorer với chủ đề đã chọn sẵn: 466 bài trong mẫu. Gõ thêm từ khóa `MRI` thì còn 29 bài.
3. Sinh viên lưu ba bài. Danh sách đọc được ghi vào một tệp trên máy nên vẫn còn sau khi tải lại trang hoặc khởi động lại máy, và có thể tải về dạng CSV.
4. Khi đã có bản thảo, sinh viên dán tiêu đề và tóm tắt vào Classify My Research để nhận ba gợi ý, rồi tự chọn và xác nhận chủ đề.

![Trang Home: ví dụ đề tài và tổng quan lĩnh vực.](../presentation/figures/home_chrome.png)

![Topic Explorer mở chủ đề Medical Image Segmentation Techniques: mô tả, số bài trong mẫu và xu hướng.](../presentation/figures/thesis_topic_home_chrome.png)

![Paper Explorer lọc theo chủ đề và từ khóa MRI: 29 bài, ba bài đã lưu.](../presentation/figures/papers_mri_chrome.png)

![Reading List với ba bài đã lưu và nút tải CSV.](../presentation/figures/reading_list_chrome.png)

![Classify My Research: ba gợi ý cho bản thảo về phân đoạn u não trên MRI, kèm độ đúng đã kiểm thử trên dữ liệu 2025.](../presentation/figures/classify_example_chrome.png)

### 8.3 Chất lượng tìm kiếm

Chưa có người chấm mức liên quan của kết quả tìm kiếm, nên nhóm dùng hai thước đo tự động trên 500 bài chọn ngẫu nhiên từ mẫu [14]:

| Bảng 7. Thước đo | Kết quả |
|---|---:|
| Tìm bằng đúng tiêu đề của bài: bài đó đứng đầu (Hit@1) | 96,0% |
| Bài đó nằm trong 10 kết quả đầu (Hit@10) | 99,6% |
| Hạng nghịch đảo trung bình (MRR, top 20) | 0,974 |
| Tìm bằng tiêu đề và tóm tắt: kết quả cùng chủ đề OpenAlex với bài truy vấn (Precision@10) | 62,5% |
| Cùng thước đo nếu chọn bài ngẫu nhiên | 1,8% |
| Thời gian tìm trung vị | 156 ms |

- **Tìm bài đã biết:** người dùng nhớ tiêu đề thì gần như luôn tìm thấy bài ở vị trí đầu.
- **Bài tương tự:** trung bình 6,25 trên 10 kết quả cùng chủ đề với bài truy vấn, gấp khoảng 35 lần chọn ngẫu nhiên.

Nhãn chủ đề là nhãn bạc và mỗi bài chỉ có một, nên một bài hữu ích thuộc chủ đề lân cận vẫn bị tính là sai. Thước đo này cho thấy kết quả nhất quán về chủ đề, chưa cho thấy nhà nghiên cứu thấy chúng hữu ích. Kết quả được xếp theo độ tương đồng văn bản, không theo trích dẫn hay chất lượng.

### 8.4 Cập nhật dữ liệu và mô hình

Dữ liệu bài mới từ 2026 được đồng bộ theo lịch 14 ngày (mục 3.5). Ngoài ra, từ ngày 15 của tháng 1, 4, 7 và 10, một quy trình huấn luyện lại mô hình với dữ liệu mới nhất. Mô hình mới chỉ được đánh giá trên quý gần nhất, một quý mà nó chưa từng thấy. Nó chỉ được đưa vào dùng khi qua mọi cổng kiểm tra:
- macro-F1 không thấp hơn mô hình hiện tại quá 0,02;
- tỷ lệ chấp nhận nhầm ngoài danh mục không quá 25%;
- và các điều kiện khác ghi trong tài liệu dự án.

Nếu không qua, mô hình đang dùng được giữ nguyên. Mô hình đóng băng `topic_placement_v2` luôn được giữ làm phương án dự phòng. Kết quả nghiên cứu và tập kiểm thử 2025 không bao giờ bị thay đổi bởi các quy trình này.

### 8.5 Kiến trúc và an toàn

Luồng xử lý: trình duyệt → Streamlit → lớp truy vấn dữ liệu và mô hình → gói dữ liệu và mô hình có manifest. Mã nguồn, dữ liệu đã xác minh và mô hình được công khai trên GitHub qua Git LFS. Chỉ mục tìm bài được dựng lại trên máy bằng một lệnh.

Tệp mô hình `joblib` chỉ nên tải từ kho của nhóm, vì giải tuần tự hóa có thể chạy mã. Checksum bảo vệ tính toàn vẹn của tệp, nhưng không biến một tệp không tin cậy thành an toàn. Tiêu đề bài được hiển thị dạng văn bản thuần, không chèn HTML. Bản thảo người dùng nhập không được lưu lại và không dùng để huấn luyện.

## 9. Kiểm thử và tái lập

### 9.1 Kiểm thử tự động

- **Kiểm thử đơn vị và tích hợp** (427 bài kiểm thử) kiểm tra:
  - chuẩn hóa ID và bộ lọc;
  - nhóm phiên bản và chỉ số;
  - sự khớp giữa số liệu trong báo cáo và tệp kết quả;
  - hợp đồng dữ liệu của website.
- **Kiểm thử trên trình duyệt** (11 bài) dùng Chrome thật với một máy chủ Streamlit riêng, và kiểm tra:
  - luồng chủ đề → tìm bài → lưu 3 bài → tải CSV;
  - danh sách đọc còn sau khi tải lại trang;
  - xác nhận chủ đề và việc xóa gợi ý cũ khi sửa văn bản;
  - màn hình điện thoại và thao tác chỉ bằng bàn phím.
- **CI trên GitHub** chạy ba job (Python 3.11, Python 3.12 và trình duyệt) ở mỗi lần đẩy code.

Đây là kiểm thử kỹ thuật, không thay thế khảo sát người dùng thật.

### 9.2 Tái lập

Mỗi bước có lệnh kiểm tra riêng. Các lệnh này đối chiếu checksum của:
- trang raw;
- tám bảng Parquet;
- các tệp kết quả phân tích;
- gói dữ liệu web;
- mô hình;
- biên nhận chạy một lần của kiểm thử 2025.

Lệnh `openalex-check-setup` kiểm tra liên kết, tệp Git LFS và chỉ mục tìm bài, rồi in lệnh sửa cho từng lỗi. Kho dùng `* -text` trong `.gitattributes` để Git trên Windows không đổi ký tự xuống dòng, vì đổi ký tự xuống dòng sẽ làm sai checksum. Trên Windows, dự án chạy qua WSL 2.

## 10. Thảo luận và hạn chế

**Về dữ liệu.**
- Mẫu lấy qua API không bảo đảm xác suất chọn. Cơ cấu chủ đề của mẫu khớp tổng thể, nhưng các biến khác chưa được kiểm tra.
- Thiếu tóm tắt làm giảm dữ liệu cho cả phân tích nhãn lẫn mô hình.
- Thiếu FWCI ở mọi preprint khiến so sánh FWCI chỉ dựa trên một phần mẫu.
- OpenAlex thay đổi theo thời gian, nên mọi con số là ảnh chụp tại thời điểm thu thập.

**Về suy luận.** Phân tích OA là nghiên cứu quan sát, không xác định được tác động nhân quả. Tỷ lệ hợp tác chỉ có nghĩa trên các bài đủ thông tin liên kết.

**Về mô hình.**
- Mô hình đo mức khớp với nhãn bạc của OpenAlex, không phải tri thức chủ đề do chuyên gia xác lập.
- Tỷ lệ chấp nhận nhầm ngoài danh mục khoảng 21% là rủi ro chính, nên mọi gợi ý phải được người dùng xác nhận.
- Bằng chứng mô hình đã đóng băng trước kiểm thử 2025 đến từ lịch sử git, không từ một kiểm toán độc lập.
- Mọi thay đổi mô hình về sau cần một khoảng thời gian đánh giá mới, vì tập 2025 đã được dùng.

**Về sản phẩm.**
- Website chưa được đánh giá với người dùng thật: chưa đo thời gian tiết kiệm, mức hài lòng hay mức phù hợp của Topic Brief.
- Quyền tái phân phối tóm tắt từ OpenAlex chưa được thẩm định cho việc triển khai công khai.

**Hướng tiếp theo.**
- Thử lớp OTHER tường minh theo một giao thức mới, đánh giá trên một năm mới.
- Phân tích độ nhạy theo thay đổi phân loại chủ đề.
- Nếu muốn khẳng định độ đúng ngữ nghĩa, cần một nghiên cứu riêng có người chấm độc lập.

## 11. Kết luận

Dự án hoàn thành một chuỗi nghiên cứu khoa học dữ liệu, tách rõ tổng thể với mẫu và kiểm tra được nguồn gốc của từng con số.
- Số công trình AI/CV trong khung đã định nghĩa tăng mạnh từ 2023.
- Phân tích trích dẫn, OA và hợp tác phải tính đến tuổi bài, dữ liệu thiếu và thành phần nhóm.
- Hướng gợi ý tài liệu trích dẫn bị loại vì dữ liệu không đủ.

Mô hình Linear SVM khớp tốt với nhãn OpenAlex trong 14 chủ đề và ổn định từ phát triển 2024 (macro-F1 0,8808) sang kiểm thử 2025 (0,8698). Tuy vậy, tỷ lệ chấp nhận nhầm khoảng 21% cho thấy mô hình chưa đủ tin cậy để gán nhãn tự động. Kết quả phù hợp nhất là một nguyên mẫu hỗ trợ: website giúp sinh viên tìm hiểu chủ đề, tìm bài, lưu danh sách đọc và nhận gợi ý mà họ tự xác nhận.

## Phụ lục A — Lệnh tái tạo

```bash
git lfs install
GIT_LFS_SKIP_SMUDGE=1 git clone --depth 1 https://github.com/namkhanh2k5/AI-Research-Trends.git
cd AI-Research-Trends
git lfs pull
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -c constraints.txt -e ".[dev,web,deliverables]"
openalex-build-web-data verify data/artifacts/web/topic_explorer
openalex-verify-final-ml data/analysis/finalization_p3_models_20261101_v1
openalex-paper-discovery build
openalex-check-setup
streamlit run dashboard/app.py --server.address 127.0.0.1
python -m pytest -q -ra -o addopts=''
python deliverables/generate.py
```

`openalex-final-test` đã chạy một lần; registry chặn mọi lần chạy lại, nên chỉ cần đọc kết quả đã lưu. Thu thập dữ liệu mới cần khóa `OPENALEX_API_KEY` trong tệp `.env` (không đưa lên Git).

## Phụ lục B — Từ điển dữ liệu rút gọn

| Bảng 8. Bảng | Một dòng là | Ghi chú |
|---|---|---|
| works | Một Work ID | Tiêu đề, năm, loại, OA, trích dẫn, FWCI, tóm tắt |
| work_topics | Một cặp bài–chủ đề | Thứ tự chủ đề và điểm phân loại của OpenAlex (không phải chất lượng) |
| authorships | Một vị trí tác giả trên bài | Vị trí tác giả, tác giả liên hệ; ID thiếu giữ null |
| work_institutions | Một cặp bài–cơ quan | Đã bỏ trùng theo bài |
| work_countries | Một cặp bài–quốc gia liên kết | Không phải quốc tịch |
| references | Một cạnh bài dẫn → bài được dẫn | Phần lớn đích nằm ngoài mẫu |
| category_membership | Một cặp bài–nhóm | Tách nhãn OpenAlex và nhãn từ khóa |
| population_year_counts | Một năm | Chỉ từ truy vấn tổng hợp đã xác minh |

Chi tiết đầy đủ ở `docs/05_data_dictionary.md` [10].

## Phụ lục C — Ma trận nguồn dữ liệu và khả năng suy luận

| Bảng 9. Thành phần | Nguồn | Mẫu số | Có thể kết luận | Không thể kết luận |
|---|---|---|---|---|
| RQ1 | Truy vấn tổng hợp đã xác minh | Công trình trong khung AI/CV | Số bản ghi theo năm tại thời điểm thu thập | Tăng trưởng của mọi nghiên cứu AI thế giới |
| RQ2 | Mẫu 12.000 | Bài có trường trích dẫn | Phân phối trích dẫn trong mẫu | Chất lượng khoa học của từng bài |
| RQ3 | Mẫu 12.000 | Bài có trường OA và biến kiểm soát | Liên hệ có điều kiện trên thang log | Tác động nhân quả của OA |
| RQ4 | Mẫu 12.000, phần có liên kết | 7.970 bài đủ thông tin quốc gia | Đồng liên kết trong phần đủ dữ liệu | Quốc tịch hay toàn mạng hợp tác |
| RQ5 | Cạnh tham khảo của mẫu | Bài và cạnh tham khảo | Mức trùng của tập ứng viên | Độ phù hợp của tài liệu chưa được dẫn |
| RQ6 | Nhãn OpenAlex và văn bản | Primary topic của bài đủ điều kiện | Mức khớp với nhãn bạc | Độ đúng ngữ nghĩa do chuyên gia |
| Phát triển 2024 | Mẫu gốc 2024 | 681 bài trong danh mục; 1.105 bài open-set | Chỉ số dùng để chọn mô hình | Hiệu quả trên năm chưa thấy |
| Kiểm thử 2025 | Mẫu gốc 2025, chạy một lần | 831 bài trong danh mục; 2.318 bài open-set | Mức khớp nhãn bạc sau một năm | Độ đúng ngữ nghĩa do chuyên gia |
| Kho từ 2026 | Đồng bộ ứng dụng | Thay đổi theo từng lần đồng bộ | Tìm bài mới | Bất kỳ ước lượng thống kê nào |

## Phụ lục D — Danh mục 14 chủ đề và F1 theo lớp

| Bảng 10. Chủ đề OpenAlex | Bài 2024 | F1 2024 | Bài 2025 | F1 2025 |
|---|---:|---:|---:|---:|
| T10036 Advanced Neural Network Applications | 143 | 0,889 | 160 | 0,876 |
| T10028 Topic Modeling | 84 | 0,800 | 134 | 0,833 |
| T10664 Sentiment Analysis and Opinion Mining | 58 | 0,941 | 77 | 0,948 |
| T10775 Generative Adversarial Networks and Image Synthesis | 53 | 0,906 | 64 | 0,884 |
| T10462 Reinforcement Learning in Robotics | 45 | 0,936 | 71 | 0,952 |
| T10052 Medical Image Segmentation Techniques | 45 | 0,889 | 42 | 0,955 |
| T11307 Domain Adaptation and Few-Shot Learning | 42 | 0,841 | 39 | 0,716 |
| T11689 Adversarial Robustness in Machine Learning | 39 | 0,909 | 56 | 0,849 |
| T10181 Natural Language Processing Techniques | 36 | 0,704 | 35 | 0,740 |
| T12026 Explainable Artificial Intelligence (XAI) | 35 | 0,925 | 38 | 0,835 |
| T10100 Metaheuristic Optimization Algorithms Research | 34 | 0,970 | 35 | 0,958 |
| T10201 Speech Recognition and Synthesis | 24 | 0,870 | 33 | 0,939 |
| T10331 Video Surveillance and Tracking Methods | 22 | 0,818 | 29 | 0,821 |
| T10812 Human Pose and Action Recognition | 21 | 0,933 | 18 | 0,872 |

Nguồn: `reports/topic_model/final_test_2025.md` [9].

## Tài liệu tham khảo (IEEE)

[1] J. Priem, H. Piwowar, R. Orr, “OpenAlex: A fully-open index of scholarly works, authors, venues, institutions, and concepts,” 2022. https://arxiv.org/abs/2205.01833

[2] OpenAlex, “Works overview,” tài liệu chính thức, truy cập 01/11/2026. https://help.openalex.org/data/works/

[3] OpenAlex, “Topics – Aboutness,” tài liệu chính thức, truy cập 01/11/2026. https://help.openalex.org/data/topics/

[4] G. Salton, C. Buckley, “Term-weighting approaches in automatic text retrieval,” *Information Processing & Management*, vol. 24, no. 5, pp. 513–523, 1988. https://doi.org/10.1016/0306-4573(88)90021-0

[5] scikit-learn, “TfidfVectorizer,” tài liệu chính thức. https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html

[6] scikit-learn, “LinearSVC,” tài liệu chính thức. https://scikit-learn.org/stable/modules/generated/sklearn.svm.LinearSVC.html

[7] Dự án, `reports/research/3_rq5_references/PHASE5_FINAL_DECISION.md` và `reports/research/3_rq5_references/PHASE5_REFERENCE_EDA_REPORT.md`.

[8] Dự án, `reports/research/1_data_collection/collection_report.md` và manifest thu thập đã kiểm chứng.

[9] Dự án, `reports/topic_model/final_report.md`, `reports/topic_model/open_set_evaluation.md` và `reports/topic_model/final_test_2025.md`.

[10] Dự án, `docs/05_data_dictionary.md` và `docs/history/protocols/FINALIZATION_P2_WEB_DATA_CONTRACT.md`.

[11] Dự án, `reports/research/2_rq1-rq4_landscape/analysis_report.md`.

[12] Dự án, `reports/research/4_rq6_topic_labels/label_reliability_analysis.md`.

[13] Dự án, `reports/research/1_data_collection/sample_representativeness.md`.

[14] Dự án, `reports/web_app/search_quality_evaluation.md`.

[15] Dự án, `reports/research/2_rq1-rq4_landscape/sensitivity_rq2_rq3.md`.
