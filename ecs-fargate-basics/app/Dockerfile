# ============================================================
# まめぞう和菓子店 の Web サイトのコンテナイメージ
# ============================================================

# ① 土台（ベースイメージ）。Docker Hub ではなく、ECR Public にある同じイメージを使う
FROM public.ecr.aws/docker/library/python:3.12-slim

# ② Python の設定（.pyc を作らない・ログをためずにすぐ出す）と、EC2 のメタデータを見に行かない設定
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AWS_EC2_METADATA_DISABLED=true

# ③ これから先の作業をするフォルダ
WORKDIR /srv

# ④ ライブラリを先に入れる（コードだけ変えたときは、ここまでのレイヤーを使い回せる）
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# ⑤ アプリのコードを入れる
COPY server.py menu.json ./

# ⑥ どの版か・どの季節かを、ビルドのときに決める（docker build --build-arg で渡す）
ARG APP_VERSION=dev
ARG SEASON=spring
ENV APP_VERSION=${APP_VERSION} \
    SEASON=${SEASON}

# ⑦ root ではないユーザーで動かす
RUN useradd --uid 10001 --no-create-home mamezo
USER mamezo

# ⑧ 使うポート（メモのようなもの）と、起動するときのコマンド
EXPOSE 8000
CMD ["python", "server.py"]
