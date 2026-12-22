# 05 API Gateway で Web API にしよう

[← 04 DynamoDB に保存しよう](04-dynamodb.md) ｜ [目次](../README.md) ｜ [次へ：06 ブラウザから使う →](06-cors-throttling.md)

## この章のゴール

- API Gateway の **HTTP API** `sorairo-notices-http-api` を作り、`https://…/notices` で関数を呼べるようになった
- **ルート・統合・ステージ** の役割を説明できる
- **curl**（bash）と **Invoke-RestMethod**（PowerShell）で、一覧・投稿・削除ができた
- **200・201・400・404・500** を自分で起こし、**だれが返したか** を見分けられる
- **HTTP API と REST API** の違いを説明できる

---

## 1. API Gateway とは

**Amazon API Gateway** は、Web API の **受付** です。インターネットからの HTTPS のリクエストを受け取り、決まった相手（この教材では Lambda 関数）に渡し、返事をクライアントに返します。自分でサーバーを用意しなくても、**HTTPS の URL・同時に大量のリクエストをさばく力・呼ばれすぎを防ぐ制限** が手に入ります。

![API Gateway の中でリクエストがたどる道](../images/api-gateway-flow.svg)

| 言葉 | 意味 | この教材では |
|---|---|---|
| **ルート** | 「**メソッド ＋ パス**」の組み合わせ。どのリクエストを受け付けるか | `GET /notices`・`POST /notices`・`DELETE /notices/{noticeId}` |
| **統合**（Integration） | ルートに来たリクエストを **どこに渡すか** | Lambda 関数 `sorairo-notices-api`（ペイロード形式 2.0） |
| **ステージ** | API の **公開の単位**（URL の区切り）。スロットリングなどの設定を持つ | `$default`（URL にステージ名が付かない）・自動デプロイ |
| **パスパラメータ** | パスの中の `{…}` の部分。値はイベントの `pathParameters` に入る | `{noticeId}` |

## 2. HTTP API を作る

1. コンソールの検索欄で `API Gateway` を開きます（リージョンは **東京**）。
2. **API を作成**（Create API）を押し、**HTTP API** の **構築**（Build）を押します。

> [!CAUTION]
> **REST API** や **WebSocket API** の「構築」ではなく、**HTTP API** の「構築」を押してください。REST API との違いは 8 節で説明します。

### ステップ 1：統合と API 名

| 項目 | 入力・選択する値 |
|---|---|
| 統合 | **統合を追加** → **Lambda** |
| AWS リージョン | **ap-northeast-1** |
| Lambda 関数 | `sorairo-notices-api`（一覧から選ぶ） |
| バージョン | **2.0**（ペイロード形式。既定のまま） |
| API 名 | `sorairo-notices-http-api` |

**次へ** を押します。

### ステップ 2：ルートを設定

最初に 1 つ、ルートが入っていることがあります。次の **3 つ** になるように、**ルートを追加** で足したり、書き換えたりします。統合のターゲットは、3 つとも `sorairo-notices-api` です。

| メソッド | リソースパス | 統合ターゲット |
|---|---|---|
| **GET** | `/notices` | sorairo-notices-api |
| **POST** | `/notices` | sorairo-notices-api |
| **DELETE** | `/notices/{noticeId}` | sorairo-notices-api |

> [!IMPORTANT]
> メソッドに **ANY**、パスに `/{proxy+}` などを使うと、どんなリクエストでも関数に届いてしまいます。この教材では、**使うルートだけ** を作ります（作っていないルートは、API Gateway が **404** を返し、関数は呼ばれません）。

**次へ** を押します。

### ステップ 3：ステージを設定

| 項目 | 値 |
|---|---|
| ステージ名 | `$default`（既定のまま） |
| 自動デプロイ | **オン**（既定のまま） |

**次へ** → 内容を確かめて **作成** を押します。

### 作れたか確かめる

1. API の画面の **詳細**（または **ステージ** → `$default`）に、**呼び出し URL**（Invoke URL）が表示されます。

```text
https://abc123defg.execute-api.ap-northeast-1.amazonaws.com
```

2. この URL をメモ帳にコピーします。以降、この教材では **`<API の URL>`** と書きます（最後の `/` は付けません）。
3. ブラウザで **`<API の URL>/notices`** を開きます。04 章で入れたお知らせが、JSON で表示されれば成功です。

> [!NOTE]
> Lambda の画面で `sorairo-notices-api` の **設定** → **アクセス権限** → **リソースベースのポリシーステートメント** を見てみましょう。API Gateway（`apigateway.amazonaws.com`）が **この関数を呼んでよい** という許可が、**自動で追加** されています。04 章の「だれが関数を呼べるか」のポリシーです。関数の画面の上の図にも、**トリガー** として API Gateway が表示されます。

