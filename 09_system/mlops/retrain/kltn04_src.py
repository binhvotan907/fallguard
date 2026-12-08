# %% [markdown]
# # 04 - Huấn luyện mô hình: khung thực nghiệm grouped 5-fold CV (gộp Notebook 11 → 37)
#
# Notebook này gộp **mọi phiên bản của khung thực nghiệm** (Notebook 11, 15, 19, 19b, 20, 20b, 21, 22, 23a, 23b, 26, 31, 31b,
# 37) thành một file. Code lõi (feature causal, window Event20, evaluator event-level, tune ngưỡng/hậu xử lý trên VAL,
# GRU/LSTM/1D-CNN/TCN/RF/XGBoost, train final, kiểm tra tương đương với `fallcore.py`) là bản mới nhất (NB37) - mọi tham số
# thêm vào về sau đều có giá trị mặc định trùng hành vi cũ, nên **mỗi cấu hình cũ cho đúng kết quả cũ** khi chạy cùng dữ
# liệu (`DATA_ENV`) và cùng thiết bị. Chọn phần cần chạy bằng `STAGE` ở mục 0.
#
# **Mặc định (`STAGE = "mac_dinh"`, `REUSE_OLD_RESULTS = True`, bật GPU T4 để XGBoost trùng bit với bản gốc NB21-37):**
# các vòng GRU/LSTM/1D-CNN cũ không train lại
# mà đọc kết quả đã lưu (mục 17); chạy lại thật các cấu hình cây (RF, XGBoost: so sánh mô hình, đặc trưng mở rộng, vận tốc)
# và train các gói final XGB/RF. Nhóm UP-Fall + trọng số động tác dễ nhầm cần dữ liệu khác → chạy phiên riêng
# `STAGE = "upfall_hardneg"` trên CPU (bản gốc NB31 chạy CPU; kernel `bnhvtn/kltn-04b-upfall-hardneg`). Đặt `REUSE_OLD_RESULTS = False` (và bật GPU) để train lại GRU/LSTM khi cần.
#
# ## Mục lục: notebook cũ → stage / mục trong notebook này
#
# | Notebook cũ (Kaggle) | Nội dung | Stage | Khóa cấu hình (mục 2) | Final |
# |---|---|---|---|---|
# | 11 `mcfd-experiment-runner-v3` (v1/v2/v3) | vòng 1 E0-E5b, vòng 2 R0-R5, vòng 3 S0-S4 (chỉ MCFD) | `vong1_3` | `E*`, `R*s{42,7}`, `S*s*` | `S2s7` |
# | 15 `mcfd-multidataset-training` | T0-T4: + Le2i, augmentation FPS thấp / hình học / pose 640 | `da_bo_du_lieu` | `T0s7`…`T4s7`, `T3s42`, `T4s42` | `T3s7` (gói T3_gru) |
# | 19 / 19b `upfall-multidataset-training`, `upfall-baseline-u0` | U1 / U0: T3 + UP-Fall 4 người | `upfall4` | `U1s7`, `U0s7` | `U1s7` |
# | 20 / 20b `upfall7-training`, `upfall7-baseline` | U2 / U0b: T3 + UP-Fall 7 người | `upfall7` | `U2s7`, `U0bs7` | `U2s7` |
# | 21 `model-comparison-t3data` | LSTM, RF, XGBoost trên dữ liệu T3 | `so_sanh_mo_hinh` | `Ls7`, `Ls42`, `RFs7`, `XGBs7` | - |
# | 22 `xgb-final-t3data` | XGB seed 42 + final XGB 37 feature | `so_sanh_mo_hinh` / `final` | `XGBs42` | `XGBs7` |
# | 23a / 23b `lstm-final-t3data`, `rf-final-t3data` | final LSTM / RF | `so_sanh_mo_hinh` / `final` | - | `Ls7`, `RFs7` |
# | 26 `xgb-ext-features` | XGB + đặc trưng mở rộng: XGB / XA / XH / XJ / XF × 2 seed; tương đương stream/batch | `dac_trung_mo_rong` | `XGBs*`, `XAs*`, `XHs*`, `XJs*`, `XFs*` | AUTO → `XFs7` (gói XGB 43 feature, đang triển khai) |
# | 31 / 31b `xgb-upfall-hardneg[-s42]` | XGB 43 feature + UP-Fall 2 camera ± trọng số động tác dễ nhầm | `upfall_hardneg` | `B0s7`, `BHs7`, `Us*`, `UHs*` | `Us7` (XGB_U), `UHs7` (XGB_UH) |
# | 37 `xgb-vel-smoothing` | vận tốc qua k tick (k = 1, 3, 5); tương đương stream/batch; test ngoài bằng code demo | `van_toc` | `XL1s*`, `XL3s*`, `XL5s*` | `FINAL_EXTRA` (AUTO) |
#
# Mục: 0 tham số - 1 setup - 2 cấu hình + STAGE - 3 tìm input - 4 MCFD - 3b dữ liệu ngoài + augmentation - 5 feature -
# 6 window - 7 evaluator - 8 data pipeline + RF/XGB - 9 mô hình mạng - 10 tune trên VAL - 11 chạy một thí nghiệm -
# 11b train final - 12 chạy `RUN` - 13 so sánh - 14 đóng gói - 14b tương đương stream/batch - 15 final AUTO -
# 16 test ngoài bằng code demo - 17 kết quả cũ - 18 bảng tổng hợp của stage.
#
# ---- Mô tả Notebook 15 / 21 (giữ nguyên) ----
#
# Dữ liệu, fold, augmentation, cách tune ngưỡng/hậu xử lý trên VAL và bộ đánh giá giữ nguyên như T3 (Notebook 15). RF và
# XGB không đọc chuỗi nên mỗi window 30 frame được tóm tắt theo thời gian: trung bình, độ lệch chuẩn, min, max, giá trị cuối
# và (cuối − đầu) của từng feature (37 × 6 = 222 đặc trưng).
#
# | Nguồn | Vai trò |
# |---|---|
# | MCFD (24 scenario × 8 camera) | Train / VAL / TEST (fold theo scenario) |
# | Le2i (127 video, 4 phòng) | **Chia vào 5 fold** (theo video, cân bằng từng phòng) → vừa train vừa có OOF |
# | URFD camera 0 (67 video, camera ngang tầm người) | **Chỉ để test ngoài**: đánh giá bằng model của cả 5 fold |
# | UP-Fall (tùy `DATA_ENV`) | fold theo người; luôn có trong VAL/TEST của mọi cấu hình cùng stage |
#
# Augmentation ở mức keypoint (bản sao chỉ dùng để train): FPS thấp (giữ 1/2-1/4 frame rồi nội suy về 30 Hz), hình học
# (xoay ±12°, co giãn, ép chiều dọc, dịch khung), Le2i pose 640. Đánh giá thêm (không dùng để chọn cấu hình): OOF tách
# riêng từng bộ, OOF ở 8 FPS giả lập, URFD 1280/640. Chọn cấu hình theo metric VAL.

# %% [markdown]
# ## 0. THAM SỐ CHẠY
#
# | `STAGE` | Nội dung | Chạy thật | Thiết bị | Ước tính |
# |---|---|---|---|---|
# | `mac_dinh` | so sánh mô hình (RF/XGB) + đặc trưng mở rộng + vận tốc + final XGB37 / RF / XGB43 / `FINAL_EXTRA` + test ngoài demo | 15 cấu hình cây + 4 final | GPU T4 (XGBoost trùng bit bản gốc) | ~2 giờ (đo 03/11/2026) |
# | `upfall_hardneg` | NB31/31b: B0, BH, U, UH + final U, UH | 6 cấu hình + 2 final | CPU (bản gốc NB31 chạy CPU) | ~2 giờ (đo 03/11/2026) |
# | `so_sanh_mo_hinh` | NB21-23: RF s7, XGB s7/s42 + final XGB37, RF | 3 + 2 final | CPU | ~1,5 giờ |
# | `dac_trung_mo_rong` | NB26: 5 cấu hình × 2 seed + tương đương + final AUTO | 10 + 1 final | CPU | ~2,5 giờ |
# | `van_toc` | NB37: k = 1, 3, 5 × 2 seed + tương đương + final + test ngoài demo | 6 + 1 final | CPU | ~2,5 giờ |
# | `final` | final XGB37, RF, XGB43, `FINAL_EXTRA` (+ T3_gru, LSTM khi không dùng lại kết quả cũ) | 4 final | CPU | ~1,5 giờ |
# | `vong1_3`, `da_bo_du_lieu`, `upfall4`, `upfall7` | NB11, 15, 19/19b, 20/20b | chỉ in kết quả cũ (khi `REUSE_OLD_RESULTS`) | - | vài phút |
#
# Với `REUSE_OLD_RESULTS = False`: các stage trên train lại cả GRU/LSTM/1D-CNN/TCN → cần GPU T4 (xem `04_NOTES.md`).
# Biến môi trường (chạy bằng CLI / smoke test) ghi đè: `MCFD_STAGE`, `MCFD_REUSE` (1/0), `MCFD_RUN` (danh sách khóa, `NONE`
# = không chạy), `MCFD_FINAL` (danh sách khóa / `AUTO:<nhóm>` / `EXTRA`; rỗng hoặc `NONE` = không train final; `AUTO` = mặc
# định của stage), `MCFD_FINAL_EXTRA`, `MCFD_PARITY`, `MCFD_DEMO` (1/0), `MCFD_QUICK=1` (smoke test: ít epoch, grid nhỏ), `MCFD_XGB_DEVICE`.

# %%
import os

STAGE = os.environ.get("MCFD_STAGE", "mac_dinh")
# True: không train lại GRU/LSTM/1D-CNN/TCN của các vòng cũ, đọc kết quả đã lưu (dataset kltn-ket-qua-cu / output kernel cũ).
REUSE_OLD_RESULTS = os.environ.get("MCFD_REUSE", "1") == "1"
# Cấu hình vận tốc (NB37) đưa vào gói final: "AUTO:van_toc" = VAL PR-AUC trung bình 2 seed cao nhất trong XL1/XL3/XL5,
# hoặc một khóa cụ thể, vd "XL3s7".
FINAL_EXTRA = os.environ.get("MCFD_FINAL_EXTRA", "XL3s7")   # NB37 chọn k = 3 (AUTO:van_toc theo VAL PR-AUC), đang triển khai
# Thiết bị XGBoost: "auto" = CUDA nếu máy có GPU (như bản gốc NB21-37), "cpu", "cuda".
XGB_DEVICE = os.environ.get("MCFD_XGB_DEVICE", "auto")
# Test ngoài bằng code demo (mục 16): None = theo stage (bật ở van_toc, mac_dinh).
DANH_GIA_NGOAI_DEMO = {"1": True, "0": False}.get(os.environ.get("MCFD_DEMO", ""), None)
# Cấu hình dùng kiểm tra tương đương stream/batch (mục 14b): None = theo stage; "" = bỏ qua.
PARITY_EXP = os.environ.get("MCFD_PARITY")
# Nạp experiments_log_v3.csv cũ để cộng dồn (hành vi bản gốc). Mặc định tắt: kết quả cũ đọc riêng ở mục 17.
NAP_LOG_CU = False

# %% [markdown]
# ## 1. Setup

# %%
import os
import gc
import json
import math
import time
import random
import shutil
import hashlib
import warnings
from pathlib import Path
from itertools import product

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers, regularizers

try:
    display
except NameError:  # chạy ngoài Jupyter
    def display(x):
        print(x)

pd.set_option("display.max_columns", 200)
pd.set_option("display.width", 200)

SEED = 42
FPS = 30.0
FRAME_WIDTH = 720.0
FRAME_HEIGHT = 480.0
N_FOLDS = 5

MAX_CAUSAL_FFILL = 10
MIN_TORSO_SCALE_PX = 5.0
MIN_WINDOW_OBS_RATIO = 0.25

# Event20: window dương tính khi có >= 6 frame Falling.
FALL_MIN_FRAMES = 6
# Đuôi nhãn dương tính và grace khi đánh giá event: giữ cố định 24 frame cho mọi thí nghiệm.
POST_GRACE_FRAMES = 24
# FA nghiêm ngặt: cho phép cảnh báo bật sớm tối đa 0.5 s trước event_start.
PRE_EVENT_TOLERANCE = 15

ROOTS = [
    Path(p)
    for p in os.environ.get(
        "MCFD_ROOTS",
        "/kaggle/input" + os.pathsep + "/kaggle/working",
    ).split(os.pathsep)
]
OUTPUT_ROOT = Path(os.environ.get("MCFD_OUTPUT", "/kaggle/working/mcfd_experiments_v3"))
OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

# QUICK=1 chỉ dùng để smoke test pipeline (ít epoch, grid nhỏ).
QUICK = os.environ.get("MCFD_QUICK") == "1"

print("TensorFlow:", tf.__version__)
print("GPU:", tf.config.list_physical_devices("GPU"))
print("Output:", OUTPUT_ROOT)
print("QUICK mode:", QUICK)

# ---- Notebook 19: in RAM + thời gian, ghi progress.log (nếu kernel bị kill vẫn còn dấu vết) ----
import psutil
_T0 = time.time()


def mem(tag):
    msg = f"[{(time.time() - _T0) / 60:6.1f} phút | RAM {psutil.Process().memory_info().rss / 1e9:5.1f} GB / {psutil.virtual_memory().total / 1e9:.0f} GB] {tag}"
    print(msg, flush=True)
    with open(OUTPUT_ROOT / "progress.log", "a", encoding="utf-8") as fh:
        fh.write(msg + chr(10))


def _xgb_use_gpu():
    """Như bản gốc (NB21-37): XGBoost dùng CUDA khi máy có GPU. XGB_DEVICE = "cpu" / "cuda" để ép."""
    if XGB_DEVICE in ("cpu", "cuda"):
        return XGB_DEVICE == "cuda"
    return bool(tf.config.list_physical_devices("GPU"))


# ---- fallcore.py (code demo / backend): dùng cho nạp UP-Fall alldets (NB31), kiểm tra tương đương (NB26/37), test ngoài (NB37)
import sys
import importlib
Path("fallcore.py").write_text(__FALLCORE__, encoding="utf-8")
sys.path.insert(0, os.getcwd())
import fallcore as _fc
importlib.reload(_fc)

# %% [markdown]
# ## 2. Cấu hình thí nghiệm
#
# Mọi cấu hình từng chạy (NB11 → NB37) được định nghĩa ở đây, đúng tên và tham số như lần chạy gốc (tên thí nghiệm giữ nguyên
# để so được với `04_results`). `STAGE` (mục 0) chọn nhóm cấu hình + final; `MCFD_RUN` / `MCFD_FINAL` ghi đè nếu cần.
#
# Vòng 1 (E0-E5b): E3 (midpoints) và E4 (shape) tốt hơn baseline; E2 và window dài (E5) kém hơn.
# Vòng 2: sửa lỗi keypoint (0,0) rồi ghép E3 + E4, thêm augmentation → R4 tốt nhất (VAL PR-AUC 0,481).
# Vòng 3: trên R4; tune threshold/hậu xử lý theo **số giây cảnh báo sai mỗi giờ** và thêm bước **xác nhận bất động sau ngã**
# (chờ 0/1/2 giây, chọn trên VAL); S0 chạy 3 seed để xác nhận R4 → chọn S2 (GRU).

# %%
BASE_CONFIG = {
    "name": "E0_baseline_v2",
    # "selected6": đúng 6 keypoint của V2; "midpoints": điểm giữa đối xứng (cần COCO-17).
    "keypoint_mode": "selected6",
    # Keypoint YOLO trả về tại (0,0) dù conf >= 0.3 → coi là mất (lỗi phát hiện ở vòng 1).
    "mask_zero_kp": True,
    "mid_require_both": True,
    "drop_abs_position": False,
    "shape_features": False,
    "window_size": 30,
    "ignore_zone": False,
    "augment": {
        "flip": False,
        "noise_std": 0.0,
        "kp_dropout": 0.0,
        "time_warp": 0.0,
    },
    "model": "cnn",          # "cnn" | "gru" | "tcn"
    "loss": "bce",           # "bce" | "focal"
    "learning_rate": 5e-4,
    "batch_size": 256,
    "max_epochs": 60,
    "patience": 8,
    "train_stride": 5,
    "val_monitor_stride": 2,
    "seed": SEED,
    # ---- Notebook 15 ----
    "train_sources": ["mcfd"],   # thêm "le2i" để train cả Le2i
    "aug_lowfps": False,          # bản sao FPS thấp (nội suy về 30 Hz)
    "aug_geom": False,            # bản sao biến đổi hình học + FPS thấp ngẫu nhiên
    "le2i_m640": False,           # bản sao Le2i với keypoint YOLO 640
    # ---- Notebook 26 ----
    "ext_feats": [],              # "acc" | "head" | "joint"
    # ---- Notebook 37 ----
    "vel_lag": 1,                 # vận tốc qua k tick
}


def make_config(name, **overrides):
    cfg = json.loads(json.dumps(BASE_CONFIG))
    augment = overrides.pop("augment", None)
    cfg.update(overrides)
    if augment:
        cfg["augment"].update(augment)
    cfg["name"] = name
    return cfg


V1 = {"mask_zero_kp": False}  # vòng 1 chưa sửa lỗi keypoint (0,0)

EXPERIMENTS = {
    # ---- Vòng 1 (đã chạy 2026-10-11, giữ để tái lập) ----
    "E0": make_config("E0_baseline_v2", **V1),
    "E1": make_config("E1_ignore_zone", ignore_zone=True, **V1),
    "E2": make_config("E2_no_abs_position", drop_abs_position=True, **V1),
    "E3": make_config("E3_midpoints", keypoint_mode="midpoints", **V1),
    "E4": make_config("E4_shape_features", shape_features=True, **V1),
    "E5a": make_config("E5a_window45", window_size=45, **V1),
    "E5b": make_config("E5b_window60", window_size=60, **V1),
    "A1": make_config("A1_aug_noise_dropout", augment={"noise_std": 0.05, "kp_dropout": 0.10}, **V1),
    "A2": make_config("A2_aug_timewarp", augment={"time_warp": 0.20}, **V1),
    "A3": make_config("A3_aug_flip_midpoints", keypoint_mode="midpoints", augment={"flip": True}, **V1),
    "M1": make_config("M1_gru", model="gru", **V1),
    "M2": make_config("M2_tcn", model="tcn", **V1),
    "M3": make_config("M3_focal", loss="focal", **V1),
}

# ---- Vòng 2: sửa keypoint (0,0) + ghép E3/E4 (tốt nhất trên VAL ở vòng 1), mỗi cấu hình 2 seed ----
ROUND2 = {
    "R0": dict(),                                                        # baseline + mask (0,0)
    "R1": dict(keypoint_mode="midpoints"),                               # + E3
    "R2": dict(shape_features=True),                                     # + E4
    "R3": dict(keypoint_mode="midpoints", shape_features=True),          # + E3 + E4
    "R4": dict(keypoint_mode="midpoints", shape_features=True,
               augment={"noise_std": 0.05, "kp_dropout": 0.10}),         # + A1
    "R5": dict(keypoint_mode="midpoints", shape_features=True,
               augment={"noise_std": 0.05, "kp_dropout": 0.10, "flip": True}),  # + A1 + A3
}
ROUND2_NAMES = {
    "R0": "R0_mask0", "R1": "R1_mask0_mid", "R2": "R2_mask0_shape", "R3": "R3_mask0_mid_shape",
    "R4": "R4_mid_shape_aug", "R5": "R5_mid_shape_aug_flip",
}
for key, kw in ROUND2.items():
    for seed in (42, 7):
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{ROUND2_NAMES[key]}_s{seed}", seed=seed, **json.loads(json.dumps(kw)))

# ---- Vòng 3: trên R4, tune theo số giây cảnh báo sai/giờ + xác nhận bất động sau ngã ----
R4_BASE = dict(keypoint_mode="midpoints", shape_features=True, augment={"noise_std": 0.05, "kp_dropout": 0.10})
ROUND3 = {
    "S0": ("S0_R4_newtune", dict(), (42, 7, 123)),
    "S1": ("S1_R4_timewarp", dict(augment={"time_warp": 0.20}), (42, 7)),
    "S2": ("S2_R4_gru", dict(model="gru"), (42, 7)),
    "S3": ("S3_R4_tcn", dict(model="tcn"), (42, 7)),
    "S4": ("S4_R4_focal", dict(loss="focal"), (42, 7)),
}
for key, (name, extra_spec, seeds) in ROUND3.items():
    for seed in seeds:
        kw = json.loads(json.dumps(R4_BASE))
        extra = json.loads(json.dumps(extra_spec))  # bản sao mới cho mỗi seed
        if "augment" in extra:
            kw["augment"].update(extra.pop("augment"))
        kw.update(extra)
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_s{seed}", seed=seed, **kw)

# ---- Vòng 4 (Notebook 15): S2 + dữ liệu ngoài + augmentation điều kiện triển khai ----
S2_BASE = dict(json.loads(json.dumps(R4_BASE)), model="gru")
L = ["mcfd", "le2i"]
ROUND4 = {
    "T0": ("T0_S2_mcfd", dict()),
    "T1": ("T1_S2_le2i", dict(train_sources=L)),
    "T2": ("T2_le2i_lowfps", dict(train_sources=L, aug_lowfps=True)),
    "T3": ("T3_le2i_lowfps_geom", dict(train_sources=L, aug_lowfps=True, aug_geom=True)),
    "T4": ("T4_le2i_lowfps_geom_640", dict(train_sources=L, aug_lowfps=True, aug_geom=True, le2i_m640=True)),
}
for key, (name, extra) in ROUND4.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(json.loads(json.dumps(extra)))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_s{seed}", seed=seed, **kw)
# v1 (2026-10-13): T0-T4 seed 7 → chọn T3 theo VAL. v2: seed 42 cho T3/T4 để xác nhận + final model T3s7.

