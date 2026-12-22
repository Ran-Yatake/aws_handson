# 04 DynamoDB に保存しよう（実行ロール）

[← 03 はじめての Lambda 関数](03-first-lambda.md) ｜ [目次](../README.md) ｜ [次へ：05 API Gateway で Web API にしよう →](05-api-gateway.md)

## この章のゴール

- DynamoDB のテーブル `sorairo-notices` を、**パーティションキー** `noticeId`・**オンデマンド** で作った
- お知らせ API の関数 `sorairo-notices-api` を作り、テストイベントで **一覧・投稿・削除** ができた
- 「権限がない」エラーを自分で起こし、**実行ロール** に **最小権限** のポリシーを付けて直した
- **実行ロール** と **リソースベースのポリシー** の違いを説明できる
- **Scan と Query**、**オンデマンドとプロビジョンド** の違いを説明できる

---

## 1. DynamoDB とは

**Amazon DynamoDB** は、AWS が管理する **NoSQL** の データベースです。サーバーを用意する必要がなく、**キーを指定して 1 件を読み書きする** のがとても速いのが特徴です。

| | リレーショナル DB（RDS など） | DynamoDB |
|---|---|---|
| データの形 | 表（列が決まっている）。SQL で結合・集計 | **項目**（JSON のような属性の集まり）。決まっているのは **キーだけ** |
| 得意なこと | 複雑な検索・集計・テーブルの結合 | **キーを指定した読み書き**（件数が増えても速さが変わりにくい） |
| サーバー | インスタンスを選ぶ（時間課金） | **なし**（オンデマンドなら使った分だけ） |
| 可用性 | マルチ AZ は設定で | リージョンの **複数の AZ に自動で保存** |

入門編「[EC2 と RDS で 2 層構成の Web アプリを作ろう](../../rds-two-tier/README.md)」の RDS と比べながら読むと、違いがよくわかります。

![DynamoDB のテーブル](../images/dynamodb-table.svg)

| 言葉 | 意味 | この教材では |
|---|---|---|
| **テーブル** | 項目の入れ物 | `sorairo-notices` |
| **項目**（Item） | 1 件のデータ | お知らせ 1 件 |
| **属性**（Attribute） | 項目の中の 1 つの値 | `title`・`body`・`author`・`category`・`createdAt` |
| **パーティションキー** | 項目を見分ける ID。値のハッシュで、保存する場所（パーティション）が決まる | `noticeId`（文字列） |
| **ソートキー**（任意） | パーティションキーと組み合わせて使う 2 つ目のキー。範囲での検索・並べ替えに使う | 使わない（09 章の発展課題） |

## 2. テーブルを作る

1. コンソールの検索欄で `DynamoDB` を開きます（リージョンは **東京**）。
2. 左のメニューの **テーブル** → **テーブルの作成**（Create table）を押します。
3. 次のように入力します。

| 項目 | 入力・選択する値 |
|---|---|
| テーブル名 | `sorairo-notices` |
| パーティションキー | `noticeId`、型は **文字列**（String） |
| ソートキー | 空のまま |
| テーブル設定 | **デフォルト設定**（Default settings） |

4. 画面の下の **デフォルトのテーブル設定** の一覧で、**キャパシティモード**（読み込み/書き込みキャパシティの設定）が **オンデマンド**（On-demand）になっていることを確かめます。違っていたら、**設定をカスタマイズ** を選び、**オンデマンド** を選びます。
5. **テーブルの作成** を押します。数十秒で **ステータス** が **アクティブ**（Active）になります。

> [!NOTE]
> **オンデマンド** は、読み書きした回数だけ課金されるモードで、**どれくらい使うかの見積もりが要りません**。もう 1 つの **プロビジョンド** は、1 秒あたりの読み書きの量（**RCU・WCU**）を先に決めて、時間で課金されるモードです。使う量が安定していて予測できるなら、プロビジョンド（＋ Auto Scaling）のほうが安くなることがあります（9 節）。

### 項目を 1 件、手で入れてみる

1. テーブル `sorairo-notices` を開き、右上の **テーブルアイテムの探索**（Explore table items）を押します。
2. **項目を作成**（Create item）を押し、**JSON ビュー** に切り替えます。**DynamoDB JSON の表示** はオフにして、次を貼り付けます。

