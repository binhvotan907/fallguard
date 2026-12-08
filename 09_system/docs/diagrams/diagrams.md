# Sơ đồ thiết kế FallGuard (mã nguồn Mermaid)

Mỗi khối dưới đây là một sơ đồ; `render.py` tách từng khối theo tên và xuất ảnh PNG. ERD sinh tự động từ code
(`gen_erd.py` → `erd*.mmd`), không viết tay.

## pipeline_mo_hinh
```mermaid
flowchart TB
    A["Khung hình camera<br/>(RTSP / webcam)"] --> B["YOLO11-pose<br/>17 keypoint / người"]
    B --> C["Theo dõi nhiều người<br/>(IoU tracker)"]
    C --> D["43 đặc trưng nhân quả<br/>mỗi tick (vị trí, vận tốc 3 tick,<br/>gia tốc, góc thân, góc khớp)"]
    D --> E["Cửa sổ 30 tick<br/>+ 6 thống kê / đặc trưng"]
    E --> F["XGBoost<br/>xác suất ngã"]
    F --> G["Hậu xử lý<br/>ngưỡng 0,65, K-of-N 6/10,<br/>chặn mép khung"]
    G --> H{"Nghi ngã"}
    H --> I["Xác nhận tư thế 1,5 s<br/>(quy tắc K)"]
    I -->|"vẫn nằm / khuất"| J["Xác nhận té ngã<br/>→ cảnh báo"]
    I -->|"đứng / ngồi thẳng"| K["Hủy cảnh báo"]
```

## kien_truc
```mermaid
flowchart LR
    subgraph NHA["Trong nhà"]
        direction TB
        CAM["Camera IP / webcam"] --> WK["Worker<br/>YOLO-pose + XGBoost<br/>(fallcore)"]
    end
    subgraph SV["Máy chủ - Docker Compose"]
        direction TB
        API["API FastAPI<br/>+ giao diện web"]
        DB[("PostgreSQL")]
        MLF["MLflow<br/>Tracking + Registry"]
        PROM["Prometheus"]
        GRAF["Grafana"]
        API --- DB
        API --- MLF
        API -. "/metrics" .-> PROM
        PROM --> GRAF
    end
    subgraph ND["Người dùng"]
        direction TB
        WEB["Trình duyệt web"]
        APP["Ứng dụng di động"]
    end
    KG["Kaggle<br/>tái huấn luyện"]
    WK == "kết quả + keypoint<br/>(không gửi ảnh)" ==> API
    API == "WebSocket, thông báo đẩy" ==> ND
    API <-. "phản hồi / mô hình ứng viên" .-> KG
```

## trien_khai
```mermaid
flowchart TB
    subgraph HOME["Nhà người dùng"]
        C1["Camera"] --> W1["Worker trên laptop / mini PC"]
    end
    subgraph LAP["Laptop chạy Docker"]
        direction LR
        A1["api:8000"] --- P1[("db:5432")]
        A1 --- M1["mlflow:5000"]
        PR["prometheus:9090"] --> GF["grafana:3000"]
        T1["cloudflared<br/>(tunnel)"] --> A1
        RN["GitHub Actions<br/>self-hosted runner"]
    end
    CF["Cloudflare<br/>https://*.trycloudflare.com"] --> T1
    U1["Điện thoại / trình duyệt<br/>người nhà"] --> CF
    W1 -->|"localhost:8000"| A1
    GH["GitHub: CI 5 job"] -->|"job deploy"| RN
    RN -->|"sao lưu, build, thay API,<br/>kiểm tra sức khỏe, quay lui"| A1
```

## usecase
```mermaid
flowchart LR
    AD(["Quản trị viên"])
    TV(["Thành viên gia đình"])
    WK(["Worker / camera"])
    KG(["Kaggle"])
    subgraph HT["Hệ thống FallGuard"]
        U1(["Đăng nhập, quản lý tài khoản"])
        U2(["Thêm / sửa / xóa camera của mình"])
        U3(["Xem trực tiếp (khung xương)"])
        U4(["Nhận cảnh báo té ngã"])
        U5(["Xử lý cảnh báo: đang đến, đã xử lý"])
        U6(["Đánh giá té thật / báo nhầm"])
        U7(["Báo bỏ sót"])
        U8(["Mời người nhà bằng mã mời"])
        U9(["Quản lý thành viên"])
        U10(["Quản lý phiên bản mô hình, quay lại phiên bản trước"])
        U11(["Giám sát mô hình, drift, chất lượng sau khi đổi mô hình"])
        U12(["Tái huấn luyện, duyệt mô hình"])
        U13(["Kiểm thử video"])
        U14(["Xử lý sự cố vận hành"])
        U15(["Gửi heartbeat, dự đoán, cảnh báo"])
    end
    TV --- U1 & U2 & U3 & U4 & U5 & U6 & U7 & U8
    AD --- U9 & U10 & U11 & U12 & U13 & U14
    AD -. "kế thừa mọi chức năng<br/>của thành viên" .- TV
    WK --- U15
    U12 --- KG
```

