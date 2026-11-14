"""Model registry: danh sách phiên bản mô hình và phiên bản đang chạy (stage = production).

Lần chạy đầu, khai báo sẵn lịch sử mô hình của đề tài từ thư mục 05_models (theo thứ tự thời gian), để registry phản ánh
đúng quá trình phát triển: GRU S2 → GRU T3 → XGB 37 → XGB 43 → XGB 43 vận tốc 3 tick (production).
"""
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import utcnow
from ..models import AuditLog, ModelVersion, User
from .realtime import commands

# (thư mục gói trong 05_models, mô tả, chỉ số đã công bố trong 04_results)
HISTORY = [
    ("archive/S2_gru_mcfd", "GRU, chỉ huấn luyện trên MCFD (vòng tối ưu 3)", {}),
    ("candidates/T3_gru", "GRU, MCFD + Le2i + augmentation FPS thấp / hình học (T3)", {"val_pr_auc": 0.665}),
    ("archive/XGB_37feat", "XGBoost 37 đặc trưng trên dữ liệu T3 (NB22)", {"val_pr_auc": 0.698}),
    ("archive/XGB_43feat_k1", "XGBoost 43 đặc trưng (gia tốc hông, đầu, góc khớp - NB26)",
     {"val_pr_auc": 0.716, "ext_fall_recall": 338 / 357, "ext_adl_alarm_rate": 66 / 424}),
    ("deployed/XGB", "XGBoost 43 đặc trưng, vận tốc qua 3 tick (NB37) - mô hình triển khai",
     {"val_pr_auc": 0.720, "ext_fall_recall": 339 / 357, "ext_adl_alarm_rate": 52 / 424,
      "ext_fall_recall_confirm_k": 338 / 357, "ext_adl_alarm_rate_confirm_k": 27 / 424}),
]


def read_package(path: Path) -> dict:
    dep = json.loads((path / "deploy_config.json").read_text(encoding="utf-8"))
    algo = "xgboost" if (path / "model.joblib").exists() else "gru/lstm"
    exp = dep.get("experiment") or path.name
    if "LSTM" in exp:
        algo = "lstm" if algo != "xgboost" else algo
    elif "RF" in exp and algo == "xgboost":
        algo = "random_forest"
    elif algo == "gru/lstm":
        algo = "gru"
    params = {k: dep[k] for k in ("window_size", "fps", "postprocess", "edge_gate", "inactive_thr") if k in dep}
    return {"experiment": exp, "algorithm": algo, "threshold": dep.get("threshold"), "params": params}


def seed_history(db: Session) -> int:
    if db.scalar(select(func.count(ModelVersion.id))):
        return 0
    root = get_settings().models_dir
    n = 0
    for rel, desc, metrics in HISTORY:
        p = root / rel
        if not (p / "deploy_config.json").exists():
            continue
        info = read_package(p)
        n += 1
        # đường dẫn tương đối với thư mục mô hình → API (Docker) và worker (máy có camera) tự ghép với thư mục của mình
        db.add(ModelVersion(version=n, package_path=rel, description=desc, metrics=metrics,
                            stage="archived", **info))
    db.flush()
    last = db.scalars(select(ModelVersion).order_by(ModelVersion.version.desc())).first()
    if last is not None:
        last.stage, last.promoted_at = "production", utcnow()
    db.commit()
    return n


def production(db: Session) -> ModelVersion | None:
    return db.scalars(select(ModelVersion).where(ModelVersion.stage == "production")
                      .order_by(ModelVersion.promoted_at.desc())).first()


def label(mv: ModelVersion | None) -> str | None:
    return f"{mv.name} v{mv.version} ({mv.experiment})" if mv else None


def promote(db: Session, mv: ModelVersion, user: User | None, reason: str = "promote"):
    prev = production(db)
    for other in db.scalars(select(ModelVersion).where(ModelVersion.stage == "production")):
        other.stage = "archived"
    mv.stage, mv.promoted_at = "production", utcnow()
    db.add(AuditLog(user_id=user.id if user else None, action=f"model.{reason}", target=f"model:{mv.id}",
                    detail={"from": label(prev), "to": label(mv)}))
    db.commit()
    from . import ops
    for e in db.scalars(select(ops.OpsEvent).where(ops.OpsEvent.kind == "model_degraded", ops.OpsEvent.resolved_at.is_(None))).all():
        if e.key != f"model_quality:{mv.id}":   # đã đổi sang phiên bản khác → sự cố của phiên bản cũ không còn hiệu lực
            ops.resolve(db, e.key, f"Đã chuyển mô hình production sang {label(mv)}")
    commands.bump_config()   # worker thấy config_version đổi → nạp mô hình mới
    from . import mlflow_sync
    mlflow_sync.submit("push")   # alias production / staging trong MLflow Model Registry
