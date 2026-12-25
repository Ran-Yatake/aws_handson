# 03 イメージを作って ECR に置こう

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 タスクを動かす →](04-task.md)

## この章のゴール

- **Dockerfile** を読んで、何をしているか説明できる
- CloudShell で **`docker build`** し、できたイメージを **`docker run`** で試した
- **Amazon ECR** のリポジトリ `mamezo-web` を作り、イメージ `v1` を **push** した
- イメージの **タグ** と **ダイジェスト**、**タグの上書き禁止** の意味がわかる

---

## 1. Dockerfile を読む

![Dockerfile から ECR まで](../images/image-flow.svg)

`app/` フォルダには、4 つのファイルがあります。

| ファイル | 中身 |
|---|---|
| `server.py` | お店のサイト（Python の標準ライブラリの Web サーバー） |
| `menu.json` | 春と夏のお品書き |
| `requirements.txt` | 使うライブラリ（`boto3`：Python から AWS を使う道具） |
| `Dockerfile` | イメージの作り方 |

[`app/Dockerfile`](../app/Dockerfile) を開いてみましょう。コメントを除くと、次のようになっています。

```dockerfile
FROM public.ecr.aws/docker/library/python:3.12-slim   # ① 土台
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ...   # ② 環境変数
WORKDIR /srv                                           # ③ 作業フォルダ
COPY requirements.txt .                                # ④ ライブラリを先に
RUN pip install --no-cache-dir ... -r requirements.txt
COPY server.py menu.json ./                            # ⑤ アプリのコード
ARG APP_VERSION=dev                                    # ⑥ ビルドのときに渡す値
ARG SEASON=spring
ENV APP_VERSION=${APP_VERSION} SEASON=${SEASON}
RUN useradd --uid 10001 --no-create-home mamezo        # ⑦ root で動かさない
USER mamezo
EXPOSE 8000                                            # ⑧ ポートと起動コマンド
CMD ["python", "server.py"]
```

| 命令 | 意味 |
|---|---|
| `FROM` | 土台にするイメージ（**ベースイメージ**）。Python 入りの小さな Linux |
| `COPY` | ファイルをイメージの中に入れる |
| `RUN` | **ビルドのとき** に実行するコマンド（結果がイメージに残る） |
| `ARG`／`ENV` | ビルドのときだけの値／コンテナの中で使える環境変数 |
| `USER` | どのユーザーで動かすか |
| `CMD` | **コンテナが起動したとき** に実行するコマンド |

ポイントは 3 つです。

- **レイヤーとキャッシュ**：イメージは、命令ごとの **レイヤー**（層）の重なりでできています。変わっていない層は使い回されるので、**あまり変わらないもの（ライブラリ）を先に**、よく変わるもの（コード）を後に書くと、2 回目からのビルドが速くなります。
- **root で動かさない**：万一アプリが乗っ取られても、できることを減らせます。
- **パスワードやアクセスキーを入れない**：イメージを取得できる人は、**中身を全部見られます**。秘密の値は、起動するときに外から渡します（09 章）。

> [!NOTE]
> 土台のイメージは、Docker Hub と同じものが置いてある **Amazon ECR Public**（`public.ecr.aws/docker/library/...`）から取っています。Docker Hub から直接取ると、**取得の回数の制限** にかかることがあるためです。

## 2. ビルドして、CloudShell の中で試す

CloudShell で実行します。

```bash
cd ~/mamezo/app
docker build --build-arg APP_VERSION=v1 --build-arg SEASON=spring -t mamezo-web:v1 .
```

- `-t mamezo-web:v1`：イメージの名前と **タグ**（版の名札）
- 最後の `.`：材料のあるフォルダ（いまのフォルダ）

1〜2 分で終わります。できたイメージを確かめ、コンテナとして動かします。

```bash
docker images mamezo-web
docker run -d --name test -p 8000:8000 mamezo-web:v1
curl http://localhost:8000/health
curl http://localhost:8000/whoami
docker logs test
```

```text
ok
{"version": "v1", "task": "local", "az": "-"}
{"event": "started", "version": "v1", "season": "spring", "port": 8000, "task": "local", "az": "-"}
...
```

`task` が `local` なのは、まだ ECS の上ではないからです。確かめたら、止めて消します。

```bash
docker stop test && docker rm test
```

> [!NOTE]
> CloudShell には外から入れないので、ブラウザでこのコンテナを開くことはできません。ページを見るのは 04 章のお楽しみです。

## 3. ECR にリポジトリを作る

**Amazon ECR**（Elastic Container Registry）は、イメージの置き場です。ECS は、ここからイメージを取ってきて動かします。

