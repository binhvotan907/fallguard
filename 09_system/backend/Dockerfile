# Bước 1: build giao diện web
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# Bước 2: API FastAPI phục vụ cả web
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# tái huấn luyện trên Kaggle: kaggle CLI (lớp riêng để giữ cache thư viện chính) + mã dựng kernel
RUN pip install --no-cache-dir kaggle==2.2.4 six
COPY mlops/retrain/build_kernel.py mlops/retrain/kltn04_src.py mlops/retrain/kltn04_kernel-metadata.json mlops/retrain/holdout_half.json /app/mlops/retrain/
COPY backend/app ./app
COPY --from=web /web/dist /app/web/dist
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
