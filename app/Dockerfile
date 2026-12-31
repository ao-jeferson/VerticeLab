# Contexto de build: raiz do repositório (ver infra/docker-compose.yml),
# para o estágio do front enxergar frontend/ e o final enxergar app/.

# ---- estágio 1: compila o front novo (Svelte/Vite) ----
FROM node:20-alpine AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- estágio 2: backend FastAPI + front compilado + legado ----
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends git smartmontools openssh-client samba && rm -rf /var/lib/apt/lists/*

# Cliente Docker e plugin compose, para o assistente subir as dependências
# (usa o socket montado em verticelab-ui). Binários das imagens oficiais.
COPY --from=docker:27-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker/compose-bin:v2.29.7 /docker-compose /usr/libexec/docker/cli-plugins/docker-compose

WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./
COPY --from=frontend-build /build/dist ./frontend-dist

# Commit mostrado no login e no assistente. Fica no fim para não invalidar o cache do build.
ARG VERTICELAB_COMMIT=""
ENV VERTICELAB_COMMIT=$VERTICELAB_COMMIT

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
