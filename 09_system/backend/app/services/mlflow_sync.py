"""Tích hợp MLflow (Tracking + Model Registry) cho FallGuard.

Bật khi đặt FG_MLFLOW_TRACKING_URI (ví dụ http://localhost:5000). Mọi lệnh gọi MLflow chạy trong MỘT luồng nền
(hàng đợi), nên MLflow tắt / chậm không ảnh hưởng API, worker hay cảnh báo.

- Registry: mỗi phiên bản trong bảng `model_versions` ↔ một phiên bản của registered model `fall-detector` trong MLflow.
  Gói mô hình (05_models/...) được log thành mô hình pyfunc (`mlflow_model.py`) vào run huấn luyện của nó nếu đã có
  (run được ghi từ 04_results bởi `mlops/mlflow/backfill.py`, khớp theo tag `fallguard.experiment`), nếu không thì vào
  run mới trong experiment "FallGuard - Model registry".
- Trạng thái: alias `production` / `staging` + tag `stage` trên từng phiên bản. Đồng bộ HAI CHIỀU:
  triển khai / quay lại trên web → đổi alias trong MLflow; đổi alias `production` trong giao diện MLflow → backend
  triển khai phiên bản đó (worker tự nạp), có ghi nhật ký `model.mlflow_sync`.
- Tái huấn luyện: mỗi job Kaggle xong → một run trong experiment "FallGuard - Tái huấn luyện" (tham số, chỉ số cổng
  chất lượng, báo cáo, nhãn phản hồi) + mô hình ứng viên được đăng ký (alias `staging` nếu qua cổng).
"""
import json
import logging
import os
import queue
import tempfile
import threading
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from sqlalchemy import select

from ..core.config import get_settings
from ..core.db import SessionLocal
from ..models import ModelVersion, RetrainJob

log = logging.getLogger("fallguard.mlflow")
MODEL_FILE = Path(__file__).with_name("mlflow_model.py")
EXP_REGISTRY = "FallGuard - Model registry"
EXP_RETRAIN = "FallGuard - Tái huấn luyện"
TAG_EXP = "fallguard.experiment"     # tên thí nghiệm (khớp deploy_config.json "experiment")
TAG_ID = "fallguard.id"              # id phiên bản trong bảng model_versions

state: dict = {"reachable": None, "error": None, "last_sync": None, "versions": {}, "experiments": 0,
               "alias_seen": None, "registered_model": None}
_q: "queue.Queue[tuple[str, tuple]]" = queue.Queue()
_thread: threading.Thread | None = None
_lock = threading.Lock()


def enabled() -> bool:
    return bool(get_settings().mlflow_tracking_uri)


def ui_url() -> str | None:
    s = get_settings()
    return (s.mlflow_ui_url or s.mlflow_tracking_uri or "").rstrip("/") or None


def submit(task: str, *args):
    """Đưa một việc vào hàng đợi MLflow (không chặn). task: sync | push | retrain."""
    global _thread
    if not enabled():
        return
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_run, daemon=True, name="mlflow-sync")
            _thread.start()
    if task == "sync" and any(t == "sync" for t, _ in list(_q.queue)):
        return
    _q.put((task, args))


def _run():
    while True:
        task, args = _q.get()
        try:
            with SessionLocal() as db:
                c = _client()
                if task == "sync":
                    _sync(db, c)
                elif task == "push":
                    _ensure_all(db, c)
                    _push(db, c)
                elif task == "retrain":
                    _log_retrain(db, c, *args)
            if state["reachable"] is False:
                log.info("MLflow kết nối lại được")
            state.update(reachable=True, error=None, last_sync=datetime.now(timezone.utc).isoformat())
        except Exception as e:     # MLflow tắt / lỗi mạng: thử lại ở lần đồng bộ sau
            if state["reachable"] is not False:
                log.warning("MLflow lỗi (%s): %s", task, e)
            state.update(reachable=False, error=str(e)[:300])
            if task in ("push", "retrain"):
                time.sleep(5)
                _requeue(task, args)
        finally:
            _q.task_done()


