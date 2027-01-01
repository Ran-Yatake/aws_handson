# ============================================================
# まめぞう和菓子店（Kubernetes 版）のコンテナイメージ
# ============================================================

# ① 土台（ベースイメージ）。Docker Hub ではなく、ECR Public にある同じイメージを使う
FROM public.ecr.aws/docker/library/python:3.12-slim

# ② Python の設定（.pyc を作らない・ログをためずにすぐ出す）
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ③ これから先の作業をするフォルダ
WORKDIR /srv

# ④ ライブラリを先に入れる（コードだけ変えたときは、ここまでのレイヤーを使い回せる）
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# ⑤ アプリのコードを入れる
COPY server.py menu.json ./

# ⑥ どの版かを、ビルドのときに決める（docker build --build-arg で渡す）。季節はここでは決めない
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

# ⑦ root ではないユーザーで動かす（番号で書くと、Kubernetes が「root でない」と確かめられる）
RUN useradd --uid 10001 --no-create-home mamezo
USER 10001

# ⑧ 使うポート（メモのようなもの）と、起動するときのコマンド
EXPOSE 8000
CMD ["python", "server.py"]
