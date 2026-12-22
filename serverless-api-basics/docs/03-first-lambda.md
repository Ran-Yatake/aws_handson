# 03 はじめての Lambda 関数

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 DynamoDB に保存しよう →](04-dynamodb.md)

## この章のゴール

- コンソールで Lambda 関数 `sorairo-hello` を作り、**テストイベント** で動かせた
- **ハンドラ・イベント・コンテキスト** の意味を説明できる
- **CloudWatch Logs** でログを見て、**REPORT 行**（実行時間・メモリ）を読める
- **環境変数・タイムアウト・メモリ** を変えると、何が変わるかを確かめた
- **コールドスタート** と **ウォームスタート** の違いを、自分の目で確かめた

---

## 1. Lambda の基本の言葉

![Lambda 関数の主な設定](../images/lambda-settings.svg)

| 言葉 | 意味 | この章では |
|---|---|---|
| **関数** | Lambda に置くプログラムのまとまり（名前と設定とコード） | `sorairo-hello` |
| **ランタイム** | コードを動かす言語の環境 | **Python 3.13** |
| **ハンドラ** | 呼ばれたときに最初に実行される関数。`ファイル名.関数名` で指定する | `lambda_function.lambda_handler` |
| **イベント**（`event`） | 呼び出したときに渡されるデータ（JSON） | `{"name": "はると"}` |
| **コンテキスト**（`context`） | 実行の情報（リクエスト ID・残り時間・メモリの設定など） | `context.aws_request_id` など |
| **実行環境** | 関数を動かす小さな入れ物。しばらく再利用される | 9 節で観察する |
| **実行ロール** | 関数が AWS のほかのサービスを使うための権限（IAM ロール） | ログを書く権限だけ（04 章で増やす） |

ハンドラは、次のような形の Python の関数です。

```python
def lambda_handler(event, context):
    # event：呼び出し元から渡されたデータ
    # context：実行の情報
    return {"message": "こんにちは"}   # 戻り値が、呼び出し元への返事になる
```

## 2. 関数を作る

1. コンソールの上の検索欄に `Lambda` と入力し、**Lambda** を開きます。右上のリージョンが **東京** であることを確かめます。
2. **関数の作成**（Create function）を押します。
3. 次のように入力・選択します。

| 項目 | 入力・選択する値 |
|---|---|
| 作成の方法 | **一から作成**（Author from scratch） |
| 関数名 | `sorairo-hello` |
| ランタイム | **Python 3.13** |
| アーキテクチャ | **x86_64** |
| 実行ロール（**デフォルトの実行ロールの変更** を開く） | **基本的な Lambda アクセス権限で新しいロールを作成**（Create a new role with basic Lambda permissions） |

4. **関数の作成** を押します。数秒で関数の画面が開きます。

> [!NOTE]
> **関数の種類を聞かれたら**：執筆時点のコンソールでは、Lambda に **イベント関数（Event function）** と **Web 関数（Web function）** などの種類があります（01 章の NOTE）。種類を選ぶ画面や項目が表示されたら、**イベント関数** を選んでください。Web 関数は Node.js の Web サーバーを動かすためのもので、この教材では使いません。

> [!TIP]
> **ランタイムの一覧** に Python 3.13 がない・もっと新しい Python（3.14 など）が既定で選ばれている場合は、**Python 3.12 以降** ならどれでも構いません（この教材のコードは、標準ライブラリと boto3 だけを使っています）。**Python 3.11 以前は選ばないでください**（古い Amazon Linux 2 ベースのため）。

> [!NOTE]
> 「基本的な Lambda アクセス権限」で作られるロールは、`sorairo-hello-role-xxxxxxxx` のような名前で、**CloudWatch Logs にログを書く権限だけ** を持っています。関数の **設定**（Configuration）タブ → **アクセス権限**（Permissions）→ **実行ロール** のロール名を押すと、IAM の画面で中身を見られます。くわしくは 04 章で扱います。

## 3. コードを貼り付けてデプロイする

1. 関数の画面の **コード**（Code）タブを開きます。**コードソース** に `lambda_function.py` が開いていて、ひな形のコードが入っています。
2. ひな形のコードを **すべて消し**、この教材の [`lambda/hello/lambda_function.py`](../lambda/hello/lambda_function.py) の中身を **すべて貼り付けます**。
3. コードエディタの左の **Deploy**（デプロイ）ボタンを押します。「関数 sorairo-hello が正常に更新されました」のような表示が出れば OK です。

> [!IMPORTANT]
> コードを書き換えたら、**必ず Deploy を押してください**。押さないと、テストしても **古いコード** が動きます（「直したのに直らない」のいちばん多い原因です）。

コードのポイントを見ておきましょう。