## 3. 関数に届くイベントを見る

1. Lambda の `sorairo-notices-api` の **モニタリング** → **CloudWatch Logs を表示** で、いちばん新しいログストリームを開きます。
2. `{"msg": "request", "routeKey": "GET /notices", ...}` の行があるはずです。04 章で **テストイベントとして手で作った形** と同じ形のイベントが、API Gateway から届いています。

> [!TIP]
> イベントの中身をすべて見たいときは、一時的にハンドラの最初に `print(json.dumps(event, ensure_ascii=False))` を足して Deploy し、ログを見てみましょう（ヘッダー・送信元の IP・リクエストの時刻などが入っています）。確かめたら元に戻してください。

## 4. コマンドで API を呼ぶ

まず、API の URL を **変数** に入れておきます（`abc123defg` の部分は自分のものに）。

**bash（Mac / Linux / CloudShell）**

```bash
API=https://abc123defg.execute-api.ap-northeast-1.amazonaws.com
```

**PowerShell**

```powershell
$API = "https://abc123defg.execute-api.ap-northeast-1.amazonaws.com"
```

### ① 一覧（GET）

**bash**

```bash
curl -s "$API/notices"
```

**PowerShell**

```powershell
$res = Invoke-RestMethod -Uri "$API/notices"
$res.items | Format-Table noticeId, title, author
```

### ② 投稿（POST）

**bash**

```bash
curl -s -i -X POST "$API/notices" \
  -H "Content-Type: application/json" \
  -d '{"title":"雨の日のお迎え","body":"雨の日は、玄関がこみあいます。傘の置き場所は先生に聞いてください。","author":"そらいろクラブ 先生","category":"お知らせ"}'
```

`-i` を付けると、1 行目に **ステータスコード**（`HTTP/2 201`）と、ヘッダーが表示されます。

**PowerShell**

```powershell
$body = @{
  title    = "雨の日のお迎え"
  body     = "雨の日は、玄関がこみあいます。傘の置き場所は先生に聞いてください。"
  author   = "そらいろクラブ 先生"
  category = "お知らせ"
} | ConvertTo-Json
$new = Invoke-RestMethod -Method Post -Uri "$API/notices" -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$new
```

> [!NOTE]
> PowerShell では、日本語を含む本文が文字化けしないように、`[Text.Encoding]::UTF8.GetBytes(...)` で **UTF-8 のバイト列** にして送っています（Windows PowerShell 5.1 の対策。PowerShell 7 ではそのままの文字列でも送れます）。

### ③ 削除（DELETE）

投稿で返ってきた `noticeId` を使います。

**bash**

```bash
curl -s -X DELETE "$API/notices/20261222-153000-a1b2c3"
```

**PowerShell**

```powershell
Invoke-RestMethod -Method Delete -Uri "$API/notices/$($new.noticeId)"
```

`{"deleted": "…"}` が返れば成功です。

### ④ サンプルをまとめて投稿する（seed.py）

02 章で用意した仮想環境を有効にして、`tools` フォルダで実行します。

```bash
python seed.py https://abc123defg.execute-api.ap-northeast-1.amazonaws.com
```

```text
POST https://abc123defg.execute-api.ap-northeast-1.amazonaws.com/notices
  201  20261222-154001-3c9d1e  12 月の工作の日
  201  20261222-154001-77ab02  冬休みの開所時間
  ...
```

ブラウザで `<API の URL>/notices` を開き直すと、お知らせが増えています。

## 5. ステータスコードを確かめる

![この API が返すステータスコード](../images/status-codes.svg)

わざと間違ったリクエストを送り、**だれが** 返したのかを見分けます。

| # | 送るもの | 返るステータスコードと本文 | 返したのは |
|---|---|---|---|
| a | タイトルが空の POST | **400** `{"error": "title は必須です"}` | Lambda（コードの `ValueError`） |
| b | 本文が JSON でない POST | **400** `{"error": "本文が JSON として読めません"}` | Lambda |
| c | ない ID の DELETE | **404** `{"error": "お知らせ no-such-id は見つかりません"}` | Lambda（条件付き削除） |
| d | 作っていないルート（`PUT /notices`） | **404** `{"message":"Not Found"}` | **API Gateway**（関数は呼ばれない） |
| e | 環境変数 `TABLE_NAME` を消して GET | **500** `{"message":"Internal Server Error"}` | **API Gateway**（関数がエラーで終わった） |

**bash**（`-w` で、最後にステータスコードを表示します）

```bash
curl -s -w '\n%{http_code}\n' -X POST "$API/notices" -H "Content-Type: application/json" -d '{"title":"","body":"x","author":"y"}'
curl -s -w '\n%{http_code}\n' -X POST "$API/notices" -H "Content-Type: application/json" -d 'hello'
curl -s -w '\n%{http_code}\n' -X DELETE "$API/notices/no-such-id"
curl -s -w '\n%{http_code}\n' -X PUT "$API/notices"
```

