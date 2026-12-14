# 05_models - Gói mô hình

Mỗi gói gồm: `model.*` (XGBoost/RF: `model.joblib`; GRU/LSTM: Keras), `scaler.json` (chuẩn hóa đặc trưng), `config.json`
(cấu hình đặc trưng / cửa sổ), `deploy_config.json` (ngưỡng, hậu xử lý K-of-N, chặn mép), `cv_fold_summary.csv`,
`consensus_postprocess_grid.csv`. Demo nạp gói bằng `--package <thư mục gói>`; `fallcore.py` đọc mọi tham số từ gói.

## `deployed/` - đang dùng

| Gói | Mô hình | Ngưỡng | Ghi chú |
|---|---|---|---|
| `XGB` | XGBoost 43 đặc trưng, vận tốc qua 3 tick (`M37_lag3_s7`) | 0,65 | Từ 03/11/2026. Train MCFD + Le2i + augmentation (FPS thấp, hình học). K-of-N 6/10, chặn mép. Test ngoài (code demo nhiều người): 339/357 cú ngã - 52/424 video sinh hoạt bị báo; thêm xác nhận tư thế 1,5 s theo quy tắc K (cấu hình đang chạy trong hệ thống): 338/357 - 27/424. Notebook 04 (`FINAL_EXTRA = "XL3s7"`), kết quả `04_results/13_vel_smoothing` |

`model.joblib` đã chuyển sang định dạng của xgboost 2.1.4 (qua `model_native.json`) để chạy được trên máy cục bộ;
`model_kaggle_original.joblib` là bản gốc từ Kaggle. Xác suất dự đoán của hai bản trùng nhau.

## `candidates/` - ứng viên / để so sánh (không đưa lên GitHub)

| Gói | Mô hình | Ngưỡng | Ghi chú |
|---|---|---|---|
| `T3_gru` | GRU, dữ liệu T3 | 0,85 | Mô hình học sâu tốt nhất; dự phòng và dùng làm mô hình xác nhận (`--confirm-gru`) |
| `LSTM` | LSTM, dữ liệu T3 | 0,89 | So sánh mô hình (NB21/23a) |
| `RF` | Random Forest, dữ liệu T3 | 0,41 | So sánh mô hình (NB21/23b) |
| `U2_gru_upfall7` | GRU, T3 + UP-Fall 7 người | 0,94 | Tốt trên UP-Fall / URFD nhưng báo nhầm nhiều hơn khi ngồi / cúi |
| `XGB_U`, `XGB_UH` | XGBoost 43 đặc trưng + UP-Fall 2 camera (± trọng số động tác dễ nhầm) | 0,73 / 0,72 | Không triển khai: báo nhầm trên test ngoài tăng (`04_results/11_upfall_hardneg`) |

## `archive/` - đã thay thế

| Gói | Mô hình | Ngưỡng | Dùng đến |
|---|---|---|---|
| `XGB_43feat_k1` | XGBoost 43 đặc trưng, vận tốc 1 tick (NB26) | 0,58 | 19/10 → 03/11/2026 |
| `XGB_37feat` | XGBoost 37 đặc trưng (NB22) | 0,60 | đến 19/10/2026 |
| `S2_gru_mcfd` | GRU, chỉ MCFD (vòng 3) | 0,85 | mô hình đầu tiên đủ tốt |
| `S2_fold0_demo` | GRU, fold 0 | 0,87 | demo tạm thời |
| `U1_gru_upfall4` | GRU, T3 + UP-Fall 4 người | 0,93 | không dùng |

## `pose/` (không đưa lên GitHub, tải riêng)

YOLO11m-pose (chính xác, mặc định) và YOLO11n-pose (nhanh) đã chuyển sang OpenVINO để chạy trên CPU Intel.