```python
# ★ ここ（ハンドラの外）は、実行環境が作られたとき（コールドスタート）に 1 回だけ動く
ENV_ID = uuid.uuid4().hex[:8]  # この実行環境の目印（再利用されると同じ値になる）
_invocations = 0

def lambda_handler(event, context):
    global _invocations
    _invocations += 1
    cold_start = _invocations == 1  # この実行環境で 1 回目なら、コールドスタート
    club = os.environ.get("CLUB_NAME", "そらいろクラブ")   # 環境変数（6 節）
    ...
    sleep_seconds = float(event.get("sleepSeconds", 0))  # タイムアウトの実験（7 節）
```

- **ハンドラの外** のコードは、実行環境が作られたときに **1 回だけ** 動きます。**ハンドラの中** は、呼ばれるたびに動きます。
- `print` で出した内容は、**CloudWatch Logs** に送られます。

## 4. テストイベントで動かす

Lambda 関数は、ふつうは API Gateway などから呼ばれますが、コンソールの **テスト** で、自分で作ったイベントを渡して動かせます。

1. **テスト**（Test）タブを開きます。
2. **新しいイベントを作成** を選び、次のように入力します。
   - イベント名：`hello`
   - イベント JSON：[`samples/events/hello.json`](../samples/events/hello.json) の中身

```json
{
  "name": "はると"
}
```

3. **保存**（Save）を押し、**テスト**（Test）を押します。
4. **実行中の関数: 成功**（Executing function: succeeded）と表示されたら、**詳細** を開きます。次のような結果が表示されます。

```json
{
  "message": "はると さん、そらいろクラブ へようこそ！",
  "coldStart": true,
  "envId": "3f9c2a1b",
  "invocationsInThisEnv": 1,
  "secondsSinceInit": 0.0,
  "remainingTimeMs": 2996,
  "memoryLimitMb": 128
}
```

5. もう一度 **テスト** を押します。今度は `"coldStart": false`、`"invocationsInThisEnv": 2` になり、`envId` は **同じ** はずです（9 節でくわしく見ます）。

画面の下の **ログ出力** には、次のような行があります。

```text
START RequestId: 0b1c… Version: $LATEST
{"msg": "hello が呼ばれました", "coldStart": true, "envId": "3f9c2a1b", ...}
END RequestId: 0b1c…
REPORT RequestId: 0b1c…  Duration: 1.85 ms  Billed Duration: 98 ms  Memory Size: 128 MB  Max Memory Used: 36 MB  Init Duration: 95.40 ms
```

| REPORT 行の項目 | 意味 |
|---|---|
| **Duration** | ハンドラの実行にかかった時間 |
| **Billed Duration** | 課金の対象になった時間（ミリ秒単位で切り上げ）。執筆時点では、コールドスタートの **初期化の時間も含まれる** |
| **Memory Size** | 設定したメモリ |
| **Max Memory Used** | 実際に使ったメモリの最大値 |
| **Init Duration** | 初期化（ハンドラの外のコードなど）にかかった時間。**コールドスタートのときだけ** 表示される |

