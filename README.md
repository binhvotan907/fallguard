# KLTN - Xây dựng hệ thống MLOps phát hiện té ngã qua camera quan sát

Võ Tấn Bình - Nguyễn Phạm Chí Bảo - Ngành Khoa học dữ liệu, Trường Đại học Công nghiệp TP.HCM (IUH)
Giảng viên hướng dẫn: TS. Bùi Thanh Hùng - Cập nhật: 03/11/2026

Pipeline (một camera): video → YOLO11m-pose (khung xương) → theo dõi từng người → 43 đặc trưng nhân quả trên cửa sổ 1 giây
(30 frame) → XGBoost → hậu xử lý (K-of-N 6/10, ngưỡng, chặn mép khung hình, tùy chọn xác nhận tư thế 1,5 s) → cảnh báo.

## Kết quả chính (mô hình đang triển khai)

| Đánh giá | Kết quả |
|---|---|
| MCFD, grouped 5-fold CV theo kịch bản | VAL PR-AUC 0,720 (trung bình 2 seed) |
| Test ngoài: Le2i Lecture/Office, UP-Fall cam 1 + 2, URFD - không dùng để train | 339/357 cú ngã được báo - 52/424 video sinh hoạt bị báo nhầm |
| Như trên, xác nhận tư thế 1,5 s (quy tắc K, 04/11/2026) | 338/357 - 27/424 |

Chi tiết: `04_results/13_vel_smoothing/README.md`, `04_results/12_false_alarm_reduction/quy_tac_xac_nhan_K/README.md`.

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `01_docs/` | `proposal/`: đề cương; `references/`: MCFD technical report, Erratum 2025, bài báo tham khảo |
| `02_reports/` | Báo cáo tiến độ theo buổi (`early/`, `buoi3/`, `buoi4/`) |
| `03_notebooks/` | **8 notebook Kaggle** của toàn bộ pipeline (dữ liệu → keypoint → đặc trưng → huấn luyện → realtime → đánh giá ngoài → giảm báo nhầm → so sánh hướng B); notebook cũ trong `_archive/` - xem `03_notebooks/README.md` |
| `04_results/` | Kết quả thực nghiệm (bảng, log, dự đoán, video kiểm thử) - xem `04_results/README.md` |
| `05_models/` | Gói mô hình: `deployed/`, `candidates/`, `archive/`, `pose/` - xem `05_models/README.md` |
| `06_demo/` | Mã nguồn demo: `fallcore.py` (lõi phát hiện), `live_demo.py`, `record_tool.py`, `eval_recordings.py`; `logs/` (cảnh báo), `recordings/` (video quay có đánh dấu), `video_test/`, `_archive/` (phiên bản code cũ) |
| `07_release/` | Bản phát hành: `KLTN_demo_2026-11-04.zip` (gói demo chạy độc lập, = `demo_package/`), `KLTN_notebooks_2026-11-07.zip` (notebook có output, kèm video demo), `KLTN_code_2026-11-07.zip` (gói gọn gửi Bảo viết bài), `chia_se_kaggle.md` (link notebook + dataset); bản cũ trong `_archive/` |
| `08_demo_Bao/` | Demo mô hình của Chí Bảo (YOLOv8m-pose + ST-GCN++ & XGBoost 11 đặc trưng, xác nhận nằm sàn 3 s), nhận 29/10/2026; hướng dẫn trong `README.md` của thư mục |
| `09_system/` | **Hệ thống MLOps FallGuard** (từ 04/11/2026): API FastAPI + CSDL, worker camera, web React, registry / monitoring - xem `09_system/README.md` |
| `MOVES_LOG.csv` | Nhật ký sắp xếp thư mục (vị trí cũ → vị trí mới), các đợt 17/10/2026 và 03/11/2026 |

## Chạy demo

Người khác chạy thử: giải nén `07_release/KLTN_demo_2026-11-04.zip`, làm theo `HUONG_DAN.md` (Windows, không cần GPU).

Chạy từ mã nguồn:

```
cd 06_demo
python live_demo.py --package ..\05_models\deployed\XGB --source 0 --pose-model ..\05_models\pose\yolo11m-pose_openvino_model
```

| Tùy chọn | Ý nghĩa |
|---|---|
| `--source` | `0` = webcam, `rtsp://...` = camera IP, hoặc đường dẫn video |
| `--threshold 0.75` | Ngưỡng khác ngưỡng trong gói (0,65): cao hơn thì ít báo nhầm hơn, dễ bỏ sót hơn |
| `--confirm-lying 1.5` | Báo 2 mức: nghi ngã → chờ 1,5 s xác nhận tư thế (đứng / ngồi thẳng thì hủy) |
| `--confirm-gru` | Chỉ báo khi XGBoost và GRU (`candidates/T3_gru`) cùng đồng ý |
| `--confirm-rule v0` | Dùng quy tắc xác nhận cũ (Notebook 35); mặc định `k` |
| `--save-dets` | Lưu keypoint từng frame (không lưu ảnh) vào `logs/` để phát lại / chẩn đoán |
| `--single-person` | Chỉ theo dõi một người (cách cũ); mặc định theo dõi mọi người |

Cảnh báo được giữ đến khi người ngã đứng dậy hoặc bấm `c`. Quay video test có đánh dấu:
`python record_tool.py --name A_01 --camera-note "..."`; chấm điểm: `python eval_recordings.py --package ...`.
