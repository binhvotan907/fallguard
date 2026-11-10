"""Mô hình MLflow (pyfunc, "models from code") bọc một gói mô hình FallGuard trong 05_models.

File này được log nguyên văn vào MLflow (không pickle), nên chỉ phụ thuộc numpy / joblib / xgboost (hoặc tensorflow với
gói GRU / LSTM), không import gì từ backend. Nạp lại ở bất kỳ máy nào:

    m = mlflow.pyfunc.load_model("models:/fall-detector@production")
    p = m.predict(X)     # X: (n, W, F) đặc trưng thô từng tick (CausalFeatureStream), W = 30, F = số đặc trưng

Kết quả: xác suất ngã (n,) cho mỗi cửa sổ, giống hệt `fallcore.FallDetector._infer` (chuẩn hóa theo scaler.json, mô hình
cây chạy trên 6 thống kê của cửa sổ). Ngưỡng cảnh báo và hậu xử lý nằm trong `deploy_config.json` của gói (artifact
"package").
"""
import json
from pathlib import Path

import numpy as np
import mlflow
from mlflow.pyfunc import PythonModel


def window_stats(X):
    """(n, W, F) → (n, 6F): trung bình, độ lệch chuẩn, min, max, giá trị cuối, cuối − đầu (giống fallcore.window_stats)."""
    return np.concatenate([X.mean(1), X.std(1), X.min(1), X.max(1), X[:, -1], X[:, -1] - X[:, 0]], axis=1).astype(np.float32)


class FallGuardPackage(PythonModel):
    def load_context(self, context):
        d = Path(context.artifacts["package"])
        exp = json.loads((d / "config.json").read_text(encoding="utf-8"))
        scaler = json.loads((d / "scaler.json").read_text(encoding="utf-8"))
        self.deploy = json.loads((d / "deploy_config.json").read_text(encoding="utf-8"))
        self.continuous, self.binary = exp["continuous"], exp["binary"]
        self.W = int(exp["config"]["window_size"])
        self.F = len(self.continuous) + len(self.binary)
        self.mu = np.array([scaler[c]["mean"] for c in self.continuous], dtype=np.float32)
        self.sd = np.array([scaler[c]["std"] for c in self.continuous], dtype=np.float32)
        if (d / "model.joblib").exists():
            import joblib
            self.model = joblib.load(d / "model.joblib")
            for k, v in (("device", "cpu"), ("n_jobs", 1)):
                try:
                    self.model.set_params(**{k: v})
                except Exception:
                    pass
            self.kind = "tree"
        else:
            from tensorflow import keras
            self.model = keras.models.load_model(d / "model.keras", compile=False)
            self.kind = "keras"

    def _scale(self, X):
        X = X.astype(np.float32).copy()
        n = len(self.continuous)
        X[..., :n] = (X[..., :n] - self.mu) / self.sd
        return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)

    def predict(self, context, model_input, params=None):
        if isinstance(model_input, dict):          # tensor có tên trong signature → {"windows": array}
            model_input = next(iter(model_input.values()))
        elif hasattr(model_input, "to_numpy"):     # pandas DataFrame
            model_input = model_input.to_numpy()
        X = np.asarray(model_input, dtype=np.float32)
        if X.ndim == 2:                       # mỗi dòng = một cửa sổ đã làm phẳng (W*F)
            X = X.reshape(len(X), self.W, self.F)
        X = self._scale(X)
        if self.kind == "tree":
            return self.model.predict_proba(window_stats(X))[:, 1]
        return np.asarray(self.model(X, training=False)).reshape(-1)


mlflow.models.set_model(FallGuardPackage())