_retries: dict = {}


def _requeue(task, args):
    key = (task, args)
    _retries[key] = _retries.get(key, 0) + 1
    if _retries[key] <= 20:      # tối đa ~20 lần (đồng bộ định kỳ cũng tự sửa phần registry)
        threading.Timer(30, lambda: _q.put((task, args))).start()


# ------------------------------------------------------------------ tiện ích MLflow
def _client():
    # MLflow tắt thì báo lỗi nhanh (mặc định client thử lại ~2 phút), luồng đồng bộ thử lại ở chu kỳ sau
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "2")
    os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "20")
    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    import mlflow
    from mlflow.tracking import MlflowClient
    uri = get_settings().mlflow_tracking_uri
    mlflow.set_tracking_uri(uri)
    return MlflowClient(tracking_uri=uri)


KIND = {"mlflow.experimentKind": "custom_model_development"}   # giao diện MLflow 3 hiện bảng run huấn luyện (không phải GenAI)


def experiment_id(c, name: str, description: str = "") -> str:
    e = c.get_experiment_by_name(name)
    if e is not None:
        if (e.tags or {}).get("mlflow.experimentKind") != KIND["mlflow.experimentKind"]:
            c.set_experiment_tag(e.experiment_id, "mlflow.experimentKind", KIND["mlflow.experimentKind"])
        return e.experiment_id
    return c.create_experiment(name, tags={**KIND, **({"mlflow.note.content": description} if description else {})})


def _clean_key(k: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in "_-. /") else "_" for ch in str(k))[:250]


def log_run_data(c, run_id: str, params: dict | None = None, metrics: dict | None = None, tags: dict | None = None,
                 ts_ms: int | None = None):
    from mlflow.entities import Metric, Param, RunTag
    ts = ts_ms or int(time.time() * 1000)
    P = [Param(_clean_key(k), str(v)[:6000]) for k, v in (params or {}).items() if v is not None and str(v) != ""]
    M = []
    for k, v in (metrics or {}).items():
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if f == f and abs(f) != float("inf"):
            M.append(Metric(_clean_key(k), f, ts, 0))
    T = [RunTag(k, str(v)[:5000]) for k, v in (tags or {}).items() if v is not None]
    for i in range(0, max(len(P), len(M), len(T), 1), 100):
        c.log_batch(run_id, metrics=M[i:i + 100], params=P[i:i + 100], tags=T[i:i + 100])


def _requirements(package: Path) -> list[str]:
    names = ["numpy", "joblib", "scikit-learn", "xgboost"] if (package / "model.joblib").exists() else ["numpy", "tensorflow"]
    out = []
    for n in names:
        try:
            out.append(f"{n}=={metadata.version(n)}")
        except metadata.PackageNotFoundError:
            out.append(n)
    return out


def _signature(package: Path):
    import numpy as np
    from mlflow.models import ModelSignature
    from mlflow.types.schema import Schema, TensorSpec
    cfg = json.loads((package / "config.json").read_text(encoding="utf-8"))
    W, F = int(cfg["config"]["window_size"]), len(cfg["continuous"]) + len(cfg["binary"])
    return ModelSignature(inputs=Schema([TensorSpec(np.dtype(np.float32), (-1, W, F), "windows")]),
                          outputs=Schema([TensorSpec(np.dtype(np.float32), (-1,), "fall_probability")]))


