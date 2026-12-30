FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /srv/civictrace
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1
COPY backend/requirements-runtime.txt ./backend/requirements-runtime.txt
RUN pip install --no-cache-dir -r backend/requirements-runtime.txt
COPY backend/ ./backend/
RUN PYTHONPATH=backend python -c "from app.vision import encoder; encoder()"
RUN PYTHONPATH=backend python -c "from app.reports import document; pdf=document('font-check'); pdf.field('Sample', 'Test'); pdf.output()"
COPY datasets/routing.csv ./datasets/routing.csv
COPY scripts/start.sh ./scripts/start.sh
COPY --from=frontend /build/dist ./frontend/dist
RUN useradd --create-home --uid 10001 civictrace
USER civictrace
EXPOSE 10000
CMD ["sh", "./scripts/start.sh"]
