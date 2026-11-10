"""Endpoint /metrics cho Prometheus (Grafana vẽ dashboard vận hành + MLOps)."""
import time
from datetime import timedelta

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import case, func, select

from ..core.db import SessionLocal, utcnow
from ..models import Alert, Camera, CameraMetric, FeatureSample, Prediction, RetrainJob

_drift_cache: dict = {"t": 0.0, "v": None}
DRIFT_CODE = {"insufficient": -1, "stable": 0, "watch": 1, "drift": 2}


def _drift(db):
    """PSI trên 600 mẫu đặc trưng gần nhất (~10 phút có người), lưu đệm 60 s."""
    from . import drift
    if time.time() - _drift_cache["t"] < 60:
        return _drift_cache["v"]
    ref = drift.load_reference(db)
    v = None
    if ref is not None:
        rows = db.scalars(select(FeatureSample.values).order_by(FeatureSample.ts.desc()).limit(600)).all()
        res = drift.compute(ref, list(rows))
        v = (res["median_psi"], DRIFT_CODE[drift.status_of(res)], res["n"])
    _drift_cache.update(t=time.time(), v=v)
    return v


class DbCollector:
    def collect(self):
        now = utcnow()
        with SessionLocal() as db:
            up = GaugeMetricFamily("fallguard_camera_up", "1 nếu camera đang gửi heartbeat", labels=["camera"])
            fps = GaugeMetricFamily("fallguard_camera_fps", "FPS xử lý của camera", labels=["camera"])
            for c in db.scalars(select(Camera)):
                up.add_metric([c.name], 1.0 if c.status == "online" else 0.0)
                fps.add_metric([c.name], c.fps or 0.0)
            yield up
            yield fps

            alerts = GaugeMetricFamily("fallguard_alerts", "Số cảnh báo theo trạng thái (30 ngày)", labels=["status"])
            for st, n in db.execute(select(Alert.status, func.count(Alert.id))
                                    .where(Alert.onset_at >= now - timedelta(days=30)).group_by(Alert.status)):
                alerts.add_metric([st], n)
            yield alerts

            since = now - timedelta(minutes=5)
            n, fall = db.execute(select(func.count(Prediction.id), func.sum(case((Prediction.label == "fall", 1), else_=0)))
                                 .where(Prediction.ts >= since)).one()
            ratio = GaugeMetricFamily("fallguard_fall_ratio_5m", "Tỉ lệ giây dự đoán Fall trong 5 phút")
            ratio.add_metric([], (fall or 0) / n if n else 0.0)
            yield ratio
            prob = GaugeMetricFamily("fallguard_mean_prob_5m", "Xác suất té ngã trung bình (5 phút, giây có người)")
            prob.add_metric([], db.scalar(select(func.avg(Prediction.max_prob)).where(Prediction.ts >= since)) or 0.0)
            yield prob
            lat = GaugeMetricFamily("fallguard_pose_ms_5m", "Thời gian pose trung bình (ms, 5 phút)")
            lat.add_metric([], db.scalar(select(func.avg(CameraMetric.pose_ms)).where(CameraMetric.ts >= since)) or 0.0)
            yield lat

            # ---------------- MLOps
            from . import mlflow_sync, registry
            mv = registry.production(db)
            info = GaugeMetricFamily("fallguard_model_info", "Phiên bản mô hình đang chạy (production)", labels=["version", "experiment", "algorithm"])
            if mv is not None:
                info.add_metric([str(mv.version), mv.experiment, mv.algorithm], 1.0)
            yield info
            thr = GaugeMetricFamily("fallguard_model_threshold", "Ngưỡng cảnh báo của mô hình đang chạy")
            thr.add_metric([], float(mv.threshold or 0) if mv else 0.0)
            yield thr
            d = _drift(db)
            psi = GaugeMetricFamily("fallguard_drift_median_psi", "PSI trung vị 43 đặc trưng so với dữ liệu huấn luyện (600 mẫu gần nhất)")
            dst = GaugeMetricFamily("fallguard_drift_status", "-1 chưa đủ mẫu, 0 ổn định, 1 cần theo dõi, 2 drift")
            psi.add_metric([], float(d[0]) if d and d[0] is not None else 0.0)
            dst.add_metric([], float(d[1]) if d else -1.0)
            yield psi
            yield dst
            jobs = GaugeMetricFamily("fallguard_retrain_jobs", "Số job tái huấn luyện theo trạng thái", labels=["status"])
            for st, k in db.execute(select(RetrainJob.status, func.count(RetrainJob.id)).group_by(RetrainJob.status)):
                jobs.add_metric([st], k)
            yield jobs
            fb = GaugeMetricFamily("fallguard_feedback", "Phản hồi của người dùng trên cảnh báo (30 ngày)", labels=["verdict"])
            for v, k in db.execute(select(Alert.verdict, func.count(Alert.id)).where(Alert.verdict.is_not(None), Alert.onset_at >= now - timedelta(days=30))
                                   .group_by(Alert.verdict)):
                fb.add_metric([v], k)
            yield fb
            from ..models import OpsEvent
            ops_open = GaugeMetricFamily("fallguard_ops_open", "Sự cố vận hành đang mở", labels=["kind", "severity"])
            for kind, sev, k in db.execute(select(OpsEvent.kind, OpsEvent.severity, func.count(OpsEvent.id))
                                           .where(OpsEvent.resolved_at.is_(None)).group_by(OpsEvent.kind, OpsEvent.severity)):
                ops_open.add_metric([kind, sev], k)
            yield ops_open
            up = GaugeMetricFamily("fallguard_mlflow_up", "1 kết nối MLflow được, 0 mất kết nối, -1 chưa cấu hình")
            st = mlflow_sync.status()
            up.add_metric([], -1.0 if not st["enabled"] else (1.0 if st["reachable"] else 0.0))
            yield up


registry = CollectorRegistry()
registry.register(DbCollector())


def render() -> bytes:
    return generate_latest(registry)