# Vòng 3 lúc chạy thật (NB11 v3) có lỗi: augment của S1 bị pop ở seed đầu (42) nên S1_R4_timewarp_s7 thực tế chạy KHÔNG có
# time warp (kết quả trùng hệt S0_R4_newtune_s7). Giữ đúng cấu hình đã chạy để tái lập số đã báo cáo; bản đúng ý đồ: "S1s7tw".
EXPERIMENTS["S1s7tw"] = dict(json.loads(json.dumps(EXPERIMENTS["S1s7"])), name="S1_R4_timewarp_fixed_s7")
EXPERIMENTS["S1s7"]["augment"]["time_warp"] = 0.0

# ---- Vòng 5 (Notebook 19 / 19b): T3 + UP-Fall 4 người - chạy với DATA_ENV = "upfall_nb19" ----
ROUND5 = {
    "U0": ("U0_T3cfg", dict(train_sources=L, aug_lowfps=True, aug_geom=True)),
    "U1": ("U1_T3_upfall", dict(train_sources=L + ["upfall"], aug_lowfps=True, aug_geom=True)),
}
for key, (name, extra) in ROUND5.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(json.loads(json.dumps(extra)))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_s{seed}", seed=seed, **kw)

# ---- Vòng 6 (Notebook 20 / 20b): T3 + UP-Fall 7 người - chạy với DATA_ENV = "upfall_nb20" ----
ROUND6 = {
    "U2": ("U2_T3_upfall7", dict(train_sources=L + ["upfall"], aug_lowfps=True, aug_geom=True)),
    "U0b": ("U0b_T3cfg", dict(train_sources=L, aug_lowfps=True, aug_geom=True)),
}
for key, (name, extra) in ROUND6.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(json.loads(json.dumps(extra)))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_s{seed}", seed=seed, **kw)

# ---- Vòng 7 (Notebook 21-23): LSTM / RF / XGBoost trên dữ liệu T3 ----
ROUND7 = {"L": ("M_LSTM", "lstm"), "RF": ("M_RF", "rf"), "XGB": ("M_XGB", "xgb")}
for key, (name, mdl) in ROUND7.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(dict(train_sources=L, aug_lowfps=True, aug_geom=True, model=mdl))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_T3data_s{seed}", seed=seed, **kw)

# ---- Notebook 26: XGBoost + đặc trưng mở rộng (ablation; "XGB" trùng hẳn cấu hình M_XGB_T3data của NB21/22) ----
XGB_EXT26 = {"XGB": [], "XA": ["acc"], "XH": ["head"], "XJ": ["joint"], "XF": ["acc", "head", "joint"]}
for key, ext in XGB_EXT26.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(dict(train_sources=L, aug_lowfps=True, aug_geom=True, model="xgb", ext_feats=ext))
        name = "M_XGB_T3data" if not ext else "M_XGB_T3data_" + "_".join(ext)
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"{name}_s{seed}", seed=seed, **kw)

# ---- Notebook 31 / 31b: XGB 43 feature + UP-Fall 2 camera ± trọng số động tác dễ nhầm - DATA_ENV = "upfall_alldets" ----
XGB_HARDNEG31 = {"B0": (L, 1.0), "BH": (L, 3.0), "U": (L + ["upfall"], 1.0), "UH": (L + ["upfall"], 3.0)}
for key, (srcs, hw) in XGB_HARDNEG31.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(dict(train_sources=srcs, aug_lowfps=True, aug_geom=True, model="xgb", ext_feats=["acc", "head", "joint"], hard_neg_w=hw))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"M31_{key}_s{seed}", seed=seed, **kw)

# ---- Notebook 37: vận tốc qua k tick (XL1 = đúng cấu hình XF của NB26, chỉ khác tên → không chạy lại, xem cfg_sig) ----
XGB_VEL37 = {"XL1": 1, "XL3": 3, "XL5": 5}
for key, lag in XGB_VEL37.items():
    for seed in (7, 42):
        kw = json.loads(json.dumps(S2_BASE))
        kw.update(dict(train_sources=L, aug_lowfps=True, aug_geom=True, model="xgb", ext_feats=["acc", "head", "joint"], vel_lag=lag))
        EXPERIMENTS[f"{key}s{seed}"] = make_config(f"M37_lag{lag}_s{seed}", seed=seed, **kw)


def _seeds(keys, seeds=(7, 42)):
    """Thứ tự như bản gốc: hết seed 7 rồi tới seed 42."""
    return [f"{k}s{s}" for s in seeds for k in keys]


def _uniq(keys):
    return list(dict.fromkeys(keys))


# Nhóm cấu hình được chọn AUTO theo VAL PR-AUC trung bình 2 seed (không dùng OOF) - như mục 15 của NB26 / NB31 / NB37.
AUTO_GROUPS = {"dac_trung_mo_rong": list(XGB_EXT26), "upfall_hardneg": list(XGB_HARDNEG31), "van_toc": list(XGB_VEL37)}

# Nhóm bảng kết quả (mục 17-18): đúng các thí nghiệm đã báo cáo trong 04_results.
NHOM_KQ = {
    "vong1": ["E0", "E1", "E2", "E3", "E4", "E5a", "E5b"],
    "vong2": [f"{k}s{s}" for k in ROUND2 for s in (42, 7)],
    "vong3": [f"{k}s{s}" for k, (_, _, seeds) in ROUND3.items() for s in seeds],
    "T": [f"{k}s7" for k in ROUND4] + ["T3s42", "T4s42"],
    "U": ["U0s7", "U1s7", "U0bs7", "U2s7"],
    "so_sanh_mo_hinh": ["T3s7", "T3s42", "Ls7", "Ls42", "RFs7", "XGBs7", "XGBs42"],
    "dac_trung_mo_rong": _seeds(XGB_EXT26),
    "upfall_hardneg": ["B0s7", "BHs7", "Us7", "UHs7", "Us42", "UHs42"],
    "van_toc": _seeds(XGB_VEL37),
}

# ---- STAGE: dữ liệu + cấu hình mạng (nn: chỉ chạy khi REUSE_OLD_RESULTS = False) + cấu hình cây + final ----
# final: khóa cấu hình | "AUTO:<nhóm>" | "EXTRA" (= FINAL_EXTRA). Final của mạng (final_nn) chỉ train khi không dùng lại kết quả cũ.
_STAGE_DEFAULT = dict(du_lieu="t3", nn=[], cay=[], final_nn=[], final_cay=[], bang=[], parity="", demo=False)
STAGES = {
    "vong1_3": dict(du_lieu="mcfd", nn=NHOM_KQ["vong1"] + NHOM_KQ["vong2"] + NHOM_KQ["vong3"], final_nn=["S2s7"],
                    bang=["vong1", "vong2", "vong3"]),
    "da_bo_du_lieu": dict(nn=NHOM_KQ["T"], final_nn=["T3s7"], bang=["T", "U"]),
    "upfall4": dict(du_lieu="upfall_nb19", nn=["U0s7", "U1s7"], final_nn=["U1s7"], bang=["U"]),
    "upfall7": dict(du_lieu="upfall_nb20", nn=["U0bs7", "U2s7"], final_nn=["U2s7"], bang=["U"]),
    "so_sanh_mo_hinh": dict(nn=["Ls7", "Ls42"], cay=["RFs7", "XGBs7", "XGBs42"], final_nn=["Ls7"], final_cay=["XGBs7", "RFs7"],
                            bang=["so_sanh_mo_hinh"]),
    "dac_trung_mo_rong": dict(cay=_seeds(XGB_EXT26), final_cay=["AUTO:dac_trung_mo_rong"], bang=["dac_trung_mo_rong"],
                              parity="XFs42"),
    "upfall_hardneg": dict(du_lieu="upfall_alldets", cay=NHOM_KQ["upfall_hardneg"], final_cay=["Us7", "UHs7"],
                           bang=["upfall_hardneg"]),
    "van_toc": dict(cay=_seeds(XGB_VEL37), final_cay=["EXTRA"], bang=["van_toc"], parity="XL5s42", demo=True),
    "final": dict(final_nn=["T3s7", "Ls7"], final_cay=["XGBs7", "RFs7", "XFs7", "EXTRA"],
                  bang=["so_sanh_mo_hinh", "dac_trung_mo_rong", "van_toc"]),
    "mac_dinh": dict(nn=_uniq(NHOM_KQ["T"] + ["Ls7", "Ls42"]),
                     cay=_uniq(["RFs7", "XGBs7", "XGBs42"] + _seeds(XGB_EXT26) + _seeds(XGB_VEL37)),
                     final_nn=["T3s7", "Ls7"], final_cay=["XGBs7", "RFs7", "XFs7", "EXTRA"],
                     bang=list(NHOM_KQ), parity="XL5s42", demo=True),
}
STAGES = {k: dict(_STAGE_DEFAULT, **v) for k, v in STAGES.items()}
assert STAGE in STAGES, f"STAGE không hợp lệ: {STAGE} (chọn một trong {list(STAGES)})"
_st = STAGES[STAGE]
DATA_ENV = _st["du_lieu"]
RUN = list(_st["cay"]) + ([] if REUSE_OLD_RESULTS else list(_st["nn"]))
FINALS = list(_st["final_cay"]) + ([] if REUSE_OLD_RESULTS else list(_st["final_nn"]))
if PARITY_EXP is None:
    PARITY_EXP = _st["parity"]
if DANH_GIA_NGOAI_DEMO is None:
    DANH_GIA_NGOAI_DEMO = _st["demo"]

# ---- ghi đè bằng biến môi trường (giữ cách dùng cũ: MCFD_RUN, MCFD_FINAL) ----
RUN = [k for k in os.environ.get("MCFD_RUN", ",".join(RUN)).split(",") if k and k != "NONE"]
_env_final = os.environ.get("MCFD_FINAL")
if _env_final is not None and _env_final != "AUTO":
    FINALS = [k for k in _env_final.split(",") if k and k != "NONE"]

if QUICK:
    for key in EXPERIMENTS:
        EXPERIMENTS[key]["max_epochs"] = 2
        EXPERIMENTS[key]["patience"] = 1

for key in RUN:
    assert key in EXPERIMENTS, f"Không có thí nghiệm {key}"
for key in FINALS + [FINAL_EXTRA]:
    assert key == "EXTRA" or key in EXPERIMENTS or (key.startswith("AUTO:") and key[5:] in AUTO_GROUPS), f"Final không hợp lệ: {key}"
assert not PARITY_EXP or PARITY_EXP in EXPERIMENTS

# Stage chỉ đọc kết quả cũ → không cần nạp dữ liệu (bỏ qua mục 4, 3b, 7).
CAN_DU_LIEU = bool(RUN or FINALS or PARITY_EXP)
_nn_run = [k for k in RUN if EXPERIMENTS[k]["model"] not in ("rf", "xgb")]
if _nn_run and not tf.config.list_physical_devices("GPU"):
    warnings.warn(f"{len(_nn_run)} cấu hình mạng nơ-ron ({_nn_run[:4]}…) sẽ train trên CPU → rất chậm; bật GPU T4.")
print(f"STAGE = {STAGE} | DATA_ENV = {DATA_ENV} | REUSE_OLD_RESULTS = {REUSE_OLD_RESULTS} | XGB_DEVICE = {XGB_DEVICE}")
print("Sẽ chạy:", [EXPERIMENTS[k]["name"] for k in RUN])
print("Final:", FINALS, "| FINAL_EXTRA:", FINAL_EXTRA, "| kiểm tra tương đương:", PARITY_EXP or "-",
      "| test ngoài demo:", DANH_GIA_NGOAI_DEMO)

# %% [markdown]
# ## 3. Tìm input

# %%
# NB20 dựng chỉ mục file một lần (bỏ qua thư mục ảnh/video) vì dataset ảnh UP-Fall rất lớn; các notebook khác dùng rglob.
TIM_FILE = "index" if DATA_ENV == "upfall_nb20" else "rglob"
SKIP_DIRS = ("Camera_Subject", "upfall_sub", "Subject", "Videos", "videos", "video", "Lecture", "poses", "UR_Fall", "Fall", "No_Fall")
FILE_INDEX = {}
if TIM_FILE == "index":
    _t_idx = time.time()
    for _root in ROOTS:
        if not _root.exists():
            continue
        for _dp, _dns, _fns in os.walk(_root):
            _dns[:] = [d for d in _dns if not d.startswith(SKIP_DIRS)]
            for _fn in _fns:
                FILE_INDEX.setdefault(_fn, []).append(Path(_dp) / _fn)
    print(f"Chỉ mục file: {sum(len(v) for v in FILE_INDEX.values()):,} file, {time.time() - _t_idx:.0f}s")


def _all_hits(name):
    if TIM_FILE == "index":
        return list(FILE_INDEX.get(name, []))
    return [p for root in ROOTS if root.exists() for p in root.rglob(name) if p.is_file()]


def find_file(names, required=False):
    names = names if isinstance(names, (list, tuple)) else [names]
    hits = [p for name in names for p in _all_hits(name)]
    hits = sorted(set(hits), key=lambda p: (0 if "/input" in str(p).replace("\\", "/") else 1, len(str(p))))
    if not hits:
        if required:
            raise FileNotFoundError(f"Không tìm thấy: {names}")
        return None
    return hits[0]


def find_in(parent_name, name):
    """NB19+: tìm file theo tên thư mục cha (tránh lấy nhầm pose_spec của bộ khác khi gắn nhiều input)."""
    hits = [p for p in _all_hits(name) if p.parent.name == parent_name]
    return sorted(hits, key=lambda p: len(str(p)))[0] if hits else None


PATHS = {
    "selected6": find_file("mcfd_keypoint_selected6_v4_syncedgt.parquet", required=True),
    "folds": find_file(["scenario_folds_v2_1.csv", "scenario_folds_v2_1.txt"]),
    "raw17": find_file("mcfd_keypoint_coco17_raw_v4_syncedgt.parquet"),
    "ref_frame": find_file("mcfd_frame_features_causal_v2_1.parquet"),
    "ref_windows": find_file("mcfd_window_metadata_event20_v2_1.parquet"),
    "ref_oof": find_file("oof_predictions_24_scenarios.parquet"),
    # Bản gốc nạp log cũ để cộng dồn; bản gộp mặc định KHÔNG nạp (kết quả cũ đọc riêng ở mục 17).
    "prev_log": find_file(["experiments_log_v3.csv", "experiments_log_v3.txt"]) if NAP_LOG_CU else None,
}

for key, path in PATHS.items():
    print(f"{'✓' if path else '✗'} {key:12s} {path if path else '(không có)'}")

# %% [markdown]
# ## 4. Load dữ liệu và fold

# %%
V2_KEYPOINTS = ["vai_trai", "vai_phai", "khuyu_tay_trai", "khuyu_tay_phai", "hong_phai", "dau_goi_trai"]

if CAN_DU_LIEU:
    sel_cols = ["chute", "camera", "frame", "trong_gt", "ma_trang_thai"]
    for kp in V2_KEYPOINTS:
        sel_cols += [f"{kp}_x", f"{kp}_y", f"{kp}_da_noi_suy"]

    selected_df = pd.read_parquet(PATHS["selected6"], columns=sel_cols)
    labeled = (
        selected_df.loc[selected_df["trong_gt"].fillna(False).astype(bool)]
        .sort_values(["chute", "camera", "frame"])
        .reset_index(drop=True)
    )
    labeled["chute"] = labeled["chute"].astype(int)
    labeled["camera"] = labeled["camera"].astype(int)
    labeled["frame"] = labeled["frame"].astype(int)
    labeled["ma_trang_thai"] = labeled["ma_trang_thai"].astype(int)
    del selected_df
    gc.collect()

    # Nguồn tọa độ "đã quan sát": bỏ các điểm do Notebook 02 nội suy hai chiều (look-ahead).
    for kp in V2_KEYPOINTS:
        interp = labeled[f"{kp}_da_noi_suy"].fillna(False).astype(bool)
        labeled[f"{kp}_x"] = labeled[f"{kp}_x"].where(~interp)
        labeled[f"{kp}_y"] = labeled[f"{kp}_y"].where(~interp)
    labeled = labeled.drop(columns=[f"{kp}_da_noi_suy" for kp in V2_KEYPOINTS])

    RAW17_AVAILABLE = PATHS["raw17"] is not None
    if RAW17_AVAILABLE:
        import pyarrow.parquet as pq
        raw_schema = pq.read_schema(PATHS["raw17"]).names
        extra_kps = ["hong_trai", "dau_goi_phai", "co_chan_trai", "co_chan_phai", "mui", "mat_trai", "mat_phai", "tai_trai", "tai_phai"]
        raw_cols = ["chute", "camera", "frame"]
        raw_cols += [c for kp in extra_kps for c in (f"{kp}_x", f"{kp}_y") if c in raw_schema]
        raw_cols += [c for c in ["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"] if c in raw_schema]
        raw17 = pd.read_parquet(PATHS["raw17"], columns=raw_cols)
        for c in ["chute", "camera", "frame"]:
            raw17[c] = raw17[c].astype(int)
        labeled = labeled.merge(raw17, on=["chute", "camera", "frame"], how="left")
        del raw17
        gc.collect()
        print("Đã ghép cột COCO-17:", [c for c in raw_cols if c not in ("chute", "camera", "frame")])

    if PATHS["folds"] is not None:
        fold_df = pd.read_csv(PATHS["folds"])
        FOLD_MAP = dict(zip(fold_df["chute"].astype(int), fold_df["fold"].astype(int)))
    elif PATHS["ref_windows"] is not None:
        ref_w = pd.read_parquet(PATHS["ref_windows"], columns=["chute", "fold"]).drop_duplicates()
        FOLD_MAP = dict(zip(ref_w["chute"].astype(int), ref_w["fold"].astype(int)))
    else:
        raise FileNotFoundError("Cần scenario_folds_v2_1.csv hoặc mcfd_window_metadata_event20_v2_1.parquet để giữ đúng fold V2.")

    assert set(FOLD_MAP) == set(labeled["chute"].unique()), "Fold map không khớp danh sách chute"
    labeled["fold"] = labeled["chute"].map(FOLD_MAP).astype(int)

    print("Frame có GT:", len(labeled))
    print("Scenario:", labeled["chute"].nunique(), "| Camera:", labeled["camera"].nunique())
    display(labeled.groupby("fold")["chute"].unique().to_frame("chutes"))

# %% [markdown]
# ## 3b. Dữ liệu ngoài (Le2i, URFD) và bản sao augmentation
#
# Mã fold: 0-4 = dữ liệu gốc (MCFD + Le2i [+ UP-Fall]); 10+f = bản FPS thấp; 20+f = bản hình học; 30+f = bản 8 FPS giả lập
# (chỉ đánh giá); 50+f = Le2i pose 640; 90/91 = URFD pose 1280/640; 92/93 = URFD 1280/640 ở 8 FPS giả lập.
# Bản sao mang mã chute riêng (chute gốc + 1000 × nhóm) nên không bao giờ lẫn vào VAL/TEST.
#
# `DATA_ENV` (theo STAGE) quyết định dữ liệu nạp - phải đúng như notebook gốc vì scaler, VAL và OOF phụ thuộc toàn bộ dữ liệu:
#
# | DATA_ENV | Notebook gốc | Dữ liệu |
# |---|---|---|
# | `mcfd` | 11 | chỉ MCFD (không nạp Le2i/URFD; bản sao augmentation MCFD vẫn tạo nhưng không dùng) |
# | `t3` | 15, 21, 22, 23, 26, 37 | MCFD + Le2i (5 fold) + URFD (test ngoài) |
# | `upfall_nb19` | 19, 19b | `t3` + UP-Fall người 11, 12, 16, 17 (keypoint NB18, nhãn CompleteDataSet) |
# | `upfall_nb20` | 20, 20b | `t3` + UP-Fall 7 người (NB17 + NB18) |
# | `upfall_alldets` | 31, 31b | `t3` + UP-Fall 10 người × 2 camera (alldets NB28, track người làm thí nghiệm) |

