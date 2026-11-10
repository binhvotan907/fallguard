# 09_system - FallGuard: hệ thống MLOps phát hiện té ngã

Hiện thực phần "backend/API, cơ sở dữ liệu, MLOps, giao diện" của đề cương. Mô hình và lõi phát hiện dùng lại nguyên
`06_demo/fallcore.py` (một nguồn code duy nhất với demo) và gói mô hình trong `05_models/`.

```
Camera (webcam / RTSP / video / replay keypoint)
   │
   ▼
worker/  ── YOLO11m-pose → MultiPersonFallDetector (XGB43 + xác nhận tư thế quy tắc K)
   │  HTTP: sự kiện cảnh báo, dự đoán mỗi giây, heartbeat (FPS, độ trễ), mẫu đặc trưng, ảnh khung xương, keypoint quanh cú ngã
   ▼
backend/ ── FastAPI + SQLAlchemy (SQLite khi dev, PostgreSQL khi Docker)
   │  REST + WebSocket (/api/ws) + MJPEG (/api/cameras/{id}/live) + /metrics (Prometheus)
   ├─► web/     React + Ant Design: tổng quan, giám sát trực tiếp, cảnh báo, camera, giám sát mô hình, registry, người dùng
   ├─► mobile/  Expo React Native (iPhone / Android): báo động realtime, xử lý cảnh báo, xem camera - xem mobile/README.md
   ├─► MLflow   Tracking + Model Registry (đồng bộ hai chiều, run tái huấn luyện) - xem mlops/README.md
   └─► Kaggle   dataset phản hồi có phiên bản + kernel tái huấn luyện
```

## Chạy khi phát triển (Windows, không cần Docker)

```powershell
# 1. API (tự tạo DB SQLite trong backend/data, tài khoản admin@fallguard.local / admin123, khai báo 5 phiên bản mô hình)
cd 09_system\backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload            # http://localhost:8000/docs

# 2. Web
cd 09_system\web
npm install
npm run dev                              # http://localhost:5173 (proxy /api → 8000)

# 3. (tùy chọn) MLflow - cửa sổ riêng; backend/.env đã trỏ FG_MLFLOW_TRACKING_URI=http://localhost:5000
09_system\mlops\mlflow\chay_mlflow.bat     # http://localhost:5000 ; lần đầu: python 09_system/mlops/mlflow/backfill.py

# 4. Worker (máy có camera) - thêm camera trên web trước (Camera → Thêm camera, nguồn 0 = webcam)
cd 09_system\worker
python -m fallguard_worker --api http://localhost:8000
```

Không muốn bật webcam (đỡ nóng máy): tạo camera với nguồn `replay:C:\...\06_demo\logs\dets_20261104_210936.pkl` - worker
phát lại keypoint đã lưu bằng `live_demo.py --save-dets`, toàn bộ hệ thống chạy như có camera thật.

Build web một lần (`npm run build`) thì API phục vụ luôn giao diện ở http://localhost:8000.

### Người nhà / người chăm sóc (web + app mobile)

Luồng cho người dùng cuối (vai trò viewer): người lắp đặt (admin) thêm camera → trang Camera bấm **Mời người nhà** → được **mã
mời** (kèm QR, link `/register?code=...`, hạn 7 ngày, số lượt tùy chọn). Người nhà mở web hoặc app → **Tạo tài khoản bằng mã
mời** → tự có tài khoản và thấy đúng camera trong mã. Người nhà cũng mời thêm người thân được (chỉ cho camera mình theo dõi) và
nhập mã để thêm camera vào tài khoản sẵn có.

- **Trang chủ gia đình** (web `/`, app tab Trang chủ): mỗi camera một thẻ - hình trực tiếp, trạng thái lúc này (bình thường /
  không có ai / đang kiểm tra cử động / TÉ NGÃ / mất kết nối), lần ngã gần nhất, số lần trong 7 ngày, ai đang cùng theo dõi.
- **Hồ sơ người được chăm sóc** cho từng camera (tên, năm sinh, điện thoại, địa chỉ, ghi chú sức khỏe, người liên hệ, số cấp cứu).
- **Báo động tức thời**: chuông + màn hình đỏ trên web và app (thông báo đẩy khi app tắt), hiện hồ sơ, nút **Tôi đang đến**
  (mọi người nhà khác thấy đã có người đến), **Gọi** người được chăm sóc / người liên hệ / **115**.