**PowerShell**（Invoke-RestMethod は 4xx・5xx で **例外** になるので、`try` / `catch` で受け取ります）

```powershell
function Show-Status($Method, $Path, $Body) {
  try {
    $params = @{ Method = $Method; Uri = "$API$Path" }
    if ($Body) { $params.ContentType = "application/json; charset=utf-8"; $params.Body = [Text.Encoding]::UTF8.GetBytes($Body) }
    $r = Invoke-RestMethod @params
    "成功: $($r | ConvertTo-Json -Compress)"
  } catch {
    "$([int]$_.Exception.Response.StatusCode) : $($_.ErrorDetails.Message)"
  }
}
Show-Status Post "/notices" '{"title":"","body":"x","author":"y"}'
Show-Status Post "/notices" 'hello'
Show-Status Delete "/notices/no-such-id"
Show-Status Put "/notices"
```

### e：500 を起こしてみる（終わったら必ず元に戻す）

1. Lambda の `sorairo-notices-api` → **設定** → **環境変数** → **編集** で、`TABLE_NAME` の **キーの名前** を `TABLE_NAME_X` に変えて保存します。
2. `curl -s -w '\n%{http_code}\n' "$API/notices"`（PowerShell は `Show-Status Get "/notices"`）を実行します。**500** `{"message":"Internal Server Error"}` が返ります。
3. CloudWatch Logs を見ると、`KeyError: 'TABLE_NAME'` と、どこでエラーが起きたか（トレースバック）が出ています。
4. **キーの名前を `TABLE_NAME` に戻して保存** し、もう一度 GET して **200** に戻ることを確かめます。

> [!IMPORTANT]
> **5xx が返ったら、まず CloudWatch Logs**。API Gateway の `Internal Server Error` という返事には、理由が書かれていません（理由をインターネットに見せないため）。理由は **関数のログ** にあります。4xx が返ったら、まず **送ったリクエスト**（URL・メソッド・本文）を見直します。

## 6. ステージとデプロイ

この教材では、ステージ `$default` の **自動デプロイ** をオンにしています。そのため、ルートや統合を変えると、**すぐに公開中の API に反映** されます。

| | `$default` ステージ | 名前付きステージ（`dev`・`prod` など） |
|---|---|---|
| URL | `https://…amazonaws.com/notices` | `https://…amazonaws.com/dev/notices` |
| 使いどころ | 1 つだけ公開する簡単な API | 開発用と本番用を分ける・**ステージ変数** で接続先を切り替える |

> [!TIP]
> 自動デプロイをオフにすると、変更は **デプロイ** を押すまで公開されません。本番の API では、確かめてから公開できるように、自動デプロイをオフにしたり、**IaC（07 章の CDK）** で変更を管理したりします。

## 7. Lambda 関数 URL との違い

Lambda には、API Gateway を使わずに関数に **専用の HTTPS の URL** を付ける **関数 URL**（Function URL）という機能もあります。

| | API Gateway（HTTP API） | Lambda 関数 URL |
|---|---|---|
| ルート | メソッド ＋ パスごとに作れる（ないものは 404） | 1 つの URL に **すべて** 届く（関数の中で分ける） |
| 認証 | JWT（Cognito など）・Lambda オーソライザー・IAM | IAM か、なし |
| スロットリング | **ステージ・ルートごと** に設定できる | 関数の **予約済み同時実行数** で上限を付けるだけ |
| 独自ドメイン | 付けられる | 直接は付けられない（CloudFront を前に置く） |
| 料金 | API Gateway のリクエストの料金がかかる | 追加の料金なし（Lambda の料金だけ） |

「1 つの関数を手軽に公開したい」なら関数 URL、「ルート・認証・制限を管理したい Web API」なら API Gateway、と考えます。

## 8. HTTP API と REST API の違い

![HTTP API と REST API](../images/http-vs-rest.svg)

API Gateway には、Web API 用に **HTTP API** と **REST API** の 2 種類があります（ほかに、双方向通信の **WebSocket API**）。

| | HTTP API（この教材） | REST API |
|---|---|---|
| 料金・速さ | **安く、遅延も小さい** | HTTP API より高め |
| 認証 | **JWT オーソライザー**（Cognito など）、Lambda オーソライザー、IAM | **Cognito ユーザープール**、Lambda オーソライザー、IAM、**API キー** |
| 利用者ごとの制限 | なし | **使用量プラン**（API キーごとのスロットリング・クォータ） |
| キャッシュ | なし | **あり**（ステージごとに応答をキャッシュ） |
| AWS WAF | **直接は付けられない**（CloudFront を前に置いて付ける） | **付けられる** |
| リクエストの検証・変換 | パラメータの書き換え程度 | **リクエストの検証**・**マッピングテンプレート** |
| エンドポイントの種類 | リージョン | **エッジ最適化・リージョン・プライベート**（VPC の中からだけ） |
| CORS | 設定画面でかんたんに | OPTIONS のメソッドなどを用意する |

