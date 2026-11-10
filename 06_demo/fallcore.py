"""Lõi phát hiện té ngã dùng chung cho demo camera và backend.

Logic được tách nguyên từ Notebook 13 (realtime v2), là phiên bản đã kiểm tra tương đương với pipeline huấn luyện:
pose = Notebook 02 v4.1, feature = Notebook 11, hậu xử lý = bộ đánh giá offline của Notebook 11.

Luồng xử lý một frame (timeline 30 FPS):
    keypoint (PoseExtractor) -> CausalFeatureStream -> buffer W frame -> model GRU -> AlarmStream -> cảnh báo
"""
import copy
import json
import os
import zipfile
import tempfile
from bisect import insort
from collections import deque
from pathlib import Path

import numpy as np

FPS = 30.0
FRAME_W, FRAME_H = 720.0, 480.0  # kích thước khung hình lúc huấn luyện (MCFD)
CONFIRM_MIN_FRACTION = 0.6

COCO17 = ["mui", "mat_trai", "mat_phai", "tai_trai", "tai_phai", "vai_trai", "vai_phai", "khuyu_tay_trai", "khuyu_tay_phai",
          "co_tay_trai", "co_tay_phai", "hong_trai", "hong_phai", "dau_goi_trai", "dau_goi_phai", "co_chan_trai", "co_chan_phai"]
V2_KEYPOINTS = ["vai_trai", "vai_phai", "khuyu_tay_trai", "khuyu_tay_phai", "hong_phai", "dau_goi_trai"]
MIDPOINT_SPEC = {
    "mid_vai": ["vai_trai", "vai_phai"],
    "mid_khuyu_tay": ["khuyu_tay_trai", "khuyu_tay_phai"],
    "mid_hong": ["hong_trai", "hong_phai"],
    "mid_dau_goi": ["dau_goi_trai", "dau_goi_phai"],
}
SKELETON = [("vai_trai", "vai_phai"), ("vai_trai", "khuyu_tay_trai"), ("vai_phai", "khuyu_tay_phai"),
            ("khuyu_tay_trai", "co_tay_trai"), ("khuyu_tay_phai", "co_tay_phai"), ("vai_trai", "hong_trai"),
            ("vai_phai", "hong_phai"), ("hong_trai", "hong_phai"), ("hong_trai", "dau_goi_trai"),
            ("hong_phai", "dau_goi_phai"), ("dau_goi_trai", "co_chan_trai"), ("dau_goi_phai", "co_chan_phai")]
TORSO = [5, 6, 11, 12]
HEAD_KPS = ["mui", "mat_trai", "mat_phai", "tai_trai", "tai_phai"]


# ----------------------------------------------------------------------------------------------------------------------
# Pose
# ----------------------------------------------------------------------------------------------------------------------
class PoseExtractor:
    """Chọn người và lọc keypoint đúng logic Notebook 02 v4.1.

    Model / imgsz có thể khác lúc huấn luyện (yolo11m-pose 1280 FP16) để chạy kịp trên máy yếu; khi đó keypoint
    có sai khác nhỏ so với dữ liệu huấn luyện (đánh đổi cho demo).
    """

    def __init__(self, model_path="yolo11m-pose.pt", imgsz=1280, device="cpu", half=False,
                 person_conf=0.25, kp_conf=0.30, dist_weight=0.5, track_max_age=10):
        from ultralytics import YOLO
        self.model = YOLO(model_path, task="pose")
        self.imgsz, self.device, self.half = imgsz, device, half
        self.person_conf, self.kp_conf = person_conf, kp_conf
        self.dist_weight, self.track_max_age = dist_weight, track_max_age
        self.diag = float(np.hypot(FRAME_W, FRAME_H))
        self.reset()

    def reset(self):
        self.prev_center = None
        self.age = 0

    def _choose(self, res):
        if res.boxes is None or len(res.boxes) == 0:
            return None
        boxes = res.boxes.xyxy.cpu().numpy()
        conf = res.boxes.conf.cpu().numpy()
        if self.prev_center is None:
            return int(np.argmax(conf))
        cx = (boxes[:, 0] + boxes[:, 2]) / 2
        cy = (boxes[:, 1] + boxes[:, 3]) / 2
        dist = np.hypot(cx - self.prev_center[0], cy - self.prev_center[1])
        return int(np.argmax(conf - self.dist_weight * dist / self.diag))

    def _geometry(self, xy, kc, box_h):
        if any((not np.isfinite(kc[i])) or kc[i] < self.kp_conf for i in TORSO):
            return "khong_du_diem_torso"
        neck = (xy[5] + xy[6]) / 2
        hip = (xy[11] + xy[12]) / 2
        torso = float(np.linalg.norm(neck - hip))
        shoulder = float(np.linalg.norm(xy[5] - xy[6]))
        if torso < 0.15 * box_h or shoulder > 2.5 * torso:
            return "hinh_hoc"
        return "ok"

    def __call__(self, frame_bgr):
        """frame_bgr phải có kích thước 720×480 (dùng `prepare_frame`)."""
        kw = dict(imgsz=self.imgsz, conf=self.person_conf, verbose=False)
        if self.device:
            kw["device"] = self.device
        if self.half:
            kw["half"] = True
        res = self.model(frame_bgr, **kw)[0]
        idx = self._choose(res)
        row = {f"{kp}_{a}": np.nan for kp in COCO17 for a in ("x", "y")}
        row.update({"bbox_x1": np.nan, "bbox_y1": np.nan, "bbox_x2": np.nan, "bbox_y2": np.nan})
        if idx is None:
            self.age += 1
        else:
            box = res.boxes.xyxy[idx].cpu().numpy()
            xy = res.keypoints.xy[idx].cpu().numpy()
            kc = res.keypoints.conf[idx].cpu().numpy()
            bad = self._geometry(xy, kc, box[3] - box[1]) == "hinh_hoc"
            n_ok = int(np.sum(np.isfinite(kc) & (kc >= self.kp_conf)))
            row.update(dict(zip(["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"], map(float, box))))
            if (not bad) and n_ok >= 4:
                self.prev_center = (float((box[0] + box[2]) / 2), float((box[1] + box[3]) / 2))
                self.age = 0
            else:
                self.age += 1
            for i, kp in enumerate(COCO17):
                if (not bad) and kc[i] >= self.kp_conf:
                    row[f"{kp}_x"], row[f"{kp}_y"] = float(xy[i, 0]), float(xy[i, 1])
        if self.age > self.track_max_age:
            self.prev_center = None
        return row

    def detect_all(self, frame_bgr):
        """Mọi người phát hiện được (không chọn người): mảng (n, 56) = x1, y1, x2, y2, conf, 17 × (x, y, conf)."""
        kw = dict(imgsz=self.imgsz, conf=self.person_conf, verbose=False)
        if self.device:
            kw["device"] = self.device
        if self.half:
            kw["half"] = True
        res = self.model(frame_bgr, **kw)[0]
        if res.boxes is None or len(res.boxes) == 0:
            return np.zeros((0, 56), np.float32)
        b = res.boxes.xyxy.cpu().numpy()
        c = res.boxes.conf.cpu().numpy()[:, None]
        kxy = res.keypoints.xy.cpu().numpy()
        kc = res.keypoints.conf.cpu().numpy() if res.keypoints.conf is not None else np.ones(kxy.shape[:2])
        return np.concatenate([b, c, np.concatenate([kxy, kc[..., None]], 2).reshape(len(b), -1)], 1).astype(np.float32)


