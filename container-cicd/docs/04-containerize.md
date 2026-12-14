# 04 アプリをコンテナにする

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 CI/CD パイプライン →](05-cicd-pipeline.md)

## この章のゴール

- `app/Dockerfile` を読んで、**マルチステージビルド** と **レイヤーのキャッシュ** を説明できる
- 設定を **環境変数** で渡し、パスワードを **Secrets Manager から注入** するしくみを説明できる
- コンテナを **ステートレス** に保つ理由と、呼び出し番号を **Valkey の INCR** で決める理由を説明できる
- `/health` が DB を見ない理由、**マイグレーション**（テーブル作成）の方法を説明できる
- （任意）自分の PC でアプリを動かせる

---

## 1. Dockerfile を読む

`app/Dockerfile` を開いてください。この Dockerfile は、3 つの **ステージ** でできています（**マルチステージビルド**）。

![Dockerfile のステージとレイヤー](../images/dockerfile-stages.svg)

| ステージ | 中身 | 使い道 |
|---|---|---|
| `base` | Python 3.12 の公式イメージ + 本番で使うライブラリ + アプリのコード | 下の 2 つの共通の土台 |
| `test` | `base` + テスト用のライブラリ（pytest）+ テストのコード → **`pytest` を実行** | CodeBuild がテストに使う。テストに落ちると、ここでビルドが止まる |
| `runtime` | `base` + root でないユーザー + 起動コマンド | **本番のイメージ**。テスト用のライブラリやテストのコードは入らない |

1 行ずつ、大事なところを見ていきます。

```dockerfile
FROM public.ecr.aws/docker/library/python:3.12-slim AS base
```

- **ベースイメージ** は、Python の公式イメージの `slim`（小さい版）です。
- 取ってくる場所を Docker Hub ではなく **Amazon ECR Public**（`public.ecr.aws`）にしています。Docker Hub は、ログインしていない取得に **回数の制限** があり、CodeBuild のように多くの人が同じ IP アドレスから取ってくる環境では、制限にかかって失敗することがあるからです。

```dockerfile
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
```

- Docker のイメージは **レイヤー**（層）の積み重ねで、各命令が 1 つのレイヤーになります。ビルドするとき、**前と同じ命令・同じファイルなら、そのレイヤーを使い回します**（キャッシュ）。
- `requirements.txt` だけを **先に** コピーして `pip install` しているのがポイントです。アプリのコード（`app/`）だけを直したときは、`pip install` のレイヤーはキャッシュが効き、**ライブラリを入れ直さずに済みます**。逆に、`COPY . .` を先に書くと、コードを 1 文字直すたびに `pip install` からやり直しになります。

```dockerfile
FROM base AS test
...
RUN python -m pytest -q
```

- テストを **イメージのビルドの中** で動かします。CodeBuild の環境に Python の版を合わせる必要がなく、**本番と同じ環境でテストできる** のが良い点です。

```dockerfile
FROM base AS runtime
ARG APP_VERSION=local
ENV APP_VERSION=${APP_VERSION}
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", ...]
```

| 命令 | 意味 |
|---|---|
| `ARG` / `ENV APP_VERSION` | ビルドのときに CodeBuild が渡す **イメージのタグ** を、環境変数としてイメージに焼き込む。画面の帯の `version` はこれ |
| `useradd` / `USER appuser` | **root でないユーザー** で動かす。もしアプリに弱点があって乗っ取られても、コンテナの中でできることを小さくする |
| `EXPOSE 8000` | このコンテナが 8000 番で待つ、という **説明**（実際にポートを開けるのは ECS のタスク定義） |
| `CMD` | コンテナを起動したときに動くコマンド。`--proxy-headers` は、ALB の後ろで、元のクライアントの情報（`X-Forwarded-*`）を使うため |

`app/.dockerignore` には、イメージに入れないもの（`.git`、`.venv`、`__pycache__` など）を書いています。

> [!TIP]
> イメージは **小さいほど** 良いです。ECR からの取得（タスクの起動）が速くなり、入っているソフトが少ないほど **脆弱性** も少なくなります。`slim` を使う・テストのライブラリを本番に入れない・`--no-cache-dir` で pip のキャッシュを残さない、はそのための工夫です。

## 2. 設定は環境変数で、パスワードは注入する