# %%
if CAN_DU_LIEU:
    import pickle
    import glob as _glob

    G_LOWFPS, G_GEOM, G_EVAL8, G_LE2I640 = 1, 2, 3, 5
    URFD_CODES = {"m1280": 90, "m640": 91}
    URFD8_CODES = {"m1280": 92, "m640": 93}
    EVAL_FOLDS = list(range(N_FOLDS))
    DATASET_OF = {int(c): "mcfd" for c in labeled["chute"].unique()}
    XY_PAIRS = [(c, c[:-2] + "_y") for c in labeled.columns if c.endswith("_x") and c[:-2] + "_y" in labeled.columns]
    BBOX_COLS = [c for c in ["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"] if c in labeled.columns]
    VALUE_COLS = [c for p in XY_PAIRS for c in p] + BBOX_COLS
    BASE_COLS = ["chute", "camera", "frame", "ma_trang_thai", "fold"]
    print("Cột tọa độ dùng cho dữ liệu ngoài / augmentation:", len(VALUE_COLS))


    def code(group, f):
        return group * 10 + f


    def interp_fill(vals, kept, n_total):
        """Giữ các dòng `kept`, nội suy các dòng giữa giống `interpolate_rows` của demo (NaN ở một đầu → lấy dòng sau).

        Trả về mảng cho các vị trí kept[0]..kept[-1]."""
        n0, n1 = int(kept[0]), int(kept[-1])
        out = np.empty((n1 - n0 + 1, vals.shape[1]), dtype=np.float64)
        out[kept - n0] = vals[kept]
        for a_, b_ in zip(kept[:-1], kept[1:]):
            if b_ - a_ <= 1:
                continue
            pa, pb = vals[a_], vals[b_]
            both = np.isfinite(pa) & np.isfinite(pb)
            alpha = ((np.arange(a_ + 1, b_) - a_) / (b_ - a_))[:, None]
            out[a_ + 1 - n0:b_ - n0] = np.where(both[None, :], pa[None, :] + alpha * (pb - pa)[None, :], pb[None, :])
        return out, n0, n1


    def lowfps_kept(n, k=None, phase=0, fps=None):
        if fps:
            kept = np.unique(np.round(np.arange(0, n / FPS, 1.0 / fps) * FPS).astype(int))
        else:
            kept = np.arange(phase, n, k)
        return kept[kept < n]


    def resample_stream(seg, kept):
        """seg: các frame liên tục của một stream (đã sort). Trả về DataFrame đã mô phỏng pose chậm."""
        if len(kept) < 2:
            return None
        vals, n0, n1 = interp_fill(seg[VALUE_COLS].to_numpy(dtype=np.float64), kept, len(seg))
        out = seg.iloc[n0:n1 + 1][BASE_COLS].copy()
        out[VALUE_COLS] = vals
        return out


    def geom_transform(seg, rng):
        seg = seg.copy()
        for cx_, cy_ in XY_PAIRS:  # (0,0) phải được coi là mất TRƯỚC khi biến đổi
            z = (seg[cx_] < 1) & (seg[cy_] < 1)
            seg.loc[z, [cx_, cy_]] = np.nan
        th = np.deg2rad(rng.uniform(-12, 12))
        s, sy = rng.uniform(0.85, 1.15), rng.uniform(0.75, 1.10)
        tx, ty = rng.uniform(-40, 40), rng.uniform(-30, 30)
        c0, c1 = FRAME_WIDTH / 2, FRAME_HEIGHT / 2

        def f(x, y):
            dx, dy = x - c0, y - c1
            return c0 + s * (np.cos(th) * dx - np.sin(th) * dy) + tx, c1 + s * sy * (np.sin(th) * dx + np.cos(th) * dy) + ty

        for cx_, cy_ in XY_PAIRS:
            seg[cx_], seg[cy_] = f(seg[cx_].to_numpy(), seg[cy_].to_numpy())
        if BBOX_COLS:
            xs, ys = [], []
            for bx, by in (("bbox_x1", "bbox_y1"), ("bbox_x2", "bbox_y1"), ("bbox_x1", "bbox_y2"), ("bbox_x2", "bbox_y2")):
                x_, y_ = f(seg[bx].to_numpy(), seg[by].to_numpy())
                xs.append(x_)
                ys.append(y_)
            xs, ys = np.vstack(xs), np.vstack(ys)
            seg["bbox_x1"], seg["bbox_x2"] = xs.min(0), xs.max(0)
            seg["bbox_y1"], seg["bbox_y2"] = ys.min(0), ys.max(0)
        return seg


    def segments(df):
        for _, g in df.groupby(["chute", "camera"], sort=False):
            g = g.sort_values("frame")
            sid = g["frame"].diff().ne(1).cumsum()
            for _, seg in g.groupby(sid, sort=False):
                yield seg.reset_index(drop=True)


    # ---- đọc keypoint Le2i / URFD từ output Notebook 14 ----
    def interpolate_row_dicts(prev, cur, alpha):
        out = {}
        for k_, v in cur.items():
            p_ = prev.get(k_, np.nan)
            out[k_] = p_ + alpha * (v - p_) if (np.isfinite(p_) and np.isfinite(v)) else v
        return out


    def rows_to_30hz(rows, src_fps):
        src_fps = src_fps if 5 <= src_fps <= 121 else 25.0
        out, prev_row, prev_tick = [], None, -1
        for i, row in enumerate(rows):
            tick = int(round(i / src_fps * FPS))
            for j in range(prev_tick + 1, tick + 1):
                out.append(row if (prev_row is None or j == tick) else interpolate_row_dicts(prev_row, row, (j - prev_tick) / (tick - prev_tick)))
            prev_row, prev_tick = row, tick
        return out, src_fps


    EXT_SPEC = {}
    for cfg_name in ("m1280", "m640"):
        hit = find_in("mcfd_external_eval", f"pose_spec_{cfg_name}.json") if DATA_ENV != "mcfd" else None
        if hit is not None:
            EXT_SPEC[cfg_name] = (hit, json.load(open(hit, encoding="utf-8")))
    print("Keypoint dữ liệu ngoài:", {k: str(v[0]) for k, v in EXT_SPEC.items()})

    LE2I_GT = {}
    _txt_files = ([p for name, ps in FILE_INDEX.items() if name.endswith(".txt") for p in ps] if TIM_FILE == "index"
                  else [ann for r in ROOTS if r.exists() for ann in r.rglob("*.txt")])
    for r in [None]:
        if True:
            for ann in _txt_files:
                if ann.parent.name.startswith("Annotation"):
                    lines = [l.strip() for l in open(ann, encoding="utf-8", errors="ignore") if l.strip()]
                    try:
                        s_, e_ = int(float(lines[0])), int(float(lines[1]))
                    except Exception:
                        continue
                    LE2I_GT[f"{ann.parents[1].name}/{ann.stem}"] = (s_, e_) if (s_ > 0 and e_ >= s_) else None
    URFD_LAB = None
    hit = find_file("urfall-cam0-falls.csv")
    if hit is not None:
        URFD_LAB = pd.read_csv(hit, header=None).iloc[:, :3]
        URFD_LAB.columns = ["seq", "frame", "label"]
    print(f"Nhãn Le2i: {len(LE2I_GT)} file | nhãn URFD: {'có' if URFD_LAB is not None else 'KHÔNG'}")

    ext_parts, le2i_fold = [], {}
    if EXT_SPEC:
        spec0 = EXT_SPEC.get("m1280", next(iter(EXT_SPEC.values())))[1]["videos"]
        le2i_items = [(k_, v) for k_, v in enumerate(spec0) if "/" in v["name"] and v["name"] in LE2I_GT]
        urfd_items = [(k_, v) for k_, v in enumerate(spec0) if "/" not in v["name"]]
        # fold Le2i: theo video, xoay vòng trong từng phòng
        by_scene = {}
        for k_, v in le2i_items:
            by_scene.setdefault(v["name"].split("/")[0], []).append(v["name"])
        for si, (scene, names) in enumerate(sorted(by_scene.items())):
            for ri, nm in enumerate(sorted(names)):
                le2i_fold[nm] = (ri + si) % N_FOLDS
        le2i_id = {v["name"]: 100 + i for i, (_, v) in enumerate(le2i_items)}
        urfd_id = {v["name"]: j for j, (_, v) in enumerate(urfd_items)}

        def ext_frame(rows30, chute, fold, states):
            df = pd.DataFrame(rows30)
            df = df.reindex(columns=VALUE_COLS)
            df.insert(0, "chute", chute)
            df.insert(1, "camera", 0)
            df.insert(2, "frame", np.arange(len(df)))
            df.insert(3, "ma_trang_thai", states[: len(df)])
            df.insert(4, "fold", fold)
            return df

        for cfg_name, (spec_path, spec) in EXT_SPEC.items():
            base = spec_path.parent / "poses" / cfg_name
            for k_, v in enumerate(spec["videos"]):
                pk = base / f"{k_:04d}.pkl"
                if not pk.exists():
                    continue
                data_ = pickle.load(open(pk, "rb"))
                rows30, src_fps = rows_to_30hz(data_["rows"], data_["src_fps"])
                n = len(rows30)
                states = np.ones(n, dtype=int)
                nm = v["name"]
                if nm in le2i_id:
                    lab = LE2I_GT[nm]
                    if lab is not None:
                        a_ = int(round((lab[0] - 1) / src_fps * FPS))
                        b_ = int(round((lab[1] - 1) / src_fps * FPS))
                        states[a_:b_ + 1] = 2
                        states[b_ + 1:] = 3
                    if cfg_name == "m1280":
                        chute, fold = le2i_id[nm], le2i_fold[nm]
                    else:
                        chute, fold = 5000 + le2i_id[nm], code(G_LE2I640, le2i_fold[nm])
                    DATASET_OF[chute] = "le2i"
                elif nm in urfd_id:
                    if URFD_LAB is not None and nm.startswith("fall"):
                        g = URFD_LAB[URFD_LAB["seq"] == nm.replace("-cam0", "")]
                        st = g.set_index("frame")["label"].map({-1: 1, 0: 2, 1: 3})
                        for fr, sv in st.items():
                            if 1 <= fr <= n:
                                states[int(fr) - 1] = int(sv)
                    chute = (300 if cfg_name == "m1280" else 400) + urfd_id[nm]
                    fold = URFD_CODES[cfg_name]
                    DATASET_OF[chute] = "urfd"
                else:
                    continue
                ext_parts.append(ext_frame(rows30, chute, fold, states))
        print(f"Le2i: {len(le2i_id)} video, URFD: {len(urfd_id)} video, {len(ext_parts)} stream (mọi cấu hình pose)")
    else:
        warnings.warn("Không có output Notebook 14 → chỉ dùng MCFD.")

    # ---- UP-Fall: nạp đúng như notebook gốc tương ứng với DATA_ENV ----
    CHUTE_ACT = {}   # chute UP-Fall → mã hoạt động (NB31, dùng cho trọng số động tác dễ nhầm)
    n_upf = 0
    if DATA_ENV == "upfall_nb19":
        # Notebook 19 / 19b: UP-Fall người 11, 12, 16, 17 (keypoint Notebook 18) → fold theo người; người 7-9 để test ngoài
        UPF_SPEC = find_in("upfall_rest", "pose_spec_m1280.json")
        UPF_LABELS = next((p for r in ROOTS if r.exists() for p in sorted(r.rglob("CompleteDataSet*.csv"))), None)
        UPF_TEST_SUBJECTS = {7, 8, 9}
        n_upf = 0
        if UPF_SPEC is not None and UPF_LABELS is not None:
            import re as _re
            PNG_RE = _re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2})_(\d{2})_(\d{2})(?:\.(\d+))?$")

            def _png_time(p):
                m_ = PNG_RE.match(p.stem)
                return pd.Timestamp(f"{m_.group(1)}T{m_.group(2)}:{m_.group(3)}:{m_.group(4)}.{(m_.group(5) or '0')[:6].ljust(6, '0')}")

            ulab = pd.read_csv(UPF_LABELS, skiprows=2, header=None, usecols=[0, 43, 44, 45, 46])
            ulab.columns = ["ts", "subject", "activity", "trial", "tag"]
            ulab["ts"] = pd.to_datetime(ulab["ts"], errors="coerce")
            ulab = ulab.dropna(subset=["ts"]).sort_values("ts")
            spec_u = json.load(open(UPF_SPEC, encoding="utf-8"))["videos"]
            subjects = sorted({int(_re.match(r"S(\d+)_", v["name"]).group(1)) for v in spec_u} - UPF_TEST_SUBJECTS)
            SUBJ_FOLD = {s: i % N_FOLDS for i, s in enumerate(subjects)}
            print("UP-Fall train - người → fold:", SUBJ_FOLD)

            def rows_30hz_times(rows, times):
                out, prev_row, prev_tick = [], None, -1
                for t, row in zip(times, rows):
                    tick = int(round(t * FPS))
                    if tick <= prev_tick:
                        continue
                    for j in range(prev_tick + 1, tick + 1):
                        out.append(row if (prev_row is None or j == tick) else interpolate_row_dicts(prev_row, row, (j - prev_tick) / (tick - prev_tick)))
                    prev_row, prev_tick = row, tick
                return out

            for k_, v in enumerate(spec_u):
                s_, a_, t_, c_ = map(int, _re.match(r"S(\d+)_A(\d+)_T(\d+)_C(\d+)", v["name"]).groups())
                if s_ in UPF_TEST_SUBJECTS:
                    continue
                pk_path = UPF_SPEC.parent / "poses" / "m1280" / f"{k_:04d}.pkl"
                if not pk_path.exists():
                    continue
                data_ = pickle.load(open(pk_path, "rb"))
                g_lab = ulab[(ulab["subject"] == s_) & (ulab["activity"] == a_) & (ulab["trial"] == t_)]
                names = [n for n in os.listdir(v["video"]) if n.endswith(".png") and PNG_RE.match(n[:-4])] if Path(v["video"]).exists() else []
                if data_.get("t") is None or (not names and not len(g_lab)):
                    continue
                # t0 = thời điểm ảnh đầu tiên; nếu không đọc được thư mục ảnh thì lấy mốc nhãn đầu tiên (xấp xỉ, chỉ để chạy thử)
                t0 = min(_png_time(Path(n)) for n in names) if names else g_lab["ts"].iloc[0]
                rows30 = rows_30hz_times(data_["rows"], data_["t"])
                tick_ts = pd.DataFrame({"ts": t0 + pd.to_timedelta(np.arange(len(rows30)) / FPS, unit="s")})
                tags = pd.merge_asof(tick_ts, g_lab[["ts", "tag"]], on="ts", direction="nearest", tolerance=pd.Timedelta("200ms"))["tag"].to_numpy()
                states = np.ones(len(rows30), dtype=int)
                if a_ <= 5:
                    states[(tags >= 1) & (tags <= 5)] = 2
                states[tags == 11] = 3
                chute = 600 + k_
                DATASET_OF[chute] = "upfall"
                ext_parts.append(ext_frame(rows30, chute, SUBJ_FOLD[s_], states))
                n_upf += 1
        print(f"UP-Fall: {n_upf} đoạn đưa vào CV")
    elif DATA_ENV == "upfall_nb20":
        # Notebook 20 / 20b: UP-Fall 7 người (keypoint Notebook 17 + 18), mọi người vào CV
        UPF_SPECS = [p for p in (find_in("upfall_eval", "pose_spec_m1280.json"), find_in("upfall_rest", "pose_spec_m1280.json")) if p is not None]
        UPF_SPEC = UPF_SPECS[0] if UPF_SPECS else None
        UPF_LABELS = next((p for name, ps in sorted(FILE_INDEX.items()) if name.startswith("CompleteDataSet") and name.endswith(".csv") for p in ps), None)
        UPF_TEST_SUBJECTS = set()  # NB20: mọi người đều vào CV
        n_upf = 0
        if UPF_SPEC is not None and UPF_LABELS is not None:
            import re as _re
            PNG_RE = _re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2})_(\d{2})_(\d{2})(?:\.(\d+))?$")

            def _png_time(p):
                m_ = PNG_RE.match(p.stem)
                return pd.Timestamp(f"{m_.group(1)}T{m_.group(2)}:{m_.group(3)}:{m_.group(4)}.{(m_.group(5) or '0')[:6].ljust(6, '0')}")

            ulab = pd.read_csv(UPF_LABELS, skiprows=2, header=None, usecols=[0, 43, 44, 45, 46])
            ulab.columns = ["ts", "subject", "activity", "trial", "tag"]
            ulab["ts"] = pd.to_datetime(ulab["ts"], errors="coerce")
            ulab = ulab.dropna(subset=["ts"]).sort_values("ts")
            spec_all = [(sp, k_, v) for sp in UPF_SPECS for k_, v in enumerate(json.load(open(sp, encoding="utf-8"))["videos"])]
            subjects = sorted({int(_re.match(r"S(\d+)_", v["name"]).group(1)) for _, _, v in spec_all} - UPF_TEST_SUBJECTS)
            SUBJ_FOLD = {s: i % N_FOLDS for i, s in enumerate(subjects)}
            print("UP-Fall train - người → fold:", SUBJ_FOLD)

            def rows_30hz_times(rows, times):
                out, prev_row, prev_tick = [], None, -1
                for t, row in zip(times, rows):
                    tick = int(round(t * FPS))
                    if tick <= prev_tick:
                        continue
                    for j in range(prev_tick + 1, tick + 1):
                        out.append(row if (prev_row is None or j == tick) else interpolate_row_dicts(prev_row, row, (j - prev_tick) / (tick - prev_tick)))
                    prev_row, prev_tick = row, tick
                return out

            for gi, (sp, k_, v) in enumerate(spec_all):
                s_, a_, t_, c_ = map(int, _re.match(r"S(\d+)_A(\d+)_T(\d+)_C(\d+)", v["name"]).groups())
                if s_ in UPF_TEST_SUBJECTS:
                    continue
                pk_path = sp.parent / "poses" / "m1280" / f"{k_:04d}.pkl"
                if not pk_path.exists():
                    continue
                data_ = pickle.load(open(pk_path, "rb"))
                g_lab = ulab[(ulab["subject"] == s_) & (ulab["activity"] == a_) & (ulab["trial"] == t_)]
                names = [n for n in os.listdir(v["video"]) if n.endswith(".png") and PNG_RE.match(n[:-4])] if Path(v["video"]).exists() else []
                if data_.get("t") is None or (not names and not len(g_lab)):
                    continue
                # t0 = thời điểm ảnh đầu tiên; nếu không đọc được thư mục ảnh thì lấy mốc nhãn đầu tiên (xấp xỉ, chỉ để chạy thử)
                t0 = min(_png_time(Path(n)) for n in names) if names else g_lab["ts"].iloc[0]
                rows30 = rows_30hz_times(data_["rows"], data_["t"])
                tick_ts = pd.DataFrame({"ts": t0 + pd.to_timedelta(np.arange(len(rows30)) / FPS, unit="s")})
                tags = pd.merge_asof(tick_ts, g_lab[["ts", "tag"]], on="ts", direction="nearest", tolerance=pd.Timedelta("200ms"))["tag"].to_numpy()
                states = np.ones(len(rows30), dtype=int)
                if a_ <= 5:
                    states[(tags >= 1) & (tags <= 5)] = 2
                states[tags == 11] = 3
                chute = 20000 + gi  # dải mã riêng, không trùng MCFD/Le2i/URFD và bản sao (+1000×nhóm)
                DATASET_OF[chute] = "upfall"
                ext_parts.append(ext_frame(rows30, chute, SUBJ_FOLD[s_], states))
                n_upf += 1
        print(f"UP-Fall: {n_upf} đoạn đưa vào CV")
    elif DATA_ENV == "upfall_alldets":
        # Notebook 31 / 31b: UP-Fall 10 người × camera 1 + 2 từ NB28 (mọi người phát hiện được) → track người làm thí nghiệm
        import glob as _gl2, re
        from fallcore import IoUTracker as _IoUTracker, det_to_row as _det_to_row
        UPF_FILES = sorted(_gl2.glob("/kaggle/input/**/alldets/upfall_cam*/*.pkl", recursive=True)
                           + _gl2.glob(os.environ.get("UPF_ALLDETS", "__none__") + "/upfall_cam*/*.pkl"))
        UPF_SUBJECTS = sorted({int(re.search(r"S(\d+)_A", f).group(1)) for f in UPF_FILES})
        SUBJ_FOLD = {int(s): k for k, g in enumerate(np.array_split(UPF_SUBJECTS, N_FOLDS)) for s in g} if UPF_SUBJECTS else {}
        print("UP-Fall:", len(UPF_FILES), "lần thử × camera | người → fold:", SUBJ_FOLD)
        _trial_id = {}


        def _rows_30hz_times(rows, times):
            out, src_, prev_row, prev_tick = [], [], None, -1
            for i_, (t_, row) in enumerate(zip(times, rows)):
                tick = int(round(t_ * FPS))
                if tick <= prev_tick:
                    continue
                for j in range(prev_tick + 1, tick + 1):
                    out.append(row if (prev_row is None or j == tick) else interpolate_row_dicts(prev_row, row, (j - prev_tick) / (tick - prev_tick)))
                    src_.append(i_)
                prev_row, prev_tick = row, tick
            return out, np.array(src_)


        n_upf, n_upf_skip = 0, 0
        for f_ in UPF_FILES:
            s_, a_, t_, c_ = map(int, re.search(r"S(\d+)_A(\d+)_T(\d+)_C(\d+)", os.path.basename(f_)).groups())
            d_ = pickle.load(open(f_, "rb"))
            times_ = np.asarray(d_["t"], float)
            trk = _IoUTracker()
            per_frame = [trk.update(D_, float(tt)) for D_, tt in zip(d_["dets"], times_)]
            motion, boxes = {}, {}
            for fr_, lst in enumerate(per_frame):
                for tid, det_ in lst:
                    if det_ is not None:
                        boxes.setdefault(tid, []).append((fr_, det_[:4]))
            for tid, bl in boxes.items():
                b_ = np.array([x[1] for x in bl])
                if times_[bl[-1][0]] - times_[bl[0][0]] < 1.0:
                    continue
                c2 = np.c_[(b_[:, 0] + b_[:, 2]) / 2, (b_[:, 1] + b_[:, 3]) / 2]
                motion[tid] = float(np.abs(np.diff(c2, axis=0)).sum() / (np.median(b_[:, 3] - b_[:, 1]) + 1e-6))
            if not motion:
                n_upf_skip += 1
                continue
            subj = max(motion, key=motion.get)
            fr_idx = [fr_ for fr_, lst in enumerate(per_frame) if any(tid == subj for tid, _ in lst)]
            rows_ = [_det_to_row(dict(per_frame[fr_])[subj]) for fr_ in fr_idx]
            rows30, src_ = _rows_30hz_times(rows_, times_[fr_idx] - times_[fr_idx[0]])
            if len(rows30) < 40:
                n_upf_skip += 1
                continue
            tags = np.asarray(d_["tags"], float)[np.asarray(fr_idx)[src_]]
            states = np.ones(len(rows30), dtype=int)
            if a_ <= 5:
                states[(tags >= 1) & (tags <= 5)] = 2
            states[tags == 11] = 3
            chute = 500 + _trial_id.setdefault((s_, a_, t_), len(_trial_id))
            df_ = pd.DataFrame(rows30).reindex(columns=VALUE_COLS)
            df_.insert(0, "chute", chute); df_.insert(1, "camera", c_); df_.insert(2, "frame", np.arange(len(df_)))
            df_.insert(3, "ma_trang_thai", states); df_.insert(4, "fold", SUBJ_FOLD[s_])
            ext_parts.append(df_)
            DATASET_OF[chute] = "upfall"
            CHUTE_ACT[chute] = a_
            n_upf += 1
        assert max(_trial_id.values(), default=0) + 500 < 1000, "mã chute UP-Fall vượt 999"
        print(f"UP-Fall: {n_upf} stream đưa vào CV ({n_upf_skip} bỏ qua vì quá ngắn / không có người)")
    mem("đã nạp dữ liệu ngoài")

    orig_ext = pd.concat(ext_parts, ignore_index=True) if ext_parts else pd.DataFrame(columns=BASE_COLS + VALUE_COLS)
    base_rows = pd.concat([labeled[BASE_COLS + VALUE_COLS], orig_ext[orig_ext["fold"] < N_FOLDS]], ignore_index=True)

    aug_parts = []
    rng_aug = np.random.default_rng(2026)
    n_segs = 0
    for seg in segments(base_rows):
        n_segs += 1
        c0_, f0_ = int(seg["chute"].iloc[0]), int(seg["fold"].iloc[0])
        n = len(seg)
        k = int(rng_aug.integers(2, 5))
        out = resample_stream(seg, lowfps_kept(n, k, int(rng_aug.integers(0, k))))
        if out is not None:
            out["chute"], out["fold"] = c0_ + 1000 * G_LOWFPS, code(G_LOWFPS, f0_)
            DATASET_OF[c0_ + 1000 * G_LOWFPS] = DATASET_OF[c0_]
            aug_parts.append(out)
        gseg = geom_transform(seg, rng_aug)
        k = int(rng_aug.integers(1, 5))
        out = gseg[BASE_COLS + VALUE_COLS].copy() if k == 1 else resample_stream(gseg, lowfps_kept(n, k, int(rng_aug.integers(0, k))))
        if out is not None:
            out["chute"], out["fold"] = c0_ + 1000 * G_GEOM, code(G_GEOM, f0_)
            DATASET_OF[c0_ + 1000 * G_GEOM] = DATASET_OF[c0_]
            aug_parts.append(out)
        out = resample_stream(seg, lowfps_kept(n, fps=8))
        if out is not None:
            out["chute"], out["fold"] = c0_ + 1000 * G_EVAL8, code(G_EVAL8, f0_)
            DATASET_OF[c0_ + 1000 * G_EVAL8] = DATASET_OF[c0_]
            aug_parts.append(out)
    # URFD ở 8 FPS giả lập
    for seg in segments(orig_ext[orig_ext["fold"].isin(list(URFD_CODES.values()))]):
        out = resample_stream(seg, lowfps_kept(len(seg), fps=8))
        if out is not None:
            c0_ = int(seg["chute"].iloc[0])
            out["chute"] = c0_ + 1000 * G_EVAL8
            out["fold"] = URFD8_CODES["m1280" if c0_ < 400 else "m640"]
            aug_parts.append(out)

    new_rows = pd.concat([orig_ext] + aug_parts, ignore_index=True)
    for c_ in new_rows["chute"].unique():
        c_ = int(c_)
        if c_ not in DATASET_OF:
            DATASET_OF[c_] = DATASET_OF.get(c_ % 1000, "le2i" if 100 <= c_ % 1000 < 300 else ("urfd" if c_ % 1000 >= 300 else "mcfd"))
    mem("đã tạo bản sao augmentation")
    labeled = pd.concat([labeled[BASE_COLS + VALUE_COLS], new_rows], ignore_index=True)  # NB19: bỏ cột không dùng để giảm RAM
    labeled["chute"] = labeled["chute"].astype(int)
    labeled["camera"] = labeled["camera"].astype(int)
    labeled["frame"] = labeled["frame"].astype(int)
    labeled["ma_trang_thai"] = labeled["ma_trang_thai"].astype(int)
    labeled["fold"] = labeled["fold"].astype(int)
    FOLD_MAP = labeled.groupby("chute")["fold"].first().astype(int).to_dict()
    del base_rows, aug_parts, new_rows
    gc.collect()
    summary_rows = (labeled[["fold", "chute", "frame"]].assign(dataset=labeled["chute"].map(DATASET_OF))
                    .groupby(["fold", "dataset"]).agg(streams=("chute", "nunique"), frames=("frame", "size")))
    print(f"Đã tạo bản sao cho {n_segs} đoạn liên tục. Tổng số frame: {len(labeled):,}")
    display(summary_rows)
    mem("xong bảng dữ liệu")



