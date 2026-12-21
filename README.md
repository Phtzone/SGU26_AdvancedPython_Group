# CreditSeg Analytics

Đồ án môn Python nâng cao về phân khúc khách hàng thẻ tín dụng và theo dõi chuyển nhóm qua nhiều kỳ. Ứng dụng Streamlit chạy trên máy cá nhân, lưu lịch sử bằng SQLite.

**Nghiên cứu mua lại** · [Notebook đã chạy](notebooks/01_chien_luoc_mua_lai.ipynb) và [thiết kế thử nghiệm](docs/chien-luoc-mua-lai.md). Notebook, báo cáo và tệp xuất cùng dùng `src/services/repurchase.py`.

## Chạy ứng dụng

Từ thư mục gốc trên Windows, dùng Python 3.12 và PowerShell. Với môi trường đã cài sẵn, chỉ cần chạy lệnh cuối.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe generate_demo.py --random_seed 42
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Mở [CreditSeg trên máy](http://127.0.0.1:8501). Mô hình trong `artifacts/` đã sẵn sàng. Để xem phân tích và quy trình huấn luyện, mở [notebook](notebooks/final%20project.ipynb) với Jupyter, Matplotlib và Seaborn. Các ô xuất mô hình cuối notebook sẽ ghi lại tệp mô hình.

## Trình diễn

Ứng dụng tổ chức thanh điều hướng thành hai nhóm rõ ràng:

- **Hệ thống phân khúc:**
  1. **Tổng quan hệ thống** hiển thị đóng góp chi tiêu theo phân khúc, KPI hành vi, xu hướng đa kỳ (hoặc đường cong Pareto) và đề xuất thử nghiệm ưu tiên.
  2. **Phân tích mới** cho phép nhập CSV 18 cột hoặc chọn kỳ mô phỏng (`2026-02`, `2026-03`), kiểm tra chất lượng dữ liệu, chạy phân cụm K-Means và lưu vào SQLite.
  3. **So sánh hai kỳ** đối chiếu tỷ trọng, biểu đồ dòng chảy Sankey, ma trận chuyển nhóm 4×4 và các luồng thay đổi nổi bật.
  4. **Hồ sơ khách hàng** tra cứu lịch sử từng mã (ví dụ `C10039`), 3 thang điểm hành vi và đề xuất cá nhân hóa.
  5. **Chiến dịch & Bộ luật** quản lý các luật R01–R08, tùy chỉnh ngưỡng lưu phiên bản (`V0`, `V1`, …) và tải danh sách mục tiêu.
  6. **Phân tích chuyên sâu**, **Lịch sử phân tích** và **Trung tâm báo cáo** hỗ trợ Radar/Boxplot/Pareto/PCA, quản lý các kỳ đã lưu và xuất CSV/Excel tổng hợp.
- **Chuyên đề — Nghiên cứu mua lại:** gộp 3 tab (*Phễu sàng lọc*, *Phân tích đối tượng*, *Kế hoạch thử nghiệm & Xuất file*) theo dõi 8.950 hồ sơ → 665 người mua một lần → 318 mã cần xác minh (tra `C15508` để xem trường hợp lệch tổng mua).
- Dữ liệu và nhật ký lưu trong `database/`. Git bỏ qua thư mục này và `data/demo/`.

Dữ liệu tự tải lên cần đúng 18 cột của [CSV mẫu](data/raw/CC%20GENERAL.csv), mã khách hàng duy nhất và mã hóa UTF-8. Có thể để trống `MINIMUM_PAYMENTS` và `CREDIT_LIMIT`. Mô hình điền các giá trị này khi dự đoán. Bảng kết quả giữ các ô trống ban đầu.

## Kiểm thử & Chất lượng mã nguồn

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check src tests views app.py
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest -q --cov=src --cov-fail-under=85
```

Xem [báo cáo kỹ thuật và UML](docs/report.md) và [slide trình bày ngoại tuyến](docs/slides.html).

## Phát biểu bài toán

Ngân hàng thu thập rất nhiều dữ liệu giao dịch thẻ tín dụng, nhưng việc phân khúc khách hàng vẫn thường dựa trên kinh nghiệm hoặc một vài tiêu chí đơn giản (tuổi, thu nhập, khu vực…). Cách làm này khó phản ánh đầy đủ hành vi chi tiêu, thói quen thanh toán và mức độ sử dụng hạn mức của từng khách hàng, dẫn đến:

- Chiến dịch marketing dàn trải, hiệu quả thấp
- Khách hàng giá trị cao chưa được chăm sóc đúng mức
- Khách hàng tiềm ẩn rủi ro tín dụng không được phát hiện sớm

Dự án hướng tới xây dựng một cách tiếp cận **dựa trên dữ liệu hành vi**, dùng mô hình phân cụm để tự động nhóm khách hàng thành các phân khúc có ý nghĩa và dễ diễn giải.

---

## Mục tiêu

- Xây dựng pipeline phân khúc khách hàng thẻ tín dụng bằng **thuật toán K-Means** (unsupervised learning).
- Làm sạch, tiền xử lý và chuẩn hóa bộ dữ liệu **CC GENERAL.csv**.
- Lựa chọn số cụm phù hợp và huấn luyện mô hình với **K = 4**.
- Diễn giải đặc trưng của từng cụm và đề xuất một số gợi ý chiến lược cho Marketing, CSKH và Quản trị rủi ro.

---

## Câu hỏi nghiên cứu

Trên cơ sở mục tiêu trên, nghiên cứu tập trung trả lời các câu hỏi:

1. Làm thế nào để phân loại khách hàng dựa trên thói quen sử dụng thẻ (credit usage) và hành vi thanh toán (payment behavior), nhằm hỗ trợ tối ưu hóa các chiến dịch marketing?
2. Đặc trưng hành vi nổi bật của từng cụm khách hàng là gì, và với mỗi cụm, chiến lược hành động phù hợp nhất đối với ngân hàng là gì?
3. Có thể đề xuất các định hướng chuyển dịch khách hàng từ những nhóm có giá trị hiện tại thấp sang các nhóm khách hàng có giá trị cao hơn hay không, qua đó gia tăng doanh thu và mức độ gắn bó trong dài hạn?

---

## Tập dữ liệu

- **Nguồn:** Bộ dữ liệu công khai `CC GENERAL.csv`
  Kaggle: https://www.kaggle.com/datasets/arjunbhasin2013/ccdata
- **Số lượng quan sát:** 8.950 khách hàng thẻ tín dụng đang hoạt động
- **Số biến đặc trưng:** 18 cột gồm mã khách hàng và 17 biến, tập trung vào:
  - Số dư và biến động số dư (BALANCE, BALANCE_FREQUENCY)
  - Giá trị và tần suất mua sắm (PURCHASES, ONEOFF_PURCHASES, INSTALLMENTS_PURCHASES, …)
  - Giá trị và tần suất ứng tiền mặt (CASH_ADVANCE, CASH_ADVANCE_FREQUENCY)
  - Hạn mức tín dụng (CREDIT_LIMIT)
  - Khoản thanh toán, thanh toán tối thiểu, tỷ lệ thanh toán (PAYMENTS, MINIMUM_PAYMENTS, PRC_FULL_PAYMENT)
  - Thời gian gắn bó với ngân hàng (TENURE)
- **Cấp độ dữ liệu:** Mỗi dòng tương ứng với **một khách hàng**, được tổng hợp trong khoảng **6 tháng gần nhất**.

---
## Sơ đồ quy trình của dự án

<img width="1024" height="559" alt="image" src="https://github.com/user-attachments/assets/0959c324-3b26-4e6b-952b-67c1cabb0acf" />

---

## Kết quả tóm tắt

Mô hình K-Means với **4 cụm** cho thấy sự khác biệt rõ rệt giữa các nhóm khách hàng về:

- Mức độ chi tiêu và tần suất sử dụng thẻ
- Hành vi ứng tiền mặt và thanh toán dư nợ
- Mức độ tiềm ẩn rủi ro tín dụng

Từ đó, có thể gợi ý các hướng chiến lược như: ưu đãi giữ chân nhóm chi tiêu cao nhưng rủi ro thấp, chương trình kích hoạt lại cho nhóm ít hoạt động, và các biện pháp kiểm soát rủi ro cho nhóm sử dụng tín dụng căng thẳng.