コンテナのイメージは、**どの環境でも同じもの** を使います。DB の場所のように **環境ごとに違う値** は、イメージに書かず、**起動するときに環境変数で渡します**（The Twelve-Factor App の「設定」の考え方）。

`infra/lib/container-cicd-stack.ts` の ⑨ を見てください。

```ts
environment: {
  DB_HOST: db.clusterEndpoint.hostname,
  ...
},
secrets: {
  DB_USER: ecs.Secret.fromSecretsManager(dbSecret, 'username'),
  DB_PASSWORD: ecs.Secret.fromSecretsManager(dbSecret, 'password'),
},
```

| | `environment` | `secrets` |
|---|---|---|
| タスク定義に書かれるもの | **値そのもの**（コンソールでだれでも見える） | シークレットの **ARN（場所）だけ** |
| 値を読むのはだれか | ― | タスクの起動時に、ECS（**タスク実行ロール**）が Secrets Manager から読む |
| アプリから見ると | ふつうの環境変数 | ふつうの環境変数（`DB_PASSWORD`） |
| 向いているもの | DB のホスト名、ポート、機能のスイッチ | **パスワード・API キー** |

アプリの側（`app/app/store.py`）は、`os.environ.get("DB_PASSWORD")` で読むだけです。**コードにも、Git にも、タスク定義にも、パスワードが書かれていません**。

> [!IMPORTANT]
> シークレットは **タスクが起動するときに 1 回だけ** 読まれます。Secrets Manager でパスワードを変えても（ローテーション）、動いているタスクには反映されません。新しいタスクに入れ替える（サービスの **強制的な新しいデプロイ**）必要があります。また、パスワードを **ログに出さない** ように気をつけましょう。

> [!NOTE]
> CDK の `fromSecretsManager` を使うと、タスク実行ロールに、そのシークレットを読む権限（`secretsmanager:GetSecretValue`）が自動で付きます。

## 3. コンテナはステートレスに

この教材のアプリは、タスクが **2 つ以上** 動き、デプロイのたびに **新しいタスクに入れ替わります**。そのため、コンテナの中（メモリやファイル）に **残しておきたいデータを置いてはいけません**（**ステートレス**）。

たとえば、呼び出し番号を Python の変数で数えると、どうなるでしょう。

| 呼び出し番号の決め方 | タスク A | タスク B | 結果 |
|---|---|---|---|
| 各タスクのメモリで数える | 1, 2, 3 … | 1, 2, 3 … | **番号が重なる**。デプロイで入れ替わると 1 に戻る |
| DB の `MAX(ticket_no) + 1` | ― | ― | 同時に注文すると、同じ番号になることがある |
| **Valkey の `INCR`**（この教材） | 1, 3, 4 … | 2, 5 … | **重ならない**（`INCR` は 1 つずつ順番に処理される） |

`app/app/main.py` の注文（`create_order`）を見てください。

```python
ticket = cache.next_ticket()          # Valkey の INCR
if ticket is None:
    ticket = store.next_ticket_from_db()  # キャッシュが使えないときの予備
```

キャッシュに接続できないときは、DB で番号を決めて **動き続けます**。キャッシュは「なくても困らないが、あると速い・便利」なもの、と考えて作るのが基本です。

> [!NOTE]
> 同じ理由で、ログイン中の情報（セッション）を使うアプリでは、セッションもコンテナのメモリではなく、Valkey や DB に置きます。ファイルをアップロードさせるなら、コンテナのディスクではなく S3 に置きます。

## 4. よく見られるページをキャッシュする

呼び出しボード（`/board`）は、店の前の画面で **5 秒ごとに** 再読み込みされ、たくさんの人がスマホで見ます。毎回 DB に問い合わせると、DB の負担（Aurora の ACU = 費用）が増えます。

`app/app/main.py` の `load_board` と `app/app/cache.py` を見てください。

1. まず Valkey の `mogiten:board` を読む。あれば、それを返す（**HIT**）
2. なければ DB から読み、Valkey に **5 秒だけ** 覚えさせて（`ex=5`）、返す（**MISS**）
3. 注文・できあがり・受け渡しで中身が変わったら、`mogiten:board` を **消す**（次に読んだ人が DB から読み直す）

ボードの画面の下に、`キャッシュ: HIT` / `MISS` が出ます。何度か再読み込みして確かめてみましょう。