def fold_roles(outer_fold):
    test_fold = outer_fold
    val_fold = (outer_fold + 1) % N_FOLDS
    train_folds = [f for f in range(N_FOLDS) if f not in (test_fold, val_fold)]
    return train_folds, val_fold, test_fold

# %% [markdown]
# ## 5. Feature builder (causal)
#
# Port trực tiếp từ Notebook 03 v2.1 và mở rộng:
#
# - `keypoint_mode="midpoints"`: điểm giữa hai bên; điểm tham chiếu hông là `mid_hong`.
# - `drop_abs_position=True`: bỏ `hip_x_frame`, `hip_y_frame` (giữ vận tốc hông).
# - `shape_features=True`: thêm `hip_vx_body`, `hip_vy_body`, `torso_height_rel`, `hip_drop_15`, `kp_extent_ratio` và bbox (nếu có COCO-17).
#
# Mọi phép tính chỉ dùng frame hiện tại và quá khứ.

# %%
HEAD_KPS = ["mui", "mat_trai", "mat_phai", "tai_trai", "tai_phai"]
MIDPOINT_SPEC = {
    "mid_vai": ["vai_trai", "vai_phai"],
    "mid_khuyu_tay": ["khuyu_tay_trai", "khuyu_tay_phai"],
    "mid_hong": ["hong_trai", "hong_phai"],
    "mid_dau_goi": ["dau_goi_trai", "dau_goi_phai"],
}


def point_spec(cfg):
    """Trả về (points, sources, hip_point, shoulder_points, rel_points)."""
    if cfg["keypoint_mode"] == "selected6":
        points = list(V2_KEYPOINTS)
        sources = {kp: [kp] for kp in points}
        return points, sources, "hong_phai", ["vai_trai", "vai_phai"], points

    if cfg["keypoint_mode"] != "midpoints":
        raise ValueError(cfg["keypoint_mode"])

    sources = {}
    for name, sides in MIDPOINT_SPEC.items():
        avail = [s for s in sides if f"{s}_x" in labeled.columns]
        if len(avail) < len(sides):
            warnings.warn(f"{name}: thiếu {set(sides) - set(avail)} (chưa Add COCO-17), dùng {avail}")
        if avail:
            sources[name] = avail
    points = list(sources)
    rel_points = [p for p in points if p != "mid_hong"]
    return points, sources, "mid_hong", ["mid_vai"], rel_points


def feature_names(cfg):
    points, sources, hip_point, shoulder_points, rel_points = point_spec(cfg)
    continuous = []
    for p in rel_points:
        continuous += [f"{p}_x_rel", f"{p}_y_rel", f"{p}_vx", f"{p}_vy", f"{p}_speed"]
    if not cfg["drop_abs_position"]:
        continuous += ["hip_x_frame", "hip_y_frame"]
    continuous += ["hip_vx_frame", "hip_vy_frame", "torso_angle_sin", "torso_angle_cos", "pose_obs_ratio"]
    if cfg["shape_features"]:
        continuous += ["hip_vx_body", "hip_vy_body", "torso_height_rel", "hip_drop_15", "kp_extent_ratio"]
        if "bbox_x1" in labeled.columns:
            continuous += ["bbox_aspect", "bbox_h_rel"]
    ext = cfg.get("ext_feats") or []
    if "acc" in ext:
        continuous += ["hip_vy_s3", "hip_ay_body"]
    if "head" in ext:
        continuous += ["head_hip_rel", "head_vy_body"]
    if "joint" in ext:
        continuous += ["knee_angle", "hip_angle"]
    binary = []
    for p in points:
        binary += [f"{p}_obs", f"{p}_ffill"]
    return continuous, binary


_MASKED_CACHE = {}


def coordinate_source(cfg):
    """Trả về bảng tọa độ; nếu mask_zero_kp thì điểm có x<1 và y<1 được coi là mất."""
    if not cfg.get("mask_zero_kp", False):
        return labeled
    if "masked" not in _MASKED_CACHE:
        df = labeled.copy()
        n_masked = 0
        for c in [c for c in df.columns if c.endswith("_x")]:
            kp = c[:-2]
            if f"{kp}_y" not in df.columns:
                continue
            zero = (df[f"{kp}_x"] < 1) & (df[f"{kp}_y"] < 1)
            n_masked += int(zero.sum())
            df.loc[zero, [f"{kp}_x", f"{kp}_y"]] = np.nan
        print(f"mask_zero_kp: đã loại {n_masked} điểm (0,0)")
        _MASKED_CACHE["masked"] = df
    return _MASKED_CACHE["masked"]


def build_frame_features(cfg):
    points, sources, hip_point, shoulder_points, rel_points = point_spec(cfg)
    continuous, binary = feature_names(cfg)
    parts = []

    for (chute, camera), g in coordinate_source(cfg).groupby(["chute", "camera"], sort=False):
        g = g.sort_values("frame")
        segment_id = g["frame"].diff().ne(1).cumsum()

        for _, seg in g.groupby(segment_id, sort=False):
            out = seg[["chute", "camera", "frame", "ma_trang_thai", "fold"]].copy()
            causal = {}

            for p in points:
                xs = seg[[f"{s}_x" for s in sources[p]]]
                ys = seg[[f"{s}_y" for s in sources[p]]]
                ok_sides = xs.notna().to_numpy() & ys.notna().to_numpy()
                if len(sources[p]) == 1 or not cfg["mid_require_both"]:
                    raw_ok = ok_sides.any(axis=1)
                else:
                    raw_ok = ok_sides.all(axis=1)
                raw_ok = pd.Series(raw_ok, index=seg.index)
                x_obs = xs.mean(axis=1, skipna=True).where(raw_ok)
                y_obs = ys.mean(axis=1, skipna=True).where(raw_ok)
                x_fill = x_obs.ffill(limit=MAX_CAUSAL_FFILL)
                y_fill = y_obs.ffill(limit=MAX_CAUSAL_FFILL)
                causal[p] = (x_fill, y_fill)
                out[f"{p}_obs"] = raw_ok.astype(np.float32)
                out[f"{p}_ffill"] = ((~raw_ok) & x_fill.notna() & y_fill.notna()).astype(np.float32)

            shoulder_x = pd.concat([causal[p][0] for p in shoulder_points], axis=1).mean(axis=1, skipna=True)
            shoulder_y = pd.concat([causal[p][1] for p in shoulder_points], axis=1).mean(axis=1, skipna=True)
            hip_x, hip_y = causal[hip_point]

            scale_raw = np.hypot(shoulder_x - hip_x, shoulder_y - hip_y)
            scale_raw = scale_raw.where(scale_raw >= MIN_TORSO_SCALE_PX)
            body_scale = scale_raw.expanding(min_periods=5).median().ffill()
            contiguous = seg["frame"].diff().eq(1)
            VK = max(int(cfg.get("vel_lag", 1)), 1)

            for p in rel_points:
                x_rel = (causal[p][0] - hip_x) / body_scale
                y_rel = (causal[p][1] - hip_y) / body_scale
                vx = x_rel.diff(VK).where(contiguous) * FPS / VK
                vy = y_rel.diff(VK).where(contiguous) * FPS / VK
                out[f"{p}_x_rel"] = x_rel
                out[f"{p}_y_rel"] = y_rel
                out[f"{p}_vx"] = vx
                out[f"{p}_vy"] = vy
                out[f"{p}_speed"] = np.hypot(vx, vy)

            hip_x_frame = hip_x / FRAME_WIDTH
            hip_y_frame = hip_y / FRAME_HEIGHT
            out["hip_x_frame"] = hip_x_frame
            out["hip_y_frame"] = hip_y_frame
            out["hip_vx_frame"] = hip_x_frame.diff(VK).where(contiguous) * FPS / VK
            out["hip_vy_frame"] = hip_y_frame.diff(VK).where(contiguous) * FPS / VK

            torso_angle = np.arctan2(shoulder_y - hip_y, shoulder_x - hip_x)
            out["torso_angle_sin"] = np.sin(torso_angle)
            out["torso_angle_cos"] = np.cos(torso_angle)
            out["pose_obs_ratio"] = out[[f"{p}_obs" for p in points]].mean(axis=1)

            if cfg["shape_features"]:
                out["hip_vx_body"] = (hip_x.diff(VK) / body_scale).where(contiguous) * FPS / VK
                out["hip_vy_body"] = (hip_y.diff(VK) / body_scale).where(contiguous) * FPS / VK
                out["torso_height_rel"] = (hip_y - shoulder_y) / body_scale
                out["hip_drop_15"] = (hip_y - hip_y.rolling(16, min_periods=1).min()) / body_scale
                rel_x = pd.concat([out[f"{p}_x_rel"] for p in rel_points] + [hip_x * 0.0], axis=1)
                rel_y = pd.concat([out[f"{p}_y_rel"] for p in rel_points] + [hip_y * 0.0], axis=1)
                width = rel_x.max(axis=1) - rel_x.min(axis=1)
                height = rel_y.max(axis=1) - rel_y.min(axis=1)
                out["kp_extent_ratio"] = (width / (height + 0.1)).clip(0, 10)
                if "bbox_x1" in seg.columns:
                    bw = seg["bbox_x2"] - seg["bbox_x1"]
                    bh = seg["bbox_y2"] - seg["bbox_y1"]
                    out["bbox_aspect"] = (bw / bh.where(bh > 1)).clip(0, 10)
                    out["bbox_h_rel"] = (bh / bh.where(bh > 1).expanding(min_periods=5).median()).clip(0, 5)

            ext = cfg.get("ext_feats") or []
            if "acc" in ext:
                hv = (hip_y.diff() / body_scale).where(contiguous) * FPS
                hv3 = hv.rolling(3, min_periods=1).mean()
                out["hip_vy_s3"] = hv3
                out["hip_ay_body"] = (hv3.diff().where(contiguous) * FPS).clip(-300, 300)
            if "head" in ext:
                hk = [k for k in HEAD_KPS if f"{k}_x" in seg.columns]
                hx, hy = seg[[f"{k}_x" for k in hk]], seg[[f"{k}_y" for k in hk]]
                okh = hx.notna().to_numpy() & hy.notna().to_numpy()
                head_y = hy.where(okh).mean(axis=1, skipna=True).where(pd.Series(okh.any(axis=1), index=seg.index))
                head_y = head_y.ffill(limit=MAX_CAUSAL_FFILL)
                out["head_hip_rel"] = (hip_y - head_y) / body_scale
                out["head_vy_body"] = (head_y.diff(VK) / body_scale).where(contiguous) * FPS / VK
            if "joint" in ext:
                def _ang(a_, b_, c_):
                    if not all(f"{k}_x" in seg.columns for k in (a_, b_, c_)):
                        return pd.Series(np.nan, index=seg.index)
                    v1x, v1y = seg[f"{a_}_x"] - seg[f"{b_}_x"], seg[f"{a_}_y"] - seg[f"{b_}_y"]
                    v2x, v2y = seg[f"{c_}_x"] - seg[f"{b_}_x"], seg[f"{c_}_y"] - seg[f"{b_}_y"]
                    cos = (v1x * v2x + v1y * v2y) / (np.hypot(v1x, v1y) * np.hypot(v2x, v2y) + 1e-9)
                    return np.arccos(cos.clip(-1, 1))
                out["knee_angle"] = pd.concat([_ang("hong_trai", "dau_goi_trai", "co_chan_trai"),
                                               _ang("hong_phai", "dau_goi_phai", "co_chan_phai")], axis=1).mean(axis=1, skipna=True)
                out["hip_angle"] = pd.concat([_ang("vai_trai", "hong_trai", "dau_goi_trai"),
                                              _ang("vai_phai", "hong_phai", "dau_goi_phai")], axis=1).mean(axis=1, skipna=True)

            parts.append(out[["chute", "camera", "frame", "ma_trang_thai", "fold"] + continuous + binary])

    frame_feat = pd.concat(parts, ignore_index=True)
    return frame_feat.sort_values(["chute", "camera", "frame"]).reset_index(drop=True), continuous, binary


def check_against_reference_frames(frame_feat, continuous, binary):
    if PATHS["ref_frame"] is None:
        warnings.warn("Không có mcfd_frame_features_causal_v2_1.parquet → bỏ qua kiểm tra tái lập feature.")
        return None
    ref = pd.read_parquet(PATHS["ref_frame"])
    cols = continuous + binary
    merged = frame_feat[["chute", "camera", "frame"] + cols].merge(
        ref[["chute", "camera", "frame"] + cols], on=["chute", "camera", "frame"], suffixes=("", "_ref"), how="outer", indicator=True
    )
    assert (merged["_merge"] == "both").all(), "Tập frame khác Notebook 03 v2.1"
    worst = 0.0
    for c in cols:
        a = merged[c].to_numpy(dtype=float)
        b = merged[f"{c}_ref"].to_numpy(dtype=float)
        nan_mismatch = int((np.isnan(a) != np.isnan(b)).sum())
        diff = np.nanmax(np.abs(a - b)) if np.isfinite(a - b).any() else 0.0
        worst = max(worst, float(diff))
        assert nan_mismatch == 0, f"{c}: {nan_mismatch} vị trí NaN khác Notebook 03"
        assert diff < 1e-4, f"{c}: lệch tối đa {diff}"
    print(f"PASS: {len(cols)} feature khớp Notebook 03 v2.1 (max |diff| = {worst:.2e}).")
    return worst

# %% [markdown]
# ## 6. Window builder
#
# Nhãn dương tính: window có `>= 6` frame Falling **và** frame cuối không cách frame Falling cuối cùng quá 24 frame.
# Với window 30 frame, quy tắc này trùng chính xác Event20 của V2; với window dài hơn, đuôi nhãn được giữ 24 frame để đánh giá công bằng.

# %%
def build_windows(frame_feat, binary, window_size):
    obs_cols = [c for c in binary if c.endswith("_obs")]
    # Đếm số keypoint quan sát được (số nguyên) để ngưỡng 0.25 không bị sai số làm tròn.
    obs_count = frame_feat[obs_cols].to_numpy(dtype=np.float64).sum(axis=1).round().astype(np.int64)
    n_points = len(obs_cols)
    is_fall = frame_feat["ma_trang_thai"].to_numpy() == 2
    frames = frame_feat["frame"].to_numpy()
    states = frame_feat["ma_trang_thai"].to_numpy()

    keys = frame_feat["chute"].to_numpy() * 100 + frame_feat["camera"].to_numpy()
    new_seg = np.r_[True, (np.diff(frames) != 1) | (np.diff(keys) != 0)]
    seg_id = np.cumsum(new_seg) - 1
    seg_starts = np.flatnonzero(new_seg)
    seg_ends = np.r_[seg_starts[1:], len(frames)]

    rows = []
    W = window_size
    for s, e in zip(seg_starts, seg_ends):
        n = e - s
        if n < W:
            continue
        cs_obs = np.r_[0, np.cumsum(obs_count[s:e])]
        cs_fall = np.r_[0, np.cumsum(is_fall[s:e])]
        idx_local = np.arange(n)
        last_fall = np.where(is_fall[s:e], idx_local, -10**9)
        last_fall = np.maximum.accumulate(last_fall)

        end_local = np.arange(W - 1, n)
        start_local = end_local - W + 1
        obs_sum = cs_obs[end_local + 1] - cs_obs[start_local]
        obs_ratio = obs_sum / (W * n_points)
        fall_frames = cs_fall[end_local + 1] - cs_fall[start_local]
        since_fall = end_local - last_fall[end_local]
        keep = obs_sum * 1.0 >= MIN_WINDOW_OBS_RATIO * W * n_points - 1e-9

        label = ((fall_frames >= FALL_MIN_FRAMES) & (since_fall <= POST_GRACE_FRAMES)).astype(np.int8)
        ignore = ((fall_frames > 0) & (fall_frames < FALL_MIN_FRAMES)).astype(np.int8)

        rows.append(pd.DataFrame({
            "g_start": (s + start_local)[keep],
            "g_end": (s + end_local)[keep],
            "seg_start": np.full(int(keep.sum()), s),
            "fall_frames": fall_frames[keep],
            "label": label[keep],
            "ignore": ignore[keep],
            "obs_ratio": obs_ratio[keep],
        }))

    win = pd.concat(rows, ignore_index=True)
    win["chute"] = frame_feat["chute"].to_numpy()[win["g_end"]]
    win["camera"] = frame_feat["camera"].to_numpy()[win["g_end"]]
    win["frame_start"] = frames[win["g_start"]]
    win["frame_end"] = frames[win["g_end"]]
    win["state_end"] = states[win["g_end"]]
    win["fold"] = win["chute"].map(FOLD_MAP).astype(int)
    win["dataset"] = win["chute"].map(DATASET_OF)
    return win


def check_against_reference_windows(win):
    if PATHS["ref_windows"] is None:
        warnings.warn("Không có window metadata v2.1 → bỏ qua kiểm tra tái lập window.")
        return
    ref = pd.read_parquet(PATHS["ref_windows"])
    a = win[["chute", "camera", "frame_end", "label"]].rename(columns={"label": "label_new"})
    b = ref[["chute", "camera", "frame_end", "label_event20"]]
    m = a.merge(b, on=["chute", "camera", "frame_end"], how="outer", indicator=True)
    assert (m["_merge"] == "both").all(), f"Tập window khác Notebook 03: {m['_merge'].value_counts().to_dict()}"
    assert (m["label_new"] == m["label_event20"]).all(), "Nhãn window khác Event20"
    print(f"PASS: {len(win)} window và nhãn khớp Notebook 03 v2.1 ({int(win['label'].sum())} dương tính).")

# %% [markdown]
# ## 7. Evaluator event-level
#
# Định nghĩa giống Notebook 04.5 / 04.6 v1.1:
#
# - GT event: đoạn `ma_trang_thai == 2` liên tục trên từng camera.
# - Detection episode: chuỗi window liên tiếp ở trạng thái phát hiện (sau smoothing → threshold → K-of-N → merge gap).
# - Event được phát hiện nếu có episode chạm `[event_start, event_end + 24]`; latency tính từ `event_start`.
# - Episode không chạm event nào là false detection episode. Thời gian giám sát = số frame có GT.
#
# **False alarm nghiêm ngặt (mới):** định nghĩa cũ coi một episode là đúng nếu nó *chạm* event, nên một cảnh báo bật liên tục cả stream được tính 0 false alarm (threshold rất thấp hoặc merge gap lớn sẽ "ăn gian" được). Định nghĩa nghiêm ngặt cắt bỏ cửa sổ `[event_start − 0.5 s, event_end + 24]` khỏi mỗi episode; phần còn lại mới là false alarm. Kèm theo là số giây cảnh báo sai mỗi giờ.
#
# Threshold theo event và hậu xử lý được tune bằng **FA nghiêm ngặt**. FA kiểu cũ vẫn được báo để so với Notebook 04.5/04.6.
#
# Thêm: **phân loại false alarm theo trạng thái GT tại thời điểm bắt đầu**, và `fa_strict_excl_lying` không tính các đoạn bắt đầu trong *Lying on the ground* (cảnh báo lặp của cùng cú ngã).

