# 06 ブラウザから使う：CORS・スロットリング・コールドスタート

[← 05 API Gateway で Web API にしよう](05-api-gateway.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)

## この章のゴール

- お知らせ掲示板の画面（`web/index.html`）から、API を呼べるようになった
- **CORS のエラー** を自分で起こし、**オリジン** の意味と、CORS の設定のしかたを説明できる
- **ステージのスロットリング** を設定し、**429 Too Many Requests** を確かめた
- 同時にたくさん呼んだとき、**実行環境がいくつ作られるか**（同時実行数・コールドスタート）を観察した
- **予約済み同時実行数** と **プロビジョンド同時実行** の違いを説明できる

---

## 1. 画面を開く（まだ CORS を設定しない）

[`web/index.html`](../web/index.html) は、お知らせの一覧・投稿・削除ができる 1 ファイルだけの画面です。JavaScript の `fetch` で、05 章の API を呼びます。

1. ターミナル（PowerShell または bash）で、`serverless-api-basics` フォルダから、Python の簡易 Web サーバーを起動します。

```bash
python -m http.server 8000 --directory web
```

2. ブラウザで **`http://localhost:8000/`** を開きます。
3. **① API の URL** に `<API の URL>`（例：`https://abc123defg.execute-api.ap-northeast-1.amazonaws.com`）を入れて、**保存して読み込む** を押します。
4. **④ 通信の記録** に「**通信できませんでした（Failed to fetch）**」と表示され、一覧が出ないはずです。

> [!NOTE]
> 簡易 Web サーバーは、ターミナルで **Ctrl + C** を押すまで動き続けます。この章の間は動かしたままにしておき、コマンドは **別のターミナル** で実行してください。

### 開発者ツールでエラーを見る

1. ブラウザで **F12** を押し（Mac は **Option + Command + I**）、**コンソール**（Console）タブを開きます。
2. 次のような赤いエラーが出ています。

```text
Access to fetch at 'https://abc123defg.execute-api.ap-northeast-1.amazonaws.com/notices'
from origin 'http://localhost:8000' has been blocked by CORS policy:
No 'Access-Control-Allow-Origin' header is present on the requested resource.
```

3. 次に、Lambda の `sorairo-notices-api` の **CloudWatch Logs** を見てみましょう。`"routeKey": "GET /notices"` の行が **増えています**。つまり、**リクエストは API Gateway と Lambda に届き、返事も返っている** のに、**ブラウザが JavaScript に渡さなかった** のです。

## 2. CORS とは

![CORS のしくみ](../images/cors.svg)

**オリジン** は「**スキーム（http / https）＋ ホスト名 ＋ ポート番号**」の組み合わせです。

| | スキーム | ホスト | ポート | オリジン |
|---|---|---|---|---|
| 画面 | http | localhost | 8000 | `http://localhost:8000` |
| API | https | abc123defg.execute-api.ap-northeast-1.amazonaws.com | 443 | `https://abc123defg.execute-api…amazonaws.com` |

ブラウザには、「ある Web ページの JavaScript は、**ちがうオリジン** から返ってきたデータを、**相手が許可していない限り読めない**」という決まり（**同一オリジンポリシー**）があります。悪いサイトの JavaScript が、あなたのブラウザを使って別のサイトのデータを勝手に読むのを防ぐためです。

**CORS（Cross-Origin Resource Sharing）** は、API の側が「**このオリジンからなら読んでいいですよ**」とブラウザに伝えるしくみです。

- API は、返事に `Access-Control-Allow-Origin: http://localhost:8000` のような **ヘッダー** を付けます。
- `POST` で `Content-Type: application/json` を送るときなどは、ブラウザが先に **プリフライト**（`OPTIONS` のリクエスト）で「このメソッドとヘッダーで送っていいですか？」と確かめてから、本番のリクエストを送ります。

> [!IMPORTANT]
> **CORS は「ブラウザの決まり」で、API を守るしくみではありません**。05 章の **curl や Invoke-RestMethod は、CORS に関係なく API を呼べました**。また、1 節で見たように、CORS で止められても **リクエストそのものはサーバーに届いています**。API を守るのは、**認証・スロットリング・WAF** などです。

## 3. CORS を設定する

HTTP API では、CORS を API Gateway の画面で設定できます（Lambda のコードを変える必要はありません）。

1. API Gateway → `sorairo-notices-http-api` → 左のメニューの **CORS** を開き、**設定**（Configure）を押します。
2. 次のように入力します（項目ごとに、値を入れて **追加** を押します）。