> [!TIP]
> キャッシュで一番難しいのは **「いつ消すか（古くなった内容をいつ捨てるか）」** です。この教材では、①短い有効期限（5 秒）と ②変わったら消す、の 2 つを組み合わせています。多少古くてもよい（数秒の遅れは許せる）ページだからできる方法です。

## 5. ヘルスチェックは DB を見ない

`/health` は、**DB やキャッシュに接続せず**、すぐに `200` を返します（`BREAK_HEALTH` のスイッチは 06 章で使います）。

```python
@app.get("/health")
def health():
    ...
    return {"status": "ok", "version": APP_VERSION}
```

もし `/health` で DB を確かめると、次のようなことが起きます。

- Aurora が **一時停止** しているときや、DB が少し遅いときに、**すべてのタスクが「不調」** と判断され、ALB から外され、ECS が起動し直し続ける（DB が原因なのに、アプリが全部止まる）
- 10 秒ごとのヘルスチェック × タスクの数だけ DB に接続し、**Aurora が一時停止できなくなる**

ヘルスチェックは「**このコンテナ自体が、リクエストを受けられる状態か**」を確かめるもの、と考えます。DB の不調は、ログやメトリクス・アラームで別に見張ります。

## 6. DB への接続とマイグレーション

### リクエストごとに接続する

`app/app/store.py` は、**リクエストのたびに DB に接続して、終わったら閉じます**。ふつうは、接続を使い回す **接続プール** を使うことが多いのですが、この教材では次の理由で使っていません。

- Aurora は、**接続が 1 つでも開いていると一時停止しません**。接続プールは接続を持ち続けるので、アクセスがなくても DB が止まらず、費用がかかり続けます。
- 一時停止からの再開には 15 秒ほどかかるので、`connect_timeout` を 30 秒にし、失敗したら **3 回まで** やり直します。

> [!NOTE]
> 本番で、アクセスが多く DB をずっと動かしておくなら、接続プール（`psycopg_pool`）や **RDS Proxy** を使うほうが速く、DB の負担も小さくなります。「費用を抑えるために止めたい」か「速さが大事」かで選びます。

### マイグレーション（テーブルの作成）

DB のテーブルは、だれかが作らないとありません。テーブルを作ったり変えたりすることを **マイグレーション** と呼びます。コンテナのアプリでは、主に 2 つの方法があります。

| 方法 | しくみ | 良い点 | 注意点 |
|---|---|---|---|
| **起動時（最初に使うとき）に行う**（この教材） | アプリが `CREATE TABLE IF NOT EXISTS` を実行する | 手順が増えない。必ず実行される | 複数のタスクが **同時に** 実行しないようにする工夫が要る。大きな変更（列の削除など）には向かない |
| **ワンオフ（1 回だけ）のタスク** | デプロイの前に、同じイメージで「マイグレーションのコマンドだけを動かすタスク」を 1 回起動する（`aws ecs run-task` + コマンドの上書き） | アプリの起動と分けられる。失敗したらデプロイを止められる | パイプラインに手順を足す必要がある |

この教材では、**最初に DB を使うとき** に 1 回だけテーブルを作ります（`_ensure_schema`）。2 つのタスクが同時に作らないように、PostgreSQL の **アドバイザリーロック**（`pg_advisory_lock`）で「1 人ずつ」にしています。起動時（`/health` に答える前）に行わないのは、Aurora の再開を待っている間にヘルスチェックに落ちないようにするためです。

> [!TIP]
> ワンオフのタスクでマイグレーションをするときのコマンドの例です。`app/migrate.py`（テーブルを作るだけのスクリプト）は、09 章の課題 6 で自分で作ります。この章では実行しません。
>
> ```bash
> aws ecs run-task --cluster container-cicd-cluster --launch-type FARGATE \
>   --task-definition container-cicd-app \
>   --network-configuration "awsvpcConfiguration={subnets=[<パブリックサブネットの ID>],securityGroups=[<container-cicd-app の ID>],assignPublicIp=ENABLED}" \
>   --overrides '{"containerOverrides":[{"name":"app","command":["python","-m","app.migrate"]}]}'
> ```

## 7. ログは標準出力へ

アプリは、ログを **ファイルに書かず、標準出力に 1 行 1 つの JSON** で書きます（`app/app/main.py` の `log_json`）。

