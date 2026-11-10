"""Kiểm định gói mô hình trước khi đưa vào registry (dùng trong CI và khi phát triển).

Log gói (mặc định 05_models/deployed/XGB) thành mô hình MLflow pyfunc vào một tracking store tạm, nạp lại bằng
`mlflow.pyfunc.load_model` rồi so xác suất với lõi suy luận của demo / worker (`06_demo/fallcore.py`) trên các cửa sổ
ngẫu nhiên (có NaN). Sai khác phải bằng 0 (cùng phép tính), và gói phải đủ file mà worker cần.

    python 09_system/mlops/mlflow/check_pyfunc.py [--package 05_models/deployed/XGB]
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
SYSTEM = Path(__file__).resolve().parents[2]
KLTN = SYSTEM.parent
sys.path.insert(0, str(SYSTEM / "backend"))
sys.path.insert(0, str(KLTN / "06_demo"))

REQUIRED = ("config.json", "scaler.json", "deploy_config.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", default=str(KLTN / "05_models" / "deployed" / "XGB"))
    ap.add_argument("--n", type=int, default=256)
    a = ap.parse_args()
    pkg = Path(a.package)
    missing = [f for f in REQUIRED if not (pkg / f).exists()]
    if missing or not ((pkg / "model.joblib").exists() or (pkg / "model.keras").exists()):
        sys.exit(f"Gói {pkg} thiếu file: {missing or ['model.joblib / model.keras']}")
    dep = json.loads((pkg / "deploy_config.json").read_text(encoding="utf-8"))
    assert 0 < float(dep["threshold"]) < 1, "ngưỡng phải trong (0, 1)"

    import numpy as np
    import mlflow
    import fallcore
    from app.services import mlflow_sync as ms

    cfg = json.loads((pkg / "config.json").read_text(encoding="utf-8"))
    sc = json.loads((pkg / "scaler.json").read_text(encoding="utf-8"))
    cont, F, W = cfg["continuous"], len(cfg["continuous"]) + len(cfg["binary"]), int(cfg["config"]["window_size"])
    rng = np.random.default_rng(0)
    X = rng.normal(size=(a.n, W, F)).astype(np.float32)
    X[rng.random(X.shape) < 0.02] = np.nan

    # tham chiếu: đúng các bước của fallcore.FallDetector (chuẩn hóa từng tick + thống kê cửa sổ + predict_proba)
    mu = np.array([sc[c]["mean"] for c in cont], np.float32)
    sd = np.array([sc[c]["std"] for c in cont], np.float32)
    Xs = X.copy()
    Xs[..., :len(cont)] = (Xs[..., :len(cont)] - mu) / sd
    Xs = np.nan_to_num(Xs, nan=0.0, posinf=0.0, neginf=0.0)
    if (pkg / "model.joblib").exists():
        import joblib
        m = joblib.load(pkg / "model.joblib")
        for k, v in (("device", "cpu"), ("n_jobs", 1)):
            try:
                m.set_params(**{k: v})
            except Exception:
                pass
        ref = m.predict_proba(fallcore.window_stats(Xs))[:, 1]
    else:
        m = fallcore.load_keras_model(pkg / "model.keras", cfg["config"], (W, F))
        ref = np.asarray(m(Xs, training=False)).reshape(-1)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:   # Windows: SQLite còn mở file
        mlflow.set_tracking_uri("sqlite:///" + (Path(tmp) / "mlflow.db").as_posix())
        exp = mlflow.create_experiment("check", artifact_location=(Path(tmp) / "artifacts").as_uri())   # không ghi ra ./mlruns
        with mlflow.start_run(experiment_id=exp):
            info = mlflow.pyfunc.log_model(name="model", python_model=str(ms.MODEL_FILE), artifacts={"package": str(pkg)},
                                           signature=ms._signature(pkg), pip_requirements=ms._requirements(pkg))
        got = mlflow.pyfunc.load_model(info.model_uri).predict(X)
    diff = float(np.abs(np.asarray(got) - ref).max())
    print(f"{dep.get('experiment')}: {a.n} cửa sổ {W}x{F}, ngưỡng {dep['threshold']}, sai khác lớn nhất pyfunc - fallcore = {diff:.2e}")
    if diff > 1e-6:
        sys.exit("KHÔNG ĐẠT: mô hình MLflow cho kết quả khác lõi suy luận")
    print("ĐẠT")


if __name__ == "__main__":
    main()
