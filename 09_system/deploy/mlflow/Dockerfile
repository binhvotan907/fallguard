# MLflow Tracking + Model Registry cho FallGuard, lưu metadata trên PostgreSQL (driver psycopg2),
# xuất số liệu cho Prometheus (--expose-prometheus cần prometheus-flask-exporter)
FROM ghcr.io/mlflow/mlflow:v3.17.2
RUN pip install --no-cache-dir psycopg2-binary==2.9.10 prometheus-flask-exporter==0.23.2