```json
{"level": "INFO", "method": "GET", "path": "/board", "status": 200, "ms": 12.3, "version": "1a2b3c4-b1", "task": "0f3e9c2a"}
```

ECS のタスク定義の **awslogs** ログドライバーが、標準出力を **CloudWatch Logs**（`/ecs/container-cicd-app`）に送ります。コンテナはいつ消えるか分からないので、コンテナの中のファイルにログを書いても、あとで読めません。JSON にしておくと、07 章の **Logs Insights** で、`status` や `version` ごとに集計できます。

## 8. （任意）自分の PC で動かしてみる

ここは **任意** です。DB とキャッシュは使わず、**メモリに保存するモード**（`STORE=memory`）で動かします。

### Docker がない場合（Python で直接動かす）

`app` フォルダに、アプリ用の venv を作ります（`tools/.venv` とは別です）。

```bash
cd app
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1   Mac / Linux: source .venv/bin/activate
pip install fastapi uvicorn jinja2 python-multipart pytest httpx
```

> [!NOTE]
> `requirements.txt` の `psycopg[binary]` と `valkey` は、メモリのモードでは使わないので、ここでは入れていません（`STORE=memory` のときは import されません）。

テストを動かします。

```bash
python -m pytest -q
```

`9 passed` のように表示されれば OK です。アプリを起動します。

**Windows (PowerShell)**

```powershell
$env:STORE = "memory"; uvicorn app.main:app --port 8000
```

**Mac / Linux**

```bash
STORE=memory uvicorn app.main:app --port 8000
```

ブラウザで `http://localhost:8000/` を開きます。帯の `version` は `local`、task も `local` です。終わったら `Ctrl + C` で止めます。

### Docker がある場合

`app` フォルダで、テストのステージと本番のステージをビルドします。

```bash
docker build --target test -t mogiten-test .
docker build --target runtime -t mogiten .
docker run --rm -p 8000:8000 -e STORE=memory mogiten
```

`http://localhost:8000/` を開きます。`docker images` で、`mogiten` のイメージの大きさも確かめてみましょう。

> [!NOTE]
> 自分の PC が x86_64（Intel / AMD）の場合、ここで作るイメージは x86_64 用です。ECS のタスクは arm64（Graviton）なので、このイメージを ECR に push しても動きません。本番のイメージは、**CodeBuild（arm64）** が作ります（05 章）。

---

## ✅ チェックリスト

- [ ] Dockerfile の 3 つのステージと、それぞれの使い道を説明できる
- [ ] `requirements.txt` を先にコピーする理由（レイヤーのキャッシュ）を説明できる
- [ ] `environment` と `secrets` の違いと、パスワードがどこにも書かれていないことを説明できる
- [ ] 呼び出し番号をメモリで数えてはいけない理由を説明できる
- [ ] `/health` が DB を見ない理由を説明できる
- [ ] （任意）自分の PC でテストを動かし、アプリを開けた

## 💡 考えてみよう

- Dockerfile の `COPY requirements.txt .` と `RUN pip install ...` の **前** に `COPY app ./app` を書くと、ビルドはどう変わるでしょうか？
- `/health` を「DB に `SELECT 1` して、成功したら 200」に変えたとします。Aurora が一時停止から再開するのに 20 秒かかったとき、何が起きるでしょうか？

<details>
<summary>解答例</summary>

- 結果のイメージは同じですが、**アプリのコードを 1 文字直すたびに、`pip install` のレイヤーのキャッシュが使えなくなり**、毎回ライブラリをダウンロードして入れ直すことになります。ビルドが遅くなり、CodeBuild の時間（費用）も増えます。Dockerfile は「**変わりにくいものを上に、変わりやすいものを下に**」書くのが基本です。
- ALB のヘルスチェック（タイムアウト 5 秒）が、再開を待っている間に何度も失敗し、2 回続けて失敗した時点で **すべてのタスクが「不調」** になります。ALB は振り分け先がなくなって 503 を返し、ECS は不調のタスクを止めて新しいタスクを起動し直します。DB は 20 秒後には使えるのに、アプリ全体が何分も止まってしまいます。さらに、ヘルスチェックが DB に接続し続けるので、Aurora は一時停止できなくなります。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 CI/CD パイプライン →](05-cicd-pipeline.md)