| 項目 | 値 |
|---|---|
| Access-Control-Allow-Origin | `http://localhost:8000` |
| Access-Control-Allow-Headers | `content-type` |
| Access-Control-Allow-Methods | `GET`・`POST`・`DELETE` |
| Access-Control-Max-Age | `600`（プリフライトの結果を、ブラウザが 600 秒覚えておく） |
| Access-Control-Allow-Credentials | オフ（既定のまま） |

3. **保存** を押します（自動デプロイなので、すぐに反映されます）。
4. ブラウザの画面に戻り、**保存して読み込む** を押します。お知らせの一覧が表示されれば成功です。
5. **② お知らせを書く** から投稿し、一覧の **削除** ボタンで消してみましょう。**④ 通信の記録** に、`POST /notices → 201`・`DELETE … → 200` のように表示されます。
6. 開発者ツールの **ネットワーク**（Network）タブを開いた状態で投稿すると、`notices` へのリクエストが **2 つ**（`OPTIONS` の **プリフライト** と、本番の `POST`）並ぶのが見えます（Max-Age の間は、プリフライトが省略されることもあります）。

> [!NOTE]
> HTTP API で CORS を設定すると、`OPTIONS` のリクエストには **API Gateway が自動で返事** をし、Lambda は呼ばれません。また、Lambda が返した CORS のヘッダーよりも、**API Gateway の設定が優先** されます。

### ちがうオリジンで試す

1. 同じ画面を **`http://127.0.0.1:8000/`** で開きます（`localhost` と `127.0.0.1` は同じ PC ですが、**ホスト名がちがうので、ちがうオリジン** です）。
2. API の URL を入れて読み込むと、また **CORS のエラー** になります。
3. CORS の設定の Access-Control-Allow-Origin に `http://127.0.0.1:8000` も **追加** して保存すると、こちらでも使えるようになります。

> [!WARNING]
> Access-Control-Allow-Origin に `*`（すべてのオリジン）を入れると、どんなサイトからでも呼べるようになります。学習中は手軽ですが、本番では、**自分の画面のオリジンだけ** を書くのが基本です（特に、Cookie などの認証情報を送る API では `*` は使えません）。

## 4. 呼ばれすぎを防ぐ：スロットリング

![スロットリング](../images/throttling.svg)

この API には **認証がない** ので、URL を知っている人はだれでも、何回でも呼べます。大量に呼ばれると、**Lambda・API Gateway・DynamoDB の料金が増え**、ほかの人が使えなくなるかもしれません。そこで、**入口で回数を制限**（**スロットリング**）します。

API Gateway のスロットリングは **トークンバケット** という考え方です。

- **レート**：バケツに **1 秒あたりに補充されるトークンの数**（平均で 1 秒に何回まで）
- **バースト**：**バケツの大きさ**（一瞬にまとめて来たときに、何回まで受け付けるか）

リクエスト 1 回ごとにトークンを 1 つ使い、トークンがなければ **429 Too Many Requests** を返します（Lambda は呼ばれません）。

### ① まず、制限なしで様子を見る

別のターミナルで、02 章の仮想環境を有効にして、`tools` フォルダで実行します（`burst.py` は、同時にたくさん `GET /notices` を送るスクリプトです。**自分の API だけ** に使ってください）。

```bash
python burst.py https://abc123defg.execute-api.ap-northeast-1.amazonaws.com --requests 20 --concurrency 5
```

```text
GET https://abc123defg.execute-api.ap-northeast-1.amazonaws.com/notices  を 20 件（同時 5）× 1 回

■ 1 回目
  ステータスコード: 200=20
  実行環境の数: 5（コールドスタート 4 件）
    envId=1a2b3c4d: 5 件
    envId=5e6f7a8b: 4 件  ← 新しく作られた
    ...
  応答時間(ms): 最小 48 / 中央値 75 / 最大 612
```

すべて **200** です。実行環境の数やコールドスタートの数は、そのときの状況で変わります（6 節で観察します）。

### ② ステージにスロットリングを設定する

1. API Gateway → `sorairo-notices-http-api` → 左のメニューの **保護**（Protect）→ **スロットリング**（Throttling）を開きます。
2. ステージ `$default` の **デフォルトのルートスロットリング**（Default route throttling）の **編集** を押します。
3. **スロットリングを有効にする** をオンにし、**バーストの制限** に `2`、**レートの制限** に `1` を入れて **保存** します（わざと、とても小さくしています）。
4. もう一度、`burst.py` を実行します。

```bash
python burst.py https://abc123defg.execute-api.ap-northeast-1.amazonaws.com --requests 20 --concurrency 5
```

```text
  ステータスコード: 200=3  429=17
```

今度は、ほとんどが **429** になりました。ブラウザの画面で **再読み込み** を何度も素早く押しても、ときどき 429 が出ます。Lambda のログの行は、**200 の分しか増えていない** ことも確かめましょう。