```json
{
  "noticeId": "manual-0001",
  "title": "手で入れたお知らせ",
  "body": "DynamoDB のコンソールから入れました。",
  "author": "IT 係",
  "category": "お知らせ",
  "createdAt": "2026-12-22T08:00:00+09:00"
}
```

3. **項目を作成** を押します。一覧に 1 件表示されれば OK です。

> [!TIP]
> **DynamoDB JSON の表示** をオンにすると、`{"title": {"S": "手で入れたお知らせ"}}` のように、値ごとに **型**（`S` は文字列、`N` は数値）が付いた形で表示されます。これが DynamoDB の内部の形で、CLI でもこの形で表示されます（10 節）。

### テーブルの ARN を控える

テーブルの **概要**（Overview）タブ → **一般的な情報** の **Amazon リソースネーム (ARN)** をコピーして、メモ帳に貼っておきます（6 節で使います）。

```text
arn:aws:dynamodb:ap-northeast-1:123456789012:table/sorairo-notices
```

`123456789012` の部分は、**あなたのアカウント ID** になっています。

## 3. お知らせ API の関数を作る

03 章と同じ手順で、2 つ目の関数を作ります。

1. **Lambda** → **関数の作成** で、次のように作ります（種類を聞かれたら **イベント関数**）。

| 項目 | 入力・選択する値 |
|---|---|
| 作成の方法 | **一から作成** |
| 関数名 | `sorairo-notices-api` |
| ランタイム | **Python 3.13**（3.12 以降なら可） |
| アーキテクチャ | **x86_64** |
| 実行ロール | **基本的な Lambda アクセス権限で新しいロールを作成** |

2. **コード** タブで、ひな形を消して [`lambda/notices/lambda_function.py`](../lambda/notices/lambda_function.py) の中身を **すべて貼り付け**、**Deploy** を押します。
3. **設定** → **一般設定** → **編集** で、**メモリ 256 MB**・**タイムアウト 0 分 10 秒** にして保存します。
4. **設定** → **環境変数** → **編集** で、次の 3 つを追加して保存します。

| キー | 値 |
|---|---|
| `TABLE_NAME` | `sorairo-notices` |
| `CLUB_NAME` | `そらいろクラブ` |
| `MAX_NOTICES` | `50` |

5. 03 章と同じように、ロググループ `/aws/lambda/sorairo-notices-api` の保存期間を **1 週間** にしておきます（ロググループは、関数を 1 回動かすと作られます。7 節のあとで行っても構いません）。

> [!NOTE]
> テーブル名をコードに直接書かず、**環境変数** `TABLE_NAME` で渡しているのがポイントです。07 章の CDK 版では、**同じコード** に別のテーブル名（`serverless-api-basics-notices`）を渡して動かします。

## 4. テストする → わざと失敗する

この関数は、API Gateway から呼ばれることを想定しています。API Gateway は、リクエストを **決まった形のイベント**（**ペイロード形式 2.0**）にして関数に渡します。まだ API Gateway はないので、その形をまねた **テストイベント** で動かします。

1. **テスト** タブで、新しいイベント `list-notices` を作ります。中身は [`samples/events/list-notices.json`](../samples/events/list-notices.json) です。

```json
{
  "version": "2.0",
  "routeKey": "GET /notices",
  "rawPath": "/notices",
  ...
}
```

2. **テスト** を押します。関数は **成功** しますが、戻り値は次のようになります。

```json
{
  "statusCode": 500,
  "headers": { "Content-Type": "application/json; charset=utf-8" },
  "body": "{\"error\": \"データベースの操作に失敗しました\", \"code\": \"AccessDeniedException\"}"
}
```

`AccessDeniedException`（アクセスが拒否されました）が起きています。**ログ出力**（または CloudWatch Logs）を見ると、次のような行があるはずです。

```text
{"msg": "DynamoDB のエラー", "code": "AccessDeniedException", "detail": "An error occurred (AccessDeniedException) when calling the Scan operation: User: arn:aws:sts::123456789012:assumed-role/sorairo-notices-api-role-xxxxxxxx/sorairo-notices-api is not authorized to perform: dynamodb:Scan on resource: arn:aws:dynamodb:ap-northeast-1:123456789012:table/sorairo-notices because no identity-based policy allows the dynamodb:Scan action"}
```