def log_package_model(c, run_id: str, package: Path, registered: str | None = None, tags: dict | None = None):
    """Log gói mô hình thành pyfunc vào run (giữ nguyên thời gian của run) và (tùy chọn) đăng ký vào registry."""
    import mlflow
    run = c.get_run(run_id)
    end = run.info.end_time
    with tempfile.TemporaryDirectory() as tmp:
        pkg = Path(tmp) / "package"
        pkg.mkdir()
        for f in package.iterdir():          # bỏ các file lớn không cần cho suy luận (bản gốc Kaggle, lưới hậu xử lý)
            if f.is_file() and f.name not in ("model_kaggle_original.joblib",) and f.stat().st_size < 60_000_000:
                (pkg / f.name).write_bytes(f.read_bytes())
        with mlflow.start_run(run_id=run_id):
            info = mlflow.pyfunc.log_model(name="model", python_model=str(MODEL_FILE), artifacts={"package": str(pkg)},
                                           signature=_signature(package), pip_requirements=_requirements(package))
    if end:
        c.set_terminated(run_id, end_time=end)
    if not registered:
        return info, None
    mv = mlflow.register_model(info.model_uri, registered, tags=tags or {})
    return info, mv


def _versions(c, name: str) -> dict[int, object]:
    """id backend → ModelVersion của MLflow."""
    out = {}
    try:
        for v in c.search_model_versions(f"name='{name}'"):
            tid = (v.tags or {}).get(TAG_ID)
            if tid and tid.isdigit():
                out[int(tid)] = v
    except Exception as e:
        if "RESOURCE_DOES_NOT_EXIST" not in str(e):
            raise
    return out


def _training_run(c, experiment: str):
    exps = [e.experiment_id for e in c.search_experiments()]
    if not exps:
        return None
    runs = c.search_runs(exps, filter_string=f"tags.`{TAG_EXP}` = '{experiment}'", order_by=["attributes.start_time ASC"],
                         max_results=5)
    return runs[0] if runs else None


# ------------------------------------------------------------------ registry
def _ensure_version(db, c, mv: ModelVersion, run_id: str | None = None):
    s = get_settings()
    name = s.mlflow_registered_model
    package = Path(mv.package_path)
    if not package.is_absolute():
        package = s.models_dir / package
    if not (package / "deploy_config.json").exists():
        log.warning("MLflow: bỏ qua v%s, không thấy gói %s", mv.version, package)
        return None
    if run_id is None:
        run = _training_run(c, mv.experiment)
        used = {v.run_id for v in _versions(c, name).values()}
        if run is not None and run.info.run_id not in used:     # run huấn luyện (ghi từ 04_results) chưa gắn phiên bản nào
            run_id = run.info.run_id
        else:
            exp = experiment_id(c, EXP_REGISTRY, "Phiên bản mô hình của FallGuard không có run huấn luyện riêng trong MLflow.")
            r = c.create_run(exp, run_name=f"{name} v{mv.version} - {mv.experiment}",
                             tags={TAG_EXP: mv.experiment, "fallguard.source": "registry"})
            run_id = r.info.run_id
            log_run_data(c, run_id, params={"algorithm": mv.algorithm, "threshold": mv.threshold, "package_path": mv.package_path,
                                            **{f"deploy.{k}": json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                                               for k, v in (mv.params or {}).items()}},
                         metrics=mv.metrics or {})
            c.set_terminated(run_id)
    tags = {TAG_ID: str(mv.id), "fallguard.version": str(mv.version), "fallguard.package": mv.package_path,
            "stage": mv.stage, TAG_EXP: mv.experiment}
    _, v = log_package_model(c, run_id, package, registered=name, tags=tags)
    if mv.description:
        c.update_model_version(name, v.version, description=mv.description)
    mv.mlflow_run_id = run_id
    db.commit()
    log.info("MLflow: đăng ký %s v%s ← FallGuard v%s (%s)", name, v.version, mv.version, mv.experiment)
    return v


def _ensure_all(db, c):
    name = get_settings().mlflow_registered_model
    have = _versions(c, name)
    for mv in db.scalars(select(ModelVersion).order_by(ModelVersion.version)):
        if mv.id not in have:
            v = _ensure_version(db, c, mv)
            if v is not None:
                have[mv.id] = v
        elif have[mv.id].run_id and mv.mlflow_run_id != have[mv.id].run_id:   # đã đăng ký từ trước (CSDL khác / bản sao)
            mv.mlflow_run_id = have[mv.id].run_id
            db.commit()
    return have


