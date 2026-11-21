"""Thống kê cho trang tổng quan và giám sát mô hình (monitoring)."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import VN, get_db, utcnow
from ..models import Alert, AlertStatus, Camera, CameraMetric, Prediction, User
from ..schemas import DailyCount, OverviewStats
from ..services import drift as drift_svc
from ..services import registry
from .deps import get_current_user, require_staff, visible_camera_ids

router = APIRouter(prefix="/api/stats", tags=["stats"])
mon = APIRouter(prefix="/api/monitoring", tags=["monitoring"], dependencies=[Depends(require_staff)])


def _alerts(db: Session, user: User, since: datetime):
    stmt = select(Alert).where(Alert.onset_at >= since)
    ids = visible_camera_ids(db, user)
    if ids is not None:
        stmt = stmt.where(Alert.camera_id.in_(ids))
    return db.scalars(stmt).all()


@router.get("/overview", response_model=OverviewStats)
def overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = visible_camera_ids(db, user)
    cams = db.scalars(select(Camera) if ids is None else select(Camera).where(Camera.id.in_(ids))).all()
    now = utcnow()
    today = now.astimezone(VN).replace(hour=0, minute=0, second=0, microsecond=0)
    week = _alerts(db, user, now - timedelta(days=7))
    real = [a for a in week if a.status != AlertStatus.CANCELLED]
    # bỏ giá trị âm: camera phát lại (replay) chạy nhanh hơn thời gian thật nên mốc xác nhận có thể đi trước lúc người dùng bấm nhận
    acks = [d for d in ((a.acknowledged_at - a.confirmed_at).total_seconds() for a in real if a.acknowledged_at and a.confirmed_at) if d >= 0]
    return OverviewStats(
        cameras_total=len(cams), cameras_online=sum(c.status == "online" for c in cams if c.enabled),
        open_alerts=sum(1 for a in _alerts(db, user, now - timedelta(days=30))
                        if a.status in (AlertStatus.CONFIRMED, AlertStatus.ACKNOWLEDGED)),
        alerts_today=sum(1 for a in real if a.onset_at >= today), alerts_7d=len(real),
        false_alarms_7d=sum(a.verdict == "false_alarm" for a in real), true_falls_7d=sum(a.verdict == "true_fall" for a in real),
        median_ack_seconds_7d=median(acks) if acks else None, model_version=registry.label(registry.production(db)))


@router.get("/daily", response_model=list[DailyCount])
def daily(days: int = Query(14, ge=1, le=180), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    end = utcnow().astimezone(VN).date()
    start = end - timedelta(days=days - 1)
    buckets = {(start + timedelta(days=i)).isoformat(): defaultdict(int) for i in range(days)}
    since = datetime.combine(start, datetime.min.time(), VN)
    for a in _alerts(db, user, since):
        b = buckets.get(a.onset_at.astimezone(VN).date().isoformat())
        if b is None:
            continue
        b["cancelled" if a.status == AlertStatus.CANCELLED else ("confirmed" if a.confirmed_at else "other")] += 1
        if a.verdict:
            b[a.verdict] += 1
    return [DailyCount(day=d, confirmed=b["confirmed"], cancelled=b["cancelled"], false_alarm=b["false_alarm"],
                       true_fall=b["true_fall"]) for d, b in buckets.items()]


@router.get("/by-hour")
def by_hour(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Số cảnh báo đã xác nhận theo giờ trong ngày (giờ Việt Nam)."""
    counts = [0] * 24
    for a in _alerts(db, user, utcnow() - timedelta(days=days)):
        if a.confirmed_at:
            counts[a.onset_at.astimezone(VN).hour] += 1
    return [{"hour": h, "count": c} for h, c in enumerate(counts)]


