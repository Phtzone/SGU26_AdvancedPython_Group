# CreditSeg · Đề xuất thử nghiệm mua lại

## Quyết định cần trình bày

**Có nên thử một lời nhắc thanh toán hóa đơn thường ngày với người chỉ mua một lần trong kỳ quan sát?** Đề xuất kiểm chứng giả thuyết này trước khi mở rộng. Kết quả nghiên cứu trên 8.950 hồ sơ gốc cho ra 318 mã cần xem xét. Đây là lựa chọn thử nghiệm của nhóm, chưa có số đo phản hồi hay doanh thu tăng thêm.

Mở [notebook đã chạy](../notebooks/01_chien_luoc_mua_lai.ipynb) để kiểm tra các phép tính. Mọi con số dưới đây thuộc tệp gốc. Các tháng mô phỏng chỉ dùng để trình diễn luồng phần mềm.

## Vì sao cần đổi hướng?

| Vấn đề trong dự án hiện tại | Quyết định thiết kế |
|---|---|
| Trang tổng quan có thể đặt phát hiện về nhóm chi tiêu cao cạnh đề xuất nhắc thanh toán cho nhóm ứng tiền. Hai kết quả dùng hai tiêu chí xếp hạng khác nhau. | Chọn một mục tiêu trước. Dùng đúng một tập khách hàng từ tiêu đề đến danh sách xuất. |
| R02 chọn 528 người sau khi xếp ưu tiên. Chỉ 251 trong số này có đủ hai tỷ lệ, phát sinh mua và mua đúng một lần. | Chọn theo giao dịch thực tế rồi phân tích cơ cấu từng nhóm. R02 cũ phục vụ mục tiêu kích hoạt rộng hơn. |
| Notebook cũ đặt tên C0 là nhóm chi tiêu cao và trả đủ. Chỉ 17,61% C0 đạt ngưỡng trả đủ mà notebook dùng. | Gọi C0 là nhóm chi tiêu cao. Tránh suy ra lịch sử thanh toán của một người từ nhãn nhóm. |
| Bốn cụm được ấn định cho Marketing. Chỉ số chọn số cụm không đồng thuận. | Giữ bốn cụm để mô tả, phân tầng khi thử nghiệm và kiểm tra người bị bỏ sót. |
| Dữ liệu gốc chỉ có một lần quan sát. Script mô phỏng thay đổi nhiều khoản tiền và mã khách hàng nhưng giữ tần suất và số lần mua của từng dòng. | Chỉ trình bày chuyển nhóm mô phỏng trong phần minh họa. Muốn đo mua lại phải có giao dịch sau ngày phân nhánh. |

## Từ 8.950 hồ sơ đến 318 mã

| Điều kiện áp dụng nối tiếp | Còn lại | Loại ở bước này |
|---|---:|---:|
| Có đúng một giao dịch mua và giá trị mua dương | 665 | 8.285 |
| Tần suất mua lớn hơn 0 và dưới 20% | 663 | 2 |
| Tính được tỷ lệ thanh toán và tỷ lệ sử dụng hạn mức | 602 | 61 |
| Thanh toán tổng hợp đạt ít nhất mức tối thiểu trong tệp | 408 | 194 |
| Dư nợ bằng hoặc dưới 80% hạn mức | 368 | 40 |
| Tổng mua khớp hai thành phần với sai lệch tối đa 0,01 | 367 | 1 |
| Giữ riêng các mã đã ưu tiên cho chương trình trả góp R05 | **318** | **49** |

Các ngưỡng kế thừa quy ước phân luồng V0 để dễ đối chiếu. Chưa có dữ liệu để tối ưu ngưỡng theo phản hồi. Tại tần suất dưới 20%, nếu đổi giới hạn sử dụng từ 70% sang 90%, số mã sơ bộ thay đổi từ 340 lên 394. Số tiền tổng hợp không xác định được việc trả đúng hạn.

Trong 318 mã, **251 thuộc nhóm mua sắm không thường xuyên và 67 nằm ngoài nhóm này**. Nếu áp điều kiện C1 ngay từ đầu, nhóm sẽ bỏ qua 21,1% danh sách cuối. Khác biệt này chỉ cho thấy độ bao phủ của tiêu chí.

## Bản trình bày đề xuất trên Streamlit

1. **Quyết định.** Hiện nguồn, kỳ, câu hỏi và số hồ sơ cần xem xét. Với tệp gốc, tiêu đề là “318 khách hàng có thể tham gia nghiên cứu mua lại”. Một biểu đồ thanh ngang ghi trực tiếp số còn lại qua các bước. Cho mở lý do loại và các trường thiếu.
2. **Bằng chứng.** So sánh 251 mã trong C1 với 67 mã ngoài C1 bằng một thanh chia hai phần. Hiện tên nhóm bằng tiếng Việt. Cho phép kiểm tra từng mã và lý do chọn. Đặt các thước đo mô hình, biểu đồ PCA và công thức trong phần phương pháp.
3. **Kiểm chứng.** Trình bày thông điệp, nhóm đối chứng, chỉ số, thời gian đo và dữ liệu còn thiếu. Chỉ xuất các mã đúng với bộ lọc đang xem. Tách nhập dữ liệu, cấu hình luật, lịch sử và mô phỏng khỏi luồng thuyết trình.

## Cách đánh giá thử nghiệm

Trước khi chạy, xác minh giao dịch, quyền liên hệ và lịch chiến dịch. Tạm dừng thông điệp R02 cũ cho cả hai nhánh. Chia ngẫu nhiên theo phân khúc, giữ cùng điều kiện chăm sóc, chỉ thay đổi việc gửi thông điệp mới. Chốt trước tỷ lệ mua lại nền, mức cải thiện đáng quan tâm và cỡ mẫu. Nếu chưa đủ người, bổ sung kỳ tuyển mẫu trước khi kết luận.

**Chỉ số chính** là số khách có thêm ít nhất một giao dịch mua hợp lệ trong 30 ngày chia cho tổng số khách đã phân vào từng nhánh. So sánh chênh lệch điểm phần trăm và khoảng tin cậy. Ghi nhận chi phí và tỷ lệ từ chối liên hệ. Cần mã khách, nhánh thử nghiệm, thời điểm phân nhánh, nhật ký gửi và giao dịch có ngày, trạng thái hoàn/hủy. Chỉ đưa ra quyết định mở rộng khi có kết quả đo.

## Kiểm tra bản triển khai

1. [Hàm sàng lọc](../src/services/repurchase.py) dùng chung cho notebook, báo cáo, danh sách và Excel. [Bộ kiểm thử](../tests/test_repurchase.py) đối chiếu số lượng ở từng bước, thiếu dữ liệu, trùng chiến dịch, ngưỡng biên và mã trong tệp xuất.
2. Chuyển qua Tổng quan kinh doanh, Phân tích khách hàng và Chiến lược Marketing. Đổi nguồn ở đầu trang để tính lại kết quả. Quản lý dữ liệu tập hợp các công cụ nhập, lưu, mô phỏng và phân tích mở rộng.
3. Kiểm thử với người chưa biết K-Means. Sau một phút, họ cần nói được định thử gì, vì sao chọn những khách hàng này và khi nào biết kết quả. Nếu còn phải giải thích mã cụm hoặc đoán mẫu số, sửa báo cáo trước khi bổ sung tính năng.
