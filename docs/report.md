# CreditSeg Analytics · Báo cáo kỹ thuật

## Bài toán và dữ liệu

Ứng dụng giúp người phân tích theo dõi tỷ trọng phân khúc thẻ tín dụng và truy xuất các mã khách hàng chuyển nhóm. Bộ [Credit Card Dataset for Clustering](https://www.kaggle.com/datasets/arjunbhasin2013/ccdata) trong dự án chỉ có một dòng cho mỗi mã. Nhóm gán tháng 01/2026 cho mẫu và mô phỏng tháng 2, tháng 3 để kiểm tra chức năng theo thời gian.

Mỗi kỳ mô phỏng xáo trộn dòng, thay 447 mã và nhân một số chỉ số tiền tệ với hệ số ngẫu nhiên có phân phối log-normal. Các khoản mua hàng của một khách hàng dùng chung hệ số. Kỳ tháng 3 lấy đầu vào từ tháng 2. Với seed 42, nhóm có thể tái tạo kịch bản bên dưới. Các thay đổi phản ánh cách tạo dữ liệu mô phỏng.

## Thiết kế hướng đối tượng

```mermaid
classDiagram
    class AnalysisRepository {
        <<abstract>>
        +save(analysis)
        +list_runs()
        +load(run_id)
        +delete(run_id)
    }
    class ReportExporter {
        <<abstract>>
        +export(tables) bytes
    }
    AnalysisRepository <|-- SQLiteAnalysisRepository
    ReportExporter <|-- CSVExporter
    ReportExporter <|-- ExcelExporter
    CustomerService --> SQLiteAnalysisRepository
    AnalysisService --> SegmentationModel
    SegmentationModel *-- CreditPreprocessor
    AnalysisService ..> Analysis
    Analysis *-- Quality
    DataValidator ..> Quality
    SQLiteAnalysisRepository ..> Analysis
    ComparisonService ..> Analysis
    ComparisonService ..> Comparison
```

Các màn hình trong `views/` thu thập lựa chọn của người dùng. `DataValidator` đọc CSV dưới dạng chuỗi để giữ số 0 đầu mã, kiểm tra tên cột, ép kiểu số và từ chối dữ liệu sai miền bằng `ValidationError`. Mẫu có 313 ô thiếu thanh toán tối thiểu và một ô thiếu hạn mức. Bộ tiền xử lý dùng KNN và trung vị đã học để điền khi dự đoán. Ứng dụng báo riêng các dòng dư nợ vượt hạn mức và tần suất ứng tiền lớn hơn 1.

`AnalysisService` gọi mô hình K-Means 4 cụm đã đóng gói. Mã SHA-256 của tệp mô hình xác định phiên bản. Các lớp dữ liệu gom kết quả, thống kê chất lượng và ma trận chuyển nhóm. Decorator `timed` ghi thời gian xử lý và lỗi. Hai lớp xuất báo cáo cùng thực hiện phương thức `export`, trả về dữ liệu nhị phân để Streamlit tải xuống.

## Lưu trữ

```mermaid
erDiagram
    ANALYSES ||--|{ CUSTOMER_RESULTS : contains
    ANALYSES ||--|{ CLUSTER_STATS : summarizes
    ANALYSES ||--|| DATA_QUALITY : validates
    ANALYSES {
        int id PK
        text name
        text period
        text model_version
        int total_customers
        text created_at
    }
    CUSTOMER_RESULTS {
        int analysis_id PK,FK
        text customer_id PK
        int cluster
        text persona
        text features_json
    }
    CLUSTER_STATS {
        int analysis_id PK,FK
        int cluster PK
        int customer_count
        real percentage
        text metrics_json
    }
    DATA_QUALITY {
        int analysis_id PK,FK
        int missing_count
        int duplicate_count
        text report_json
    }
```

Mỗi lần lưu dùng một giao dịch SQLite. Context manager hoàn tác khi có lỗi và đóng kết nối sau khi xử lý. Khóa ghép chặn mã trùng trong cùng lần lưu. Chỉ mục theo mã hỗ trợ tra cứu hồ sơ. Khi người dùng xác nhận xóa, khóa ngoại xóa các dòng liên quan. Mỗi lần lưu có ID riêng, kể cả khi hai lần thuộc cùng tháng.

## Đối chiếu hai kỳ

Ứng dụng cho chọn hai tháng khác nhau dùng cùng phiên bản mô hình. Phép ghép ngoài theo mã giữ lại cả khách hàng chỉ xuất hiện trong một kỳ. Ma trận 4 × 4 chỉ đếm mã chung. Hàng biểu thị nhóm cũ, cột biểu thị nhóm mới. Tổng đường chéo là số mã giữ nhóm. Tỷ trọng từng nhóm dùng tổng khách hàng của riêng kỳ đó.

| Tháng 1 sang tháng 2 mô phỏng | C0 | C1 | C2 | C3 |
|---|---:|---:|---:|---:|
| C0 · Chi tiêu cao | 1.886 | 81 | 35 | 76 |
| C1 · Thường xuyên | 38 | 1.380 | 94 | 5 |
| C2 · Ứng tiền mặt | 31 | 75 | 2.380 | 14 |
| C3 · Trả góp | 87 | 17 | 49 | 2.255 |

Mỗi kỳ có 8.950 mã. Có 447 mã mới và 447 mã vắng ở tháng 2. Trong 8.503 mã chung, 7.901 mã giữ nhóm và 602 mã chuyển nhóm, tương ứng **7,08%**. Ví dụ, C10039 chuyển từ C2 sang C1. Việc vắng mặt chỉ cho biết mã đó thiếu trong tệp kỳ sau.

## Kiểm chứng và giới hạn

Bài kiểm thử hồi quy so sánh mã băm của toàn bộ chuỗi nhãn theo thứ tự tệp mẫu với kết quả từ ứng dụng ban đầu. Hai chuỗi khớp trên 8.950 dòng. Phép thử đo tính nhất quán khi chuyển ứng dụng. Để đánh giá hiệu quả tiếp thị cần dữ liệu các kỳ thực tế và kết quả chiến dịch.

Pytest kiểm tra dữ liệu lỗi, tập mã giao nhau một phần hoặc rỗng, lưu và mở lại lịch sử, hoàn tác giao dịch, xuất báo cáo và thao tác giao diện qua Streamlit AppTest. Lệnh trong README đặt ngưỡng bao phủ 80% cho mã trong `src/`. Kịch bản trình bày dùng tệp lỗi trước, sau đó mở hai kỳ, tra C10039, xuất Excel và truy vấn lại lịch sử.
