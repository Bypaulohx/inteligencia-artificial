# ---- Stage 1: compila o frontend Vue 3 (Vite) ----
FROM node:22-bookworm-slim AS frontend
WORKDIR /frontend
COPY app/web/frontend/package.json app/web/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app/web/frontend/ ./
RUN npm run build

# ---- Stage 2: backend FastAPI + modelos de IA ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    TZ=America/Sao_Paulo
WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY app/requirements.txt app/requirements-web.txt ./
# torch CPU explicito (evita wheels CUDA); fallback para PyPI se o indice CPU nao tiver a versao
RUN grep -v '^torch==' requirements.txt > /tmp/req-vps.txt \
 && ( pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
      || pip install --no-cache-dir torch==2.15.0 ) \
 && pip install --no-cache-dir -r /tmp/req-vps.txt -r requirements-web.txt

# Repositorio completo (src/, dados INMET, backend, artefatos de IA ja treinados)
COPY app/ /app/
# Frontend compilado servido pelo proprio FastAPI (StaticFiles em app.py)
COPY --from=frontend /frontend/dist /app/web/frontend/dist

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "web.backend.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