def _push(db, c):
    """Backend → MLflow: alias production / staging + tag stage."""
    name = get_settings().mlflow_registered_model
    have = _versions(c, name)
    prod, staging = None, None
    for mv in db.scalars(select(ModelVersion).order_by(ModelVersion.version)):
        v = have.get(mv.id)
        if v is None:
            continue
        if (v.tags or {}).get("stage") != mv.stage:
            c.set_model_version_tag(name, v.version, "stage", mv.stage)
        if mv.stage == "production":
            prod = v
        elif mv.stage == "staging":
            staging = v
    for alias, v in (("production", prod), ("staging", staging)):
        if v is not None:
            c.set_registered_model_alias(name, alias, v.version)
        else:
            try:
                c.delete_registered_model_alias(name, alias)
            except Exception:
                pass
    state["alias_seen"] = str(prod.version) if prod is not None else None
    _refresh(db, c)


def _pull(db, c) -> bool:
    """MLflow → backend: alias production đổi trong giao diện MLflow → triển khai phiên bản đó."""
    from . import registry
    name = get_settings().mlflow_registered_model
    try:
        v = c.get_model_version_by_alias(name, "production")
    except Exception:
        return False
    if str(v.version) == state["alias_seen"]:
        return False
    tid = (v.tags or {}).get(TAG_ID)
    mv = db.get(ModelVersion, int(tid)) if tid and tid.isdigit() else None
    state["alias_seen"] = str(v.version)
    if mv is None or mv.stage == "production":
        return False
    log.warning("MLflow: alias production → %s v%s, triển khai FallGuard v%s", name, v.version, mv.version)
    registry.promote(db, mv, None, "mlflow_sync")     # promote() tự đẩy lại trạng thái lên MLflow
    return True


def _sync(db, c):
    _ensure_all(db, c)
    if state["alias_seen"] is None:      # lần đầu sau khi API khởi động: backend là nguồn đúng
        _push(db, c)
    elif not _pull(db, c):
        _refresh(db, c)


def _refresh(db, c):
    name = get_settings().mlflow_registered_model
    out = {}
    try:
        amap = dict(c.get_registered_model(name).aliases or {})     # alias → số phiên bản
    except Exception:
        amap = {}
    for mid, v in _versions(c, name).items():
        exp_id = None
        if v.run_id:
            try:
                exp_id = c.get_run(v.run_id).info.experiment_id
            except Exception:
                pass
        out[mid] = {"version": int(v.version), "run_id": v.run_id, "experiment_id": exp_id,
                    "aliases": sorted(a for a, ver in amap.items() if str(ver) == str(v.version)),
                    "stage": (v.tags or {}).get("stage")}
    state["versions"] = out
    state["registered_model"] = name
    state["experiments"] = len(c.search_experiments())


# ------------------------------------------------------------------ tái huấn luyện
def retrain_run_data(job_report: dict) -> tuple[dict, dict, dict]:
    """(params, metrics, tags) của một job tái huấn luyện, từ job.report (dùng chung cho backend và backfill)."""
    rep = job_report.get("kaggle") or {}
    g = job_report.get("gate") or {}
    exp = job_report.get("export") or {}
    params = {"policy": job_report.get("policy"), "n_clips": exp.get("n"), "clips_fall": exp.get("fall"), "clips_adl": exp.get("adl"),
              "clips_missed": exp.get("missed"), "duplicates_dropped": exp.get("duplicate")}
    metrics = {"val_pr_auc_new": (rep.get("new") or {}).get("val_pr_auc"), "val_pr_auc_old": (rep.get("old") or {}).get("val_pr_auc")}
    h = rep.get("holdout_confirm_1_5") or {}
    for side in ("old", "new"):
        d = h.get(side) or {}
        if d:
            metrics[f"holdout_fall_recall_{side}"] = d["falls_detected"] / max(d["falls_total"], 1)
            metrics[f"holdout_falls_detected_{side}"] = d["falls_detected"]
            metrics[f"holdout_adl_alarms_{side}"] = d["adl_alarms"]
            metrics[f"holdout_adl_alarm_rate_{side}"] = d["adl_alarms"] / max(d["adl_total"], 1)
    metrics["gate_passed"] = 1.0 if g.get("passed") else 0.0
    tags = {"gate": "passed" if g.get("passed") else "rejected", "gate.reasons": "; ".join(g.get("reasons") or []) or "-"}
    return params, metrics, tags