# %%
STATE_NAMES = {
    1: "Walking/standing", 2: "Falling", 3: "Lying on ground", 4: "Crouching",
    5: "Moving down", 6: "Moving up", 7: "Sitting", 8: "Lying on sofa", 9: "Moving horizontally",
}

if CAN_DU_LIEU:
    FRAME_STATE_ALL = labeled[["chute", "camera", "frame", "ma_trang_thai", "fold"]].copy()
    FRAME_STATE = FRAME_STATE_ALL[FRAME_STATE_ALL["fold"] < N_FOLDS]          # MCFD + Le2i gốc (VAL / TEST)
    FRAME_STATE_MCFD = FRAME_STATE[FRAME_STATE["chute"].map(DATASET_OF) == "mcfd"]
    REPORT_CODES = list(range(N_FOLDS)) + [code(G_EVAL8, f) for f in range(N_FOLDS)] + list(URFD_CODES.values()) + list(URFD8_CODES.values())
    STATE_LOOKUP = {
        (int(key[0]), int(key[1])): dict(zip(g["frame"].astype(int).tolist(), g["ma_trang_thai"].astype(int).tolist()))
        for key, g in FRAME_STATE_ALL[FRAME_STATE_ALL["fold"].isin(REPORT_CODES)].groupby(["chute", "camera"])
    }

def extract_gt_events(frame_part):
    rows = []
    for (chute, camera), g in frame_part.groupby(["chute", "camera"], sort=False):
        g = g.sort_values("frame")
        f = g["frame"].to_numpy()
        idx = np.flatnonzero(g["ma_trang_thai"].to_numpy() == 2)
        if len(idx) == 0:
            continue
        brk = np.flatnonzero((np.diff(idx) != 1) | (np.diff(f[idx]) != 1))
        starts = np.r_[0, brk + 1]
        ends = np.r_[brk, len(idx) - 1]
        for e, (a, b) in enumerate(zip(starts, ends), 1):
            rows.append({"chute": int(chute), "camera": int(camera), "event_index": e,
                         "event_start": int(f[idx[a]]), "event_end": int(f[idx[b]])})
    return pd.DataFrame(rows, columns=["chute", "camera", "event_index", "event_start", "event_end"])


def _rolling_mean_causal(x, w):
    """Giống pandas rolling(w, min_periods=1).mean() theo thứ tự dòng."""
    if w <= 1:
        return x
    cs = np.cumsum(np.r_[0.0, x])
    i = np.arange(1, len(x) + 1)
    lo = np.maximum(0, i - w)
    return (cs[i] - cs[lo]) / (i - lo)


def _k_of_n(sig, k, n):
    """Giống pandas rolling(n, min_periods=n).sum() >= k."""
    if k == 1 and n == 1:
        return sig
    cs = np.cumsum(np.r_[0, sig])
    i = np.arange(1, len(sig) + 1)
    hits = cs[i] - cs[np.maximum(0, i - n)]
    hits[i < n] = 0
    return (hits >= k).astype(np.int8)


class EventEvaluator:
    """Chuẩn bị dữ liệu theo từng (chute, camera) một lần; mỗi cấu hình hậu xử lý chỉ tính lại bằng numpy."""

    def __init__(self, pred, frame_part, inactive=None):
        """inactive: dict (chute, camera) -> (frames tăng dần, mảng bool 'bất động') dùng cho bước xác nhận sau ngã."""
        self.inactive = inactive or {}
        thr_cols = [c for c in pred.columns if c.startswith("thr") or c == "threshold"]
        self.streams = {}
        for (chute, camera), g in pred.groupby(["chute", "camera"], sort=False):
            g = g.sort_values("frame_end")
            item = {"frames": g["frame_end"].to_numpy(dtype=np.int64), "prob": g["prob"].to_numpy(dtype=np.float64)}
            for c in thr_cols:
                item[c] = g[c].to_numpy(dtype=np.float64)
            self.streams[(int(chute), int(camera))] = item
        self.events = extract_gt_events(frame_part)
        self.ev_by = {
            (int(k[0]), int(k[1])): (g["event_start"].to_numpy(), g["event_end"].to_numpy(), g["event_index"].to_numpy())
            for k, g in self.events.groupby(["chute", "camera"])
        }
        self.hours = len(frame_part) / FPS / 3600.0

    def _confirm(self, key, st, en, confirm):
        """Giữ episode nếu ở nửa sau khoảng chờ (start + confirm/2, start + confirm], >= 60% frame bất động.

        Chỉ xét nửa sau để không tính chuyển động của chính cú ngã; cảnh báo phát ra tại start + confirm.
        """
        if confirm <= 0 or key not in self.inactive or len(st) == 0:
            return st, en
        fr, ina = self.inactive[key]
        cs = np.r_[0, np.cumsum(ina)]
        lo = np.searchsorted(fr, st + confirm // 2, side="right")
        hi = np.searchsorted(fr, st + confirm, side="right")
        n_avail = hi - lo
        frac = np.where(n_avail > 0, (cs[hi] - cs[lo]) / np.maximum(n_avail, 1), 1.0)
        keep = frac >= CONFIRM_MIN_FRACTION
        return st[keep], en[keep]

    def episodes(self, threshold, smooth=1, k=1, n=1, merge=0, confirm=0):
        out = {}
        for key, s in self.streams.items():
            prob = _rolling_mean_causal(s["prob"], smooth)
            thr = s[threshold] if isinstance(threshold, str) else threshold
            sig = _k_of_n((prob >= thr).astype(np.int8), k, n)
            on = np.flatnonzero(sig)
            if len(on) == 0:
                continue
            frames = s["frames"]
            brk = np.flatnonzero((np.diff(on) != 1) | (np.diff(frames[on]) != 1))
            st = frames[on[np.r_[0, brk + 1]]]
            en = frames[on[np.r_[brk, len(on) - 1]]]
            if merge > 0 and len(st) > 1:
                new = np.r_[True, (st[1:] - en[:-1] - 1) > merge]
                grp = np.cumsum(new) - 1
                en_merged = np.zeros(int(new.sum()), dtype=np.int64)
                np.maximum.at(en_merged, grp, en)
                st, en = st[new], en_merged
            st, en = self._confirm(key, st, en, confirm)
            if len(st):
                out[key] = (st, en)
        return out

    def evaluate(self, threshold, smooth=1, k=1, n=1, merge=0, details=False, confirm=0):
        eps = self.episodes(threshold, smooth, k, n, merge, confirm)
        empty = (np.array([], dtype=np.int64), np.array([], dtype=np.int64))

        ev_rows = []
        for key, (es_, ee_, ei_) in self.ev_by.items():
            st, en = eps.get(key, empty)
            for a, e_end, idx in zip(es_, ee_, ei_):
                b = e_end + POST_GRACE_FRAMES
                hit = (en >= a) & (st <= b)
                if hit.any():
                    ev_rows.append((key[0], key[1], int(idx), int(a), int(e_end), 1, (max(int(st[hit].min()), a) - a) / FPS * 1000.0))
                else:
                    ev_rows.append((key[0], key[1], int(idx), int(a), int(e_end), 0, np.nan))
        ev_df = pd.DataFrame(ev_rows, columns=["chute", "camera", "event_index", "event_start", "event_end", "detected", "latency_ms"])
        # Cảnh báo thực tế chỉ phát sau khi xác nhận xong → latency hiệu dụng cộng thêm thời gian chờ.
        ev_df["latency_eff_ms"] = ev_df["latency_ms"] + confirm / FPS * 1000.0

        legacy_false = 0
        strict_rows = []
        n_episodes = 0
        for key, (st, en) in eps.items():
            n_episodes += len(st)
            if key in self.ev_by:
                es_, ee_, _ = self.ev_by[key]
                matched = ((ee_[None, :] + POST_GRACE_FRAMES >= st[:, None]) & (es_[None, :] <= en[:, None])).any(axis=1)
                windows = sorted(zip(es_ - PRE_EVENT_TOLERANCE, ee_ + POST_GRACE_FRAMES))
            else:
                matched = np.zeros(len(st), dtype=bool)
                windows = []
            legacy_false += int((~matched).sum())
            lookup = STATE_LOOKUP.get(key, {})
            # FA nghiêm ngặt: phần episode nằm ngoài mọi cửa sổ event.
            for s0, e0 in zip(st, en):
                cur = int(s0)
                for a, b in windows:
                    if b < cur or a > e0:
                        continue
                    if a > cur:
                        strict_rows.append((key[0], key[1], cur, int(a) - 1, int(lookup.get(cur, -1))))
                    cur = max(cur, int(b) + 1)
                    if cur > e0:
                        break
                if cur <= e0:
                    strict_rows.append((key[0], key[1], cur, int(e0), int(lookup.get(cur, -1))))
        fa_df = pd.DataFrame(strict_rows, columns=["chute", "camera", "start", "end", "state_start"])

        m = summarize_events(ev_df, fa_df, self.hours, legacy_false)
        m["episodes"] = n_episodes
        if details:
            return m, ev_df, fa_df
        return m


def summarize_events(ev_df, fa_df, hours, legacy_false):
    """fa_df: các đoạn false alarm nghiêm ngặt. legacy_false: số episode không chạm event (định nghĩa Notebook 04.5/04.6)."""
    det = ev_df[ev_df["detected"] == 1]
    lying = int((fa_df["state_start"] == 3).sum())
    fa_frames = int((fa_df["end"] - fa_df["start"] + 1).sum()) if len(fa_df) else 0
    phys = ev_df.groupby(["chute", "event_index"])["detected"].max() if len(ev_df) else pd.Series(dtype=float)
    per_h = (lambda x: float(x / hours)) if hours > 0 else (lambda x: np.nan)
    return {
        "events": int(len(ev_df)),
        "detected": int(ev_df["detected"].sum()),
        "detection_rate": float(ev_df["detected"].mean()) if len(ev_df) else np.nan,
        "latency_median_ms": float(det["latency_ms"].median()) if len(det) else np.nan,
        "latency_p90_ms": float(det["latency_ms"].quantile(0.9)) if len(det) else np.nan,
        "latency_effective_median_ms": float(det["latency_eff_ms"].median()) if len(det) and "latency_eff_ms" in det else np.nan,
        # Định nghĩa cũ (để so với Notebook 04.5 / 04.6)
        "false_episodes": int(legacy_false),
        "fa_per_hour": per_h(legacy_false),
        # Định nghĩa nghiêm ngặt (dùng để tune và so sánh thí nghiệm)
        "false_runs_strict": int(len(fa_df)),
        "fa_strict_per_hour": per_h(len(fa_df)),
        "fa_strict_excl_lying_per_hour": per_h(len(fa_df) - lying),
        "false_alarm_sec_per_hour": per_h(fa_frames / FPS),
        "physical_any_camera": float(phys.mean()) if len(phys) else np.nan,
        "monitored_hours": hours,
    }


def evaluate_events(pred, frame_part, threshold, smooth=1, k=1, n=1, merge=0, details=False, confirm=0, inactive=None):
    return EventEvaluator(pred, frame_part, inactive).evaluate(threshold, smooth, k, n, merge, details, confirm)


def fa_breakdown(fa_df):
    if len(fa_df) == 0:
        return pd.DataFrame(columns=["state", "false_episodes", "share"])
    s = fa_df["state_start"].map(STATE_NAMES).fillna("unknown").value_counts()
    return pd.DataFrame({"state": s.index, "false_episodes": s.values, "share": (s / s.sum()).values})

# %% [markdown]
# ### 7.1. Kiểm tra evaluator bằng OOF cũ của Notebook 04 v2
#
# Kỳ vọng: 157/200 camera-event, 722 false alarm episode, 534 FA/giờ (định nghĩa cũ, đúng Notebook 04.5).

# %%
if CAN_DU_LIEU and PATHS["ref_oof"] is not None:
    ref_oof = pd.read_parquet(PATHS["ref_oof"]).rename(columns={"prob_fall": "prob"})
    ref_metrics, _, ref_fa = evaluate_events(ref_oof, FRAME_STATE_MCFD, threshold="threshold", details=True)
    print(json.dumps(ref_metrics, indent=2))
    assert ref_metrics["detected"] == 157 and ref_metrics["events"] == 200, "Evaluator không tái lập được 157/200"
    assert ref_metrics["false_episodes"] == 722, "Evaluator không tái lập được 722 false alarm"
    print("PASS: evaluator tái lập đúng Notebook 04.5.")
    print(f"FA nghiêm ngặt của OOF V2: {ref_metrics['false_runs_strict']} đoạn ({ref_metrics['fa_strict_per_hour']:.0f}/giờ), {ref_metrics['false_alarm_sec_per_hour']:.0f} giây cảnh báo sai mỗi giờ")
    print("\nPhân loại false alarm nghiêm ngặt của OOF V2 theo trạng thái GT:")
    display(fa_breakdown(ref_fa))
elif CAN_DU_LIEU:
    warnings.warn("Không có oof_predictions_24_scenarios.parquet → bỏ qua kiểm tra evaluator.")

# %% [markdown]
# ## 8. Data pipeline cho train / predict
#
# Toàn bộ frame feature được ghép thành một ma trận; mỗi window chỉ là chỉ số dòng bắt đầu, nên việc lấy batch được vector hóa.
#
# Augmentation thực hiện trên feature **chưa scale**, sau đó mới scale bằng scaler TRAIN của fold.

# %%
VELOCITY_SUFFIXES = ("_vx", "_vy", "_speed", "_vx_frame", "_vy_frame", "_vx_body", "_vy_body")


class FoldData:
    def __init__(self, frame_feat, continuous, binary, window_size):
        self.cols = continuous + binary
        self.continuous = continuous
        self.binary = binary
        self.n_cont = len(continuous)
        self.W = window_size
        self.raw = frame_feat[self.cols].to_numpy(dtype=np.float32)
        self.fold = frame_feat["fold"].to_numpy()
        self.col_idx = {c: i for i, c in enumerate(self.cols)}
        self.vel_idx = np.array([i for i, c in enumerate(continuous) if c.endswith(VELOCITY_SUFFIXES)], dtype=int)

    def fit_scaler(self, train_folds):
        rows = np.isin(self.fold, train_folds)
        cont = self.raw[rows, : self.n_cont].astype(np.float64)
        mu = np.nanmean(cont, axis=0)
        sd = np.nanstd(cont, axis=0)
        mu = np.where(np.isfinite(mu), mu, 0.0)
        sd = np.where(np.isfinite(sd) & (sd >= 1e-6), sd, 1.0)
        self.mu = mu.astype(np.float32)
        self.sd = sd.astype(np.float32)
        self.scaled = self.scale(self.raw)

    def scale(self, arr):
        out = arr.copy()
        out[..., : self.n_cont] = (out[..., : self.n_cont] - self.mu) / self.sd
        return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    def gather(self, g_start, scaled=True):
        idx = np.asarray(g_start)[:, None] + np.arange(self.W)[None, :]
        return (self.scaled if scaled else self.raw)[idx]


def flip_plan(data, cfg):
    """Chuẩn bị phép lật ngang trên feature chưa scale. Chỉ hợp lệ khi bộ điểm đối xứng."""
    points, sources, hip_point, shoulder_points, rel_points = point_spec(cfg)
    if cfg["keypoint_mode"] != "midpoints":
        raise ValueError("Flip chỉ dùng với keypoint_mode='midpoints' (bộ 6 điểm V2 không đối xứng).")
    neg = [data.col_idx[c] for c in data.cols if c.endswith(("_x_rel", "_vx", "_vx_frame", "_vx_body")) or c == "torso_angle_cos"]
    one_minus = [data.col_idx["hip_x_frame"]] if "hip_x_frame" in data.col_idx else []
    return np.array(neg, dtype=int), np.array(one_minus, dtype=int)


def point_feature_idx(data, cfg):
    points, sources, hip_point, shoulder_points, rel_points = point_spec(cfg)
    plan = []
    for p in points:
        cont = [data.col_idx[f"{p}{s}"] for s in ("_x_rel", "_y_rel", "_vx", "_vy", "_speed") if f"{p}{s}" in data.col_idx]
        plan.append((cont, data.col_idx[f"{p}_obs"], data.col_idx[f"{p}_ffill"]))
    return plan


def augment_batch(data, win_rows, cfg, rng, flip_cols=None, kp_plan=None):
    aug = cfg["augment"]
    W = data.W
    g_end = win_rows["g_end"].to_numpy()
    seg_start = win_rows["seg_start"].to_numpy()
    B = len(g_end)
    X = data.gather(win_rows["g_start"].to_numpy(), scaled=False).copy()

    if aug["time_warp"] > 0:
        a = aug["time_warp"]
        for j in range(B):
            s = rng.uniform(1 - a, 1 + a)
            L = int(round(W * s))
            L = max(2, min(L, g_end[j] - seg_start[j] + 1))
            pos = np.linspace(g_end[j] - L + 1, g_end[j], W)
            lo = np.floor(pos).astype(int)
            hi = np.minimum(lo + 1, g_end[j])
            w = (pos - lo)[:, None].astype(np.float32)
            src_lo, src_hi = data.raw[lo], data.raw[hi]
            seq = (1 - w) * src_lo + w * src_hi
            seq[:, data.n_cont:] = np.where(w >= 0.5, src_hi[:, data.n_cont:], src_lo[:, data.n_cont:])
            if len(data.vel_idx):
                seq[:, data.vel_idx] *= (L - 1) / (W - 1)
            X[j] = seq

    if aug["flip"] and flip_cols is not None:
        neg, one_minus = flip_cols
        mask = rng.random(B) < 0.5
        if mask.any():
            X[np.ix_(mask, np.arange(W), neg)] *= -1
            if len(one_minus):
                X[np.ix_(mask, np.arange(W), one_minus)] = 1 - X[np.ix_(mask, np.arange(W), one_minus)]

    if aug["kp_dropout"] > 0 and kp_plan:
        ratio_idx = data.col_idx["pose_obs_ratio"]
        for j in range(B):
            for cont, obs_i, ffill_i in kp_plan:
                if rng.random() < aug["kp_dropout"]:
                    span = int(rng.integers(5, 16))
                    st = int(rng.integers(0, max(1, W - span + 1)))
                    sl = slice(st, st + span)
                    was_obs = X[j, sl, obs_i].copy()
                    X[j, sl, cont] = np.nan
                    X[j, sl, obs_i] = 0.0
                    X[j, sl, ffill_i] = 0.0
                    X[j, sl, ratio_idx] -= was_obs / len(kp_plan)

    Xs = data.scale(X)
    if aug["noise_std"] > 0:
        finite = np.isfinite(X[..., : data.n_cont])
        Xs[..., : data.n_cont] += rng.normal(0, aug["noise_std"], size=Xs[..., : data.n_cont].shape).astype(np.float32) * finite
    return Xs


class TrainSequence(keras.utils.Sequence):
    def __init__(self, data, win, cfg, class_weight, seed, **kwargs):
        super().__init__(**kwargs)
        self.data = data
        self.win = win.reset_index(drop=True)
        self.cfg = cfg
        self.batch_size = cfg["batch_size"]
        self.cw = class_weight
        self.rng = np.random.default_rng(seed)
        self.idx = np.arange(len(self.win))
        aug = cfg["augment"]
        self.use_aug = aug["flip"] or aug["noise_std"] > 0 or aug["kp_dropout"] > 0 or aug["time_warp"] > 0
        self.flip_cols = flip_plan(data, cfg) if aug["flip"] else None
        self.kp_plan = point_feature_idx(data, cfg) if aug["kp_dropout"] > 0 else None
        self.rng.shuffle(self.idx)

    def __len__(self):
        return math.ceil(len(self.idx) / self.batch_size)

    def on_epoch_end(self):
        self.rng.shuffle(self.idx)

    def __getitem__(self, i):
        rows = self.win.iloc[self.idx[i * self.batch_size:(i + 1) * self.batch_size]]
        if self.use_aug:
            X = augment_batch(self.data, rows, self.cfg, self.rng, self.flip_cols, self.kp_plan)
        else:
            X = self.data.gather(rows["g_start"].to_numpy())
        y = rows["label"].to_numpy(dtype=np.float32)
        sw = np.where(y == 1, self.cw[1], self.cw[0]).astype(np.float32)
        return X, y, sw


def stride_subsample(win, stride):
    if stride <= 1:
        return win
    parts = []
    for _, g in win.groupby(["chute", "camera"], sort=False):
        g = g.sort_values("frame_end")
        parts.append(g[(g["frame_end"] - g["frame_end"].iloc[0]) % stride == 0])
    return pd.concat(parts, ignore_index=True)


def window_stats(X):
    """(n, W, F) → (n, 6F): trung bình, độ lệch chuẩn, min, max, giá trị cuối, cuối − đầu theo thời gian."""
    return np.concatenate([X.mean(1), X.std(1), X.min(1), X.max(1), X[:, -1], X[:, -1] - X[:, 0]], axis=1).astype(np.float32)


# ---- Notebook 31: trọng số cho window không ngã thuộc động tác dễ nhầm ----
HARD_MCFD = {4, 5, 7, 8}   # Crouching, Moving down, Sitting, Lying on a sofa
HARD_UPF = {8, 9, 11}      # ngồi, nhặt đồ, nằm


def hard_weights(tr, cfg):
    hw = float(cfg.get("hard_neg_w", 1.0))
    if hw == 1.0:
        return None
    w = np.ones(len(tr), np.float32)
    neg = tr["label"].to_numpy() == 0
    ds = tr["dataset"].to_numpy()
    hard = (ds == "mcfd") & np.isin(tr["state_end"].to_numpy(), list(HARD_MCFD))
    act = np.array([CHUTE_ACT.get(int(c) % 1000, 0) for c in tr["chute"].to_numpy()])
    hard |= (ds == "upfall") & np.isin(act, list(HARD_UPF))
    w[neg & hard] = hw
    print(f"  trọng số động tác dễ nhầm ×{hw}: {int((neg & hard).sum()):,} / {len(tr):,} window", flush=True)
    return w


class TreeModel:
    def __init__(self, cfg, pos_weight):
        self.kind, self.seed, self.pos_weight = cfg["model"], cfg["seed"], pos_weight

    def fit(self, X, y, X_mon, y_mon, w=None):
        if self.kind == "rf":
            from sklearn.ensemble import RandomForestClassifier
            self.m = RandomForestClassifier(n_estimators=300, max_depth=18, min_samples_leaf=3, max_features="sqrt",
                                            class_weight="balanced_subsample", n_jobs=-1, random_state=self.seed)
            self.m.fit(window_stats(X), y)
            return 0
        import xgboost as xgb
        gpu = _xgb_use_gpu()
        self.m = xgb.XGBClassifier(n_estimators=1500, learning_rate=0.05, max_depth=6, subsample=0.8, colsample_bytree=0.8,
                                   min_child_weight=3, reg_lambda=1.0, scale_pos_weight=self.pos_weight, tree_method="hist",
                                   device="cuda" if gpu else "cpu", eval_metric="aucpr", early_stopping_rounds=60,
                                   random_state=self.seed)
        self.m.fit(window_stats(X), y, sample_weight=w, eval_set=[(window_stats(X_mon), y_mon)], verbose=False)
        return int(self.m.best_iteration) + 1

    def fit_final(self, X, y, n_trees, w=None):
        """Train trên toàn bộ dữ liệu với số cây cố định (không dừng sớm)."""
        if self.kind == "rf":
            return self.fit(X, y, None, None)
        import xgboost as xgb
        gpu = _xgb_use_gpu()
        self.m = xgb.XGBClassifier(n_estimators=max(int(n_trees), 1), learning_rate=0.05, max_depth=6, subsample=0.8,
                                   colsample_bytree=0.8, min_child_weight=3, reg_lambda=1.0, scale_pos_weight=self.pos_weight,
                                   tree_method="hist", device="cuda" if gpu else "cpu", random_state=self.seed)
        self.m.fit(window_stats(X), y, sample_weight=w, verbose=False)
        return int(n_trees)

    def predict(self, X, batch_size=None, verbose=0):
        return self.m.predict_proba(window_stats(X))[:, 1].reshape(-1, 1)

    def save(self, path):
        import joblib
        joblib.dump(self.m, str(path).replace(".keras", ".joblib"))


def predict_windows(model, data, win, chunk=8192):
    probs = []
    g = win["g_start"].to_numpy()
    for i in range(0, len(g), chunk):
        probs.append(model.predict(data.gather(g[i:i + chunk]), batch_size=1024, verbose=0).reshape(-1))
    return np.concatenate(probs) if probs else np.array([])

# %% [markdown]
# ## 9. Mô hình
#
# - `cnn`: đúng kiến trúc 1D-CNN của Notebook 04 v2 / 04.8.
# - `gru`: GRU nhỏ 1 lớp.
# - `tcn`: các khối Conv1D causal giãn nở (dilation 1-2-4-8) có residual.

# %%
def build_model(cfg, input_shape):
    l2 = regularizers.l2(1e-4)
    inp = keras.Input(shape=input_shape, name="temporal_input")

    if cfg["model"] == "cnn":
        x = layers.Conv1D(32, 5, padding="same", activation="relu", kernel_regularizer=l2)(inp)
        x = layers.BatchNormalization()(x)
        x = layers.SpatialDropout1D(0.15)(x)
        x = layers.Conv1D(64, 3, padding="same", activation="relu", kernel_regularizer=l2)(x)
        x = layers.BatchNormalization()(x)
        x = layers.MaxPooling1D(2)(x)
        x = layers.Dropout(0.25)(x)
        x = layers.Conv1D(64, 3, padding="same", activation="relu", kernel_regularizer=l2)(x)
        x = layers.GlobalAveragePooling1D()(x)
    elif cfg["model"] == "gru":
        x = layers.GRU(48, dropout=0.2, kernel_regularizer=l2)(inp)
    elif cfg["model"] == "lstm":
        x = layers.LSTM(48, dropout=0.2, kernel_regularizer=l2)(inp)
    elif cfg["model"] == "tcn":
        x = layers.Conv1D(32, 1, padding="same")(inp)
        for d in (1, 2, 4, 8):
            h = layers.Conv1D(32, 3, padding="causal", dilation_rate=d, activation="relu", kernel_regularizer=l2)(x)
            h = layers.BatchNormalization()(h)
            h = layers.SpatialDropout1D(0.15)(h)
            x = layers.Add()([x, h])
        # Lấy bước thời gian cuối (output causal của toàn window).
        x = layers.Cropping1D(cropping=(input_shape[0] - 1, 0))(x)
        x = layers.Flatten()(x)
    else:
        raise ValueError(cfg["model"])

    x = layers.Dense(32, activation="relu", kernel_regularizer=l2)(x)
    x = layers.Dropout(0.40)(x)
    out = layers.Dense(1, activation="sigmoid", name="fall_probability")(x)
    model = keras.Model(inp, out, name=f"mcfd_{cfg['model']}")

    loss = keras.losses.BinaryFocalCrossentropy(gamma=2.0) if cfg["loss"] == "focal" else "binary_crossentropy"
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=cfg["learning_rate"]),
        loss=loss,
        metrics=[keras.metrics.AUC(name="pr_auc", curve="PR"), keras.metrics.AUC(name="roc_auc")],
    )
    return model