> [!IMPORTANT]
> このエラーメッセージには、原因がすべて書いてあります。
> - **だれが**：`assumed-role/sorairo-notices-api-role-xxxxxxxx`（関数の **実行ロール**）
> - **何をしようとして**：`dynamodb:Scan`
> - **どこに**：`table/sorairo-notices`
> - **なぜダメか**：`no identity-based policy allows`（その操作を許可するポリシーがない）
>
> 03 章で見たとおり、「基本的な Lambda アクセス権限」のロールには **ログを書く権限しかない** からです。権限のエラーは、まず **この 4 つ** を読みましょう。

## 5. 実行ロールとは

![実行ロールとリソースベースのポリシー](../images/execution-role.svg)

**実行ロール** は、Lambda 関数が **AWS のほかのサービスを使うときの身分証** です。関数が動くとき、Lambda はこのロールを **引き受け**（AssumeRole）、**自動で入れ替わる一時的な認証情報** を関数に渡します。boto3 は、その認証情報を自動で使います。だから、**コードにアクセスキーを書く必要がありません**。

IAM ロールには、2 種類のポリシーがあります。

| ポリシー | 決めること | sorairo-notices-api のロールでは |
|---|---|---|
| **信頼ポリシー** | **だれが** このロールを引き受けてよいか | `lambda.amazonaws.com`（Lambda のサービス） |
| **許可ポリシー** | このロールで **何をしてよいか** | ① `AWSLambdaBasicExecutionRole` 相当（ログを書く）、② これから付ける `sorairo-notices-dynamodb` |

もう 1 つ、似ているけれど別のものに **リソースベースのポリシー** があります。これは **Lambda 関数の側** に付けるポリシーで、「**だれがこの関数を呼んでよいか**」を決めます（05 章で API Gateway をつなぐと、自動で付きます）。

| | 実行ロール | リソースベースのポリシー |
|---|---|---|
| 向き | 関数 → ほかのサービス（**関数が何をできるか**） | ほかのサービス → 関数（**だれが関数を呼べるか**） |
| 例 | DynamoDB を読み書きする、ログを書く | API Gateway・S3・EventBridge から呼ばれる |
| 見る場所 | **設定** → **アクセス権限** → **実行ロール** | **設定** → **アクセス権限** → **リソースベースのポリシーステートメント** |

## 6. 実行ロールに、テーブルの権限を付ける（最小権限）

「DynamoDB の全部の権限」（`AmazonDynamoDBFullAccess` など）を付ければ簡単ですが、それでは **ほかのテーブルも消せてしまいます**。この関数が使う **4 つの操作** だけを、**このテーブルにだけ** 許可します。

