@echo off
REM MLflow Tracking + Model Registry cho FallGuard khi phat trien tren Windows (khong can Docker).
REM Giao dien: http://localhost:5000 - backend dat FG_MLFLOW_TRACKING_URI=http://localhost:5000
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Tao moi truong ao rieng cho MLflow server...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements-server.txt
)
if not exist "data" mkdir data
set MLFLOW_DISABLE_AGENT_HINT=1
REM tat cac tien trinh job GenAI cua MLflow 3 (khong dung, ton ~1 GB RAM)
set MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false
".venv\Scripts\python.exe" -m mlflow server --backend-store-uri sqlite:///data/mlflow.db --artifacts-destination ./data/artifacts --host 127.0.0.1 --port 5000 --workers 1
