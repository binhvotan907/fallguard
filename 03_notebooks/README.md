# Notebook - KLTN phát hiện té ngã qua camera

Cập nhật: 07/11/2026. Kaggle: tài khoản `bnhvtn` (notebook để chế độ riêng tư).

Các file `.ipynb` ở đây là **bản đã chạy trên Kaggle, có đầy đủ output** (tải `__notebook__.ipynb` của lần chạy qua Kaggle API,
07/11/2026; code trùng 100% với bản nguồn). Bản nguồn không output trước đó: `_archive/ban_nguon_chua_output_2026-11-07/`.
Ô không có output là ô chỉ định nghĩa hàm hoặc phần của giai đoạn khác (04 / 04b chạy hai `STAGE` khác nhau).

Khoảng 44 notebook cũ (NB01 → NB37) đã được gộp thành **8 notebook**, đánh số theo thứ tự pipeline. Mỗi notebook
gộp giữ nguyên thuật toán, tham số và cách chấm của các notebook cũ. Cả 8 đã chạy trên Kaggle và cho **đúng số liệu cũ**
(xem cột "Kiểm tra"). README cũ (theo từng notebook 01-32) nằm ở `_archive/README_cu_2026-10-28.md`.

## 8 notebook gộp

| # | File (= tên kernel Kaggle `bnhvtn/…`) | Nội dung | Thiết bị · thời gian | Kiểm tra trên Kaggle |
|---|---|---|---|---|
| 01 | `kltn-01-du-lieu-va-nhan` | EDA MCFD (192 video), số hóa ground truth + đồng bộ 8 camera, thống kê bộ ngoài (Le2i, URFD, UP-Fall), chất lượng keypoint, mất cân bằng nhãn | CPU · 5-10 phút | file GT tạo ra trùng dataset GT đã công bố |
| 02 | `kltn-02-trich-keypoint` | Mọi bước YOLO-pose: MCFD, Le2i/URFD, UP-Fall (người còn lại, cam 1, cam 2), alldets (mọi người mỗi frame). Chế độ `cache` / `verify` / `full` | GPU T4 · `verify` 30-45 phút (`full` ~18-22 giờ, 2-3 version) | `verify`: chạy lại YOLO trên mẫu, khớp output cũ |
| 03 | `kltn-03-dac-trung` | 49 đặc trưng nhân quả, nhãn Event20, 5 fold theo kịch bản (sequence v2.1) | CPU · ~1 phút | 131.337 cửa sổ / 11.600 dương, fold trùng bản gốc |
| 04 | `kltn-04-huan-luyen-mo-hinh` | Khung thực nghiệm grouped 5-fold CV: GRU/LSTM/1D-CNN/RF/XGBoost, đa bộ dữ liệu, đặc trưng mở rộng, vận tốc k tick, train gói final, tương đương stream/batch, test ngoài bằng code demo. Chọn phần chạy bằng `STAGE` | GPU T4 · ~2 giờ (`mac_dinh`) | 19/19 cấu hình trùng tuyệt đối; gói final k = 3 trùng từng file với gói đang triển khai; test ngoài 339/357 · 52/424 |
| 04b | `kltn-04b-upfall-hardneg` | Notebook 04 với `STAGE = "upfall_hardneg"`, `XGB_DEVICE = "cpu"` | CPU · ~2 giờ | 6/6 cấu hình trùng tuyệt đối NB31/31b |
| 05 | `kltn-05-realtime` | Realtime v2: 4 kiểm tra tương đương (pose → feature → model → hậu xử lý), demo trung thực, kiểm thử trực quan OOF | CPU · 20-40 phút | trùng output cũ |
| 06 | `kltn-06-danh-gia-ngoai` | Test ngoài (Le2i, URFD, UP-Fall): mọi gói mô hình × chế độ 1 người / nhiều người / xác nhận GRU / xác nhận tư thế 1,5 s; chọn người; chẩn đoán camera chính diện | CPU · 1,5-2,5 giờ | trùng output cũ (v2 thêm cột "chờ dở lúc hết clip") |
| 07 | `kltn-07-giam-bao-nham` | Giảm báo nhầm: XGB + GRU cùng đồng ý, vùng nội thất, xác nhận tư thế 2 mức, hồ sơ chuyển động, bảng tổng hợp chiến lược | CPU · 45-55 phút | trùng `04_results/12_false_alarm_reduction` |
| 08 | `kltn-08-so-sanh-huong-b` | So với hướng B (tái hiện Taufeeque et al. 2021) cùng giao thức: UP-Fall cam 1 (zero-shot + in-domain), Le2i Lecture/Office + URFD | CPU · 40-60 phút | trùng `04_results/08_method_b_comparison` |

Thứ tự chạy khi làm lại từ đầu: 01 → 02 → 03 → 04 → (05, 06, 07, 08 độc lập nhau). Ở chế độ mặc định, các notebook
đọc output đã có (dataset / kernel cũ) thay vì chạy lại phần nặng (YOLO, GRU/LSTM), nên mỗi notebook chạy riêng được.

Ghi chú:

- File ở đây là đúng phiên bản đã chạy trên Kaggle (chỉ có code). Bản kèm output: mở trên Kaggle → File → Download notebook.
  Số liệu đầy đủ nằm trong `../04_results/`.