# %% [markdown]
# ## 10. Threshold và hậu xử lý (chỉ trên VAL)

# %%
from sklearn.metrics import average_precision_score, roc_auc_score, precision_recall_fscore_support

POSTPROC_GRID = {
    "smooth": [1, 3, 5, 7, 11],
    "kn": [(1, 1), (2, 3), (3, 5), (4, 7), (6, 10)],
    "merge": [0, 5, 10, 20, 30],
    # Xác nhận bất động sau ngã: số frame chờ (0 = tắt; 30 = 1 s; 60 = 2 s)
    "confirm": [0, 30, 60],
}
if QUICK:
    POSTPROC_GRID = {"smooth": [1, 5], "kn": [(1, 1), (3, 5)], "merge": [0, 10], "confirm": [0, 30]}

# Tiêu chí tune (vòng 3): tối thiểu số giây cảnh báo sai mỗi giờ (không bị "ăn gian" bởi cảnh báo kéo dài).
TUNE_FA_METRIC = "false_alarm_sec_per_hour"
MAX_EFFECTIVE_LATENCY_MS = 2500
CONFIRM_MIN_FRACTION = 0.6
# Ngưỡng "bất động": phân vị 75 của mức chuyển động trên frame Lying (TRAIN của từng fold).
INACTIVE_QUANTILE = 0.75

V11_CONSENSUS = {"smooth": 5, "k": 3, "n": 5, "merge": 10, "confirm": 0}
MAX_RECALL_DROP = 0.05


def tune_threshold_f1(y, prob):
    best = None
    for t in np.round(np.arange(0.01, 1.0, 0.01), 2):
        p, r, f, _ = precision_recall_fscore_support(y, prob >= t, average="binary", zero_division=0)
        key = (f, r, p)
        if best is None or key > best[0]:
            best = (key, float(t))
    return best[1]


def tune_threshold_event(ev_val, thr_f1):
    """Tối đa detection rate trên VAL với điều kiện FA/giờ không vượt mức của threshold F1."""
    def key(m, t):
        lat = m["latency_median_ms"] if np.isfinite(m["latency_median_ms"]) else 1e9
        # Ưu tiên: detection rate cao → FA thấp → latency thấp → gần threshold F1.
        return (m["detection_rate"], -m[TUNE_FA_METRIC], -lat, -abs(t - thr_f1))

    base = ev_val.evaluate(thr_f1)
    budget = base[TUNE_FA_METRIC] + 1e-9
    best_key, best_t = key(base, thr_f1), thr_f1
    for t in np.round(np.arange(0.05, 0.96, 0.05), 2):
        m = ev_val.evaluate(float(t))
        if m[TUNE_FA_METRIC] <= budget and key(m, float(t)) > best_key:
            best_key, best_t = key(m, float(t)), float(t)
    return best_t


def tune_postproc(ev_val, thr):
    base = ev_val.evaluate(thr)
    rows = []
    for smooth, (k, n), merge, confirm in product(POSTPROC_GRID["smooth"], POSTPROC_GRID["kn"], POSTPROC_GRID["merge"], POSTPROC_GRID["confirm"]):
        m = ev_val.evaluate(thr, smooth, k, n, merge, confirm=confirm)
        rows.append({"smooth": smooth, "k": k, "n": n, "merge": merge, "confirm": confirm, **m})
    grid = pd.DataFrame(rows)
    ok = grid[grid["detection_rate"] >= base["detection_rate"] - MAX_RECALL_DROP - 1e-9]
    ok_lat = ok[ok["latency_effective_median_ms"].fillna(0) <= MAX_EFFECTIVE_LATENCY_MS]
    ok = ok_lat if len(ok_lat) else ok
    best = ok.sort_values([TUNE_FA_METRIC, "fa_strict_per_hour", "detection_rate", "latency_effective_median_ms"],
                          ascending=[True, True, False, True]).iloc[0]
    params = {"smooth": int(best["smooth"]), "k": int(best["k"]), "n": int(best["n"]), "merge": int(best["merge"]),
              "confirm": int(best["confirm"])}
    edge = {
        "smooth_at_max": params["smooth"] == max(POSTPROC_GRID["smooth"]),
        "merge_at_max": params["merge"] == max(POSTPROC_GRID["merge"]),
    }
    return params, edge

# %% [markdown]
# ## 11. Chạy một thí nghiệm

# %%
def train_codes(cfg, train_folds):
    codes = list(train_folds)
    if cfg.get("aug_lowfps"):
        codes += [code(G_LOWFPS, f) for f in train_folds]
    if cfg.get("aug_geom"):
        codes += [code(G_GEOM, f) for f in train_folds]
    if cfg.get("le2i_m640"):
        codes += [code(G_LE2I640, f) for f in train_folds]
    return codes


def _pp_of(part, prefix="pp_f1"):
    return {k: int(part[f"{prefix}_{k}"].iloc[0]) for k in ("smooth", "k", "n", "merge", "confirm")}


def _eval_group(parts):
    """parts: list (pred, frame_state, inactive). Gộp event / FA của nhiều fold; đếm stream không có event (video sinh hoạt) bị báo."""
    evs, fas, legacy, hours, adl_n, adl_hit = [], [], 0, 0.0, 0, 0
    for pred, fs, inactive in parts:
        if not len(pred):
            continue
        pp = _pp_of(pred)
        ev = EventEvaluator(pred, fs, inactive)
        m, e_, f_ = ev.evaluate("thr_f1", pp["smooth"], pp["k"], pp["n"], pp["merge"], details=True, confirm=pp["confirm"])
        eps = ev.episodes("thr_f1", pp["smooth"], pp["k"], pp["n"], pp["merge"], pp["confirm"])
        no_event = [k_ for k_ in ev.streams if k_ not in ev.ev_by]
        adl_n += len(no_event)
        adl_hit += sum(1 for k_ in no_event if k_ in eps)
        evs.append(e_)
        fas.append(f_)
        legacy += m["false_episodes"]
        hours += ev.hours
    if not evs:
        return {}
    m = summarize_events(pd.concat(evs, ignore_index=True), pd.concat(fas, ignore_index=True), hours, legacy)
    return {"dr": m["detection_rate"], "lat": m["latency_median_ms"], "fasec": m["false_alarm_sec_per_hour"],
            "adl": (adl_hit / adl_n) if adl_n else np.nan}


def deployment_report(oof, ext, fold_inactive):
    out = {}
    for ds in ("mcfd", "le2i", "upfall"):   # "upfall" chỉ có số khi DATA_ENV có UP-Fall (NB19/20/31)
        parts = []
        for outer in range(N_FOLDS):
            p_ = oof[(oof["outer_fold"] == outer) & (oof["dataset"] == ds)]
            fs = FRAME_STATE_ALL[(FRAME_STATE_ALL["fold"] == outer) & (FRAME_STATE_ALL["chute"].map(DATASET_OF) == ds)]
            parts.append((p_, fs, fold_inactive[outer]))
        out.update({f"{ds}_{k_}": v for k_, v in _eval_group(parts).items()})
        if ext is not None:
            parts = []
            for outer in range(N_FOLDS):
                c_ = code(G_EVAL8, outer)
                p_ = ext[(ext["outer_fold"] == outer) & (ext["fold"] == c_) & (ext["dataset"] == ds)]
                fs = FRAME_STATE_ALL[(FRAME_STATE_ALL["fold"] == c_) & (FRAME_STATE_ALL["chute"].map(DATASET_OF) == ds)]
                parts.append((p_, fs, None))
            out.update({f"{ds}8fps_{k_}": v for k_, v in _eval_group(parts).items()})
    if ext is not None:
        for tag, c_ in [("urfd1280", URFD_CODES["m1280"]), ("urfd640", URFD_CODES["m640"]),
                        ("urfd1280_8fps", URFD8_CODES["m1280"]), ("urfd640_8fps", URFD8_CODES["m640"])]:
            fs = FRAME_STATE_ALL[FRAME_STATE_ALL["fold"] == c_]
            per = [_eval_group([(ext[(ext["outer_fold"] == outer) & (ext["fold"] == c_)], fs, None)]) for outer in range(N_FOLDS)]
            per = [p_ for p_ in per if p_]
            if per:
                for k_ in per[0]:
                    out[f"{tag}_{k_}"] = float(np.nanmean([p_[k_] for p_ in per]))
    return out


def run_experiment(cfg):
    t0 = time.time()
    name = cfg["name"]
    exp_dir = OUTPUT_ROOT / name
    exp_dir.mkdir(parents=True, exist_ok=True)
    print("=" * 90)
    print("EXPERIMENT:", name)
    print("=" * 90)

    frame_feat, continuous, binary = build_frame_features(cfg)
    is_baseline_features = (
        cfg["keypoint_mode"] == "selected6" and not cfg["drop_abs_position"] and not cfg["shape_features"]
        and not cfg.get("mask_zero_kp", False)
    )
    if is_baseline_features:
        check_against_reference_frames(frame_feat, continuous, binary)

    win = build_windows(frame_feat, binary, cfg["window_size"])
    if is_baseline_features and cfg["window_size"] == 30:
        check_against_reference_windows(win)
    print(f"Features: {len(continuous)} continuous + {len(binary)} binary | windows: {len(win)} | positive: {win['label'].mean():.2%}")

    data = FoldData(frame_feat, continuous, binary, cfg["window_size"])
    frame_parts = {f: FRAME_STATE[FRAME_STATE["fold"] == f] for f in range(N_FOLDS)}

    # Mức chuyển động mỗi frame = trung bình tốc độ tương đối (theo body scale) của các keypoint; NaN khi mất pose.
    speed_cols = [c for c in continuous if c.endswith("_speed")]
    activity = frame_feat[speed_cols].mean(axis=1, skipna=True).to_numpy()
    act_keys = list(zip(frame_feat["chute"].to_numpy(), frame_feat["camera"].to_numpy()))
    act_frames = frame_feat["frame"].to_numpy()
    act_states = frame_feat["ma_trang_thai"].to_numpy()
    act_folds = frame_feat["fold"].to_numpy()

    def inactive_map(train_folds):
        lying = np.isin(act_folds, train_folds) & (act_states == 3) & np.isfinite(activity)
        thr = float(np.quantile(activity[lying], INACTIVE_QUANTILE)) if lying.any() else float(np.nanmedian(activity))
        ina = ~(activity > thr)  # NaN (mất pose, thường khi nằm) được coi là bất động
        out = {}
        df_ = pd.DataFrame({"k0": [k[0] for k in act_keys], "k1": [k[1] for k in act_keys], "f": act_frames, "i": ina})
        for (c, k), g in df_.groupby(["k0", "k1"], sort=False):
            out[(int(c), int(k))] = (g["f"].to_numpy(), g["i"].to_numpy().astype(np.int64))
        return out, thr

    oof_parts, val_parts, fold_rows, ext_store = [], [], [], []
    fold_inactive = {}

    for outer in range(N_FOLDS):
        train_folds, val_fold, test_fold = fold_roles(outer)
        keras.utils.set_random_seed(cfg["seed"] + outer)
        data.fit_scaler(train_folds)

        tr = win[win["fold"].isin(train_codes(cfg, train_folds)) & win["dataset"].isin(cfg["train_sources"])]
        if cfg["ignore_zone"]:
            tr = tr[tr["ignore"] == 0]
        tr = stride_subsample(tr, cfg["train_stride"])
        va = win[win["fold"] == val_fold].copy()
        te = win[win["fold"] == test_fold].copy()

        n1 = int(tr["label"].sum())
        n0 = int(len(tr) - n1)
        cw = {0: len(tr) / (2.0 * n0), 1: len(tr) / (2.0 * n1)}

        va_mon = stride_subsample(va, cfg["val_monitor_stride"])
        X_mon = data.gather(va_mon["g_start"].to_numpy())
        y_mon = va_mon["label"].to_numpy(dtype=np.float32)

        t_fit = time.time()
        if cfg["model"] in ("rf", "xgb"):
            model = TreeModel(cfg, n0 / max(n1, 1))
            best_epoch = model.fit(data.gather(tr["g_start"].to_numpy()), tr["label"].to_numpy(), X_mon, y_mon, w=hard_weights(tr, cfg))
            hist = None
        else:
            model = build_model(cfg, (cfg["window_size"], len(data.cols)))
            hist = model.fit(
                TrainSequence(data, tr, cfg, cw, seed=cfg["seed"] + outer),
                validation_data=(X_mon, y_mon),
                epochs=cfg["max_epochs"],
                callbacks=[keras.callbacks.EarlyStopping(monitor="val_pr_auc", mode="max", patience=cfg["patience"], restore_best_weights=True)],
                verbose=0,
            )
            best_epoch = int(np.argmax(hist.history["val_pr_auc"]) + 1)
        print(f"  fold {outer}: {cfg['model']} train {len(tr):,} window trong {(time.time() - t_fit) / 60:.1f} phút", flush=True)

        va["prob"] = predict_windows(model, data, va)
        te["prob"] = predict_windows(model, data, te)
        ex = win[win["fold"].isin([code(G_EVAL8, test_fold)] + list(URFD_CODES.values()) + list(URFD8_CODES.values()))].copy()
        if len(ex):
            ex["prob"] = predict_windows(model, data, ex)
        if outer == 0:
            print(f"  train windows: {len(tr):,} (theo nguồn: {tr['dataset'].value_counts().to_dict()}, theo nhóm: "
                  f"{(tr['fold'] // 10).value_counts().sort_index().to_dict()})")

        thr_f1 = tune_threshold_f1(va["label"].to_numpy(), va["prob"].to_numpy())
        INACTIVE, inactive_thr = inactive_map(train_folds)
        ev_val = EventEvaluator(va, frame_parts[val_fold], INACTIVE)
        thr_event = tune_threshold_event(ev_val, thr_f1)
        pp_f1, edge_f1 = tune_postproc(ev_val, thr_f1)
        pp_ev, edge_ev = tune_postproc(ev_val, thr_event)

        va_raw = ev_val.evaluate(thr_f1)
        te_raw = evaluate_events(te, frame_parts[test_fold], thr_f1, inactive=INACTIVE)
        fold_inactive[outer] = INACTIVE
        fold_rows.append({
            "fold": outer, "best_epoch": best_epoch, "epochs_ran": len(hist.history["val_pr_auc"]) if hist is not None else best_epoch,
            "thr_f1": thr_f1, "thr_event": thr_event,
            "pp_f1": json.dumps(pp_f1), "pp_event": json.dumps(pp_ev),
            "pp_edge": json.dumps({"f1": edge_f1, "event": edge_ev}),
            "val_pr_auc": average_precision_score(va["label"], va["prob"]),
            "test_pr_auc": average_precision_score(te["label"], te["prob"]),
            "val_dr_raw": va_raw["detection_rate"], "val_fa_h_raw": va_raw["fa_strict_per_hour"],
            "val_fa_sec_raw": va_raw["false_alarm_sec_per_hour"], "inactive_thr": inactive_thr,
            "test_dr_raw": te_raw["detection_rate"], "test_fa_h_raw": te_raw["fa_strict_per_hour"],
        })
        print(
            f"fold {outer}: epoch={best_epoch:2d} thr_f1={thr_f1:.2f} thr_ev={thr_event:.2f} | "
            f"VAL PR-AUC={fold_rows[-1]['val_pr_auc']:.3f} DR={va_raw['detection_rate']:.2%} FA/h={va_raw['fa_strict_per_hour']:.0f} | "
            f"TEST PR-AUC={fold_rows[-1]['test_pr_auc']:.3f} DR={te_raw['detection_rate']:.2%}"
        )

        for part, store in ((te, oof_parts), (va, val_parts), (ex, ext_store)):
            if not len(part):
                continue
            keep = part[["chute", "camera", "frame_start", "frame_end", "fold", "dataset", "label", "ignore", "prob"]].copy()
            keep["outer_fold"] = outer
            keep["thr_f1"] = thr_f1
            keep["thr_event"] = thr_event
            for key, pp in (("f1", pp_f1), ("event", pp_ev)):
                for pk, pv in pp.items():
                    keep[f"pp_{key}_{pk}"] = pv
            store.append(keep)

        fold_dir = exp_dir / f"fold_{outer}"
        fold_dir.mkdir(exist_ok=True)
        model.save(fold_dir / "model.keras")
        with open(fold_dir / "scaler.json", "w", encoding="utf-8") as f:
            json.dump({c: {"mean": float(m), "std": float(s)} for c, m, s in zip(continuous, data.mu, data.sd)}, f, indent=1)
        keras.backend.clear_session()
        gc.collect()

    oof = pd.concat(oof_parts, ignore_index=True)
    valp = pd.concat(val_parts, ignore_index=True)
    folds = pd.DataFrame(fold_rows)

    def evaluate_oof(thr_col, pp_prefix=None, fixed=None):
        per_fold_eps = []
        for outer in range(N_FOLDS):
            part = oof[oof["outer_fold"] == outer]
            if fixed is not None:
                p = fixed
            elif pp_prefix is not None:
                p = {k: int(part[f"{pp_prefix}_{k}"].iloc[0]) for k in ("smooth", "k", "n", "merge", "confirm")}
            else:
                p = {"smooth": 1, "k": 1, "n": 1, "merge": 0, "confirm": 0}
            per_fold_eps.append(evaluate_events(part, frame_parts[outer], thr_col, p["smooth"], p["k"], p["n"], p["merge"],
                                                details=True, confirm=p.get("confirm", 0), inactive=fold_inactive[outer]))
        ev = pd.concat([x[1] for x in per_fold_eps], ignore_index=True)
        fa = pd.concat([x[2] for x in per_fold_eps], ignore_index=True)
        legacy = sum(x[0]["false_episodes"] for x in per_fold_eps)
        m = summarize_events(ev, fa, len(FRAME_STATE) / FPS / 3600.0, legacy)  # FRAME_STATE = MCFD + Le2i gốc
        return m, ev, fa

    variants = {
        "raw_f1": evaluate_oof("thr_f1"),
        "raw_event": evaluate_oof("thr_event"),
        "post_f1": evaluate_oof("thr_f1", "pp_f1"),
        "post_event": evaluate_oof("thr_event", "pp_event"),
        "v11fixed_f1": evaluate_oof("thr_f1", fixed=V11_CONSENSUS),
    }

    y = oof["label"].to_numpy()
    pred_f1 = (oof["prob"] >= oof["thr_f1"]).to_numpy()
    p, r, f, _ = precision_recall_fscore_support(y, pred_f1, average="binary", zero_division=0)

    row = {
        "experiment": name,
        "timestamp": time.strftime("%Y-%m-%d %H:%M"),
        "n_features": len(data.cols),
        "windows": len(win),
        # --- chọn cấu hình theo VAL ---
        "val_pr_auc_mean": folds["val_pr_auc"].mean(),
        "val_dr_raw_mean": folds["val_dr_raw"].mean(),
        "val_fa_h_raw_mean": folds["val_fa_h_raw"].mean(),
        "val_fa_sec_raw_mean": folds["val_fa_sec_raw"].mean(),
        "confirm_f1_list": json.dumps([json.loads(p).get("confirm", 0) for p in folds["pp_f1"]]),
        # --- báo cáo OOF ---
        "oof_pr_auc": average_precision_score(y, oof["prob"]),
        "oof_roc_auc": roc_auc_score(y, oof["prob"]),
        "oof_pr_auc_fold_mean": folds["test_pr_auc"].mean(),
        "oof_pr_auc_fold_sd": folds["test_pr_auc"].std(),
        "oof_f1": f, "oof_precision": p, "oof_recall": r,
        "thr_f1_list": json.dumps(folds["thr_f1"].round(2).tolist()),
        "thr_event_list": json.dumps(folds["thr_event"].round(2).tolist()),
        "best_epochs": json.dumps(folds["best_epoch"].tolist()),
        "config": json.dumps(cfg, ensure_ascii=False),
        "runtime_min": (time.time() - t0) / 60,
    }
    for vname, (m, _, _) in variants.items():
        for key in ("detection_rate", "latency_median_ms", "latency_effective_median_ms", "fa_per_hour", "fa_strict_per_hour",
                    "fa_strict_excl_lying_per_hour", "false_alarm_sec_per_hour", "physical_any_camera"):
            row[f"{vname}_{key}"] = m[key]
    ext = pd.concat(ext_store, ignore_index=True) if ext_store else None
    report = deployment_report(oof, ext, fold_inactive)
    row.update(report)
    print("\nĐánh giá theo bộ dữ liệu (ngưỡng thr_f1 + hậu xử lý pp_f1 của từng fold):")
    display(pd.DataFrame([{"nhóm": k_.rsplit("_", 1)[0], "chỉ số": k_.rsplit("_", 1)[1], "giá trị": v}
                          for k_, v in report.items()]).pivot(index="nhóm", columns="chỉ số", values="giá trị").round(3))
    if ext is not None:
        ext.to_parquet(exp_dir / "ext_predictions.parquet", index=False)

    # Lưu chi tiết
    oof.to_parquet(exp_dir / "oof_predictions.parquet", index=False)
    valp.to_parquet(exp_dir / "val_predictions.parquet", index=False)
    folds.to_csv(exp_dir / "fold_summary.csv", index=False)
    variants["post_f1"][1].to_csv(exp_dir / "events_post_f1.csv", index=False)
    variants["post_f1"][2].to_csv(exp_dir / "false_alarms_post_f1.csv", index=False)
    fa_breakdown(variants["post_f1"][2]).to_csv(exp_dir / "fa_breakdown_post_f1.csv", index=False)
    with open(exp_dir / "config.json", "w", encoding="utf-8") as fh:
        json.dump({"config": cfg, "continuous": continuous, "binary": binary}, fh, ensure_ascii=False, indent=2)
    with open(exp_dir / "metrics.json", "w", encoding="utf-8") as fh:
        json.dump({k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in row.items()}, fh, ensure_ascii=False, indent=2, default=float)

    print("\nFold summary:")
    display(folds[["fold", "best_epoch", "thr_f1", "thr_event", "pp_f1", "val_pr_auc", "test_pr_auc", "val_dr_raw", "test_dr_raw"]])
    summary = pd.DataFrame({k: v[0] for k, v in variants.items()}).T
    print("\nOOF event-level (24 scenario):")
    display(summary[["detection_rate", "detected", "latency_median_ms", "latency_p90_ms", "false_episodes", "fa_per_hour", "false_runs_strict", "fa_strict_per_hour", "fa_strict_excl_lying_per_hour", "false_alarm_sec_per_hour", "physical_any_camera"]])
    print("\nFalse alarm theo trạng thái GT (post_f1):")
    display(fa_breakdown(variants["post_f1"][2]))
    edges = folds["pp_edge"].map(json.loads)
    if any(e["f1"]["merge_at_max"] or e["f1"]["smooth_at_max"] for e in edges):
        warnings.warn("Hậu xử lý được chọn đang chạm biên grid → cân nhắc mở rộng POSTPROC_GRID.")
    print(f"Thời gian: {row['runtime_min']:.1f} phút")
    LAST_RUN.clear()
    LAST_RUN.update({
        "name": name, "sig": cfg_sig(cfg), "cfg": cfg, "frame_feat": frame_feat, "continuous": continuous, "binary": binary, "win": win,
        "data": data, "folds": folds, "valp": valp, "fold_inactive": fold_inactive, "frame_parts": frame_parts,
        "inactive_map": inactive_map,
    })
    return row