- **Báo lại**: cú ngã đã xác nhận mà sau `FG_ESCALATE_AFTER_SECONDS` (120 s) chưa ai bấm "Tôi đang đến" → báo lại một lần cho mọi người.

API: `/api/family/home`, `/api/cameras/{id}/profile`, `/api/invites` (tạo / danh sách / thu hồi), `/api/invites/check/{code}`,
`/api/auth/register`, `/api/invites/redeem` (`backend/app/api/family.py`).

### Kiểm thử video (MLOps → Kiểm thử video, web và app mobile)

Admin tải video té ngã / sinh hoạt (MP4, MOV, AVI, MKV, WEBM; iPhone chọn từ thư viện ảnh) và gắn nhãn. Worker đang chạy tự
nhận video từ hàng đợi, chạy đúng pipeline của camera (cắt giữa 3:2 → YOLO-pose → XGB → xác nhận tư thế quy tắc K, mặc định
10 khung/giây như camera thật trên laptop) nhưng không chờ theo thời gian thật, rồi trả về sự kiện, xác suất theo thời gian
và keypoint để phát lại có khung xương vẽ đè; worker cũng tạo bản MP4 H.264 để trình duyệt / iOS phát được mọi định dạng.
Kết quả tách riêng khỏi cảnh báo thật (không gửi thông báo). Trang tổng hợp: tỉ lệ phát hiện trên video té ngã, tỉ lệ video
sinh hoạt bị báo nhầm và số lần báo nhầm / giờ, tốc độ xử lý. Chấm "phát hiện" = có cảnh báo xác nhận, hoặc video hết khi
đang chờ xác nhận (như test ngoài). Video lưu trong `backend/data/media/video_tests/` (không đưa vào git). Tắt bằng
`python -m fallguard_worker --no-video-tests`.

## Chạy bằng Docker

```bash
cp .env.example .env         # đổi FG_SECRET_KEY, FG_WORKER_TOKEN
docker compose up -d --build                    # API + web + PostgreSQL + MLflow (5000)
docker compose --profile monitoring up -d       # thêm Prometheus (9090) + Grafana (3000, dashboard "FallGuard - Vận hành và MLOps")
```

Worker chạy ngoài Docker trên máy có camera (Docker Desktop trên Windows không truy cập được webcam):
`python -m fallguard_worker --api http://<máy chủ>:8000 --token <FG_WORKER_TOKEN>`.

## Chạy online (Cloudflare Tunnel từ laptop)

```
chay_online.bat      # Docker + tunnel, in ra địa chỉ https://<ngẫu nhiên>.trycloudflare.com và chép vào clipboard
chay_worker.bat      # worker đọc camera trên laptop (token lấy từ .env)
tat_online.bat       # tắt, giữ dữ liệu
```

- Chỉ API + web (cổng 8000) ra Internet qua HTTPS; PostgreSQL, MLflow, Prometheus, Grafana chỉ truy cập trong máy.
- Không cần tên miền, không mở cổng modem: `cloudflared` chủ động kết nối ra Cloudflare.
- Worker và camera ở trong nhà, chỉ gửi kết quả + keypoint (không gửi hình) lên API.
- App điện thoại: nhập địa chỉ tunnel ở màn hình đăng nhập. Địa chỉ đổi mỗi lần tunnel khởi động lại
  (`deploy/tunnel_url.ps1` in lại địa chỉ hiện tại); muốn địa chỉ cố định thì dùng named tunnel với tên miền riêng.

### CD - tự động triển khai

Laptop chạy một **GitHub Actions self-hosted runner** (nhãn `fallguard-laptop`, cài tại `%USERPROFILE%\fallguard-runner`,
`chay_online.bat` tự bật). Đẩy code lên `main` → 5 job CI đạt → job `deploy` chạy trên laptop:
`git merge --ff-only` đúng commit → `deploy/cd_deploy.ps1`: sao lưu dữ liệu → giữ image API hiện tại (`:previous`) →
build → thay container API → kiểm tra `/api/health` (120 s) → lỗi thì tự quay lui image cũ và báo job thất bại.
Laptop tắt thì job chờ, bật lên runner nhận job và triển khai. Thư mục triển khai có thay đổi chưa commit → không ghi đè.

### Sao lưu / khôi phục