def prepare_frame(frame_bgr):
    """Cắt giữa về tỉ lệ 3:2 rồi resize 720×480 như dữ liệu huấn luyện (feature chuẩn hóa theo khung 720×480)."""
    import cv2
    h, w = frame_bgr.shape[:2]
    target = 1.5
    if w / h > target:
        nw = int(round(h * target))
        x0 = (w - nw) // 2
        frame_bgr = frame_bgr[:, x0:x0 + nw]
    elif w / h < target:
        nh = int(round(w / target))
        y0 = (h - nh) // 2
        frame_bgr = frame_bgr[y0:y0 + nh]
    return cv2.resize(frame_bgr, (int(FRAME_W), int(FRAME_H)))


def interpolate_rows(prev, cur, alpha):
    """Nội suy tuyến tính keypoint giữa hai frame pose (dùng để lấp nhịp 30 Hz khi pose chạy chậm hơn)."""
    out = {}
    for k, v in cur.items():
        p = prev.get(k, np.nan)
        out[k] = p + alpha * (v - p) if (np.isfinite(p) and np.isfinite(v)) else v
    return out


# ----------------------------------------------------------------------------------------------------------------------
# Feature causal (giống build_frame_features của Notebook 11)
# ----------------------------------------------------------------------------------------------------------------------
def point_spec(cfg, available):
    if cfg["keypoint_mode"] == "selected6":
        return list(V2_KEYPOINTS), {kp: [kp] for kp in V2_KEYPOINTS}, "hong_phai", ["vai_trai", "vai_phai"], list(V2_KEYPOINTS)
    sources = {n: [s for s in sides if s in available] for n, sides in MIDPOINT_SPEC.items()}
    sources = {n: s for n, s in sources.items() if s}
    points = list(sources)
    return points, sources, "mid_hong", ["mid_vai"], [p for p in points if p != "mid_hong"]