1. コンソールの検索欄で `ECR` と入力し、**Elastic Container Registry** を開きます。
2. 左のメニューの **プライベートレジストリ**（Private registry）→ **リポジトリ**（Repositories）→ **リポジトリの作成**（Create repository）を押します。
3. 次のように入力して、**作成** を押します。

| 項目 | 値 |
|---|---|
| リポジトリ名 | **`mamezo-web`** |
| イメージタグのイミュータビリティ（Image tag immutability） | **イミュータブル**（Immutable） |
| 暗号化設定 | **AES-256**（そのまま） |

**イミュータブル** にすると、**同じタグで上書きできなくなります**。「`v1` の中身が、いつの間にか変わっていた」という事故を防げます。

## 4. イメージを push する

CloudShell で実行します。アカウント ID は、コマンドで調べて変数に入れます。

```bash
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REPO=$ACCOUNT.dkr.ecr.ap-northeast-1.amazonaws.com/mamezo-web
aws ecr get-login-password | docker login --username AWS --password-stdin ${REPO%/*}
docker tag mamezo-web:v1 $REPO:v1
docker push $REPO:v1
```

| コマンド | すること |
|---|---|
| `aws ecr get-login-password` | ECR に入るための、**12 時間だけ使える** パスワードをもらう |
| `docker login` | そのパスワードで ECR にログインする（`Login Succeeded` と出れば OK） |
| `docker tag` | 「どこに送るか」がわかる名前を付ける |
| `docker push` | 送る。レイヤーごとに `Pushed` と表示される |

> [!TIP]
> `denied` や `no basic auth credentials` と出たら、`docker login` の行からやり直します。CloudShell の接続が切れると、変数（`ACCOUNT`・`REPO`）も消えるので、最初の 2 行からもう一度実行してください。

### コンソールで確かめる

ECR の `mamezo-web` を開くと、**イメージタグ** `v1` の行があります。

- **イメージの URI**：`123456789012.dkr.ecr.ap-northeast-1.amazonaws.com/mamezo-web:v1`。**04 章で使うので、コピーしておきます**。
- **ダイジェスト**（`sha256:...`）：イメージの中身から計算した **指紋**。中身が 1 文字でも違うと変わります。
- **サイズ**：圧縮された大きさ。レイヤーが少ないほど、取得も起動も速くなります。

CLI でも確かめられます（確認用。CloudShell・PowerShell・bash 共通）。

```bash
aws ecr describe-images --repository-name mamezo-web --region ap-northeast-1 --query "imageDetails[].[imageTags[0],imageSizeInBytes]" --output table
```

> [!NOTE]
> **上書き禁止を試してみよう（任意）**：もう一度 `docker push $REPO:v1` をしても、中身が同じなら何も起きません。違う中身を `v1` として push すると、`tag invalid: The image tag 'v1' already exists ...` のようなエラーになります。中身を変えたら、**新しいタグ** を付けます。

---

## ✅ チェックリスト

- [ ] `RUN` と `CMD` の違い（いつ実行されるか）を言える
- [ ] CloudShell でイメージをビルドし、`curl` で `ok` が返った
- [ ] ECR のリポジトリ `mamezo-web` を、タグ **イミュータブル** で作った
- [ ] `v1` を push し、イメージの URI をコピーした

## 💡 考えてみよう

- `COPY server.py menu.json ./` を、`RUN pip install` より **前** に書いたら、何が困るでしょうか。
- 本番のタスク定義で、タグに `latest` を使うのは、なぜすすめられないのでしょうか。

<details>
<summary>解答例</summary>

- コードを 1 文字変えただけで、その後ろのレイヤーが全部作り直しになり、**毎回ライブラリを入れ直す** ことになります。ビルドが遅くなり、push する量も増えます。
- `latest` は「最新」という意味の特別な機能ではなく、**ただのタグ名** です。中身が入れ替わるので、「いま動いているのは、どの版か」「1 つ前に戻すには、どれを指定するか」がわからなくなります。版ごとに違うタグ（`v1`・コミットの番号など）を付け、**イミュータブル** にするのが安全です。

</details>

## 📝 SAA 試験のポイント

- **Amazon ECR** はマネージドなコンテナレジストリ。アクセスは **IAM** で制御する。
- **イメージスキャン** で脆弱性を見つけられる（**ベーシックスキャン** と、Amazon Inspector を使う **拡張スキャン**）。
- **ライフサイクルポリシー** で、古いイメージを自動で消して、保存の費用を減らせる。
- **タグのイミュータビリティ** で、同じタグの上書きを防げる。
- ECR は **クロスリージョン・クロスアカウントのレプリケーション** ができる（DR や、マルチリージョンの構成）。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 タスクを動かす →](04-task.md)
