"""Phát hiện drift dữ liệu đầu vào bằng PSI (Population Stability Index).

Tham chiếu: `drift_reference.json` trong gói mô hình (tạo bởi notebook kltn-09 từ dữ liệu huấn luyện MCFD, đúng code
fallcore mà worker dùng). Mỗi đặc trưng có 10 khoảng theo phân vị dữ liệu huấn luyện; PSI = Σ (p - q) - ln(p / q) giữa
phân bố hiện tại p và tham chiếu q. Ngoài giá trị còn so tỉ lệ thiếu (NaN) - keypoint bị mất nhiều hơn cũng là drift.

Mẫu hiện tại: bảng feature_samples (worker gửi 1 vector / giây khi đang thấy người), lọc pose_obs_ratio > 0 như tham chiếu.
"""
import json
import math
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import utcnow
from ..models import FeatureSample
from . import registry

EPS = 1e-4


def reference_path(package_path: str) -> Path:
    p = Path(package_path)
    if not p.is_absolute():
        p = get_settings().models_dir / p
    return p / "drift_reference.json"


@lru_cache(maxsize=8)
def _load(path: str, mtime: float) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_reference(db: Session) -> dict | None:
    mv = registry.production(db)
    if mv is None:
        return None
    p = reference_path(mv.package_path)
    if not p.exists():
        return None
    ref = _load(str(p), p.stat().st_mtime)
    return {**ref, "model_label": registry.label(mv)}


def _hist(values: list[float], edges: list[float]) -> tuple[list[float], float]:
    finite = [v for v in values if v is not None and isinstance(v, (int, float)) and math.isfinite(v)]
    nan_rate = 1 - len(finite) / len(values) if values else 0.0
    counts = [0] * (len(edges) + 1)
    for v in finite:
        lo, hi = 0, len(edges)
        while lo < hi:               # searchsorted side="right"
            mid = (lo + hi) // 2
            if v < edges[mid]:
                hi = mid
            else:
                lo = mid + 1
        counts[lo] += 1
    n = len(finite)
    return ([c / n for c in counts] if n else [0.0] * len(counts)), nan_rate


def psi(p: list[float], q: list[float]) -> float:
    s = 0.0
    for a, b in zip(p, q):
        a, b = max(a, EPS), max(b, EPS)
        s += (a - b) * math.log(a / b)
    return s


def compute(ref: dict, samples: list[list[float | None]]) -> dict:
    feats = ref["features"]
    obs = feats.index("pose_obs_ratio") if "pose_obs_ratio" in feats else None
    rows = [r for r in samples if len(r) == len(feats) and (obs is None or (r[obs] is not None and r[obs] > 0))]
    out = []
    for j, f in enumerate(feats):
        b = ref["bins"][f]
        col = [r[j] for r in rows]
        p, nan_rate = _hist(col, b["edges"]) if rows else ([0.0] * len(b["probs"]), 0.0)
        finite = [v for v in col if v is not None and math.isfinite(v)]
        out.append({
            "name": f,
            "psi": round(psi(p, b["probs"]), 4) if finite else None,
            "nan_psi": round(psi([nan_rate, 1 - nan_rate], [b["nan_rate"], 1 - b["nan_rate"]]), 4) if rows else None,
            "ref_mean": b.get("mean"), "cur_mean": round(sum(finite) / len(finite), 4) if finite else None,
            "ref_nan": round(b["nan_rate"], 4), "cur_nan": round(nan_rate, 4),
        })
    vals = sorted(x["psi"] for x in out if x["psi"] is not None)
    med = vals[len(vals) // 2] if vals else None
    return {"n": len(rows), "features": out, "median_psi": round(med, 4) if med is not None else None,
            "max_psi": round(vals[-1], 4) if vals else None}


def status_of(res: dict) -> str:
    s = get_settings()
    if res["n"] < s.drift_min_samples or res["median_psi"] is None:
        return "insufficient"
    n_bad = sum(1 for x in res["features"] if (x["psi"] or 0) > s.drift_feature_psi)
    if res["median_psi"] > s.drift_psi_alert or n_bad >= s.drift_alert_features:
        return "drift"
    if res["median_psi"] > s.drift_psi_warn or n_bad >= s.drift_warn_features:
        return "watch"
    return "stable"


def report(db: Session, camera_id: int | None, hours: int) -> dict:
    s = get_settings()
    ref = load_reference(db)
    if ref is None:
        return {"available": False, "reason": "Gói mô hình đang chạy chưa có drift_reference.json"}
    since = utcnow() - timedelta(hours=hours)
    stmt = select(FeatureSample.ts, FeatureSample.values).where(FeatureSample.ts >= since).order_by(FeatureSample.ts)
    if camera_id:
        stmt = stmt.where(FeatureSample.camera_id == camera_id)
    data = db.execute(stmt).all()
    res = compute(ref, [v for _, v in data])
    # chuỗi thời gian: PSI trung vị theo từng khoảng (đủ mẫu mới tính)
    step = max(3600, hours * 3600 // 24)
    buckets: dict[int, list] = {}
    for ts, v in data:
        buckets.setdefault(int(ts.timestamp()) // step * step, []).append(v)
    series = []
    for k in sorted(buckets):
        r = compute(ref, buckets[k])
        if r["n"] >= s.drift_min_samples // 2:
            series.append({"ts": datetime.fromtimestamp(k, timezone.utc), "n": r["n"], "median_psi": r["median_psi"], "max_psi": r["max_psi"]})
    feats = sorted(res["features"], key=lambda x: -(x["psi"] or 0))
    return {
        "available": True, "status": status_of(res), "n": res["n"], "hours": hours, "median_psi": res["median_psi"], "max_psi": res["max_psi"],
        "n_drifted": sum(1 for x in feats if (x["psi"] or 0) > s.drift_feature_psi),
        "thresholds": {"warn": s.drift_psi_warn, "alert": s.drift_psi_alert, "feature": s.drift_feature_psi, "min_samples": s.drift_min_samples,
                       "warn_features": s.drift_warn_features, "alert_features": s.drift_alert_features},
        "reference": {"model": ref.get("model_label"), "experiment": ref.get("model_experiment"), "source": ref.get("source"),
                      "n_frames": ref.get("n_frames"), "created": ref.get("created")},
        "features": feats, "series": series,
    }