class CausalFeatureStream:
    def __init__(self, cfg, features, available_kps=frozenset(COCO17), has_bbox=True):
        self.cfg, self.features = cfg, features
        self.points, self.sources, self.hip, self.shoulders, self.rel = point_spec(cfg, set(available_kps))
        self.has_bbox = has_bbox and cfg.get("shape_features", False)
        # Đặc trưng mở rộng (Notebook 26, ý tưởng từ hướng B): "acc" gia tốc dọc hông, "head" đầu, "joint" góc khớp
        self.ext = list(cfg.get("ext_feats") or [])
        # vel_lag = k (Notebook 37): vận tốc = (giá trị hiện tại − giá trị k tick trước) / k → bớt đỉnh giả do keypoint rung
        self.k = max(int(cfg.get("vel_lag", 1)), 1)
        self.reset()

    def reset(self):
        self.last = {p: None for p in self.points}
        self.miss_age = {p: 10 ** 9 for p in self.points}
        self.scales, self.prev, self.hip_y_hist, self.bh_hist = [], None, [], []
        self.hv_hist, self.head_last, self.head_age = [], None, 10 ** 9
        self.hist = deque(maxlen=self.k)

    def _obs(self, kp_row, p):
        xs, ys = [], []
        for s in self.sources[p]:
            x, y = kp_row.get(f"{s}_x", np.nan), kp_row.get(f"{s}_y", np.nan)
            if self.cfg.get("mask_zero_kp", False) and np.isfinite(x) and np.isfinite(y) and x < 1 and y < 1:
                x = y = np.nan
            xs.append(x)
            ys.append(y)
        ok_sides = [np.isfinite(a) and np.isfinite(b) for a, b in zip(xs, ys)]
        ok = any(ok_sides) if (len(ok_sides) == 1 or not self.cfg.get("mid_require_both", True)) else all(ok_sides)
        if not ok:
            return False, np.nan, np.nan
        return True, float(np.nanmean(xs)), float(np.nanmean(ys))

    def _kp(self, kp_row, k):
        x, y = kp_row.get(f"{k}_x", np.nan), kp_row.get(f"{k}_y", np.nan)
        if self.cfg.get("mask_zero_kp", False) and np.isfinite(x) and np.isfinite(y) and x < 1 and y < 1:
            return np.nan, np.nan
        return x, y

    def _angle(self, kp_row, a, b, c):
        (ax, ay), (bx, by), (cx, cy) = self._kp(kp_row, a), self._kp(kp_row, b), self._kp(kp_row, c)
        v1x, v1y, v2x, v2y = ax - bx, ay - by, cx - bx, cy - by
        cos = (v1x * v2x + v1y * v2y) / (np.hypot(v1x, v1y) * np.hypot(v2x, v2y) + 1e-9)
        return float(np.arccos(np.clip(cos, -1, 1))) if np.isfinite(cos) else np.nan

    def _ext(self, kp_row, f, prev, hip_y, body, back=None):
        """Giống build_frame_features (Notebook 26) từng frame một."""
        if "acc" in self.ext:
            hv = (hip_y - prev.get("_hip_y", np.nan)) / body * FPS
            self.hv_hist = (self.hv_hist + [hv])[-3:]
            fin = [v for v in self.hv_hist if np.isfinite(v)]
            s3 = float(np.mean(fin)) if fin else np.nan
            f["hip_vy_s3"] = s3
            f["hip_ay_body"] = float(np.clip((s3 - prev.get("hip_vy_s3", np.nan)) * FPS, -300, 300))
        if "head" in self.ext:
            xs, ys = [], []
            for k in HEAD_KPS:
                x, y = self._kp(kp_row, k)
                if np.isfinite(x) and np.isfinite(y):
                    xs.append(x)
                    ys.append(y)
            if xs:
                self.head_last, self.head_age = (float(np.mean(xs)), float(np.mean(ys))), 0
                hy = self.head_last[1]
            else:
                self.head_age += 1
                hy = self.head_last[1] if (self.head_last is not None and self.head_age <= 10) else np.nan
            f["head_hip_rel"] = (hip_y - hy) / body
            back = prev if back is None else back
            f["head_vy_body"] = (hy - back.get("_head_y", np.nan)) / body * FPS / self.k
            f["_head_y"] = hy
        if "joint" in self.ext:
            def m2(a, b):
                v = [x for x in (a, b) if np.isfinite(x)]
                return float(np.mean(v)) if v else np.nan
            f["knee_angle"] = m2(self._angle(kp_row, "hong_trai", "dau_goi_trai", "co_chan_trai"),
                                 self._angle(kp_row, "hong_phai", "dau_goi_phai", "co_chan_phai"))
            f["hip_angle"] = m2(self._angle(kp_row, "vai_trai", "hong_trai", "dau_goi_trai"),
                                self._angle(kp_row, "vai_phai", "hong_phai", "dau_goi_phai"))

    def __call__(self, kp_row):
        f, causal = {}, {}
        for p in self.points:
            ok, x, y = self._obs(kp_row, p)
            if ok:
                self.last[p], self.miss_age[p], causal[p] = (x, y), 0, (x, y)
                f[f"{p}_obs"], f[f"{p}_ffill"] = 1.0, 0.0
            else:
                self.miss_age[p] += 1
                if self.last[p] is not None and self.miss_age[p] <= 10:
                    causal[p] = self.last[p]
                    f[f"{p}_obs"], f[f"{p}_ffill"] = 0.0, 1.0
                else:
                    causal[p] = (np.nan, np.nan)
                    f[f"{p}_obs"], f[f"{p}_ffill"] = 0.0, 0.0
        sx = [causal[p][0] for p in self.shoulders if np.isfinite(causal[p][0])]
        sy = [causal[p][1] for p in self.shoulders if np.isfinite(causal[p][1])]
        shoulder_x = float(np.mean(sx)) if sx else np.nan
        shoulder_y = float(np.mean(sy)) if sy else np.nan
        hip_x, hip_y = causal[self.hip]
        scale_raw = float(np.hypot(shoulder_x - hip_x, shoulder_y - hip_y))
        if np.isfinite(scale_raw) and scale_raw >= 5.0:
            insort(self.scales, scale_raw)
        n = len(self.scales)
        body = (self.scales[(n - 1) // 2] + self.scales[n // 2]) / 2 if n >= 5 else np.nan
        prev = self.prev or {}
        back = self.hist[0] if len(self.hist) == self.k else {}   # frame k tick trước (k = 1: frame liền trước)
        vk = FPS / self.k
        for p in self.rel:
            xr = (causal[p][0] - hip_x) / body
            yr = (causal[p][1] - hip_y) / body
            vx = (xr - back.get(f"{p}_x_rel", np.nan)) * vk
            vy = (yr - back.get(f"{p}_y_rel", np.nan)) * vk
            f.update({f"{p}_x_rel": xr, f"{p}_y_rel": yr, f"{p}_vx": vx, f"{p}_vy": vy, f"{p}_speed": float(np.hypot(vx, vy))})
        hxf, hyf = hip_x / FRAME_W, hip_y / FRAME_H
        f["hip_x_frame"], f["hip_y_frame"] = hxf, hyf
        f["hip_vx_frame"] = (hxf - back.get("hip_x_frame", np.nan)) * vk
        f["hip_vy_frame"] = (hyf - back.get("hip_y_frame", np.nan)) * vk
        ang = np.arctan2(shoulder_y - hip_y, shoulder_x - hip_x)
        f["torso_angle_sin"], f["torso_angle_cos"] = float(np.sin(ang)), float(np.cos(ang))
        f["pose_obs_ratio"] = float(np.mean([f[f"{p}_obs"] for p in self.points]))
        if self.cfg.get("shape_features", False):
            f["hip_vx_body"] = (hip_x - back.get("_hip_x", np.nan)) / body * vk
            f["hip_vy_body"] = (hip_y - back.get("_hip_y", np.nan)) / body * vk
            f["torso_height_rel"] = (hip_y - shoulder_y) / body
            self.hip_y_hist = (self.hip_y_hist + [hip_y])[-16:]
            finite = [v for v in self.hip_y_hist if np.isfinite(v)]
            f["hip_drop_15"] = (hip_y - min(finite)) / body if finite else np.nan
            rx = [f[f"{p}_x_rel"] for p in self.rel if np.isfinite(f[f"{p}_x_rel"])] + ([0.0] if np.isfinite(hip_x) else [])
            ry = [f[f"{p}_y_rel"] for p in self.rel if np.isfinite(f[f"{p}_y_rel"])] + ([0.0] if np.isfinite(hip_y) else [])
            f["kp_extent_ratio"] = float(np.clip((max(rx) - min(rx)) / ((max(ry) - min(ry)) + 0.1), 0, 10)) if rx and ry else np.nan
            if self.has_bbox:
                bw = kp_row.get("bbox_x2", np.nan) - kp_row.get("bbox_x1", np.nan)
                bh = kp_row.get("bbox_y2", np.nan) - kp_row.get("bbox_y1", np.nan)
                f["bbox_aspect"] = float(np.clip(bw / bh, 0, 10)) if (np.isfinite(bh) and bh > 1 and np.isfinite(bw)) else np.nan
                if np.isfinite(bh) and bh > 1:
                    insort(self.bh_hist, bh)
                m = len(self.bh_hist)
                med = (self.bh_hist[(m - 1) // 2] + self.bh_hist[m // 2]) / 2 if m >= 5 else np.nan
                f["bbox_h_rel"] = float(np.clip(bh / med, 0, 5)) if (np.isfinite(bh) and bh > 1 and np.isfinite(med)) else np.nan
        if self.ext:
            self._ext(kp_row, f, prev, hip_y, body, back)
        f["_hip_x"], f["_hip_y"] = hip_x, hip_y
        self.prev = f
        self.hist.append(f)
        return np.array([f.get(c, np.nan) for c in self.features], dtype=np.float64)


# ----------------------------------------------------------------------------------------------------------------------
# Hậu xử lý streaming (giống EventEvaluator của Notebook 11)
# ----------------------------------------------------------------------------------------------------------------------
class AlarmStream:
    def __init__(self, thr, pp, inactive_thr, speed_idx):
        self.thr, self.pp, self.inactive_thr, self.speed_idx = thr, pp, inactive_thr, speed_idx
        self.probs, self.bins, self.episodes, self.notifications = [], [], [], []
        self.inactive, self._pending = {}, []

    def observe_frame(self, frame, feat_raw):
        speeds = feat_raw[self.speed_idx]
        act = np.nanmean(speeds) if np.isfinite(speeds).any() else np.nan
        self.inactive[frame] = not (act > self.inactive_thr)
        new = []
        c = self.pp.get("confirm", 0)
        keep = []
        for s in self._pending:
            if frame >= s + c:
                win = [self.inactive.get(f) for f in range(s + c // 2 + 1, s + c + 1)]
                win = [v for v in win if v is not None]
                if ((sum(win) / len(win)) if win else 1.0) >= CONFIRM_MIN_FRACTION:
                    self.notifications.append((frame, s))
                    new.append((frame, s))
            else:
                keep.append(s)
        self._pending = keep
        # giữ bộ nhớ có giới hạn khi chạy lâu
        if len(self.inactive) > 4000:
            for k in sorted(self.inactive)[:2000]:
                del self.inactive[k]
        return new

    def observe_window(self, frame_end, prob, gated=False):
        """gated=True: người vừa chạm mép trái/phải khung hình → không bật cảnh báo ở window này."""
        p = self.pp
        self.probs = (self.probs + [prob])[-max(p["smooth"], 1):]
        sm = float(np.mean(self.probs))
        self.bins = (self.bins + [int(sm >= self.thr)])[-max(p["n"], 1):]
        on = bool(self.bins[-1]) if (p["k"] == 1 and p["n"] == 1) else (len(self.bins) >= p["n"] and sum(self.bins) >= p["k"])
        on = on and not gated
        new = []
        if on:
            if self.episodes and frame_end - self.episodes[-1][1] - 1 <= p["merge"]:
                self.episodes[-1][1] = frame_end
            else:
                self.episodes.append([frame_end, frame_end])
                self.episodes = self.episodes[-50:]
                if p.get("confirm", 0) > 0:
                    self._pending.append(frame_end)
                else:
                    self.notifications.append((frame_end, frame_end))
                    new.append((frame_end, frame_end))
        return sm, on, new


# ----------------------------------------------------------------------------------------------------------------------
# Model + gói triển khai
# ----------------------------------------------------------------------------------------------------------------------
def window_stats(X):
    """(n, W, F) → (n, 6F): trung bình, độ lệch chuẩn, min, max, giá trị cuối, cuối − đầu (giống Notebook 21/22)."""
    return np.concatenate([X.mean(1), X.std(1), X.min(1), X.max(1), X[:, -1], X[:, -1] - X[:, 0]], axis=1).astype(np.float32)


def build_model(cfg, input_shape):
    from tensorflow import keras
    from tensorflow.keras import layers, regularizers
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
    else:
        x = layers.Conv1D(32, 1, padding="same")(inp)
        for d in (1, 2, 4, 8):
            h = layers.Conv1D(32, 3, padding="causal", dilation_rate=d, activation="relu", kernel_regularizer=l2)(x)
            h = layers.BatchNormalization()(h)
            h = layers.SpatialDropout1D(0.15)(h)
            x = layers.Add()([x, h])
        x = layers.Cropping1D(cropping=(input_shape[0] - 1, 0))(x)
        x = layers.Flatten()(x)
    x = layers.Dense(32, activation="relu", kernel_regularizer=l2)(x)
    x = layers.Dropout(0.40)(x)
    out = layers.Dense(1, activation="sigmoid", name="fall_probability")(x)
    return keras.Model(inp, out)


def load_keras_model(path, cfg, input_shape):
    from tensorflow import keras
    try:
        return keras.models.load_model(path, compile=False)
    except Exception:  # khác phiên bản Keras giữa lúc lưu (Kaggle) và lúc nạp (máy local)
        m = build_model(cfg, input_shape)
        with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
            z.extract("model.weights.h5", tmp)
            m.load_weights(os.path.join(tmp, "model.weights.h5"))
        return m


class FallDetector:
    """Nạp gói triển khai (config.json, scaler.json, deploy_config.json, model.keras) và xử lý từng frame 30 Hz."""

    def __init__(self, package_dir):
        import tensorflow as tf
        d = Path(package_dir)
        exp = json.load(open(d / "config.json", encoding="utf-8"))
        dep = json.load(open(d / "deploy_config.json", encoding="utf-8"))
        scaler = json.load(open(d / "scaler.json", encoding="utf-8"))
        self.cfg, self.continuous, self.binary = exp["config"], exp["continuous"], exp["binary"]
        self.features = self.continuous + self.binary
        self.W = int(self.cfg["window_size"])
        self.mu = np.array([scaler[c]["mean"] for c in self.continuous], dtype=np.float32)
        self.sd = np.array([scaler[c]["std"] for c in self.continuous], dtype=np.float32)
        self.thr = float(dep["threshold"])
        self.pp = {"confirm": 0, **dep["postprocess"]}
        self.inactive_thr = float(dep.get("inactive_thr", np.inf))
        if (d / "model.joblib").exists():  # mô hình cây (XGBoost / Random Forest) trên thống kê của window
            import joblib
            self.model = joblib.load(d / "model.joblib")
            for k, v in (("device", "cpu"), ("n_jobs", 1)):
                try:
                    self.model.set_params(**{k: v})
                except Exception:
                    pass
            self._infer = lambda x: self.model.predict_proba(window_stats(np.asarray(x, dtype=np.float32)))[:, 1:2]
        else:
            self.model = load_keras_model(d / "model.keras", self.cfg, (self.W, len(self.features)))
            self._infer = tf.function(lambda x: self.model(x, training=False))
        self.obs_idx = [self.features.index(c) for c in self.binary if c.endswith("_obs")]
        self.speed_idx = [self.features.index(c) for c in self.continuous if c.endswith("_speed")]
        # Chặn cảnh báo khi khung người chạm mép trái/phải trong `window` tick gần nhất (người đi vào / ra khỏi khung hình).
        # Bật bằng "edge_gate": {"margin_px": 4, "window": 30} trong deploy_config.json; không có khóa này = tắt.
        self.edge_gate = dep.get("edge_gate")
        self.info = {"experiment": dep.get("experiment"), "threshold": self.thr, "postprocess": self.pp, "edge_gate": self.edge_gate}
        self._infer(np.zeros((1, self.W, len(self.features)), np.float32))  # warm-up
        self.reset()

    def reset(self):
        self.fs = CausalFeatureStream(self.cfg, self.features)
        self.alarm = AlarmStream(self.thr, self.pp, self.inactive_thr, self.speed_idx)
        self.buf_raw, self.buf_sc, self.t = [], [], 0
        self.edge_hist = deque(maxlen=int(self.edge_gate["window"]) if self.edge_gate else 1)

    def _scale(self, v):
        out = v.astype(np.float32).copy()
        n = len(self.continuous)
        out[:n] = (out[:n] - self.mu) / self.sd
        return np.nan_to_num(out, nan=0.0, posinf=0.0, neginf=0.0)

    def step(self, kp_row):
        """Xử lý một bước 1/30 s. Trả về dict: prob, smooth, detecting, new_alerts."""
        v = self.fs(kp_row)
        self.buf_raw = (self.buf_raw + [v])[-self.W:]
        self.buf_sc = (self.buf_sc + [self._scale(v)])[-self.W:]
        new = self.alarm.observe_frame(self.t, v)
        if self.edge_gate:
            m = float(self.edge_gate["margin_px"])
            x1, x2 = kp_row.get("bbox_x1", np.nan), kp_row.get("bbox_x2", np.nan)
            self.edge_hist.append(bool(np.isfinite(x1) and np.isfinite(x2) and (x1 <= m or x2 >= FRAME_W - m)))
        gated = bool(self.edge_gate) and any(self.edge_hist)
        prob = sm = np.nan
        detecting = False
        if len(self.buf_sc) == self.W and float(np.mean(np.array(self.buf_raw)[:, self.obs_idx])) >= 0.25 - 1e-9:
            prob = float(self._infer(np.array(self.buf_sc, dtype=np.float32)[None])[0, 0])
            sm, detecting, new2 = self.alarm.observe_window(self.t, prob, gated)
            new = new + new2
        self.t += 1
        return {"t": self.t - 1, "prob": prob, "smooth": sm, "detecting": detecting, "new_alerts": new, "edge_gated": gated}


# ----------------------------------------------------------------------------------------------------------------------
# Nhiều người (Notebook 29/30): theo dõi mọi người trong khung hình, chạy mô hình té ngã cho từng người
# ----------------------------------------------------------------------------------------------------------------------
def det_to_row(d, kp_conf=0.30):
    """Một phát hiện (56,) → dòng keypoint giống hệt PoseExtractor (lọc conf 0,3 + kiểm tra hình học). None = không có người."""
    row = {f"{kp}_{a}": np.nan for kp in COCO17 for a in ("x", "y")}
    row.update({"bbox_x1": np.nan, "bbox_y1": np.nan, "bbox_x2": np.nan, "bbox_y2": np.nan})
    if d is None:
        return row
    box = d[:4]
    kp = np.asarray(d[5:]).reshape(17, 3)
    xy, kc = kp[:, :2], kp[:, 2]
    bad = False
    if not any((not np.isfinite(kc[i])) or kc[i] < kp_conf for i in TORSO):
        neck, hip = (xy[5] + xy[6]) / 2, (xy[11] + xy[12]) / 2
        torso, shoulder = float(np.linalg.norm(neck - hip)), float(np.linalg.norm(xy[5] - xy[6]))
        bad = torso < 0.15 * (box[3] - box[1]) or shoulder > 2.5 * torso
    row.update(dict(zip(["bbox_x1", "bbox_y1", "bbox_x2", "bbox_y2"], map(float, box))))
    for i, k in enumerate(COCO17):
        if (not bad) and kc[i] >= kp_conf:
            row[f"{k}_x"], row[f"{k}_y"] = float(xy[i, 0]), float(xy[i, 1])
    return row


def _iou(a, b):
    x1, y1 = np.maximum(a[0], b[:, 0]), np.maximum(a[1], b[:, 1])
    x2, y2 = np.minimum(a[2], b[:, 2]), np.minimum(a[3], b[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    return inter / np.maximum((a[2] - a[0]) * (a[3] - a[1]) + (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]) - inter, 1e-6)


class IoUTracker:
    """Tracker IoU tham lam (giống Notebook 29): ghép cặp IoU cao nhất trước; track mất dấu quá `max_age_s` giây thì xóa."""

    def __init__(self, iou_thr=0.2, max_age_s=1.0):
        self.iou_thr, self.max_age_s = iou_thr, max_age_s
        self.reset()

    def reset(self):
        self.active, self.next_id = [], 0

    def update(self, dets, t):
        """dets: (n, 56); t: giây. Trả [(track_id, det hoặc None)] cho mọi track còn hiệu lực (kể cả track vừa mất dấu)."""
        pairs = []
        for ti, tr in enumerate(self.active):
            if len(dets):
                ious = _iou(tr["box"], dets[:, :4])
                pairs += [(ious[j], ti, j) for j in np.flatnonzero(ious >= self.iou_thr)]
        got, used = {}, set()
        for _, ti, j in sorted(pairs, reverse=True):
            if ti in got or j in used:
                continue
            got[ti] = j
            used.add(j)
            self.active[ti]["box"], self.active[ti]["last_t"] = dets[j, :4], t
        for j in range(len(dets)):
            if j not in used:
                self.active.append({"id": self.next_id, "box": dets[j, :4], "last_t": t})
                got[len(self.active) - 1] = j
                self.next_id += 1
        out = [(tr["id"], dets[got[ti]] if ti in got else None) for ti, tr in enumerate(self.active)]
        keep = [t - tr["last_t"] <= self.max_age_s for tr in self.active]
        self.active = [tr for tr, k in zip(self.active, keep) if k]
        return [o for o, k in zip(out, keep) if k]


# Quy tắc "thân ngắn" của bước xác nhận tư thế (MultiPersonFallDetector). "k" (04/11/2026, test webcam: ngồi trước camera
# thấp bị xác nhận nhầm là ngã): thân < 0,6 × lúc đứng, hoặc < 0,75 × và khung bao bè ngang (cao / rộng < 1,2).
# "v0" = Notebook 35 (thân < 0,75 × lúc đứng).
CONFIRM_RULES = {"k": dict(confirm_wide=1.2, confirm_len_strong=0.6), "v0": {}}


def box_aspect(row):
    """Cao / rộng của khung bao người; NaN nếu không có khung bao."""
    w, h = row.get("bbox_x2", np.nan) - row.get("bbox_x1", np.nan), row.get("bbox_y2", np.nan) - row.get("bbox_y1", np.nan)
    return float(h / w) if np.isfinite(w) and np.isfinite(h) and w > 0 else np.nan


def torso_pose(row):
    """(độ dài thân, góc thân so với phương thẳng đứng °) từ điểm giữa vai và điểm giữa hông; NaN nếu thiếu điểm."""
    def mid(a, b):
        xs = [row.get(f"{k}_x", np.nan) for k in (a, b)]
        ys = [row.get(f"{k}_y", np.nan) for k in (a, b)]
        ok = [np.isfinite(x) and np.isfinite(y) for x, y in zip(xs, ys)]
        if not any(ok):
            return None
        return (float(np.mean([x for x, o in zip(xs, ok) if o])), float(np.mean([y for y, o in zip(ys, ok) if o])))
    sh, hp = mid("vai_trai", "vai_phai"), mid("hong_trai", "hong_phai")
    if sh is None or hp is None:
        return np.nan, np.nan
    dx, dy = hp[0] - sh[0], hp[1] - sh[1]
    return float(np.hypot(dx, dy)), float(np.degrees(np.arctan2(abs(dx), dy))) if dy > 0 else 180.0


class MultiPersonFallDetector:
    """Mỗi người được theo dõi có bộ feature / window / hậu xử lý / chặn mép riêng; dùng chung mô hình của `base`.

    confirm: FallDetector thứ hai (vd GRU) - chỉ báo khi **cả hai** cùng đang bật ở cùng một tick (Notebook 33: báo nhầm
    giảm ~1/2). Chốt cảnh báo: sau khi báo, người đó ở trạng thái `fallen` cho đến khi **đứng dậy** (thân gần thẳng đứng,
    đủ dài so với lúc đứng, liên tục `up_ticks` tick) hoặc gọi `clear()`; mất dấu khi đang nằm vẫn giữ trạng thái.
    """

    def __init__(self, base, tracker=None, confirm=None, up_ticks=45, up_angle=35.0, up_len_ratio=0.75, confirm_lying=0.0,
                 confirm_len_ratio=None, confirm_wide=0.0, confirm_len_strong=0.0):
        """confirm_lying (giây, Notebook 35): nghi ngã → chờ ngần ấy giây; nếu 0,5 s cuối người đó không ở tư thế thẳng
        (thân nghiêng > up_angle, thân ngắn < confirm_len_ratio × lúc đứng, hoặc mất dấu) ở ≥ 60% số tick → báo; ngược lại hủy.
        confirm_len_ratio: mặc định = up_len_ratio. confirm_wide > 0: "thân ngắn" chỉ tính là nằm khi khung bao bè ngang
        (cao / rộng < confirm_wide) - ngồi trước camera thấp làm thân trông ngắn nhưng khung bao vẫn cao hơn rộng;
        trừ khi thân rất ngắn (< confirm_len_strong × lúc đứng: nằm hướng thẳng về camera, khung bao không bè ngang)."""
        self.base, self.confirm, self.confirm_lying = base, confirm, float(confirm_lying)
        self.confirm_len_ratio = up_len_ratio if confirm_len_ratio is None else float(confirm_len_ratio)
        self.confirm_wide, self.confirm_len_strong = float(confirm_wide), float(confirm_len_strong)
        self.tracker = tracker or IoUTracker()
        self.up_ticks, self.up_angle, self.up_len_ratio = up_ticks, up_angle, up_len_ratio
        self.reset()

    def reset(self):
        self.tracker.reset()
        self.people = {}
        self.fallen = {}   # id → {"since": tick, "seen": bool, "up_run": int, "ref_len": float}

    def clear(self, tid=None):
        """Người chăm sóc xác nhận / hủy cảnh báo (tid=None: tất cả)."""
        if tid is None:
            self.fallen.clear()
        else:
            self.fallen.pop(tid, None)

    def _inherit(self, tid, st, seen_now):
        """Track mới ngay chỗ một người "đã ngã" đang mất dấu (tracker đổi ID khi khung bao đổi đột ngột lúc ngã / nằm /
        đứng dậy) → kế thừa trạng thái đã ngã."""
        b1 = next((tr["box"] for tr in self.tracker.active if tr["id"] == tid), None)
        if b1 is None:
            return False
        for old, fl in list(self.fallen.items()):
            if old == tid or old in seen_now or fl.get("box") is None:
                continue
            b0 = fl["box"]
            c0, c1 = ((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2), ((b1[0] + b1[2]) / 2, (b1[1] + b1[3]) / 2)
            diag = max(np.hypot(b0[2] - b0[0], b0[3] - b0[1]), np.hypot(b1[2] - b1[0], b1[3] - b1[1]))
            overlap = min(b0[2], b1[2]) > max(b0[0], b1[0]) and min(b0[3], b1[3]) > max(b0[1], b1[1])
            if overlap or np.hypot(c0[0] - c1[0], c0[1] - c1[1]) < diag:
                self.fallen[tid] = dict(self.fallen.pop(old), up_run=0)
                return True
        return False

    def _upright(self, row, ref_len):
        ln, ang = torso_pose(row)
        if not (np.isfinite(ln) and np.isfinite(ang)) or ang > self.up_angle:
            return False
        return not (np.isfinite(ref_len) and ln < self.up_len_ratio * ref_len)

    def update(self, dets, t):
        """dets: kết quả `PoseExtractor.detect_all`; t: thời gian luồng (giây). Trả danh sách người, mỗi người:
        id, row (keypoint), out (bước 30 Hz cuối), new_alerts [(tick toàn cục, tick bắt đầu episode)], fallen, cleared."""
        tick = int(round(t * FPS))
        res = []
        assign = self.tracker.update(dets, t)
        seen_now = {tid for tid, d in assign if d is not None}
        for tid, d in assign:
            row = det_to_row(d)
            st = self.people.get(tid)
            if st is None:
                det = copy.copy(self.base)
                det.reset()
                det2 = None
                if self.confirm is not None:
                    det2 = copy.copy(self.confirm)
                    det2.reset()
                st = self.people[tid] = {"det": det, "det2": det2, "both_prev": False, "prev_row": None, "prev_tick": None,
                                         "t0": tick, "lens": deque(maxlen=300), "post": deque(maxlen=600), "pending": []}
            ticks = [tick] if st["prev_tick"] is None else range(st["prev_tick"] + 1, tick + 1)
            out, new, n_steps = None, [], 0
            for j in ticks:
                r = row if (st["prev_row"] is None or j == tick) else interpolate_rows(st["prev_row"], row, (j - st["prev_tick"]) / (tick - st["prev_tick"]))
                out = st["det"].step(r)
                n_steps += 1
                st["post"].append((j,) + ((*torso_pose(r), box_aspect(r)) if d is not None else (np.nan, np.nan, np.nan)))
                if st["det2"] is None:
                    new += [(a + st["t0"], e + st["t0"]) for a, e in out["new_alerts"]]
                else:
                    out2 = st["det2"].step(r)
                    both = bool(out["detecting"]) and bool(out2["detecting"])
                    if both and not st["both_prev"]:
                        new.append((j, j))
                    st["both_prev"] = both
                    out = dict(out, detecting=both, prob2=out2["prob"], smooth2=out2["smooth"])
            if out is not None:
                st["prev_row"], st["prev_tick"], st["last_out"] = row, tick, out
            if d is not None:
                st["last_box"] = np.asarray(d[:4], float).copy()
            # ---- xác nhận tư thế (báo 2 mức): nghi ngã → chờ → chỉ báo nếu người đó không đứng / ngồi thẳng
            if self.confirm_lying > 0:
                for a, _ in new:
                    up_prev = [L for tk, L, A, _ in st["post"] if a - 300 <= tk < a and np.isfinite(A) and A <= self.up_angle]
                    st["pending"].append({"onset": a, "due": a + int(round(self.confirm_lying * FPS)),
                                          "ref": float(np.median(up_prev)) if len(up_prev) >= 15 else np.nan})
                new, keep = [], []
                for pd_ in st["pending"]:
                    if tick < pd_["due"]:
                        keep.append(pd_)
                        continue
                    win = {tk: (L, A, R) for tk, L, A, R in st["post"] if pd_["due"] - 15 <= tk <= pd_["due"]}
                    non_up = 0
                    for tk in range(pd_["due"] - 15, pd_["due"] + 1):
                        L, A, R = win.get(tk, (np.nan, np.nan, np.nan))
                        short = np.isfinite(pd_["ref"]) and L < self.confirm_len_ratio * pd_["ref"]
                        if (short and self.confirm_wide > 0 and np.isfinite(R) and R >= self.confirm_wide
                                and not L < self.confirm_len_strong * pd_["ref"]):
                            short = False   # thân trông ngắn nhưng khung bao vẫn cao hơn rộng → ngồi, không phải nằm
                        if not np.isfinite(A) or A > self.up_angle or short:
                            non_up += 1
                    if non_up / 16 >= 0.6:
                        new.append((pd_["due"], pd_["onset"]))
                st["pending"] = keep
            # ---- chốt cảnh báo
            ln, ang = torso_pose(row)
            fl = self.fallen.get(tid)
            if new:
                ref = float(np.median(st["lens"])) if len(st["lens"]) >= 15 else np.nan
                if fl is not None and np.isfinite(fl.get("ref_len", np.nan)):
                    ref = fl["ref_len"]
                fl = self.fallen[tid] = {"since": new[0][0] if fl is None else fl["since"], "up_run": 0, "ref_len": ref}
            elif fl is None and d is not None and np.isfinite(ang) and ang <= self.up_angle:
                st["lens"].append(ln)   # độ dài thân lúc đứng / ngồi thẳng (để biết "đứng dậy" sau khi ngã)
            cleared = False
            if fl is not None:
                last = d[:4] if d is not None else next((tr["box"] for tr in self.tracker.active if tr["id"] == tid), None)
                if last is not None:
                    fl["box"] = np.asarray(last, float).copy()
            if fl is not None and not new and d is not None:
                fl["up_run"] = fl["up_run"] + max(n_steps, 1) if self._upright(row, fl["ref_len"]) else 0
                if fl["up_run"] >= self.up_ticks:
                    self.fallen.pop(tid, None)
                    fl, cleared = None, True
            res.append({"id": tid, "row": row, "out": st.get("last_out", {}), "new_alerts": new, "seen": d is not None,
                        "fallen": fl is not None, "cleared": cleared, "pending": bool(st["pending"])})
        for r in res:   # track mới tạo trong frame này: kế thừa trạng thái "đã ngã" của người vừa mất dấu ngay chỗ đó
            if r["seen"] and not r["fallen"] and self.people.get(r["id"], {}).get("t0") == tick:
                if self._inherit(r["id"], self.people[r["id"]], seen_now):
                    r["fallen"] = True
        alive = {r["id"] for r in res}
        for k, v in self.people.items():          # mất dấu hẳn khi đang chờ xác nhận → coi là ngã (thường do nằm sàn)
            if k not in alive and v["pending"]:
                pd_ = v["pending"][0]
                self.fallen[k] = {"since": pd_["onset"], "up_run": 0, "ref_len": pd_["ref"], "box": v.get("last_box")}
                v["pending"] = []
                res.append({"id": k, "row": None, "out": {}, "new_alerts": [(tick, pd_["onset"])], "seen": False,
                            "fallen": True, "cleared": False, "pending": False})
                for r in res:                     # người đó thường đã có ID mới ngay chỗ đó (tracker đổi ID lúc nằm xuống)
                    st2 = self.people.get(r["id"])
                    if r["seen"] and not r["fallen"] and st2 is not None and tick - st2["t0"] <= 2 * FPS:
                        if self._inherit(r["id"], st2, seen_now):
                            r["fallen"] = True
                            break
        self.people = {k: v for k, v in self.people.items() if k in alive}
        listed = {r["id"] for r in res}
        for tid in self.fallen:                      # người đã ngã nhưng mất dấu: vẫn giữ cảnh báo
            if tid not in listed:
                res.append({"id": tid, "row": None, "out": {}, "new_alerts": [], "seen": False, "fallen": True, "cleared": False,
                            "pending": False})
        return res
