# CreditSeg Analytics · Báo cáo kỹ thuật

## Bài toán và dữ liệu

Ứng dụng giúp người phân tích theo dõi tỷ trọng phân khúc thẻ tín dụng và truy xuất các mã khách hàng chuyển nhóm. Bộ [Credit Card Dataset for Clustering](https://www.kaggle.com/datasets/arjunbhasin2013/ccdata) trong dự án chỉ có một dòng cho mỗi mã. Nhóm gán tháng 01/2026 cho mẫu và mô phỏng tháng 2, tháng 3 để kiểm tra chức năng theo thời gian.

Mỗi kỳ mô phỏng xáo trộn dòng, thay 447 mã và nhân một số chỉ số tiền tệ với hệ số ngẫu nhiên có phân phối log-normal. Các khoản mua hàng của một khách hàng dùng chung hệ số. Kỳ tháng 3 lấy đầu vào từ tháng 2. Với seed 42, nhóm có thể tái tạo kịch bản bên dưới. Các thay đổi phản ánh cách tạo dữ liệu mô phỏng.

## Thiết kế hướng đối tượng

```mermaid
classDiagram
    class CreditSegError
    class ValidationError
    class ComparisonError
    class RepositoryError
    class RunNotFoundError
    CreditSegError <|-- ValidationError
    CreditSegError <|-- ComparisonError
    CreditSegError <|-- RepositoryError
    RepositoryError <|-- RunNotFoundError

    class AnalysisRepository {
        <<abstract>>
        +save(analysis)
        +list_runs()
        +load(run_id)
        +delete(run_id)
        +rule_versions()
        +save_rules(thresholds)
        +trend(version)
        +customer(code)
    }
    class ReportExporter {
        <<abstract>>
        +export(tables) bytes
    }
    AnalysisRepository <|-- SQLiteAnalysisRepository
    AnalysisRepository <|-- InMemoryAnalysisRepository
    ReportExporter <|-- CSVExporter
    ReportExporter <|-- ExcelExporter
    ExporterFactory ..> ReportExporter
    CreditSegApplication --> AnalysisRepository
    CreditSegApplication --> DataValidator
    CreditSegApplication --> AnalysisService
    CreditSegApplication --> ExporterFactory
    CustomerService --> AnalysisRepository
    AnalysisService --> SegmentationModel
    SegmentationModel *-- CreditPreprocessor
    AnalysisService ..> Analysis
    Analysis *-- Quality
    DataValidator ..> Quality
    ComparisonService ..> Analysis
    ComparisonService ..> Comparison
    TransitionAnalyzer ..> BehaviorMetrics
    CustomerScoringService ..> BehaviorMetrics
    StrategyRule <|-- ThresholdRule
    ThresholdRule <|-- GrowthWithPaymentRule
    StrategyRule <|-- DeclineRule
    RuleRegistry o-- StrategyRule
    RecommendationEngine --> RuleRegistry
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
| C1 · Mua sắm không thường xuyên | 38 | 1.380 | 94 | 5 |
| C2 · Ứng tiền mặt | 31 | 75 | 2.380 | 14 |
| C3 · Trả góp | 87 | 17 | 49 | 2.255 |

Mỗi kỳ có 8.950 mã. Có 447 mã mới và 447 mã vắng ở tháng 2. Trong 8.503 mã chung, 7.901 mã giữ nhóm và 602 mã chuyển nhóm, tương ứng **7,08%**. Ví dụ, C10039 chuyển từ C2 sang C1. Việc vắng mặt chỉ cho biết mã đó thiếu trong tệp kỳ sau.

## Diễn giải hành vi và chiến dịch

Trong mẫu gốc, C0 chiếm 24,55% số khách hàng và đóng góp 68,61% tổng giá trị mua sắm. C1 có tần suất mua sắm trung vị 0,182 so với 0,5 toàn mẫu. Trong C2, 76,21% mã có giá trị mua sắm bằng 0. C3 có trung vị mua sắm trả góp 339,69. Các kết quả này gợi ý bốn hướng thử nghiệm lần lượt là duy trì khách hàng, kích hoạt mua sắm, hỗ trợ theo dõi thanh toán và ưu đãi đối tác trả góp.

Khi so sánh tháng 1 và tháng 2 mô phỏng, 94 trong 1.517 khách hàng chung xuất phát từ C1 chuyển sang C2, tương ứng 6,20%. Trung vị mức thay đổi dư nợ của 94 mã này là +402,19. Bảng luồng xếp hạng đặc trưng theo trị tuyệt đối của trung vị chênh lệch chia cho độ lệch chuẩn trên mẫu gốc. Các chỉ số này mô tả sự thay đổi đồng thời. Phép chiếu PCA dùng chỉ số hành vi đã biến đổi log1p và chuẩn hóa riêng trong kỳ để minh họa độ phân tán.

### Ba thang điểm thử nghiệm

Mỗi biến quy về hạng phần trăm trên tệp gốc theo công thức 100 × (số giá trị nhỏ hơn + một nửa số giá trị bằng nhau) / số quan sát hợp lệ. Áp dụng trọng số sau rồi làm tròn điểm đến hai chữ số thập phân.

| Điểm | Thành phần |
|---|---|
| Chi tiêu | 40% mua sắm, 35% tần suất mua, 25% số giao dịch mua |
| Gắn kết | 50% tần suất mua, 20% tần suất trả góp, 30% số giao dịch mua |
| Thanh toán | 40% tỷ lệ trả đủ, 35% thanh toán trên mức tối thiểu, 25% hạng đảo chiều sử dụng hạn mức |

Thiếu thành phần thì điểm tương ứng để trống. Các tỷ lệ dùng số liệu quan sát, loại mẫu số bằng 0. Thang điểm thanh toán chưa được kiểm định bằng dữ liệu quá hạn.

### Ưu tiên hành động

Ứng dụng xét các luật theo thứ tự R04, R03, R06, R08, R01, R02, R05, R07. Mỗi mã có tối đa một đề xuất ưu tiên. Các đề xuất khác vẫn có trong báo cáo để giải thích. KPI là tiêu chí cần đo trong thử nghiệm tương lai.

Ví dụ C10039 ở tháng 2 mô phỏng có tần suất mua sắm 8,33% và thanh toán bằng 34,98% mức tối thiểu. Với V0, R04 nhắc kiểm tra thanh toán đứng trước R02 kích hoạt giao dịch. Chi tiêu tăng 104,17% nhưng thanh toán giảm 42,05%, nên R07 chưa kích hoạt. R07 yêu cầu thanh toán kỳ trước dương và kỳ sau ít nhất bằng kỳ trước.

V0 sử dụng ngưỡng mặc định trong mã. SQLite lưu các cấu hình tùy chỉnh riêng trong bảng `rule_versions`. Các trang chiến dịch, hồ sơ và báo cáo lấy lần lưu cuối của tháng gần nhất trước kỳ đang xem, cùng phiên bản mô hình. R08 cần cùng mã trong ba tháng lịch liên tiếp. Trang so sánh chỉ xét hai kỳ được chọn. Khi có nhiều lần phân tích cùng tháng, nên kiểm tra tên kỳ đối chiếu trước khi diễn giải.

## Cách đọc báo cáo cho người ra quyết định

Ở trang Tổng quan, hai thanh trên cùng một hàng cho biết nhóm đó chiếm bao nhiêu phần trăm khách hàng và đóng góp bao nhiêu phần trăm tổng chi tiêu. Chia tỷ trọng chi tiêu cho tỷ trọng khách hàng sẽ ra mức chi bình quân của nhóm so với bình quân toàn kỳ. Nhãn và số liệu nằm cạnh nhau để người đọc có thể so sánh trực tiếp. [Hướng dẫn trình bày của ONS](https://service-manual.ons.gov.uk/data-visualisation/guidance/principles) và [hướng dẫn về biểu đồ dễ tiếp cận](https://analysisfunction.civilservice.gov.uk/policy-store/data-visualisation-charts/).

Trang Marketing xếp các mục tiêu theo số khách hàng được ưu tiên. Trong từng mục tiêu, ứng dụng chọn phân khúc có nhiều mã được ưu tiên nhất để đề xuất thử nghiệm. Tỷ lệ trong thẻ đề xuất dùng tổng khách hàng của phân khúc làm mẫu số. Biểu đồ bên cạnh dùng số người được ưu tiên cho chiến dịch làm mẫu số. Với R04 cần đối chiếu sao kê và hạn thanh toán trước khi xác định đối tượng thực sự cần nhắc.

Để kiểm chứng, nhóm cần chọn trước chỉ số, thời gian đo và phân bổ ngẫu nhiên các khách hàng đủ điều kiện vào nhóm nhận thông điệp mới hoặc nhóm tiếp tục cách chăm sóc hiện tại. Đánh giá chênh lệch chỉ số cùng kỳ và độ bất định trước khi mở rộng. [Hướng dẫn thử nghiệm A/B của GOV.UK](https://www.gov.uk/guidance/ab-testing-comparative-studies).

## Kiểm chứng và giới hạn

Bài kiểm thử hồi quy so sánh mã băm của toàn bộ chuỗi nhãn theo thứ tự tệp mẫu với kết quả từ ứng dụng ban đầu. Hai chuỗi khớp trên 8.950 dòng. Phép thử đo tính nhất quán khi chuyển ứng dụng. Để đánh giá hiệu quả tiếp thị cần dữ liệu các kỳ thực tế và kết quả chiến dịch.

Pytest kiểm tra dữ liệu lỗi, tập mã giao nhau một phần hoặc rỗng, hoàn tác giao dịch, các ngưỡng luật, điểm hành vi, xuất báo cáo và giao diện qua Streamlit AppTest. Lệnh trong README đặt ngưỡng bao phủ 85% cho mã trong `src/`.