@router.get("/by-camera")
def by_camera(days: int = Query(7, ge=1, le=365), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    agg = defaultdict(lambda: {"confirmed": 0, "cancelled": 0, "false_alarm": 0, "true_fall": 0})
    for a in _alerts(db, user, utcnow() - timedelta(days=days)):
        r = agg[a.camera_id]
        if a.status == AlertStatus.CANCELLED:
            r["cancelled"] += 1
        elif a.confirmed_at:
            r["confirmed"] += 1
        if a.verdict:
            r[a.verdict] += 1
    names = {c.id: c.name for c in db.scalars(select(Camera))}
    return [{"camera_id": k, "camera": names.get(k, f"#{k}"), **v} for k, v in agg.items()]


# ------------------------------------------------------------------ monitoring
def _bucket(ts: datetime, step: int) -> datetime:
    return datetime.fromtimestamp(int(ts.timestamp()) // step * step, timezone.utc)


@mon.get("/metrics")
def metrics(camera_id: int, minutes: int = Query(60, ge=5, le=60 * 24 * 7), db: Session = Depends(get_db)):
    """Chỉ số vận hành theo thời gian (gộp theo bucket): FPS, thời gian pose / mô hình, số người, độ tin cậy keypoint."""
    since = utcnow() - timedelta(minutes=minutes)
    step = max(10, minutes * 60 // 120)
    rows = db.scalars(select(CameraMetric).where(CameraMetric.camera_id == camera_id, CameraMetric.ts >= since)
                      .order_by(CameraMetric.ts)).all()
    acc = defaultdict(lambda: defaultdict(list))
    for r in rows:
        b = acc[_bucket(r.ts, step)]
        for k in ("fps", "pose_ms", "model_ms", "n_people", "kp_conf"):
            v = getattr(r, k)
            if v is not None:
                b[k].append(v)
    return {"step_seconds": step, "points": [{"ts": t, **{k: round(sum(v) / len(v), 3) for k, v in b.items()}}
                                             for t, b in sorted(acc.items())]}


@mon.get("/predictions")
def prediction_stats(camera_id: int | None = None, hours: int = Query(24, ge=1, le=24 * 30), db: Session = Depends(get_db)):
    """Theo dõi đầu ra mô hình: số dự đoán, tỉ lệ Fall / Not Fall, xác suất trung bình, độ trễ - gộp theo bucket."""
    since = utcnow() - timedelta(hours=hours)
    step = max(60, hours * 3600 // 96)
    stmt = select(Prediction.ts, Prediction.label, Prediction.max_prob, Prediction.latency_ms, Prediction.n_people,
                  Prediction.model_version).where(Prediction.ts >= since)
    if camera_id:
        stmt = stmt.where(Prediction.camera_id == camera_id)
    acc = defaultdict(lambda: {"n": 0, "fall": 0, "prob": [], "lat": [], "people": 0})
    versions = defaultdict(int)
    for ts, label, p, lat, n_people, mv in db.execute(stmt):
        b = acc[_bucket(ts, step)]
        b["n"] += 1
        b["fall"] += label == "fall"
        b["people"] += n_people > 0
        if p is not None:
            b["prob"].append(p)
        if lat is not None:
            b["lat"].append(lat)
        versions[mv or "?"] += 1
    pts = [{"ts": t, "n": b["n"], "fall_ratio": round(b["fall"] / b["n"], 4), "with_people": b["people"],
            "mean_prob": round(sum(b["prob"]) / len(b["prob"]), 4) if b["prob"] else None,
            "p95_latency_ms": round(sorted(b["lat"])[int(0.95 * (len(b["lat"]) - 1))], 1) if b["lat"] else None}
           for t, b in sorted(acc.items())]
    total = sum(b["n"] for b in acc.values())
    fall = sum(b["fall"] for b in acc.values())
    return {"step_seconds": step, "total": total, "fall": fall, "fall_ratio": round(fall / total, 4) if total else None,
            "by_model_version": dict(versions), "points": pts}


@mon.get("/quality")
def quality(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
    """Chất lượng mô hình khi chạy thật, từ phản hồi của người chăm sóc, tách theo phiên bản mô hình."""
    since = utcnow() - timedelta(days=days)
    rows = db.scalars(select(Alert).where(Alert.onset_at >= since)).all()
    out = defaultdict(lambda: {"suspected": 0, "cancelled": 0, "confirmed": 0, "true_fall": 0, "false_alarm": 0,
                               "missed_by_confirm": 0, "unreviewed": 0, "ack_seconds": []})
    for a in rows:
        r = out[a.model_version or "?"]
        r["suspected"] += 1
        if a.status == AlertStatus.CANCELLED:
            r["cancelled"] += 1
            r["missed_by_confirm"] += a.verdict == "true_fall"   # hủy nhầm một cú ngã thật
        if a.confirmed_at:
            r["confirmed"] += 1
            if a.verdict:
                r[a.verdict] += 1
            else:
                r["unreviewed"] += 1
            if a.acknowledged_at and a.acknowledged_at >= a.confirmed_at:   # bỏ giá trị âm của camera phát lại (replay)
                r["ack_seconds"].append((a.acknowledged_at - a.confirmed_at).total_seconds())
    res = []
    for mv, r in out.items():
        reviewed = r["true_fall"] + r["false_alarm"]
        acks = r.pop("ack_seconds")
        res.append({"model_version": mv, **r, "precision": round(r["true_fall"] / reviewed, 4) if reviewed else None,
                    "median_ack_seconds": median(acks) if acks else None})
    hours = {}
    for cam_id, n in db.execute(select(Prediction.camera_id, func.count(Prediction.id)).where(Prediction.ts >= since)
                                .group_by(Prediction.camera_id)):
        hours[cam_id] = round(n / 3600, 2)
    total_h = sum(hours.values())
    fa = sum(r["false_alarm"] for r in res)
    return {"days": days, "by_model_version": res, "monitored_hours": total_h,
            "false_alarms_per_hour": round(fa / total_h, 4) if total_h else None}


@mon.get("/drift")
def drift(camera_id: int | None = None, hours: int = Query(24, ge=1, le=24 * 30), db: Session = Depends(get_db)):
    """Drift dữ liệu đầu vào: PSI từng đặc trưng so với phân bố huấn luyện (drift_reference.json của mô hình đang chạy)."""
    return drift_svc.report(db, camera_id, hours)