> [!NOTE]
> 料金は「**実行時間 × メモリ**（GB 秒）」と「**リクエスト数**」で決まります。課金の細かいルール（初期化の時間の扱いなど）は変わることがあるので、[AWS Lambda の料金](https://aws.amazon.com/lambda/pricing/) で確認してください。

## 5. CloudWatch Logs でログを見る

テストの画面のログは、その場限りの表示です。ログは **CloudWatch Logs** に保存されています。

1. 関数の画面の **モニタリング**（Monitor）タブ → **CloudWatch Logs を表示**（View CloudWatch logs）を押します。
2. ロググループ `/aws/lambda/sorairo-hello` が開きます。**ログストリーム**（実行環境ごとに 1 つ）を開くと、START・自分の `print`・END・REPORT の行が並んでいます。

> [!TIP]
> **ロググループ** は「関数ごとのログの入れ物」、**ログストリーム** は「その中の、実行環境ごとのログのファイル」のようなものです。実行環境が新しく作られると、ログストリームも新しくできます。

### 保存期間を 1 週間にする

ロググループは、**既定では保存期間が「失効しない」（Never expire）** になっていて、ログがずっと残り、少しずつ費用がかかります。

1. CloudWatch の左のメニュー → **ログ** → **ロググループ** で `/aws/lambda/sorairo-hello` にチェックを付けます。
2. **アクション** → **保持設定を編集**（Edit retention setting）を押し、**1 週間（7 日）** を選んで保存します。

> [!NOTE]
> 関数を削除しても、**ロググループは自動では消えません**。08 章で手で削除します（07 章の CDK 版では、保存期間 1 週間のロググループを自分で作り、`cdk destroy` で一緒に消えるようにしています）。

## 6. 環境変数で設定を変える

コードを書き換えずに設定を変えたいときは、**環境変数** を使います。

1. **設定**（Configuration）タブ → **環境変数**（Environment variables）→ **編集** → **環境変数の追加** を押します。
2. キー `CLUB_NAME`、値 `そらいろクラブ（あおば町）` を入れて **保存** します。
3. **テスト** タブで、もう一度 `hello` のイベントでテストします。`message` が `はると さん、そらいろクラブ（あおば町） へようこそ！` に変わります。

> [!WARNING]
> 環境変数は、関数の設定を見られる人には **だれでも読めます**。**パスワードや API キーなどの秘密の情報を、そのまま環境変数に入れない** でください。本番では **AWS Secrets Manager** や **Systems Manager パラメータストア** に保存し、関数から読み出します。

## 7. タイムアウトの実験

Lambda 関数には **タイムアウト**（これ以上かかったら打ち切る時間）があり、**既定は 3 秒** です。

1. **テスト** タブで、新しいイベント `hello-sleep` を作ります。中身は [`samples/events/hello-sleep.json`](../samples/events/hello-sleep.json) です（5 秒待つ指示）。

```json
{
  "name": "はると",
  "sleepSeconds": 5
}
```

2. **テスト** を押します。**失敗** になり、次のようなエラーが表示されます。

```text
{
  "errorType": "Sandbox.Timedout",
  "errorMessage": "RequestId: 7a2e… Error: Task timed out after 3.00 seconds"
}
```

3. **設定** タブ → **一般設定**（General configuration）→ **編集** で、**タイムアウト** を **0 分 10 秒** にして **保存** します。
4. もう一度 `hello-sleep` でテストすると、約 5 秒で **成功** します。REPORT 行の **Duration** が 5000 ms 前後になっていることを確かめましょう。

> [!IMPORTANT]
> タイムアウトの **上限は 30 分**（1,800 秒）です（**執筆時点**。2026 年 11 月に 15 分から引き上げられました）。ただし、API Gateway の裏で動く関数は、API Gateway の **統合タイムアウト（HTTP API は 30 秒）** より長く待っても意味がありません。API の関数は **数秒で返す** ように作り、タイムアウトも短め（この教材では 10 秒）にします。タイムアウトを長くしすぎると、**おかしな処理が長く動き続けて課金される** ことにもなります。

## 8. メモリを変えると何が変わるか

Lambda では **メモリ（128 MB〜10,240 MB）** だけを選びます。**CPU の性能はメモリに比例** して割り当てられます（1,769 MB でおよそ 1 vCPU 分）。

1. **一般設定** → **編集** で、**メモリ** を **512 MB** にして保存します。
2. `hello` でテストし、REPORT 行の **Memory Size**・**Max Memory Used**・**Duration** を見ます。
3. 128 MB のときと比べてみましょう。この関数はとても軽いので、**Duration はほとんど変わらず**、**Max Memory Used も 40 MB 前後のまま** のはずです。
4. 確かめたら、メモリを **128 MB** に戻します。

> [!TIP]
> **メモリを増やすと 1 ミリ秒あたりの料金は上がりますが、CPU も増えて速く終わる** ので、計算の多い関数では **合計の費用がほとんど変わらない（むしろ下がる）** こともあります。逆に、この関数のように軽い処理や、ほかのサービスの返事を待っている時間が長い処理では、メモリを増やしても速くならず、高くなるだけです。どのくらいが最適かは、**AWS Lambda Power Tuning**（オープンソースの道具）や **AWS Compute Optimizer** で調べられます。

## 9. コールドスタートを観察する

![コールドスタートとウォームスタート](../images/lambda-lifecycle.svg)

Lambda は、呼ばれたときに **実行環境** がなければ新しく作ります（**コールドスタート**）。そのあと、しばらくは同じ実行環境を **再利用** します（**ウォームスタート**）。

1. `hello` で **3 回続けて** テストし、毎回の `coldStart`・`envId`・`invocationsInThisEnv` を表にしてみましょう。
2. 次に、**設定を変えます**（例：環境変数 `CLUB_NAME` の値を変えて保存）。
3. もう一度テストすると、`coldStart` が `true` に戻り、`envId` が **新しい値** になり、REPORT 行に **Init Duration** が出ます。

| 回 | coldStart | envId | Init Duration |
|---|---|---|---|
| 1 回目 | true | 3f9c2a1b | あり |
| 2 回目 | false | 3f9c2a1b | なし |
| 3 回目 | false | 3f9c2a1b | なし |
| 設定を変えた後 | true | 8d07e4c2（新しい） | あり |

> [!NOTE]
> 設定やコードを変えると、古い実行環境は使われなくなり、次の呼び出しは必ずコールドスタートになります。また、**しばらく呼ばれない** と、実行環境は片付けられます（どのくらいで片付けられるかは決まっていません）。**同時に** 2 つ呼ばれたときも、2 つ目の実行環境が新しく作られます（06 章で観察します）。

> [!TIP]
> コールドスタートを短くするコツは、**パッケージを小さくする**、**ハンドラの外で重い準備を 1 回だけする**（boto3 のクライアントを作るなど）、**メモリを増やす**（初期化も速くなる）です。どうしても避けたいときは、**プロビジョンド同時実行**（あらかじめ実行環境を温めておく。時間課金）や、Java などでは **SnapStart** を使います。

## 10. （確認用）CLI で呼び出す

コンソールで作った関数は、CLI でも呼べます。`serverless-api-basics` フォルダで実行します。

**bash（Mac / Linux / CloudShell）**

```bash
aws lambda invoke --function-name sorairo-hello --payload fileb://samples/events/hello.json out.json
cat out.json
```

**PowerShell**

```powershell
aws lambda invoke --function-name sorairo-hello --payload fileb://samples/events/hello.json out.json
Get-Content out.json -Encoding UTF8
```

`"StatusCode": 200` と表示され、`out.json` に関数の戻り値が入ります。関数の設定は次のコマンドで確かめられます（PowerShell・bash 共通）。

```bash
aws lambda get-function-configuration --function-name sorairo-hello --query '[Runtime,Handler,MemorySize,Timeout,Environment.Variables]'
```

> [!NOTE]
> CloudShell で実行する場合は、`samples/events/hello.json` を CloudShell にアップロードするか、`--payload fileb://` の代わりに `--cli-binary-format raw-in-base64-out --payload '{"name":"はると"}'` のように直接書いてください。`out.json` は確認が終わったら消して構いません。

---

## ✅ チェックリスト

- [ ] `sorairo-hello` を作り、`hello` のテストイベントで成功した
- [ ] REPORT 行の **Duration・Billed Duration・Max Memory Used・Init Duration** の意味を言える
- [ ] ロググループ `/aws/lambda/sorairo-hello` を開き、保存期間を **1 週間** にした
- [ ] 環境変数 `CLUB_NAME` を変えると、コードを変えずに結果が変わった
- [ ] タイムアウト 3 秒で `hello-sleep` が失敗し、10 秒にすると成功した
- [ ] コールドスタートとウォームスタートで、`coldStart`・`envId`・`Init Duration` がどう変わるかを確かめた

## 💡 考えてみよう

- 次の 2 つの書き方では、どちらが速いでしょうか。理由も考えてみましょう。
  - A：ハンドラの **中** で `boto3.resource("dynamodb")` を毎回作る
  - B：ハンドラの **外** で 1 回だけ作り、ハンドラの中では使い回す
- `hello-sleep` を、タイムアウト 10 秒・メモリ 128 MB と、タイムアウト 10 秒・メモリ 1,024 MB で動かしたら、**Billed Duration** と **費用** はどう変わるでしょうか。

<details>
<summary>解答例</summary>

- **B** です。ハンドラの外のコードは、実行環境が作られたとき（コールドスタート）に 1 回だけ動き、ウォームスタートでは飛ばされます。boto3 のクライアントやリソースを作るのには数十〜数百ミリ秒かかることがあるので、毎回作る A は、**すべての呼び出しが遅くなります**。04 章のお知らせ API の関数も、テーブルを 1 回だけ作って使い回しています（`get_table()`）。
- どちらも **約 5 秒待つだけ** なので、Billed Duration は **ほぼ同じ（約 5,000 ms）** です。料金は「時間 × メモリ」なので、**1,024 MB のほうが約 8 倍高く** なります。「待っているだけ」の処理では、メモリを増やしても速くならないので、損になります。待つ処理が長いなら、**Step Functions の待機** や **非同期の呼び出し** で、待っている間の課金を避ける設計を考えます。

</details>

## 📝 SAA 試験のポイント

- Lambda の **メモリは 128 MB〜10,240 MB**。**CPU はメモリに比例** する（CPU だけを増やす設定はない）。計算の多い関数はメモリを増やすと速くなる。
- **タイムアウトの既定は 3 秒、上限は 30 分**（執筆時点。試験・問題集では **15 分** が多い）。上限を超える処理は **ECS/Fargate・AWS Batch・EC2**、または **Step Functions** で分割する。
- 一時的なファイルは **`/tmp`（512 MB〜10,240 MB）**。実行環境が片付けられると消えるので、残したいデータは **S3・DynamoDB・EFS** へ。
- **コールドスタート** 対策：ハンドラの外で初期化を使い回す、パッケージを小さくする、**プロビジョンド同時実行**（温めておく・時間課金）、**SnapStart**（Java・Python・.NET の一部）。
- 設定値は **環境変数**、秘密の情報は **Secrets Manager / パラメータストア**。ログは **CloudWatch Logs**（ロググループの **保存期間** を決めないと無期限）。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 DynamoDB に保存しよう →](04-dynamodb.md)