5. 確かめたら、ふだん使う値として **バーストの制限 `5`・レートの制限 `10`** に変えて保存します（07 章の CDK 版と同じ値です）。

> [!NOTE]
> ルートごと（たとえば `POST /notices` だけ厳しく）に設定することもできます。API Gateway には、このほかに **アカウント全体・リージョンごとの上限**（執筆時点の既定は 1 秒あたり 10,000 リクエスト・バースト 5,000）があります。REST API では、**使用量プラン** で **API キーごと** の制限もできます（05 章）。

## 5. Lambda 側の制限：同時実行数

もう 1 つの制限は、**Lambda の同時実行数**（同時に動ける実行環境の数）です。

| 言葉 | 意味 |
|---|---|
| **同時実行数** | ある瞬間に、リクエストを処理している実行環境の数。目安は **1 秒あたりのリクエスト数 × 1 回の実行時間（秒）** |
| **アカウントの同時実行数の上限** | リージョンごとに、アカウントのすべての関数で合計いくつまで動けるか（執筆時点の既定は 1,000。**新しいアカウントでは、もっと小さいことがある**） |
| **予約済み同時実行数**（Reserved concurrency） | ある関数のために **確保** し、同時に **それ以上は動かさない** 上限にもなる。**追加の料金はない** |
| **プロビジョンド同時実行**（Provisioned concurrency） | あらかじめ実行環境を **初期化して待たせておく**（コールドスタートを減らす）。**時間課金** |

上限を超えると、関数は **スロットル** され、呼び出しは失敗します。

### （任意）予約済み同時実行数を 1 にしてみる

> [!CAUTION]
> この実験は、**アカウントによってはエラーになります**。予約済み同時実行数は、アカウントの上限から「予約していない分」を一定以上残す決まりがあるため、**同時実行数の上限が小さい新しいアカウント** では、「UnreservedConcurrentExecution … below its minimum value」のようなエラーで保存できません。その場合は、この実験は読むだけにして、次の 6 節に進んでください。

1. Lambda の `sorairo-notices-api` → **設定** → **同時実行と再帰検出**（Concurrency and recursion detection）→ **同時実行** の **編集** を押します。
2. **同時実行の予約**（Reserve concurrency）を選び、`1` を入れて **保存** します。
3. `burst.py` を `--requests 20 --concurrency 5` で実行します（ステージのスロットリングはレート 10・バースト 5 のまま）。
4. **200 以外のステータスコード** がいくつか返るはずです。Lambda がスロットルされたとき、HTTP API がクライアントに **どのステータスコードを返すか**（429・500・503 など）を、**実際の結果で確かめて** メモしましょう。
5. Lambda の **モニタリング** タブで、**スロットル**（Throttles）のグラフに値が出ていることを確かめます（反映まで数分かかります）。
6. 確かめたら、**同時実行** の **編集** → **予約されていないアカウントの同時実行を使用** に戻して保存します。

> [!TIP]
> 予約済み同時実行数を **0** にすると、その関数は **まったく呼ばれなくなります**。不具合で暴走している関数を、コードを変えずに **緊急停止** するときに使えます。

## 6. コールドスタートを観察する

`burst.py` は、返事の `meta`（`envId`・`coldStart`）を数えています。**同時に呼ぶ数** と **くり返し** を変えて、実行環境がどう作られ、どう再利用されるかを観察しましょう。

**実験 A：同時に 1 つずつ**

```bash
python burst.py <API の URL> --requests 10 --concurrency 1
```

同時に 1 つしか呼ばないので、**実行環境は 1 つ** だけで足ります（最初の 1 件だけがコールドスタート、残りは再利用）。

**実験 B：同時に 5 つずつ、5 秒おきに 3 回**

```bash
python burst.py <API の URL> --requests 10 --concurrency 5 --rounds 3 --interval 5
```

- 1 回目は、同時に 5 つ来るので **実行環境が数個、新しく作られ**（コールドスタート）、最大の応答時間が長くなります。
- 2 回目・3 回目は、**同じ envId が再利用** され、コールドスタートが減り、応答時間も短くなります。

**実験 C：しばらく待ってから**

10〜20 分ほど何もせずに待ってから、実験 A をもう一度実行してみましょう。実行環境が片付けられていれば、**また新しい envId で、コールドスタート** になります（どのくらいで片付けられるかは決まっていないので、変わらないこともあります）。

> [!NOTE]
> 画面の **③ お知らせの一覧** の上にも、返した実行環境（`envId`）とコールドスタートかどうかが表示されます。何度か再読み込みしてみましょう。

## 7. （確認用）メトリクスと CLI