- `kltn-04-huan-luyen-mo-hinh.ipynb` khác bản Kaggle v1 **chỉ ở phần chữ giới thiệu** (sửa "chạy CPU" thành GPU, ghi thời
  gian đo được). Code giống hệt.
- Notebook 04 mặc định bật GPU vì các notebook gốc NB21-37 chạy XGBoost trên GPU; chạy CPU cho số hơi khác (thuật toán hist
  CPU ≠ GPU). Riêng `upfall_hardneg` phải chạy CPU vì NB31/31b gốc chạy CPU.
- Mô hình đang triển khai: XGBoost 43 đặc trưng, vận tốc qua 3 tick (`M37_lag3_s7`, ngưỡng 0,65), tạo bởi notebook 04
  (`FINAL_EXTRA = "XL3s7"`). Gói ở `../05_models/deployed/XGB`.

`ghi_chu/`: ghi chú kỹ thuật lúc gộp (input từng notebook, ước tính thời gian, cách đã kiểm tra, điểm có thể lệch).

## Notebook cũ → notebook gộp

Notebook cũ chuyển vào `_archive/notebook_cu/` (giữ nguyên cấu trúc thư mục cũ; NB33-37 ở `11_giam_bao_nham_va_van_toc/`).

| Notebook cũ | Kaggle cũ | Sang notebook gộp |
|---|---|---|
| 01 | `01-khamphadulieu-mcfd` | 01 phần A |
| 02a | `02-phantichgroundtruth-va-dongbocameramcfd` | 01 phần B |
| 02b | `02-mcfd-keypoint-extraction` | 02 (MCFD) |
| 03 | `03-taodactrung-sequence-mcfd-v1`, `03-mcfd-temporal-feature-engineering` | 03 |
| 04-07 | `04-mcfd-1dcnn-cross-validation`, `05-…`, `06-…`, `07-…` (baseline V2) | không gộp riêng: baseline = cấu hình `E0` của 04; 04 mục 7.1 tái lập bộ chấm NB04.5 |
| 08 / 09 / 10 | realtime v1, so sánh 1280 / 960 | 05 mục 11 (chỉ giữ kết luận) |
| 11 | `mcfd-experiment-runner-v3` | 04 `STAGE = "vong1_3"` |
| 12 | `mcfd-visual-test-oof` | 05 mục 10 |
| 13 | `mcfd-realtime-v2-parity` | 05 mục 2-9 |
| 14 | `mcfd-external-evaluation` | 02 (trích Le2i/URFD) + 06 mục 4 |
| 15 | `mcfd-multidataset-training` | 04 `da_bo_du_lieu` |
| 16 / 17 | `le2i-lecture-office-eval`, `upfall-eval` | 06 mục 4 |
| 18 | `upfall-rest-keypoints` | 02 (trích) + 06 mục 4 (chấm) |
| 19 / 19b | `upfall-multidataset-training`, `upfall-baseline-u0` | 04 `upfall4` |
| 20 / 20b | `upfall7-training`, `upfall7-baseline` | 04 `upfall7` |
| 21 / 22 / 23a / 23b | `model-comparison-t3data`, `xgb-final-t3data`, `lstm-final-t3data`, `rf-final-t3data` | 04 `so_sanh_mo_hinh` + `final` |
| 24 | `upfall-cam1-keypoints` | 02 (trích) + 08 mục 1 (đánh giá) |
| 25 | `methodb-external-eval` (`-cpu`) | 08 mục 2 |
| 26 | `xgb-ext-features` | 04 `dac_trung_mo_rong` |
| 27a / 27b | `upfall-cam2-keypoints`, `upfall-frontal-diagnostic` | 02 (trích) / 06 mục 7 |
| 28 | `alldets-extraction` | 02 (alldets) |
| 29 / 30 | `person-selection-eval`, `multiperson-demo-check` | 06 mục 6 / mục 5 |
| 31 / 31b | `xgb-upfall-hardneg`, `xgb-upfall-hardneg-s42` | 04 `upfall_hardneg` (kernel 04b) |
| 32 | `candidates-external-eval` | 06 mục 5 |
| 33 / 34 | `false-alarm-reduction`, `furniture-zone-suppression` | 07 mục 1 / mục 2 |
| 35 / 35b | `posture-confirmation`, `posture-confirmation-v2` | 07 mục 3 |
| 36 | `motion-profile-diagnostic` | 07 mục 4 |
| 37 / 37b | `xgb-vel-smoothing`, `xgb-vel-lag3-external` | 04 `van_toc` + mục 16 (test ngoài bằng code demo) |

Các kernel cũ vẫn còn trên Kaggle và đang được dùng làm input (output YOLO, alldets, kết quả GRU/LSTM cũ), **không xóa**.
Muốn xóa phải chép output cần dùng sang dataset trước (xem `ghi_chu/07_08_NOTES.md`, mục 3, ý 5).

`_archive/` còn có 3 bản nháp cũ hơn: `old-10-experiment-runner-draft.ipynb` (nháp khung thực nghiệm, thay bằng NB11),
`old-03-openpose-keypoints-missing-analysis.ipynb` (giai đoạn OpenPose, 08/2026), `old-02-keypoint-extraction-v3.ipynb`.