```
saoluu.bat           # backups\fallguard_backup_<ngày giờ>.zip: CSDL fallguard + mlflow (pg_dump), media, artifact MLflow; giữ 10 bản
khoiphuc.bat [zip]   # khôi phục (không tham số = bản mới nhất), ghi đè dữ liệu hiện tại
```

### Tái huấn luyện trong Docker

Image API có kaggle CLI + mã dựng kernel (`mlops/retrain`); khóa Kaggle lấy từ `%USERPROFILE%\.kaggle` (gắn chỉ đọc,
không đóng vào image, đổi bằng `FG_KAGGLE_DIR`), mô hình ứng viên ghi vào `05_models/candidates` (worker trên máy đọc chung).

## Thành phần MLOps (theo đề cương)

| Đề cương | Hiện thực |
|---|---|
| Backend/API tiếp nhận đầu vào, gọi mô hình | `worker` đọc camera và chạy mô hình; `backend` nhận kết quả, REST API có tài liệu tại `/docs` |
| CSDL lưu dự đoán: thời gian, camera, nhãn, độ tin cậy, trạng thái cảnh báo | bảng `predictions` (tóm tắt mỗi giây), `alerts` + `alert_events` (vòng đời cảnh báo) |
| Quản lý phiên bản mô hình (model registry) | bảng `model_versions`, trang "Phiên bản mô hình": triển khai / quay lại, worker tự nạp mô hình mới; **MLflow Model Registry** `fall-detector` đồng bộ hai chiều (alias production / staging), gói mô hình là MLflow pyfunc |
| Theo dõi thí nghiệm (experiment tracking) | **MLflow Tracking**: 64 run của các vòng thực nghiệm (04_results) + mỗi job tái huấn luyện một run |
| Ghi log dự đoán | `predictions`, `camera_metrics`, `audit_logs` (ai làm gì) |
| Monitoring: số dự đoán, tỉ lệ Fall/Not Fall, độ tin cậy, thời gian xử lý | trang "Giám sát mô hình", `/metrics` cho Prometheus / Grafana |
| Phát hiện thay đổi dữ liệu (drift) | `feature_samples` (43 đặc trưng, 1 mẫu / giây) → PSI so với `drift_reference.json` của gói mô hình (thẻ Drift ở trang "Giám sát mô hình", `GET /api/monitoring/drift`; hiệu chỉnh ở `04_results/15_drift`) |
| Hỗ trợ tái huấn luyện | phản hồi "Té ngã thật / Báo nhầm / Báo bỏ sót" + keypoint quanh từng cú ngã → trang "Tái huấn luyện": dataset Kaggle có phiên bản → kernel `kltn-10-retrain` → cổng chất lượng → staging → admin triển khai (xem `mlops/README.md`) |
| Cảnh báo | popup + chuông trên web, thông báo trình duyệt, Expo push cho app mobile |
| Tự động hóa (CT / CI) | tự kích hoạt tái huấn luyện khi đủ mẫu khó (`FG_RETRAIN_AUTO`); GitHub Actions `.github/workflows/fallguard-ci.yml`: pytest, kiểm định mô hình qua MLflow, build web, typecheck mobile, build image Docker |
| Dashboard vận hành | Grafana dựng sẵn: camera, FPS, cảnh báo, tỉ lệ Fall, mô hình đang chạy, drift PSI, job tái huấn luyện, phản hồi, trạng thái MLflow |

## Kiểm thử

```
cd backend && python -m pytest -q        # 18 kiểm thử: luồng camera → cảnh báo → xử lý → phản hồi → thống kê, phân quyền, registry, drift, báo bỏ sót, xuất phản hồi, cổng chất lượng, kiểm thử video, số liệu MLOps, tự kích hoạt tái huấn luyện, NaN trong JSON, người nhà (mã mời, đăng ký, phạm vi camera, hồ sơ, báo lại)
python mlops/mlflow/check_pyfunc.py      # gói mô hình đang triển khai: MLflow pyfunc trùng tuyệt đối với fallcore
```

Kiểm thử đầu-cuối 04/11/2026: worker phát lại buổi test webcam 04/11 → nghi ngã 52,3 s, xác nhận 53,8 s (trùng log của
`live_demo.py`); các lần ngồi xuống của buổi 03/11 → "nghi ngã" rồi tự hủy.