Lambda の **モニタリング** タブでは、**呼び出し**（Invocations）・**期間**（Duration）・**エラー数**・**スロットル**・**同時実行数**（ConcurrentExecutions）のグラフが見られます。API Gateway の API の画面の **モニタリング** でも、**リクエスト数・4xx・5xx・レイテンシー** のグラフが見られます。

CLI では次のように確かめられます（PowerShell・bash 共通。`abc123defg` は自分の API の ID）。

```bash
aws apigatewayv2 get-api --api-id abc123defg --query 'CorsConfiguration'
aws apigatewayv2 get-stage --api-id abc123defg --stage-name '$default' --query 'DefaultRouteSettings'
aws lambda get-function-concurrency --function-name sorairo-notices-api
```

`DefaultRouteSettings` に `ThrottlingBurstLimit: 5`・`ThrottlingRateLimit: 10.0` が、`get-function-concurrency` は予約を外していれば **何も表示されない**（`{}`）はずです。

> [!NOTE]
> PowerShell では、`'$default'` を **シングルクォート** で囲んでください（ダブルクォートだと `$default` が変数として扱われます）。bash でもシングルクォートで構いません。

---

## ✅ チェックリスト

- [ ] `http://localhost:8000/` で画面を開き、CORS のエラーを開発者ツールで見た
- [ ] CORS で止められても、**Lambda のログにはリクエストが届いていた** ことを確かめた
- [ ] CORS を設定して、画面から一覧・投稿・削除ができた
- [ ] `http://127.0.0.1:8000/` が **ちがうオリジン** になることを確かめた
- [ ] スロットリングをレート 1・バースト 2 にして **429** を確かめ、**レート 10・バースト 5** に戻した
- [ ] `burst.py` で、同時に呼ぶ数と実行環境の数の関係を観察した
- [ ] （任意）予約済み同時実行数の実験をした人は、**予約を外した**

## 💡 考えてみよう

- 「CORS を設定したから、ほかのサイトからこの API に **投稿されることはない**」という考えは、正しいでしょうか。
- そらいろクラブの API が、1 秒に平均 20 回呼ばれ、1 回の処理に平均 0.2 秒かかるとき、同時実行数はおよそいくつになるでしょうか。

<details>
<summary>解答例</summary>

- **正しくありません**。CORS は **ブラウザ** が「ちがうオリジンの JavaScript に返事を読ませない」決まりで、curl やスクリプト、サーバーからのリクエストは **CORS に関係なく** API を呼べます。さらに、ブラウザからでも、条件によってはリクエストそのものは送られます（1 節で見たとおり）。だれが投稿できるかを決めるには **認証**（Cognito など）、回数を抑えるには **スロットリング**、悪いリクエストを止めるには **WAF**（REST API や CloudFront に付ける）が必要です。
- 同時実行数の目安は「1 秒あたりのリクエスト数 × 1 回の実行時間（秒）」なので、**20 × 0.2 = 4** です。平均で 4 つくらいの実行環境が同時に動いていれば足ります（実際には、波があるのでもう少し多くなります）。もし処理が遅くなって 1 回 2 秒かかるようになると、**40** に増えます。**処理を速くすると、同時実行数（と費用）も減る** ことがわかります。

</details>

## 📝 SAA 試験のポイント

- **CORS** はブラウザのしくみ。ちがうオリジンの画面から API を呼ぶなら、API 側で **Access-Control-Allow-Origin** などを返す。HTTP API は **CORS の設定** で、REST API は **OPTIONS メソッド**（コンソールの「CORS を有効にする」）で対応。CORS は **アクセス制御（認証）ではない**。
- API Gateway の **スロットリング**：**アカウント・リージョン単位**（既定 10,000 rps）→ **ステージ / ルート単位** → REST API なら **使用量プラン（API キー単位）**。超えると **429 Too Many Requests**。
- Lambda の **同時実行数** ≒ **rps × 実行時間**。アカウントの上限（既定 1,000、引き上げ可）。**予約済み同時実行数** は「確保 ＋ 上限」（無料）。0 にすると停止。**プロビジョンド同時実行** は「温めておく」（コールドスタート対策・有料）。
- Lambda が上限でスロットルされると、**同期呼び出し**（API Gateway など）は失敗が返り、**非同期呼び出し**（S3・SNS など）は Lambda が **自動で再試行** する。急な増加には **SQS を間に入れて** 平準化する（入門編「[SQS と SNS でシステムを疎結合にしよう](../../sqs-sns-decoupling/README.md)」）。
- 監視は **CloudWatch のメトリクス**：Lambda の Invocations・Errors・Throttles・Duration・ConcurrentExecutions、API Gateway の Count・4xx・5xx・Latency。

[← 05 API Gateway で Web API にしよう](05-api-gateway.md) ｜ [目次](../README.md) ｜ [次へ：07 答え合わせ（CDK） →](07-cdk.md)