## trang_thai_canh_bao
```mermaid
stateDiagram-v2
    [*] --> suspected: mô hình nghi ngã
    suspected --> confirmed: vẫn nằm sau 1,5 s
    suspected --> cancelled: đứng / ngồi thẳng
    confirmed --> acknowledged: người nhà "Tôi đang đến"
    confirmed --> confirmed: nhắc lại sau 120 s nếu chưa ai nhận
    confirmed --> resolved: tự đứng dậy / đánh giá "Báo nhầm"
    acknowledged --> resolved: "Đã xử lý", tự đứng dậy hoặc "Báo nhầm"
    cancelled --> [*]
    resolved --> [*]
    note right of resolved: đánh giá té thật / báo nhầm → dữ liệu tái huấn luyện
```

## tuan_tu_canh_bao
```mermaid
sequenceDiagram
    autonumber
    participant W as Worker
    participant A as API
    participant D as PostgreSQL
    participant R as WebSocket / Expo push
    participant N as Người nhà (web / app)
    W->>A: POST /api/worker/alerts (nghi ngã, keypoint)
    A->>D: tạo alert (suspected), alert_event
    A-->>R: alert.created
    R-->>N: hiển thị "nghi ngã"
    W->>A: POST /api/worker/alerts (xác nhận sau 1,5 s)
    A->>D: alert = confirmed
    A-->>R: alert.updated + thông báo đẩy
    R-->>N: màn hình báo động, chuông
    N->>A: POST /api/alerts/{id}/acknowledge
    A->>D: alert = acknowledged
    A-->>W: lệnh clear qua heartbeat (khi xử lý xong)
    N->>A: POST /api/alerts/{id}/verdict (té thật / báo nhầm)
    A->>D: lưu nhãn → dữ liệu phản hồi
```

## vong_mlops
```mermaid
flowchart TB
    D["Dữ liệu<br/>MCFD, Le2i, UP-Fall"] --> T["Huấn luyện + kiểm định<br/>(notebook Kaggle)"]
    T --> R["Model Registry<br/>MLflow + CSDL"]
    R -->|"production"| S["Phục vụ<br/>(worker)"]
    S --> M["Giám sát<br/>Prometheus, Grafana,<br/>drift PSI"]
    S --> F["Phản hồi người dùng<br/>té thật, báo nhầm, bỏ sót"]
    M -->|"drift kéo dài"| RT
    F -->|"đủ mẫu khó"| RT["Tái huấn luyện<br/>(kernel Kaggle)"]
    RT --> G{"Cổng chất lượng<br/>3 tiêu chí"}
    G -->|"đạt"| ST["staging"] -->|"admin duyệt"| R
    G -->|"không đạt"| X["Loại, ghi lý do"]
    F -->|"14 ngày sau khi đổi"| Q{"Chất lượng so với<br/>phiên bản trước"}
    Q -->|"giảm: admin bấm quay lại"| R
```

## cicd
```mermaid
flowchart TB
    P["git push lên main"] --> CI
    CI["<b>GitHub Actions (CI): 5 job chạy song song</b><br/>Backend: pytest - Kiểm định mô hình: MLflow pyfunc = fallcore<br/>Web: build - Mobile: typecheck - Docker: build image"]
    CI -->|"5/5 đạt"| CD
    subgraph CD["Job deploy (runner trên máy chủ)"]
        direction LR
        C1["git merge<br/>--ff-only"] --> C2["Sao lưu<br/>CSDL + media"] --> C3["Giữ image cũ<br/>:previous"] --> C4["Build<br/>image API"] --> C5["Thay<br/>container API"]
    end
    CD --> C6{"/api/health<br/>trong 120 s"}
    C6 -->|"ok"| OK["Triển khai thành công"]
    C6 -->|"lỗi"| RB["Quay lui image cũ,<br/>báo job thất bại"]
```
