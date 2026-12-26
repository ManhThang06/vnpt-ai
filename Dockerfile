FROM python:3.12-slim AS backend
WORKDIR /srv/safepay
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SAFEPAY_DB_PATH=/data/safepay.sqlite
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -c "from rapidocr import RapidOCR; RapidOCR(params={'Global.use_cls': False})"
COPY backend/app app
COPY backend/assets assets
COPY ml/__init__.py ml/__init__.py
COPY ml/gatekeeper/__init__.py ml/gatekeeper/__init__.py
COPY ml/gatekeeper/preprocessing.py ml/gatekeeper/preprocessing.py
COPY ml/gatekeeper/calibrate.py ml/gatekeeper/calibrate.py
COPY ml/gatekeeper/inference.py ml/gatekeeper/inference.py
COPY ml/gatekeeper/feature_schema.json ml/gatekeeper/feature_schema.json
COPY ml/gatekeeper/artifacts/gatekeeper_int8.onnx ml/gatekeeper/artifacts/gatekeeper_int8.onnx
COPY ml/gatekeeper/artifacts/calibration.json ml/gatekeeper/artifacts/calibration.json
COPY ml/gatekeeper/tokenizer/safepay_spm.model ml/gatekeeper/tokenizer/safepay_spm.model
COPY ml/gatekeeper/tokenizer/tokenizer_config.json ml/gatekeeper/tokenizer/tokenizer_config.json
RUN mkdir -p /data /srv/safepay/storage/uploads
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.wallet.api:app --host 0.0.0.0 --port ${PORT:-8000}"]

FROM node:24-bookworm-slim AS frontend-builder
WORKDIR /srv/safepay
ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_API_BASE_URL=
ARG BACKEND_INTERNAL_URL=http://backend:8000
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
ENV BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL}
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend .
RUN npm run build

FROM node:24-bookworm-slim AS frontend
WORKDIR /srv/safepay
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=frontend-builder /srv/safepay/public ./public
COPY --from=frontend-builder /srv/safepay/.next/standalone ./
COPY --from=frontend-builder /srv/safepay/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
