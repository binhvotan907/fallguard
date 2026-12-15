<div align="center">

# FallGuard

### Xây dựng hệ thống MLOps phát hiện té ngã qua camera quan sát

**Khóa luận tốt nghiệp ngành Khoa học Dữ liệu, Trường Đại học Công nghiệp TP.HCM (IUH), 2026**

[![FallGuard CI](https://github.com/binhvotan907/fallguard/actions/workflows/fallguard-ci.yml/badge.svg)](https://github.com/binhvotan907/fallguard/actions/workflows/fallguard-ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_19-149ECA?logo=react&logoColor=white)
![Expo](https://img.shields.io/badge/Expo_SDK_58-000020?logo=expo&logoColor=white)
![MLflow](https://img.shields.io/badge/MLflow_3.17-0194E2?logo=mlflow&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)

</div>

FallGuard phát hiện té ngã từ camera gia đình, báo tức thời tới người nhà qua web và ứng dụng di động, và tự cải tiến mô hình từ phản hồi của người dùng. Hình ảnh không rời khỏi nhà: máy xử lý camera chỉ gửi khung xương, xác suất và sự kiện lên máy chủ.

Đề tài gồm hai phần gắn liền nhau:

1. **Mô hình phát hiện té ngã** trên khung xương tư thế: YOLO11m-pose, 43 đặc trưng nhân quả, XGBoost và hậu xử lý xác nhận tư thế, được đánh giá nghiêm ngặt trên bốn bộ dữ liệu mô hình chưa từng học.
2. **Hệ thống MLOps hoàn chỉnh** đưa mô hình vào vận hành: registry, giám sát trôi dữ liệu, vòng phản hồi, tái huấn luyện có cổng chất lượng và CI/CD.

## Mục lục

- [Thông tin khóa luận](#thông-tin-khóa-luận)
- [Kết quả chính](#kết-quả-chính)
- [Mô hình phát hiện té ngã](#mô-hình-phát-hiện-té-ngã)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Vòng MLOps](#vòng-mlops)
- [Chức năng](#chức-năng)
- [Giao diện](#giao-diện)
- [Công nghệ](#công-nghệ)
- [Cấu trúc repo](#cấu-trúc-repo)
- [Cài đặt và chạy](#cài-đặt-và-chạy)
- [Kiểm thử và CI/CD](#kiểm-thử-và-cicd)
- [Dữ liệu và thực nghiệm](#dữ-liệu-và-thực-nghiệm)
- [Công trình công bố](#công-trình-công-bố)
- [Tác giả](#tác-giả)

## Thông tin khóa luận

| | |
|---|---|
| Đề tài | Xây dựng hệ thống MLOps phát hiện té ngã qua camera quan sát |
| Sinh viên thực hiện | Võ Tấn Bình, Nguyễn Phạm Chí Bảo |
| Giảng viên hướng dẫn | TS. Bùi Thanh Hùng |
| Ngành | Khoa học Dữ liệu, Khoa Công nghệ Thông tin |
| Trường | Trường Đại học Công nghiệp TP.HCM (IUH) |
| Năm | 2026 |

## Kết quả chính

**Mô hình** (đánh giá chia theo kịch bản, dự đoán liên tục mọi cửa sổ):

| Đánh giá | Kết quả |
|---|---|
| MCFD, 5 fold chia theo kịch bản, tập kiểm định | PR-AUC 0,720 (trung bình 2 seed), so với 0,385 của mô hình cơ sở STFT + 1D-CNN |
| So sánh 4 họ mô hình trên dự đoán ngoài mẫu (OOF) | XGBoost dẫn đầu: PR-AUC 0,656, nhanh nhất (0,53 ms mỗi cửa sổ); GRU 0,615, LSTM 0,590, Random Forest 0,631 |
| **Kiểm tra ngoài trên 4 bộ chưa từng học** (Le2i hai cảnh Lecture room, Office; UP-Fall camera 1, 2; URFD) | **Phát hiện 338/357 cú ngã (94,7%), báo nhầm 27/424 video sinh hoạt (6,4%)** |
| Hậu xử lý (vận tốc 3 bước, xác nhận tư thế 1,5 s, quy tắc K) | Báo nhầm giảm 59% (66 còn 27) mà không mất cú ngã nào |
| Sửa lỗi chọn người trên camera chính diện (UP-Fall camera 2) | Phát hiện tăng từ 69/149 (46,3%) lên 141/149 (94,6%), không cần đổi mô hình |

Kết quả theo từng bộ dữ liệu ngoài:

| Bộ dữ liệu | Cú ngã được phát hiện | Video sinh hoạt bị báo nhầm |
|---|---|---|
| Le2i (Lecture room, Office) | 29/31 | 0/29 |
| UP-Fall camera 1 | 140/150 | 13/177 |
| UP-Fall camera 2 | 142/149 | 4/178 |
| URFD | 27/27 | 10/40 |
| **Tổng** | **338/357** | **27/424** |

**Hệ thống** (đo khi chạy thật trên laptop Intel Core i7-1360P, không GPU rời):

| Chỉ số | Kết quả |
|---|---|
| Tốc độ ước lượng tư thế | khoảng 8 khung hình mỗi giây (OpenVINO, ảnh 640) |
| Độ trễ cảnh báo | trung vị 2,2 s sau lúc ngã (đã gồm 1,5 s xác nhận tư thế); sự kiện qua Internet khoảng 0,3 s |
| Kiểm thử | 69/69 ca kiểm thử chức năng đạt; 27 ca pytest chạy tự động trên GitHub Actions |
| Giám sát trôi dữ liệu (PSI) | 40/40 cửa sổ cùng miền được đánh giá ổn định, 20/20 cửa sổ khác miền được nhận ra là drift |
| Tái huấn luyện từ phản hồi (2 job mô phỏng) | Cả hai qua cổng chất lượng: báo nhầm trên nửa tập giữ riêng giảm 11, 8, rồi 7 trên 130 video; phát hiện 101 lên 102 trên 109 cú ngã |
| Triển khai CD | khoảng 65 s; tự quay về bản cũ sau 120 s nếu bản mới lỗi |

## Mô hình phát hiện té ngã

<p align="center"><img src="09_system/docs/images/pipeline_mo_hinh.png" alt="Pipeline mô hình phát hiện té ngã" width="900"></p>

- **Khung xương:** YOLO11m-pose cho 17 khớp COCO của từng người; bộ theo dõi ghép theo IoU để mỗi người có một định danh ổn định.
- **Đặc trưng:** 43 đặc trưng nhân quả (chỉ dùng hiện tại và quá khứ) trên trung điểm các cặp khớp thân: vị trí, vận tốc 3 bước, gia tốc, góc thân, hình dáng, góc khớp. Cửa sổ 30 bước (khoảng 1 s) được tóm tắt thành vector 258 chiều.
- **Phân loại:** XGBoost 537 cây, trọng số mẫu cho lớp ngã hiếm (chỉ 8,8% cửa sổ), ngưỡng 0,65 chọn trên tập kiểm định.
- **Hậu xử lý:** K-of-N 6/10, chặn mép khung hình, theo dõi mọi người, giữ trạng thái đã ngã, và xác nhận tư thế 1,5 s (người vẫn nằm mới báo, ngồi xuống nhanh thì tự hủy).
- **Một mã nguồn dùng chung:** toàn bộ pipeline nằm trong [`06_demo/fallcore.py`](06_demo/fallcore.py), dùng chung cho notebook huấn luyện, worker và bước kiểm định mô hình trong CI, nên mô hình lúc huấn luyện và lúc chạy thật là một.

## Kiến trúc hệ thống

<p align="center"><img src="09_system/docs/images/kien_truc.png" alt="Kiến trúc hệ thống FallGuard" width="900"></p>

| Khu vực | Thành phần |
|---|---|
| Trong nhà | Camera (RTSP, HTTP, webcam) và **worker**: chạy YOLO11m-pose và mô hình tại chỗ, mỗi camera một luồng, tự kết nối lại khi camera mất tín hiệu |
| Máy chủ (Docker Compose) | **API FastAPI** (85 endpoint REST, WebSocket, phục vụ giao diện web), **PostgreSQL** (15 bảng), **MLflow**, **Prometheus**, **Grafana**; ra Internet qua **Cloudflare Tunnel**, không cần tên miền hay mở cổng |
| Người dùng | **Web** (React, Ant Design) và **ứng dụng di động** (React Native, Expo) cho iOS và Android |
| Dịch vụ ngoài | **Kaggle** chạy kernel tái huấn luyện; **GitHub Actions** chạy CI và điều khiển CD |

## Vòng MLOps

<p align="center"><img src="09_system/docs/images/vong_mlops.png" alt="Vòng MLOps của FallGuard" width="900"></p>

1. **Registry:** mô hình được đăng ký vào cơ sở dữ liệu và MLflow Model Registry (`fall-detector`), đồng bộ hai chiều qua alias `production` và `staging`. Worker tự nạp bản production, không cần khởi động lại.
2. **Giám sát:** FPS, độ trễ, tỉ lệ dự đoán ngã theo camera; trôi dữ liệu đo bằng PSI trên 43 đặc trưng so với phân bố tham chiếu đóng gói trong mô hình; 7 loại sự cố vận hành tự mở và tự đóng.
3. **Phản hồi:** người nhà đánh giá "Té ngã thật", "Báo nhầm" hoặc báo bỏ sót; mỗi phản hồi lưu kèm đoạn khung xương 15 s quanh cú ngã thành một mẫu huấn luyện có nhãn.
4. **Tái huấn luyện:** khi đủ số phản hồi mới (ngưỡng do quản trị viên đặt), hệ thống đẩy dữ liệu lên Kaggle và chạy kernel dùng đúng mã huấn luyện của đề tài.
5. **Cổng chất lượng:** chấm trên nửa tập giữ riêng cố định (109 cú ngã, 130 video sinh hoạt), mô hình mới phải đạt cả ba tiêu chí: PR-AUC kiểm định cao hơn, phát hiện không giảm, báo nhầm không tăng. Mô hình vào staging và **chỉ quản trị viên mới đưa lên production**.
6. **Theo dõi sau khi đổi mô hình:** trong 14 ngày, so sánh báo nhầm mỗi giờ và tỉ lệ bỏ sót với phiên bản trước; chất lượng giảm thì mở sự cố kèm nút quay lại.

Mã nguồn và mô hình đi hai luồng tách biệt: mã nguồn qua CI/CD, mô hình qua registry, nên đổi mô hình không cần triển khai lại hệ thống.

## Chức năng

**Quản trị viên** (bên vận hành hệ thống):

- Tổng quan toàn hệ thống, giám sát trực tiếp mọi camera, lịch sử cảnh báo, xuất báo cáo CSV.
- Quản lý camera và cấu hình phát hiện riêng từng camera (ngưỡng, thời gian xác nhận, chế độ riêng tư).
- Tạo tài khoản thành viên gia đình và gán camera, hoặc gửi mã mời có QR (hạn 7 ngày, thu hồi được).
- Nhóm MLOps: giám sát mô hình và trôi dữ liệu, phiên bản mô hình (duyệt, quay lại), kiểm thử mô hình trên video, tái huấn luyện.
- Nhật ký hệ thống ghi lại mọi thao tác.

**Thành viên gia đình:**

- Trang chủ với các camera của gia đình, xem trực tiếp (chế độ riêng tư chỉ hiện khung xương).
- Nhận báo động: chuông, rung và màn hình toàn phần trên ứng dụng, thông báo đẩy khi ứng dụng tắt; bấm "Tôi đang đến" để cả nhà biết đã có người xử lý; sau 120 s chưa ai nhận thì hệ thống báo lại.
- Xem lại đoạn khung xương quanh cú ngã, đánh giá cảnh báo, báo bỏ sót.
- Tự thêm camera của nhà mình (chỉ camera thật), mời thêm người thân.

## Giao diện

| Tổng quan của quản trị viên | Chi tiết cảnh báo và phát lại khung xương |
|---|---|
| <img src="09_system/docs/images/web_tong_quan.png" alt="Trang tổng quan" width="440"> | <img src="09_system/docs/images/web_chi_tiet_canh_bao.png" alt="Chi tiết cảnh báo" width="440"> |

<p align="center"><img src="09_system/docs/images/ung_dung_di_dong.png" alt="Ứng dụng di động" width="900"><br><em>Ứng dụng di động: trang chủ gia đình, báo động té ngã, danh sách cảnh báo, đăng ký bằng mã mời</em></p>

## Công nghệ

| Lớp | Công nghệ |
|---|---|
| Thị giác máy tính và mô hình | Ultralytics YOLO11m-pose 8.3.40, OpenVINO, XGBoost 2.1.4, NumPy |
| Backend | Python, FastAPI, SQLAlchemy 2, Pydantic 2, WebSocket |
| Cơ sở dữ liệu | PostgreSQL 16 (SQLite khi phát triển) |
| Web | React 19, TypeScript, Vite, Ant Design 5, TanStack Query, Recharts |
| Di động | React Native 0.88, Expo SDK 58, Expo Notifications |
| MLOps | MLflow 3.17.2 (Tracking, Model Registry, pyfunc), Kaggle (dataset có phiên bản, kernel tái huấn luyện) |
| Giám sát | Prometheus 2.55.1 (6 luật cảnh báo), Grafana 11.3.1 (dashboard dựng sẵn) |
| Triển khai | Docker Compose, Cloudflare Tunnel, GitHub Actions (CI trên máy chủ GitHub, CD qua self-hosted runner) |

## Cấu trúc repo

Repo chứa mã nguồn, gói mô hình nhỏ cần cho kiểm thử và các notebook thực nghiệm. Dữ liệu, video và báo cáo không đưa lên.

```
.
├── .github/workflows/fallguard-ci.yml   CI/CD: 5 job kiểm tra và job triển khai
├── 03_notebooks/                        notebook thực nghiệm chạy trên Kaggle (giữ nguyên output)
├── 05_models/                           gói mô hình (deployed: đang chạy; archive: lịch sử registry)
├── 06_demo/
│   └── fallcore.py                      lõi phát hiện dùng chung cho huấn luyện, worker và CI
└── 09_system/                           hệ thống FallGuard
    ├── backend/                         API FastAPI, cơ sở dữ liệu, tác vụ nền, 27 ca pytest
    ├── worker/                          đọc camera, chạy mô hình, gửi kết quả lên API
    ├── web/                             giao diện web (React)
    ├── mobile/                          ứng dụng di động (Expo React Native)
    ├── mlops/                           MLflow, kernel tái huấn luyện, mô phỏng phản hồi
    ├── deploy/                          Prometheus, Grafana, CD, sao lưu, Cloudflare Tunnel
    ├── docs/                            sơ đồ kiến trúc, ERD, hình ảnh
    └── docker-compose.yml
```

Tài liệu chi tiết từng phần: [03_notebooks/README.md](03_notebooks/README.md) (notebook thực nghiệm), [09_system/README.md](09_system/README.md) (hệ thống), [09_system/mlops/README.md](09_system/mlops/README.md) (MLflow và tái huấn luyện), [09_system/mobile/README.md](09_system/mobile/README.md) (ứng dụng di động), [05_models/README.md](05_models/README.md) (gói mô hình).

## Cài đặt và chạy

Yêu cầu: Docker Desktop, Python 3.12, Node.js 22. Không cần GPU.

**1. Máy chủ (API, web, cơ sở dữ liệu, MLflow, Prometheus, Grafana):**

```bash
cd 09_system
cp .env.example .env                              # đổi FG_SECRET_KEY, FG_WORKER_TOKEN
docker compose --profile monitoring up -d --build
```

| Dịch vụ | Địa chỉ |
|---|---|
| Web và API | http://localhost:8000 (tài liệu API: `/docs`) |
| MLflow | http://localhost:5000 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |

Lần chạy đầu, hệ thống tự tạo tài khoản quản trị viên theo `FG_FIRST_ADMIN_EMAIL` và `FG_FIRST_ADMIN_PASSWORD` trong `.env`; hãy đặt mật khẩu riêng trước khi đưa hệ thống ra Internet.

**2. Worker** (máy có camera, chạy ngoài Docker để dùng webcam và OpenVINO). Thêm camera trên web trước, rồi chạy:

```bash
cd 09_system/worker
python -m fallguard_worker --api http://localhost:8000 --token <FG_WORKER_TOKEN>
```

Mô hình tư thế YOLO11m-pose (bản OpenVINO) không kèm trong repo, cần tải riêng vào `05_models/pose/`.

**3. Ứng dụng di động:**

```bash
cd 09_system/mobile
npm install
npx expo start            # quét mã QR bằng Expo Go
```

**Chạy online từ laptop** (Windows, Docker Desktop đang chạy): `09_system/chay_online.bat` khởi động các container, Cloudflare Tunnel và runner CD, in ra địa chỉ `https://...trycloudflare.com` để dùng từ điện thoại; `chay_worker.bat` bật worker; `tat_online.bat` tắt hệ thống và giữ dữ liệu.

## Kiểm thử và CI/CD

```bash
cd 09_system/backend && python -m pytest -q            # 27 ca kiểm thử tự động
python 09_system/mlops/mlflow/check_pyfunc.py          # mô hình nạp qua MLflow cho kết quả trùng với fallcore
```

Mỗi lần đẩy mã lên `main`, GitHub Actions chạy song song 5 job:

| Job | Nội dung |
|---|---|
| Backend | 27 ca pytest: luồng camera đến cảnh báo, phân quyền, registry, drift, phản hồi, cổng chất lượng, tái huấn luyện tự động |
| Kiểm định mô hình | gói mô hình nạp qua MLflow pyfunc phải cho xác suất trùng tuyệt đối với fallcore |
| Web | build giao diện web |
| Mobile | kiểm tra kiểu TypeScript |
| Docker | build image API |

Đạt hết thì job **deploy** chạy trên laptop qua self-hosted runner: sao lưu dữ liệu, build bản mới, thay container API, kiểm tra `/api/health`; bản mới lỗi thì tự quay về image cũ.

## Dữ liệu và thực nghiệm

| Bộ dữ liệu | Vai trò |
|---|---|
| MCFD (Multiple Cameras Fall Dataset), 24 kịch bản, 8 camera | Huấn luyện chính, chia 5 fold theo kịch bản |
| Le2i, hai cảnh Coffee room, Home | Bổ sung vào huấn luyện |
| Le2i, hai cảnh Lecture room, Office | Kiểm tra ngoài |
| URFD | Kiểm tra ngoài |
| UP-Fall, camera 1 và 2 | Kiểm tra ngoài |
| CAUCAFall | Phát qua camera của hệ thống để kiểm thử vận hành và mô phỏng phản hồi |

Các bộ dữ liệu thuộc quyền của tác giả gốc và không được đưa vào repo. Toàn bộ thực nghiệm chạy trên Kaggle, gộp thành 11 notebook theo thứ tự pipeline: dữ liệu và nhãn, trích khung xương, đặc trưng, huấn luyện mô hình, kiểm tra thời gian thực, đánh giá ngoài, giảm báo nhầm, so sánh với hướng tiếp cận khác, tham chiếu trôi dữ liệu, tái huấn luyện, và biểu đồ kết quả. Các notebook phần mô hình (01 đến 08, kèm biến thể 04b) nằm trong [`03_notebooks/`](03_notebooks), giữ nguyên output của lần chạy trên Kaggle. Kernel tái huấn luyện được backend tự dựng từ [`09_system/mlops/retrain`](09_system/mlops/retrain).

## Công trình công bố

- Võ Tấn Bình, Nguyễn Phạm Chí Bảo, Bùi Thanh Hùng. *Phát hiện té ngã thời gian thực qua camera: từ khung xương tư thế đến cảnh báo theo sự kiện.* Được chấp nhận đăng tại Hội nghị SSRC lần 1, năm 2026.

## Tác giả

- **Võ Tấn Bình**, sinh viên ngành Khoa học Dữ liệu, IUH
- **Nguyễn Phạm Chí Bảo**, sinh viên ngành Khoa học Dữ liệu, IUH
- Giảng viên hướng dẫn: **TS. Bùi Thanh Hùng**

Nhóm xin cảm ơn TS. Bùi Thanh Hùng đã hướng dẫn trong suốt quá trình thực hiện khóa luận, và các tác giả của MCFD, Le2i, URFD, UP-Fall, CAUCAFall đã công bố dữ liệu cho cộng đồng nghiên cứu.

---

<sub>Mã nguồn phục vụ mục đích học tập và nghiên cứu trong khuôn khổ khóa luận tốt nghiệp tại IUH.</sub>
