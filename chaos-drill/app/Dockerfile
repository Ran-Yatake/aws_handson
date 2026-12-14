# ============================================================
# ほしぞら雑貨店 のコンテナイメージ（3 つのサービスで同じイメージを使う）
#   - どのサービスとして動くかは、環境変数 SERVICE_ROLE（storefront / orders / inventory）で決まる
#   - ベースイメージは Docker Hub ではなく ECR Public から取る（取得回数の制限を避ける）
#   - ビルドは CodeBuild が行う（学生の PC に Docker は要らない）
# ============================================================
FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv
# requirements.txt だけを先にコピーする（コードだけ変えたときは、このレイヤーのキャッシュが効く）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

# どのビルドから作ったイメージかを、/api/info で表示するための値（CodeBuild が渡す）
ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}

# root ではないユーザーで動かす
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000

# ★ opentelemetry-instrument で起動すると、コードを書き換えずに計測（トレース・メトリクス）が始まる
#   uvicorn は 1 プロセスで動かす（--workers を付けると、計測の設定がうまく引き継がれないことがある）
CMD ["opentelemetry-instrument", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
