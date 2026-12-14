# ============================================================
# ひだまり祭 模擬店オーダー のコンテナイメージ
#   - ベースイメージは Docker Hub ではなく ECR Public から取る（取得回数の制限を避ける）
#   - マルチステージビルド: test ステージでテストし、runtime ステージを本番に使う
# ============================================================

# ---------- base: 本番でも使うライブラリを入れる ----------
FROM public.ecr.aws/docker/library/python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /srv
# requirements.txt だけを先にコピーする（コードだけ変えたときは、このレイヤーのキャッシュが効く）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

# ---------- test: テストを動かす（失敗するとビルドが止まる） ----------
FROM base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests ./tests
RUN python -m pytest -q

# ---------- runtime: 本番用（テストのライブラリは入れない） ----------
FROM base AS runtime
# どのビルドから作ったイメージかを、画面に表示するための値（CodeBuild が渡す）
ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}
# root ではないユーザーで動かす
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