LAST_RUN = {}


def cfg_sig(cfg):
    """Chữ ký cấu hình (mọi tham số trừ tên): hai khóa cùng chữ ký cho kết quả giống hệt → không chạy lại."""
    return json.dumps({k: v for k, v in cfg.items() if k != "name"}, sort_keys=True, ensure_ascii=False)

# %% [markdown]
# ## 11b. Train final deployment model (hàm dùng cho mục 12 và 15)
#
# Quy trình (chỉ dùng validation, không dùng OOF test để chọn tham số) - giữ nguyên mục 15 của các notebook gốc:
#
# 1. Lấy CV của cấu hình đã chọn (nếu vừa chạy thì dùng lại, nếu không thì chạy lại - kết quả trùng vì notebook tái lập
#    chính xác) để có best epoch / số cây, threshold và dự đoán VAL của từng fold.
# 2. Số epoch (số cây với XGB) = median best epoch; threshold = median threshold F1 của 5 fold.
# 3. Hậu xử lý **consensus**: thử toàn bộ grid trên VAL của cả 5 fold (mỗi fold dùng threshold của fold đó); điều kiện:
#    detection rate trung bình giảm ≤ 5 điểm, không fold nào giảm quá 10 điểm, latency hiệu dụng ≤ 2,5 s; chọn ít giây
#    cảnh báo sai nhất.
# 4. Ngưỡng bất động = phân vị 75 mức chuyển động trên frame Lying của toàn bộ dữ liệu train.
# 5. Fit scaler và train model trên toàn bộ dữ liệu, xuất gói triển khai (`final_<tên>/`: model, scaler.json, config.json,
#    deploy_config.json) cho demo / backend.

# %%
FINAL_DIRS = {}            # khóa cấu hình → thư mục gói final
_FINAL_BY_SIG = {}         # chữ ký cấu hình → thư mục (hai khóa trùng cấu hình chỉ train một lần)
FINAL_KEYS_RESOLVED = {}   # "AUTO:<nhóm>" / "EXTRA" → khóa cụ thể


def train_final(key):
    cfg = EXPERIMENTS[key]
    sig = cfg_sig(cfg)
    if sig in _FINAL_BY_SIG:
        print(f"Final {key}: trùng cấu hình đã train → dùng lại {_FINAL_BY_SIG[sig]}")
        FINAL_DIRS[key] = _FINAL_BY_SIG[sig]
        return FINAL_DIRS[key]
    print("=" * 90)
    print("FINAL:", key, "→", cfg["name"])
    print("=" * 90)
    if LAST_RUN.get("sig") != sig:
        print("Chạy CV của cấu hình final để lấy epoch / threshold / VAL predictions...")
        global log_rows
        _row = run_experiment(cfg)
        log_rows = [r for r in log_rows if r.get("experiment") != _row["experiment"]] + [_row]
        pd.DataFrame(log_rows).to_csv(LOG_PATH, index=False)
    R = LAST_RUN
    folds, valp = R["folds"], R["valp"]
    final_epochs = max(1, int(round(folds["best_epoch"].median())))
    final_thr = float(folds["thr_f1"].median())
    print("Best epoch theo fold:", folds["best_epoch"].tolist(), "→ FINAL_EPOCHS =", final_epochs)
    print("Threshold theo fold:", folds["thr_f1"].round(2).tolist(), "→ FINAL_THRESHOLD =", final_thr)

    # ---- consensus hậu xử lý trên VAL của 5 fold ----
    evs = {}
    for outer in range(N_FOLDS):
        _, val_fold, _ = fold_roles(outer)
        evs[outer] = EventEvaluator(valp[valp["outer_fold"] == outer], R["frame_parts"][val_fold], R["fold_inactive"][outer])
    base = {o: evs[o].evaluate("thr_f1")["detection_rate"] for o in evs}
    rows = []
    for smooth, (k, n), merge, confirm in product(POSTPROC_GRID["smooth"], POSTPROC_GRID["kn"], POSTPROC_GRID["merge"], POSTPROC_GRID["confirm"]):
        ms = {o: evs[o].evaluate("thr_f1", smooth, k, n, merge, confirm=confirm) for o in evs}
        drops = [base[o] - ms[o]["detection_rate"] for o in evs]
        rows.append({
            "smooth": smooth, "k": k, "n": n, "merge": merge, "confirm": confirm,
            "mean_dr": np.mean([m["detection_rate"] for m in ms.values()]),
            "mean_drop": float(np.mean(drops)), "max_drop": float(np.max(drops)),
            "mean_fa_sec": np.mean([m["false_alarm_sec_per_hour"] for m in ms.values()]),
            "mean_fa_strict": np.mean([m["fa_strict_per_hour"] for m in ms.values()]),
            "mean_lat_eff": np.nanmean([m["latency_effective_median_ms"] for m in ms.values()]),
        })
    grid = pd.DataFrame(rows)
    ok = grid[(grid["mean_drop"] <= MAX_RECALL_DROP + 1e-9) & (grid["max_drop"] <= 0.10 + 1e-9) & (grid["mean_lat_eff"].fillna(0) <= MAX_EFFECTIVE_LATENCY_MS)]
    best = ok.sort_values(["mean_fa_sec", "mean_fa_strict", "mean_dr"], ascending=[True, True, False]).iloc[0]
    final_pp = {k_: int(best[k_]) for k_ in ("smooth", "k", "n", "merge", "confirm")}
    print("Consensus hậu xử lý (VAL 5 fold):", final_pp)
    display(ok.sort_values("mean_fa_sec").head(10).round(3))

    # ---- ngưỡng bất động trên toàn bộ dữ liệu ----
    _, final_inactive_thr = R["inactive_map"](list(range(N_FOLDS)))

    # ---- train final model trên toàn bộ dữ liệu ----
    data, win = R["data"], R["win"]
    keras.utils.set_random_seed(cfg["seed"])
    data.fit_scaler(list(range(N_FOLDS)))
    tr = win[win["fold"].isin(train_codes(cfg, list(range(N_FOLDS)))) & win["dataset"].isin(cfg["train_sources"])]
    tr = tr if not cfg["ignore_zone"] else tr[tr["ignore"] == 0]
    tr = stride_subsample(tr, cfg["train_stride"])
    n1 = int(tr["label"].sum()); n0 = int(len(tr) - n1)
    cw = {0: len(tr) / (2.0 * n0), 1: len(tr) / (2.0 * n1)}
    if cfg["model"] in ("rf", "xgb"):
        final_model = TreeModel(cfg, cw[1] / cw[0])
        final_model.fit_final(data.gather(tr["g_start"].to_numpy()), tr["label"].to_numpy(), final_epochs, w=hard_weights(tr, cfg))
    else:
        final_model = build_model(cfg, (cfg["window_size"], len(data.cols)))
        hist = final_model.fit(TrainSequence(data, tr, cfg, cw, seed=cfg["seed"]), epochs=final_epochs, verbose=2)

    allp = win[win["fold"] < N_FOLDS].copy()
    allp["prob"] = predict_windows(final_model, data, allp)
    sanity_pr = average_precision_score(allp["label"], allp["prob"])
    print(f"SANITY (train, không phải kết quả đánh giá): PR-AUC = {sanity_pr:.3f}")

    final_dir = OUTPUT_ROOT / f"final_{cfg['name']}"
    final_dir.mkdir(parents=True, exist_ok=True)
    final_model.save(final_dir / "model.keras")
    with open(final_dir / "scaler.json", "w", encoding="utf-8") as fh:
        json.dump({c: {"mean": float(m), "std": float(s)} for c, m, s in zip(R["continuous"], data.mu, data.sd)}, fh, indent=1)
    with open(final_dir / "config.json", "w", encoding="utf-8") as fh:
        json.dump({"config": cfg, "continuous": R["continuous"], "binary": R["binary"]}, fh, ensure_ascii=False, indent=2)
    deploy = {
        "experiment": cfg["name"], "window_size": cfg["window_size"], "fps": FPS,
        "threshold": final_thr, "postprocess": final_pp, "inactive_thr": float(final_inactive_thr),
        "confirm_min_fraction": CONFIRM_MIN_FRACTION,
        "final_epochs": final_epochs, "fold_best_epochs": folds["best_epoch"].tolist(),
        "fold_thresholds": folds["thr_f1"].tolist(), "train_windows": int(len(tr)), "class_weight": cw,
        "consensus_val": {k_: float(best[k_]) for k_ in ("mean_dr", "mean_drop", "max_drop", "mean_fa_sec", "mean_fa_strict", "mean_lat_eff")},
        "sanity_train_pr_auc": float(sanity_pr),
        "pose": {"model": "yolo11m-pose.pt", "imgsz": 1280, "person_conf": 0.25, "kp_conf": 0.30, "half": True, "ultralytics": "8.3.40"},
        "note": "Model train trên 24 scenario; kết quả đánh giá chính thức lấy từ OOF cross-validation của cùng cấu hình.",
    }
    with open(final_dir / "deploy_config.json", "w", encoding="utf-8") as fh:
        json.dump(deploy, fh, ensure_ascii=False, indent=2, default=float)
    folds.to_csv(final_dir / "cv_fold_summary.csv", index=False)
    grid.to_csv(final_dir / "consensus_postprocess_grid.csv", index=False)
    zip_final = shutil.make_archive(str(OUTPUT_ROOT.parent / f"mcfd_final_{cfg['name']}"), "zip", root_dir=final_dir)
    print(json.dumps(deploy, ensure_ascii=False, indent=2, default=float))
    print("Gói triển khai:", final_dir, "| ZIP:", zip_final)
    FINAL_DIRS[key] = final_dir
    _FINAL_BY_SIG[sig] = final_dir
    gc.collect()
    return final_dir

# %% [markdown]
# ## 12. Chạy các thí nghiệm trong `RUN`
#
# - Hai khóa có cùng cấu hình (vd `XL1` của NB37 = `XF` của NB26, `XGB` của NB26 = `XGB` của NB21) chỉ chạy một lần, dòng
#   log của khóa sau được chép lại với tên của nó.
# - Final có khóa cố định được train **ngay sau CV của cấu hình đó** (dùng lại CV vừa chạy, khỏi chạy lại); final AUTO /
#   `FINAL_EXTRA` được giải và train ở mục 15.

# %%
LOG_PATH = OUTPUT_ROOT / "experiments_log_v3.csv"
log_rows = []
if PATHS["prev_log"] is not None:
    log_rows = pd.read_csv(PATHS["prev_log"]).to_dict("records")
    print("Đã nạp log cũ:", len(log_rows), "dòng")
_DONE = {}   # chữ ký cấu hình → dòng log
_FIXED_FINALS = [k for k in FINALS if k in EXPERIMENTS]

for key in RUN:
    cfg = EXPERIMENTS[key]
    sig = cfg_sig(cfg)
    if sig in _DONE:
        row = dict(_DONE[sig], experiment=cfg["name"], config=json.dumps(cfg, ensure_ascii=False))
        print(f"{key} ({cfg['name']}): trùng cấu hình {_DONE[sig]['experiment']} → dùng lại kết quả, không chạy lại.")
    else:
        row = run_experiment(cfg)
        _DONE[sig] = row
    log_rows = [r for r in log_rows if r.get("experiment") != row["experiment"]] + [row]
    pd.DataFrame(log_rows).to_csv(LOG_PATH, index=False)
    print("Đã cập nhật log:", LOG_PATH)
    if key in _FIXED_FINALS and LAST_RUN.get("sig") == sig:
        train_final(key)

# %% [markdown]
# ## 12b. Hàm đọc kết quả cũ
#
# Thứ tự ưu tiên (mỗi tên thí nghiệm lấy bản gặp đầu tiên): `ket_qua_cu.csv` (dataset `kltn-ket-qua-cu`, dựng từ
# `04_results`, đúng bản số liệu đã báo cáo) → `experiments_log_*.csv` → `metrics.json` trong output các kernel cũ gắn làm input.

# %%
_OLD_CACHE = {}


def load_old_results():
    if "df" in _OLD_CACHE:
        return _OLD_CACHE["df"]
    rows, seen = [], set()

    def _inputs(name):
        return sorted((p for p in _all_hits(name) if "/input" in str(p).replace("\\", "/")), key=lambda p: (len(str(p)), str(p)))

    def _add(recs, src_):
        for r in recs:
            e = r.get("experiment")
            if isinstance(e, str) and e not in seen:
                seen.add(e)
                rows.append(dict(r, nguon=r.get("nguon") if isinstance(r.get("nguon"), str) else src_))

    for p in _inputs("ket_qua_cu.csv"):
        _add(pd.read_csv(p).to_dict("records"), str(p))
    for nm in ("experiments_log_all.csv", "experiments_log_v3.csv", "experiments_log_s42.csv"):
        for p in _inputs(nm):
            _add(pd.read_csv(p).to_dict("records"), str(p))
    for p in _inputs("metrics.json"):
        try:
            _add([json.load(open(p, encoding="utf-8"))], str(p))
        except Exception:  # noqa: BLE001
            continue
    df = pd.DataFrame(rows)
    _OLD_CACHE["df"] = df
    print(f"Kết quả cũ: {len(df)} thí nghiệm" + (f" (nguồn: {df['nguon'].map(lambda s: str(s).split('/')[3] if str(s).count('/') > 3 else s).value_counts().to_dict()})" if len(df) else " - chưa gắn dataset kltn-ket-qua-cu / output kernel cũ"))
    return df

# %% [markdown]
# ## 13. So sánh thí nghiệm
#
# Cột chọn cấu hình: `val_pr_auc_mean`, `val_dr_raw_mean`, `val_fa_h_raw_mean`.
# Cột báo cáo: OOF window và OOF event (`post_f1_*` tương đương protocol v1.1 của Notebook 04.6).

# %%
if log_rows:
    log_df = pd.DataFrame(log_rows)
    show_cols = [
        "experiment", "n_features",
        "val_pr_auc_mean", "val_dr_raw_mean", "val_fa_h_raw_mean",
        "oof_pr_auc", "oof_pr_auc_fold_sd", "oof_f1",
        "raw_f1_detection_rate", "raw_f1_fa_strict_per_hour",
        "post_f1_detection_rate", "post_f1_fa_strict_per_hour", "post_f1_fa_strict_excl_lying_per_hour",
        "post_f1_false_alarm_sec_per_hour", "post_f1_latency_median_ms", "post_f1_latency_effective_median_ms", "post_f1_fa_per_hour", "confirm_f1_list",
        "post_event_detection_rate", "post_event_fa_strict_per_hour",
        "v11fixed_f1_detection_rate", "v11fixed_f1_fa_strict_per_hour",
    ]
    show_cols = ["experiment", "val_pr_auc_mean", "val_dr_raw_mean", "val_fa_sec_raw_mean", "oof_pr_auc"] + [
        f"{g}_{m}" for g in ("mcfd", "mcfd8fps", "le2i", "le2i8fps", "upfall", "upfall8fps", "urfd1280", "urfd640", "urfd640_8fps")
        for m in ("dr", "fasec", "adl")]
    display(log_df[[c for c in show_cols if c in log_df.columns]].round(3))

    # Gộp các seed của cùng một cấu hình (tên kết thúc bằng _s<seed>): mean ± sd
    log_df["config_name"] = log_df["experiment"].str.replace(r"_s\d+$", "", regex=True)
    agg_cols = [c for c in ["val_pr_auc_mean", "val_dr_raw_mean", "val_fa_sec_raw_mean", "oof_pr_auc",
                            "post_f1_detection_rate", "post_f1_false_alarm_sec_per_hour", "post_f1_fa_strict_per_hour",
                            "post_f1_latency_effective_median_ms"] if c in log_df.columns]
    seed_summary = log_df.groupby("config_name")[agg_cols].agg(["mean", "std", "count"])
    print("\nTrung bình theo cấu hình (gộp seed):")
    display(seed_summary.round(3))

    fa_col = "post_f1_fa_strict_per_hour" if "post_f1_fa_strict_per_hour" in log_df.columns else "post_f1_fa_per_hour"
    plot_df = log_df.dropna(subset=[fa_col])
    if len(plot_df):
        fig, ax = plt.subplots(figsize=(8, 5))
        for _, r in plot_df.iterrows():
            ax.scatter(r[fa_col], r["post_f1_detection_rate"], s=60)
            ax.annotate(r["experiment"], (r[fa_col], r["post_f1_detection_rate"]), fontsize=8, xytext=(4, 4), textcoords="offset points")
        ax.set_xlabel("False alarm nghiêm ngặt / giờ (OOF, sau hậu xử lý)")
        ax.set_ylabel("Camera-event detection rate (OOF)")
        ax.set_title("Trade-off detection vs false alarm theo thí nghiệm (góc trên-trái là tốt)")
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(OUTPUT_ROOT / "tradeoff_experiments.png", dpi=120)
        plt.show()