1. 関数の **設定** → **アクセス権限** → **実行ロール** のロール名（`sorairo-notices-api-role-xxxxxxxx`）を押します。IAM のロールの画面が開きます。
2. **許可**（Permissions）タブ → **許可を追加**（Add permissions）→ **インラインポリシーを作成**（Create inline policy）を押します。
3. **JSON** に切り替え、[`samples/policies/sorairo-notices-dynamodb.json`](../samples/policies/sorairo-notices-dynamodb.json) の中身を貼り付けます。
4. `Resource` の ARN を、2 節で控えた **自分のテーブルの ARN** に書き換えます（`123456789012` のままでは動きません）。

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "NoticesTableReadWrite",
      "Effect": "Allow",
      "Action": [
        "dynamodb:Scan",
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:DeleteItem"
      ],
      "Resource": "arn:aws:dynamodb:ap-northeast-1:123456789012:table/sorairo-notices"
    }
  ]
}
```

5. **次へ** を押し、ポリシー名に `sorairo-notices-dynamodb` と入れて **ポリシーの作成** を押します。
6. ロールの **許可ポリシー** に、最初からあるポリシー（`AWSLambdaBasicExecutionRole-…`）と `sorairo-notices-dynamodb` の 2 つが並んでいることを確かめます。

> [!NOTE]
> `GetItem` はこの関数では使っていませんが、09 章の発展課題（1 件だけ読む `GET /notices/{noticeId}`）で使うので入れています。「使わない権限は付けない」をもっと厳しく守るなら、外しても構いません。

## 7. もう一度テストする

権限は、数秒〜十数秒で反映されます。Lambda の画面に戻って、テストイベントを順に作って試しましょう。

| テストイベント | ファイル | 期待される `statusCode` | 何を確かめるか |
|---|---|---|---|
| `list-notices` | [`list-notices.json`](../samples/events/list-notices.json) | **200** | 2 節で手で入れた 1 件が `items` に入っている |
| `post-notice` | [`post-notice.json`](../samples/events/post-notice.json) | **201** | 投稿できる。`noticeId` と `createdAt` が付いて返る |
| `post-notice-invalid` | [`post-notice-invalid.json`](../samples/events/post-notice-invalid.json) | **400** | タイトルが空なので `"title は必須です"` |
| `delete-notice` | [`delete-notice.json`](../samples/events/delete-notice.json) | **404** | `no-such-id` はないので「見つかりません」 |

最後に、`list-notices` をもう一度テストし、**2 件** になっていることを確かめます。DynamoDB の **テーブルアイテムの探索** でも、投稿したお知らせが見えるはずです。

> [!TIP]
> `delete-notice` の `noticeId`（2 か所）を、投稿で返ってきた ID（例：`20261222-153000-a1b2c3`）に書き換えてテストすると、**200** で削除できます。

## 8. コードを読む（boto3 で読み書きする）

[`lambda/notices/lambda_function.py`](../lambda/notices/lambda_function.py) の大事なところを見ていきます。

### ① ルートで処理を分ける

```python
ROUTES = {
    "GET /notices": list_notices,
    "POST /notices": create_notice,
    "DELETE /notices/{noticeId}": delete_notice,
}
handler = ROUTES.get(event.get("routeKey", ""))
```

API Gateway（HTTP API）は、イベントの `routeKey` に「**メソッド ＋ パス**」を入れて渡します。1 つの関数で、3 つの処理を分けています。

### ② テーブルは 1 回だけ作って使い回す

```python
_table = None
def get_table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _table
```

03 章の「ハンドラの外で 1 回だけ」の考え方です。

### ③ 書き込みは「条件付き」

```python
get_table().put_item(Item=notice, ConditionExpression="attribute_not_exists(noticeId)")
get_table().delete_item(Key={"noticeId": notice_id}, ConditionExpression="attribute_exists(noticeId)")
```

- `put_item` は、同じキーの項目があると **上書き** してしまいます。`attribute_not_exists` で「まだないときだけ書く」にしています。
- `delete_item` は、ない項目を消しても **エラーになりません**。`attribute_exists` で「あるときだけ消す」にして、なければ `ConditionalCheckFailedException` → **404** を返しています。

### ④ 一覧は Scan（学習用）

```python
page = get_table().scan(**kwargs)   # テーブル全体を読む（1 回で最大 1 MB まで）
...
if "LastEvaluatedKey" not in page:  # 続きがあれば、もう一度読む
    break