> [!NOTE]
> 機能の差は、少しずつ変わっています（**執筆時点** の比較です）。迷ったら、まず **HTTP API** を考え、REST API にしかない機能（API キーと使用量プラン・キャッシュ・WAF・プライベート API・リクエストの検証など）が必要なら **REST API** を選びます。最新の比較は、公式ドキュメントの「HTTP API と REST API の選択」で確認してください。

## 9. （確認用）CLI で確かめる

PowerShell・bash 共通です。

```bash
aws apigatewayv2 get-apis --query 'Items[].[Name,ProtocolType,ApiEndpoint]' --output table
```

`sorairo-notices-http-api`・`HTTP`・`https://…` が表示されたら、API の ID（`https://` の直後の 10 文字）を使って、ルートとステージを確かめます。

```bash
aws apigatewayv2 get-routes --api-id abc123defg --query 'Items[].RouteKey' --output table
aws apigatewayv2 get-stages --api-id abc123defg --query 'Items[].[StageName,AutoDeploy]' --output table
aws lambda get-policy --function-name sorairo-notices-api --query 'Policy' --output text
```

最後のコマンドで、`"Principal":{"Service":"apigateway.amazonaws.com"}` を含む **リソースベースのポリシー** が表示されます。

---

## ✅ チェックリスト

- [ ] HTTP API `sorairo-notices-http-api` に、3 つのルートを作った
- [ ] ブラウザで `<API の URL>/notices` を開き、JSON が表示された
- [ ] curl または Invoke-RestMethod で、一覧・投稿・削除ができた
- [ ] `seed.py` でサンプルのお知らせを投稿した
- [ ] 400・404（2 種類）・500 を起こし、**Lambda が返したもの** と **API Gateway が返したもの** を見分けられた
- [ ] `TABLE_NAME` を **元に戻し**、GET が 200 になった
- [ ] HTTP API と REST API の違いを 3 つ以上言える

## 💡 考えてみよう

- `PUT /notices` を送ったとき、Lambda の **ログが増えなかった** のはなぜでしょうか。これは、費用やセキュリティの面で、どんなよいことがあるでしょうか。
- そらいろクラブで「**保護者ごとに API キーを配り、1 日 100 回まで** しか呼べないようにしたい」と言われたら、HTTP API と REST API のどちらを選びますか。

<details>
<summary>解答例</summary>

- `PUT /notices` という **ルートがない** ので、API Gateway が **404** を返し、**関数を呼ばなかった** からです。関数が呼ばれないので、**Lambda の料金がかからず**、関数のコードに届く入り口も減ります（作ったルートだけが関数に届く）。`ANY /{proxy+}` のように何でも受け付けると、変なリクエストまで関数で処理することになります。
- **REST API** です。**API キー** と **使用量プラン**（キーごとのスロットリングと、1 日・1 週間・1 か月あたりの **クォータ**）は、REST API の機能です。ただし、API キーは **利用者を見分けて制限するためのもの** で、**認証（本人の確認）の代わりにはなりません**。だれが投稿できるかを決めるなら、Cognito などの認証と組み合わせます。

</details>

## 📝 SAA 試験のポイント

- **API Gateway ＋ Lambda** で、サーバーなしの HTTPS の API が作れる。API Gateway は **ルート（メソッド＋パス）→ 統合 → バックエンド**。ステージごとに公開する。
- **HTTP API**：安い・速い・JWT 認証・CORS がかんたん。**REST API**：**API キー＋使用量プラン**・**キャッシュ**・**WAF**・**リクエストの検証**・**プライベート API**・エッジ最適化。問題文の「必要な機能」で選ぶ。
- API Gateway の **統合タイムアウト**：HTTP API は **最大 30 秒**、REST API は **既定 29 秒**（執筆時点では、リージョン・プライベートの REST API は申請で延長できる）。長い処理は **非同期**（SQS に入れてすぐ返す・Step Functions など）にする。
- Lambda を HTTPS で公開するもう 1 つの方法が **Lambda 関数 URL**（シンプル・追加料金なし。ルート・使用量プランなどはない）。
- **4xx はクライアント、5xx はサーバー**。API Gateway の 5xx の原因は、関数のログ（**CloudWatch Logs**）や、API Gateway の **アクセスログ**・**実行ログ**（REST API）で調べる。

[← 04 DynamoDB に保存しよう](04-dynamodb.md) ｜ [目次](../README.md) ｜ [次へ：06 ブラウザから使う →](06-cors-throttling.md)