# %% [markdown]
# ## 14. Đóng gói output

# %%
if log_rows:
    zip_path = shutil.make_archive(str(OUTPUT_ROOT.parent / "mcfd_experiments_v3"), "zip", root_dir=OUTPUT_ROOT)
    shutil.copy2(LOG_PATH, OUTPUT_ROOT.parent / "experiments_log_v3.csv")
    print("ZIP:", zip_path, f"({Path(zip_path).stat().st_size / 1024**2:.1f} MB)")
    print("Log:", OUTPUT_ROOT.parent / "experiments_log_v3.csv")
    print("\nLần chạy sau: Add Input output của notebook này để log được cộng dồn.")

# %% [markdown]
# ## 14b. Kiểm tra tương đương: feature streaming (`fallcore.py`, dùng trong demo) so với batch (notebook)
#
# Chạy `CausalFeatureStream` từng frame trên keypoint MCFD gốc của vài đoạn liên tục rồi so với `frame_feat` của cấu hình
# `PARITY_EXP` (NB26: XFs42 - đủ 3 nhóm đặc trưng mở rộng; NB37: XL5s42 - vận tốc qua 5 tick). Bỏ qua nếu PARITY_EXP rỗng.

# %%
if PARITY_EXP and CAN_DU_LIEU:
    importlib.reload(_fc)
    _cfgP = EXPERIMENTS[PARITY_EXP]
    if LAST_RUN.get("sig") != cfg_sig(_cfgP):
        run_experiment(_cfgP)
    _ff, _cols = LAST_RUN["frame_feat"], LAST_RUN["continuous"] + LAST_RUN["binary"]
    _ff_idx = _ff.set_index(["chute", "camera", "frame"])
    _par = []
    _mc = labeled[labeled["chute"].map(DATASET_OF) == "mcfd"]
    for (ch, cam), g in list(_mc.groupby(["chute", "camera"]))[:: 12][:16]:
        g = g.sort_values("frame")
        sid = g["frame"].diff().ne(1).cumsum()
        for _, seg in g.groupby(sid):
            st = _fc.CausalFeatureStream(_cfgP, _cols)
            V = np.vstack([st({k: float(v) for k, v in r.items() if isinstance(v, (int, float, np.floating, np.integer))})
                           for r in seg.to_dict("records")])
            ref = _ff_idx.loc[[(ch, cam, f) for f in seg["frame"]], _cols].to_numpy(dtype=np.float64)
            nan_mis = int((np.isnan(V) != np.isnan(ref)).sum())
            d = np.abs(np.nan_to_num(V) - np.nan_to_num(ref))
            _par.append({"chute": ch, "camera": cam, "frames": len(seg), "nan_mismatch": nan_mis, "max_abs_diff": float(d.max()),
                         "worst_feature": _cols[int(d.max(0).argmax())]})
    _par = pd.DataFrame(_par)
    display(_par)
    _par.to_csv(OUTPUT_ROOT / "parity_stream_vs_batch.csv", index=False)
    print(f"PARITY: {int(_par['frames'].sum())} frame | nan lệch {int(_par['nan_mismatch'].sum())} | sai khác lớn nhất {_par['max_abs_diff'].max():.2e}")
else:
    print("Bỏ qua kiểm tra tương đương stream/batch (PARITY_EXP rỗng hoặc stage chỉ đọc kết quả cũ).")

# %% [markdown]
# ## 15. Final: giải AUTO / `FINAL_EXTRA` và train các gói final còn lại
#
# `AUTO:<nhóm>` = cấu hình có VAL PR-AUC trung bình (2 seed) cao nhất trong nhóm (không dùng OOF) → train bản seed 7, đúng
# như mục 15 của NB26 / NB37. Kết quả chọn được ghi ra `ext_selection_<nhóm>.csv` (cùng dạng `04_results/.../ext_selection.csv`).
# Nếu nhóm không chạy trong phiên này thì dùng kết quả cũ (mục 17) để chọn.

# %%
def _old_val_pr_auc(names):
    """VAL PR-AUC từ kết quả cũ (mục 17 nạp sau; ở đây đọc trực tiếp nếu đã có)."""
    try:
        old = load_old_results()
    except Exception as e:  # noqa: BLE001
        warnings.warn(f"Không đọc được kết quả cũ: {e}")
        return pd.Series(dtype=float)
    if old is None or not len(old):
        return pd.Series(dtype=float)
    return old.set_index("experiment").reindex(names)["val_pr_auc_mean"].dropna()


def auto_select(group):
    _lg = pd.DataFrame(log_rows) if log_rows else pd.DataFrame(columns=["experiment", "val_pr_auc_mean"])
    _sel, nguon = {}, "chạy lại"
    for key in AUTO_GROUPS[group]:
        names = [EXPERIMENTS[f"{key}s{s}"]["name"] for s in (7, 42)]
        v = _lg[_lg["experiment"].isin(names)]["val_pr_auc_mean"]
        if len(v):
            _sel[key] = float(v.mean())
    if not _sel:
        nguon = "kết quả cũ"
        for key in AUTO_GROUPS[group]:
            v = _old_val_pr_auc([EXPERIMENTS[f"{key}s{s}"]["name"] for s in (7, 42)])
            if len(v):
                _sel[key] = float(v.mean())
    if not _sel:
        warnings.warn(f"Không có kết quả nào của nhóm {group} (chạy lại hoặc kết quả cũ) để chọn AUTO → bỏ qua; đặt khóa cụ thể nếu cần.")
        return None
    print(f"AUTO {group} ({nguon}) - VAL PR-AUC trung bình 2 seed:", {k: round(v, 4) for k, v in _sel.items()})
    best_key = max(_sel, key=_sel.get)
    pd.Series(_sel).rename("val_pr_auc_2seed").to_csv(OUTPUT_ROOT / f"ext_selection_{group}.csv")
    print(f"→ {group}: {best_key}s7")
    return f"{best_key}s7"


def resolve_final(token):
    if token in FINAL_KEYS_RESOLVED:
        return FINAL_KEYS_RESOLVED[token]
    if token == "EXTRA":
        key = resolve_final(FINAL_EXTRA) if FINAL_EXTRA != "EXTRA" else None
    elif token.startswith("AUTO:"):
        key = auto_select(token[5:])
    else:
        key = token
    FINAL_KEYS_RESOLVED[token] = key
    return key


for token in FINALS:
    key = resolve_final(token)
    if key is None:
        continue
    if key in FINAL_DIRS:
        print(f"Final {token} → {key}: đã train ở mục 12 ({FINAL_DIRS[key]})")
        continue
    train_final(key)
# FINAL_EXTRA luôn được giải (mục 16 cần biết khóa) nếu nhóm vận tốc có kết quả trong phiên.
if "EXTRA" not in FINAL_KEYS_RESOLVED and FINAL_EXTRA in EXPERIMENTS:
    FINAL_KEYS_RESOLVED["EXTRA"] = FINAL_EXTRA

if FINAL_DIRS:
    display(pd.DataFrame([{"khóa": k, "thí nghiệm": EXPERIMENTS[k]["name"], "mô hình": EXPERIMENTS[k]["model"], "gói": str(v)}
                          for k, v in FINAL_DIRS.items()]))
else:
    print("Không train final trong phiên này.")
if REUSE_OLD_RESULTS and _st["final_nn"]:
    print("Final mạng nơ-ron không train lại (REUSE_OLD_RESULTS):", _st["final_nn"],
          "→ dùng gói cũ: 05_models/archive/T3_gru (NB15), 05_models/candidates/LSTM (NB23a), S2/U1/U2 trong output kernel cũ.")

# %% [markdown]
# ## 16. Test ngoài bằng code demo nhiều người: XGB hiện tại vs mô hình mới, báo ngay / xác nhận tư thế 1,5 s (NB37)
#
# Chạy khi `DANH_GIA_NGOAI_DEMO` bật và đã có final của `FINAL_EXTRA`. Cần input: `fall-fa33-package` (gói XGB đang triển
# khai), `alldets-extraction` (NB28), `fall-external-labels` (nhãn Le2i Lecture/Office, URFD).

# %%
# Chạy trong một tiến trình Python mới (không mang TensorFlow / CUDA của notebook, ẩn GPU): bản NB37 gọi ProcessPoolExecutor ngay
# trong notebook trên máy GPU → tiến trình con fork sau khi CUDA đã khởi tạo, bị treo đến khi Kaggle cắt ở mốc 12 giờ.
# Cùng script đã chạy riêng trên CPU ~40 phút (kernel `xgb-vel-lag3-external`).
import glob as _gl, subprocess as _sp
_EXTRA_KEY = FINAL_KEYS_RESOLVED.get("EXTRA")
_DEMO_EVAL = '"""Chấm test ngoài bằng code demo nhiều người (chạy như tiến trình riêng). argv: gói_cũ tên_cũ gói_mới tên_mới thư_mục_ra"""\nimport glob, os, pickle, re, sys\nfrom concurrent.futures import ProcessPoolExecutor\nfrom pathlib import Path\nimport numpy as np, pandas as pd\n\nsys.path.insert(0, os.getcwd())\nPKGS = {sys.argv[2]: sys.argv[1], sys.argv[4]: sys.argv[3]}\nOUT = Path(sys.argv[5])\nUL = pd.read_csv(sorted(glob.glob("/kaggle/input/**/urfall-cam0-falls.csv", recursive=True))[0], header=None).iloc[:, :3]\nUL.columns = ["seq", "frame", "label"]\nLO = pd.read_csv(sorted(glob.glob("/kaggle/input/**/le2i_lo_labels.csv", recursive=True))[0]).set_index("name")["is_fall_video"].astype(bool).to_dict()\nFILES, seen = [], set()\nfor f in sorted(glob.glob("/kaggle/input/**/alldets*/*/*.pkl", recursive=True)):\n    k = (Path(f).parent.name, Path(f).stem)\n    if k not in seen:\n        seen.add(k)\n        FILES.append(f)\nACT = {1: "ngã", 2: "ngã", 3: "ngã", 4: "ngã", 5: "ngã", 6: "đi", 7: "đứng", 8: "ngồi", 9: "nhặt đồ", 10: "nhảy", 11: "nằm"}\n\n\ndef eval_one(f):\n    import fallcore as fc\n    d = pickle.load(open(f, "rb"))\n    ds, name, dets = d["dataset"], d["name"], d["dets"]\n    times = np.asarray(d["t"], float)\n    win, act = None, ""\n    if ds.startswith("upfall"):\n        a_ = int(re.search(r"_A(\\d+)_", name).group(1))\n        is_fall, grp, act = a_ <= 5, f"UP-Fall cam{ds[-1]}", ACT[a_]\n    elif ds == "urfd":\n        is_fall, grp = name.startswith("fall"), "URFD"\n        g = UL[(UL.seq == name.replace("-cam0", "")) & (UL.label == 0)]\n        fps = d["fps"] if d["fps"] and 5 <= d["fps"] <= 121 else 30.0\n        if is_fall and len(g):\n            win = ((g.frame.min() - 1) / fps - 0.5, (g.frame.max() - 1) / fps + 0.8)\n    elif name in LO:\n        is_fall, grp = LO[name], "Le2i Lecture+Office"\n    else:\n        return []\n    out = []\n    for mname, pk in PKGS.items():\n        det = fc.FallDetector(pk)\n        det.edge_gate = {"margin_px": 4, "window": 30}\n        for cl in (0.0, 1.5):\n            mp = fc.MultiPersonFallDetector(det, confirm_lying=cl)\n            al = []\n            for D, t in zip(dets, times):\n                al += [(a, e) for p in mp.update(D, float(t)) for a, e in p["new_alerts"]]\n            # clip hết khi cảnh báo còn chờ xác nhận tư thế (URFD ngắn) → cột riêng "chờ dở = ngã" (như notebook 06 / 07)\n            pend = [(p_["due"], p_["onset"]) for v in mp.people.values() for p_ in v.get("pending", [])]\n            use = (lambda a, e: e) if cl > 0 else (lambda a, e: a)\n            hit = lambda A: any(win[0] <= use(a, e) / fc.FPS <= win[1] for a, e in A) if win else bool(A)\n            out.append({"bộ": grp, "mục": name, "hoạt động": act, "is_fall": is_fall, "mô hình": mname, "xác nhận (s)": cl,\n                        "báo": hit(al), "báo (chờ dở = ngã)": hit(al + pend), "số cảnh báo": len(al)})\n    return out\n\n\nif __name__ == "__main__":\n    print("số mục:", len(FILES), "| gói:", PKGS, flush=True)\n    with ProcessPoolExecutor(4) as ex:\n        R = pd.DataFrame([r for rs in ex.map(eval_one, FILES, chunksize=8) for r in rs])\n    R.to_csv(OUT / "external_demo_eval.csv", index=False)\n    S = []\n    for (m, cl), g in R.groupby(["mô hình", "xác nhận (s)"]):\n        for col in (["báo"] + (["báo (chờ dở = ngã)"] if cl > 0 else [])):\n            row = {"mô hình": m, "xác nhận (s)": cl, "cách chấm": col}\n            for grp, gg in list(g.groupby("bộ")) + [("TỔNG", g)]:\n                fa, ad = gg[gg.is_fall], gg[~gg.is_fall]\n                row[grp] = f"{int(fa[col].sum())}/{len(fa)} - {int(ad[col].sum())}/{len(ad)}"\n            S.append(row)\n    pd.DataFrame(S).to_csv(OUT / "external_demo_summary.csv", index=False)\n    R[R["bộ"].str.startswith("UP-Fall")].pivot_table(index="hoạt động", columns=["mô hình", "xác nhận (s)"], values="báo",\n                                                     aggfunc="sum").to_csv(OUT / "external_upfall_by_activity.csv")\n'

if DANH_GIA_NGOAI_DEMO and _EXTRA_KEY in FINAL_DIRS:
    _pkg_old = Path(sorted(_gl.glob("/kaggle/input/**/fall-fa33-package/**/XGB/deploy_config.json", recursive=True) or _gl.glob("/kaggle/input/**/XGB/deploy_config.json", recursive=True))[0]).parent
    Path("danh_gia_ngoai_demo.py").write_text(_DEMO_EVAL, encoding="utf-8")
    _t16 = time.time()
    _r = _sp.run([sys.executable, "danh_gia_ngoai_demo.py", str(_pkg_old), "XGB43 k=1 (fall-fa33-package)",
                  str(FINAL_DIRS[_EXTRA_KEY]), f"mới ({EXPERIMENTS[_EXTRA_KEY]['name']})", str(OUTPUT_ROOT)],
                 env={**os.environ, "CUDA_VISIBLE_DEVICES": "", "TF_CPP_MIN_LOG_LEVEL": "3"}, capture_output=True, text=True)
    print(_r.stdout[-3000:])
    if _r.returncode != 0:
        print(_r.stderr[-5000:])
        raise RuntimeError("test ngoài bằng code demo lỗi")
    print(f"test ngoài xong sau {(time.time() - _t16) / 60:.1f} phút")
    display(pd.read_csv(OUTPUT_ROOT / "external_demo_summary.csv"))
    display(pd.read_csv(OUTPUT_ROOT / "external_upfall_by_activity.csv", header=[0, 1], index_col=0))
else:
    print("Bỏ qua test ngoài bằng code demo (DANH_GIA_NGOAI_DEMO tắt hoặc chưa có final FINAL_EXTRA).")

# %% [markdown]
# ## 17. Kết quả cũ (không train lại)
#
# Khi `REUSE_OLD_RESULTS = True`, các vòng GRU / LSTM / 1D-CNN / TCN (vòng 1-3, T*, U*, LSTM) lấy từ kết quả đã lưu. Bảng
# dưới in lại đúng các thí nghiệm đã báo cáo của từng nhóm trong stage.

# %%
OLD = load_old_results()
OLD_BY_NAME = OLD.set_index("experiment") if len(OLD) else pd.DataFrame()
COT_GON = ["experiment", "n_features", "val_pr_auc_mean", "val_dr_raw_mean", "val_fa_sec_raw_mean", "oof_pr_auc",
           "post_f1_detection_rate", "post_f1_false_alarm_sec_per_hour", "post_f1_fa_strict_per_hour",
           "post_f1_latency_effective_median_ms"] + [
    f"{g}_{m}" for g in ("mcfd", "mcfd8fps", "le2i", "le2i8fps", "upfall", "upfall8fps", "urfd1280", "urfd640", "urfd640_8fps")
    for m in ("dr", "fasec", "adl")]
for nhom in _st["bang"]:
    names = [EXPERIMENTS[k]["name"] for k in NHOM_KQ[nhom]]
    have = [n for n in names if len(OLD_BY_NAME) and n in OLD_BY_NAME.index]
    print(f"\n=== {nhom}: {len(have)}/{len(names)} thí nghiệm có kết quả cũ ===")
    if have:
        t = OLD_BY_NAME.loc[have].reset_index()
        display(t[[c for c in COT_GON if c in t.columns]].round(3))

# %% [markdown]
# ## 18. Bảng tổng hợp của stage
#
# Mỗi nhóm: thí nghiệm chạy lại trong phiên này (nếu có) hoặc kết quả cũ. File xuất (cùng cột với
# `04_results/.../experiments_log_v3.csv`): `ket_qua_<STAGE>.csv` (thêm cột `nhom`, `nguon`), `experiments_log_<nhóm>.csv`;
# `so_sanh_cu_moi_<STAGE>.csv`: cấu hình chạy lại so với số liệu cũ (kiểm tra tái lập).

# %%
_cur = pd.DataFrame(log_rows).set_index("experiment") if log_rows else pd.DataFrame()
_all, _cmp = [], []
for nhom in _st["bang"]:
    for k in NHOM_KQ[nhom]:
        name = EXPERIMENTS[k]["name"]
        new = _cur.loc[name].to_dict() if len(_cur) and name in _cur.index else None
        old = OLD_BY_NAME.loc[name].to_dict() if len(OLD_BY_NAME) and name in OLD_BY_NAME.index else None
        if new is None and old is None:
            continue
        r = dict(new if new is not None else old)
        r.update({"experiment": name, "nhom": nhom, "khoa": k, "nguon": "chạy lại" if new is not None else "kết quả cũ"})
        _all.append(r)
        if new is not None and old is not None:
            c = {"nhom": nhom, "khoa": k, "experiment": name}
            for m in ("val_pr_auc_mean", "oof_pr_auc", "post_f1_detection_rate", "post_f1_false_alarm_sec_per_hour"):
                if m in new and m in old:
                    c[f"{m}_cu"], c[f"{m}_moi"] = old[m], new[m]
                    c[f"{m}_lech"] = float(new[m]) - float(old[m])
            c["khop"] = all(abs(v) < 1e-6 for kk, v in c.items() if kk.endswith("_lech") and np.isfinite(v))
            _cmp.append(c)
TONG = pd.DataFrame(_all)
if len(TONG):
    TONG.to_csv(OUTPUT_ROOT / f"ket_qua_{STAGE}.csv", index=False)
    log_cols = [c for c in TONG.columns if c not in ("nhom", "khoa", "nguon")]
    for nhom, g in TONG.groupby("nhom", sort=False):
        print(f"\n=== {nhom} ===")
        g[log_cols].to_csv(OUTPUT_ROOT / f"experiments_log_{nhom}.csv", index=False)
        display(g[["nguon"] + [c for c in COT_GON if c in g.columns]].round(3))
        g = g.assign(config_name=g["experiment"].str.replace(r"_s\d+$", "", regex=True))
        agg_cols = [c for c in ["val_pr_auc_mean", "val_dr_raw_mean", "val_fa_sec_raw_mean", "oof_pr_auc",
                                "post_f1_detection_rate", "post_f1_false_alarm_sec_per_hour"] if c in g.columns]
        print("Trung bình theo cấu hình (gộp seed):")
        display(g.groupby("config_name", sort=False)[agg_cols].agg(["mean", "std", "count"]).round(3))
        if nhom in AUTO_GROUPS:
            sel = {}
            for key in AUTO_GROUPS[nhom]:
                v = g[g["khoa"].isin([f"{key}s7", f"{key}s42"])]["val_pr_auc_mean"]
                if len(v):
                    sel[key] = float(v.mean())
            if sel:
                s_ = pd.Series(sel).rename("val_pr_auc_2seed")
                s_.to_csv(OUTPUT_ROOT / f"ext_selection_{nhom}_bang.csv")
                print("Chọn theo VAL PR-AUC trung bình 2 seed (định dạng ext_selection.csv):")
                display(s_.to_frame().round(4))
else:
    print("Không có kết quả nào (chưa chạy và chưa gắn kết quả cũ).")
if _cmp:
    CMP = pd.DataFrame(_cmp)
    CMP.to_csv(OUTPUT_ROOT / f"so_sanh_cu_moi_{STAGE}.csv", index=False)
    print("\nSo sánh chạy lại vs kết quả cũ (khop = lệch < 1e-6; XGBoost chạy CPU thay vì GPU như bản gốc sẽ lệch nhẹ):")
    display(CMP.round(4))
if FINAL_DIRS:
    print("\nGói final của phiên:", {k: str(v) for k, v in FINAL_DIRS.items()})
print("Output:", OUTPUT_ROOT)
