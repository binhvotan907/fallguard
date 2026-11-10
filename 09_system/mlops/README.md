# mlops - MLflow, tái huấn luyện liên tục (continuous training), mô phỏng

Vòng phản hồi của FallGuard:

```
camera → worker (fallcore) → cảnh báo → người dùng bấm "Té ngã thật / Báo nhầm"  ─┐
                    ↘ bộ đệm keypoint 90 s ← "Báo bỏ sót" (cú ngã không có cảnh báo) ─┤
                                                                                     ▼
backend: xuất clip keypoint + feedback_labels.csv, gói mô hình đang chạy
   → Kaggle dataset bnhvtn/fallguard-feedback + bnhvtn/fallguard-production-model (có phiên bản, riêng tư)
   → kernel bnhvtn/kltn-10-retrain (CPU): CV 5 fold + mô hình cuối FBs7, phản hồi chỉ vào tập train
   → retrain_report.json + candidate_package/
backend: tải kết quả → cổng chất lượng → model_versions (stage = staging) → admin bấm "Triển khai" → worker tự nạp
```

## Thư mục

| File | Vai trò |
|---|---|
| `retrain/kltn04_src.py` | mã nguồn notebook 04 (huấn luyện + đánh giá đề tài), `__FALLCORE__` thay bằng `06_demo/fallcore.py` khi dựng |
| `retrain/build_kernel.py` | dựng kernel `kltn-10-retrain` từ notebook 04: stage `phan_hoi`, cấu hình `FBs7` (= XL3s7 + nguồn `feedback`), nạp dữ liệu phản hồi, test ngoài có quy tắc K, bỏ người UP-Fall của luồng phản hồi khỏi test ngoài, viết báo cáo |
| `simulation/build_stream.py` | dựng luồng camera mô phỏng từ keypoint UP-Fall (người 8, 11, 13, 15, 17) + nhãn thật |
| `simulation/caregiver.py` | người chăm sóc ảo: đánh giá cảnh báo theo nhãn thật, báo bỏ sót cú ngã không có cảnh báo |
| `../backend/app/services/retrain.py` | pipeline trong backend (xuất, tải lên Kaggle, đẩy kernel, theo dõi, cổng chất lượng, triển khai, tự kích hoạt) |
| `mlflow/chay_mlflow.bat` | chạy MLflow server khi phát triển (môi trường ảo riêng `mlflow/.venv`, SQLite + thư mục artifact `mlflow/data/`) |
| `mlflow/backfill.py` | ghi lịch sử thí nghiệm của khóa luận (`04_results`) và 2 job tái huấn luyện mô phỏng vào MLflow |
| `mlflow/check_pyfunc.py` | kiểm định gói mô hình: log thành MLflow pyfunc, nạp lại, so với `fallcore` (dùng trong CI) |
| `../backend/app/services/mlflow_sync.py`, `mlflow_model.py` | đồng bộ registry hai chiều, ghi run tái huấn luyện; mô hình pyfunc "models from code" |

## MLflow (Tracking + Model Registry)

```
# 1. server (cửa sổ riêng, để mở):  09_system\mlops\mlflow\chay_mlflow.bat          → http://localhost:5000
# 2. lịch sử thí nghiệm (một lần):  python 09_system/mlops/mlflow/backfill.py
# 3. API: backend/.env có FG_MLFLOW_TRACKING_URI=http://localhost:5000 → tự đăng ký các phiên bản mô hình
```

Docker: `docker compose up -d` đã gồm service `mlflow` (metadata trong CSDL `mlflow` của PostgreSQL, artifact trong volume
`mlartifacts`, số liệu cho Prometheus).

- **Tracking**: 8 experiment `KLTN 02.1` ... `KLTN 13` (64 run từ `experiments_log*.csv`: thời điểm chạy gốc, cấu hình,
  mọi chỉ số VAL / OOF / hậu xử lý, file kết quả nhỏ) và `FallGuard - Tái huấn luyện` (mỗi job: chính sách, số clip,
  chỉ số cổng chất lượng cũ / mới, báo cáo Kaggle, nhãn phản hồi, nhật ký job).
- **Model Registry**: registered model `fall-detector`, mỗi phiên bản ↔ một dòng `model_versions` (tag `fallguard.id`).
  Gói mô hình được log thành **pyfunc** vào đúng run huấn luyện của nó (khớp tag `fallguard.experiment`), nên có lineage
  thí nghiệm → mô hình. Nạp ở bất kỳ đâu: `mlflow.pyfunc.load_model("models:/fall-detector@production").predict(X)`,
  X có dạng (n, 30, F) đặc trưng thô từng tick; kết quả trùng tuyệt đối với `fallcore` (`check_pyfunc.py`, sai khác 0).