def _log_retrain(db, c, job_id: int):
    job = db.get(RetrainJob, job_id)
    if job is None or (job.report or {}).get("mlflow"):
        return
    s = get_settings()
    exp = experiment_id(c, EXP_RETRAIN, "Mỗi run = một job tái huấn luyện từ phản hồi người dùng (kernel Kaggle kltn-10-retrain).")
    started = int(job.created_at.replace(tzinfo=timezone.utc).timestamp() * 1000) if job.created_at else None
    r = c.create_run(exp, run_name=f"retrain-job-{job.id}", start_time=started,
                     tags={"fallguard.retrain_job": str(job.id), "fallguard.source": "retrain",
                           "kaggle.kernel": job.external_ref or "", TAG_EXP: f"retrain_job{job.id:04d}"})
    params, metrics, tags = retrain_run_data(job.report or {})
    base = db.get(ModelVersion, job.base_version_id) if job.base_version_id else None
    params.update({"base_model": f"v{base.version} {base.experiment}" if base else None, "kaggle_kernel": job.external_ref,
                   "gpu": s.retrain_gpu, "holdout_exclude": s.retrain_holdout_exclude,
                   "fast_mode": (job.report or {}).get("fast"),
                   "gate": "VAL PR-AUC > cũ; phát hiện ngã giữ riêng >= cũ; báo nhầm giữ riêng <= cũ"})
    log_run_data(c, r.info.run_id, params, metrics, tags)
    wd = s.retrain_workdir / f"job_{job.id:04d}"
    for sub, dest in (("output", "kaggle_output"), ("feedback", "feedback")):
        d = wd / sub
        if d.exists():
            for f in d.rglob("*"):
                if f.is_file() and f.suffix in (".json", ".csv", ".log") and "candidate_package" not in f.parts and f.stat().st_size < 20_000_000:
                    c.log_artifact(r.info.run_id, str(f), dest)
    c.log_text(r.info.run_id, job.log or "", "job_log.txt")
    end = int(job.finished_at.replace(tzinfo=timezone.utc).timestamp() * 1000) if job.finished_at else None
    c.set_terminated(r.info.run_id, end_time=end)
    v = None
    mv = db.get(ModelVersion, job.candidate_version_id) if job.candidate_version_id else None
    if mv is not None and mv.id not in _versions(c, s.mlflow_registered_model):
        v = _ensure_version(db, c, mv, run_id=r.info.run_id)
        if v is not None:
            for k, val in tags.items():
                c.set_model_version_tag(s.mlflow_registered_model, v.version, k, val)
    job.report = {**(job.report or {}), "mlflow": {"run_id": r.info.run_id, "experiment_id": exp,
                                                   "model_version": int(v.version) if v is not None else None}}
    db.commit()
    _push(db, c)
    log.info("MLflow: ghi job tái huấn luyện #%s → run %s", job.id, r.info.run_id)


def status() -> dict:
    s = get_settings()
    return {"enabled": enabled(), "tracking_uri": s.mlflow_tracking_uri or None, "ui_url": ui_url(),
            "registered_model": s.mlflow_registered_model, "reachable": state["reachable"], "error": state["error"],
            "last_sync": state["last_sync"], "experiments": state["experiments"],
            "versions": {str(k): v for k, v in state["versions"].items()}}