```

### ⑤ エラーをステータスコードに変える

| 起きたこと | 返すステータスコード |
|---|---|
| 入力の間違い（`ValueError`） | **400** |
| 消す項目がない | **404** |
| DynamoDB のエラー（`ClientError`：権限がない・テーブルがない など） | **500**（エラーの種類 `code` だけを返す） |

> [!WARNING]
> エラーの種類（`AccessDeniedException` など）を返事に入れているのは、**学習用の簡略化**（原因を見つけやすくするため）です。本番では、内部のエラーの中身を外に返さず、「時間をおいて試してください」などの一般的なメッセージにして、くわしくは **ログ** で調べます。

## 9. Scan と Query、オンデマンドとプロビジョンド

### Scan と Query

| | Scan | Query | GetItem |
|---|---|---|---|
| 読むもの | **テーブル全体**（1 回で最大 1 MB、続きはページ送り） | **パーティションキーが一致する項目**（ソートキーで範囲も） | キーで指定した **1 件** |
| 速さ・費用 | 件数が増えると **遅く・高く** なる（読んだ量だけ課金） | 必要な分だけ読むので速い・安い | いちばん速い |
| この教材 | 一覧（お知らせは多くても数百件なので学習用に使う） | 使わない（09 章の発展課題） | 使わない（09 章の発展課題） |

お知らせが何万件にもなったら、「`category` ごとに新しい順に 20 件」のような読み方を **Query** でできるように、**グローバルセカンダリインデックス（GSI）** を作ります（09 章）。**DynamoDB は「どう読むか」から先にキーを決める** のがコツです。

### キャパシティモード

| | オンデマンド | プロビジョンド |
|---|---|---|
| 決めること | なし | 1 秒あたりの読み込み（**RCU**）・書き込み（**WCU**）の量 |
| 課金 | 読み書きした **回数** ＋ 保存容量 | 決めた量 × **時間** ＋ 保存容量（使わなくても課金） |
| 向いている | 使う量が **読めない**・波が大きい・新しいシステム | 使う量が **安定** していて予測できる（Auto Scaling も使える） |
| 決めた量を超えると | 自動で受け付ける（急な増加には上限あり） | **スロットリング**（`ProvisionedThroughputExceededException`） |

## 10. （確認用）CLI で確かめる

テーブルの設定（PowerShell・bash 共通）：

```bash
aws dynamodb describe-table --table-name sorairo-notices --query 'Table.[TableStatus,BillingModeSummary.BillingMode,KeySchema[0].AttributeName]'
```

`ACTIVE`・`PAY_PER_REQUEST`（オンデマンド）・`noticeId` と表示されれば OK です。項目の一覧：

```bash
aws dynamodb scan --table-name sorairo-notices --query 'Items[].[noticeId.S,title.S]' --output table
```

実行ロールに付いているインラインポリシー：

```bash
aws iam list-role-policies --role-name <実行ロールの名前>
```

`<実行ロールの名前>` は、`sorairo-notices-api-role-xxxxxxxx` に置き換えます。`sorairo-notices-dynamodb` が表示されれば OK です。

---

## ✅ チェックリスト

- [ ] テーブル `sorairo-notices`（パーティションキー `noticeId`・オンデマンド）が **アクティブ** になった
- [ ] 関数 `sorairo-notices-api` を作り、メモリ 256 MB・タイムアウト 10 秒・環境変数 3 つを設定した
- [ ] 権限がないときの `AccessDeniedException` を見て、「だれが・何を・どこに・なぜ」を読み取れた
- [ ] 実行ロールに、4 つの操作だけを許可する `sorairo-notices-dynamodb` を付けた
- [ ] テストイベントで 200・201・400・404 を確かめた
- [ ] 実行ロールとリソースベースのポリシーの違いを説明できる

## 💡 考えてみよう

- インラインポリシーの `Resource` を `"*"`（すべて）にすると、何が困るでしょうか。
- お知らせが 10 万件になったとき、「一覧」を Scan のままにすると、何が起きるでしょうか。

<details>
<summary>解答例</summary>

- この関数が、**アカウントの中のすべてのテーブル** を読み書き・削除できてしまいます。コードの間違い（たとえばテーブル名の設定ミス）や、関数が悪用されたとき（入力のチェックの漏れなど）に、**ほかのシステムのデータまで消える** おそれがあります。権限を「このテーブルに・この 4 つの操作だけ」にしておけば、被害を小さくできます（**最小権限の原則**、**影響範囲（blast radius）を小さくする**）。
- 一覧を出すたびに **10 万件ぶん（数十 MB）を全部読む** ことになり、**時間がかかり**（API Gateway の 30 秒を超えることも）、**読んだ量だけ費用がかかり** ます。画面に出すのは新しい 50 件だけなのに、残りは捨てているのでむだです。**GSI** を作って「新しい順に 50 件」を **Query** で読む、**ページ送り**（`Limit` と `LastEvaluatedKey`）にする、などの対策をします。

</details>

## 📝 SAA 試験のポイント

- Lambda から AWS のサービスを使うときは **実行ロール**（一時的な認証情報）。**アクセスキーをコードや環境変数に入れない**。
- **実行ロール**（関数が何をできるか）と **リソースベースのポリシー**（だれが関数を呼べるか）は別物。S3・API Gateway・SNS などから呼ばれるには、リソースベースのポリシーが必要（コンソールでトリガーを付けると自動で付く）。
- DynamoDB は **サーバーレスの NoSQL**。**パーティションキー**（＋任意の **ソートキー**）で設計し、**Query / GetItem** で読むのが基本。**Scan は全件を読むので大きなテーブルでは避ける**。別の読み方が必要なら **GSI**（あとから追加できる）／**LSI**（作成時だけ）。
- キャパシティは **オンデマンド**（予測できない・波がある）と **プロビジョンド**（安定・予測できる。**Auto Scaling**・リザーブドキャパシティで安く）。
- DynamoDB は **複数の AZ に自動で複製**。読み込みは既定で **結果整合性**（強い整合性も選べる）。マイクロ秒の読み込みには **DAX**、自動で期限切れの項目を消すには **TTL**、変更を流すには **DynamoDB Streams**、複数リージョンには **グローバルテーブル**。

[← 03 はじめての Lambda 関数](03-first-lambda.md) ｜ [目次](../README.md) ｜ [次へ：05 API Gateway で Web API にしよう →](05-api-gateway.md)