- **Đồng bộ hai chiều**: alias `production` / `staging` + tag `stage`. Triển khai / quay lại trên web → đổi alias trong
  MLflow; đổi alias `production` trong giao diện MLflow → backend triển khai phiên bản đó (nhật ký `model.mlflow_sync`),
  worker tự nạp. Đã kiểm thử 08/11/2026: MLflow v3 → backend v3 trong ≤ 20 s; web v5 → alias về v5.
- MLflow tắt / lỗi: mọi lệnh gọi chạy trong một luồng nền, API và cảnh báo không bị ảnh hưởng; trang "Phiên bản mô hình"
  hiện "Mất kết nối" và tự đồng bộ lại khi MLflow chạy lại.

## Tự động kích hoạt tái huấn luyện

`FG_RETRAIN_AUTO=true` (mặc định tắt): khi có ≥ `FG_RETRAIN_AUTO_MIN_HARD` (20) báo nhầm + bỏ sót mới từ job trước và đã
qua `FG_RETRAIN_AUTO_COOLDOWN_HOURS` (24) giờ, hệ thống tự bắt đầu job chính sách `hard` (nhật ký `retrain.auto`). Mô hình
mới vẫn phải qua cổng chất lượng và chờ quản trị viên triển khai.

## Chính sách chọn phản hồi

- `hard` (mặc định trên web): chỉ báo nhầm + bỏ sót. Mô phỏng 07/11: qua cổng, báo nhầm trên tập giữ riêng 20 → 14/248.
- `all`: thêm cả cảnh báo đúng. Mô phỏng 07/11: bị cổng từ chối, báo nhầm 20 → 37/248 (dữ liệu lệch về mẫu dương,
  khoảng ngã chỉ ước lượng quanh mốc cảnh báo). Chi tiết: `04_results/16_retrain`.

Kernel chạy ~2,6 giờ trên GPU T4 (`FG_RETRAIN_GPU=true`), ~3,1 giờ trên CPU.

## Cổng chất lượng

Mô hình mới chỉ được đề xuất triển khai khi, so với mô hình đang chạy:

1. VAL PR-AUC (MCFD + Le2i, grouped 5-fold CV) không giảm quá 0,01 (`FG_RETRAIN_GATE_VAL_DROP`);
2. trên tập giữ riêng (Le2i, URFD, UP-Fall trừ người của luồng phản hồi), có xác nhận tư thế 1,5 s quy tắc K:
   tỉ lệ phát hiện ngã không giảm quá 1 điểm (`FG_RETRAIN_GATE_RECALL_DROP`) và số video sinh hoạt bị báo nhầm không tăng.

Không qua cổng → job `rejected`; admin vẫn có thể "Bỏ qua cổng" (ghi vào nhật ký `model.promote_retrain_forced`).

## Kiểm thử khi chưa có người dùng thật

Không có người dùng thật để bấm phản hồi nên dùng mô phỏng có nhãn:

- tập UP-Fall chia theo người: nhóm A (8, 11, 13, 15, 17) phát lại như camera đang chạy, nhóm B (7, 9, 12, 14, 16) + Le2i + URFD
  giữ riêng để đánh giá → mô hình mới không được đánh giá trên chính người đã sinh ra phản hồi;
- người chăm sóc ảo dùng nhãn thật để bấm Đúng / Nhầm / Bỏ sót qua đúng API mà người dùng dùng.

```
python mlops/simulation/build_stream.py <alldets NB28> <ra> --subjects 8,11,13,15,17 --cameras 1,2
# backend + worker (--replay-speed 5) với 2 camera nguồn replay:<ra>/upfall_stream_..._C1.pkl, ..._C2.pkl
python mlops/simulation/caregiver.py --api http://127.0.0.1:8000 --camera 1=<ra>/upfall_stream_S8-11-13-15-17_C1 \
    --camera 2=<ra>/upfall_stream_S8-11-13-15-17_C2 --speed 5
# trang Tái huấn luyện → "Tái huấn luyện" (hoặc POST /api/retrain/jobs)
```

Lưu ý: máy chạy backend cần kaggle CLI đã đăng nhập (`~/.kaggle/kaggle.json`) và thư mục `06_demo` (fallcore) để dựng kernel.
Trong Docker có thể đặt `FG_RETRAIN_ENABLED=false` và dùng "Tải dữ liệu phản hồi" để huấn luyện thủ công.
