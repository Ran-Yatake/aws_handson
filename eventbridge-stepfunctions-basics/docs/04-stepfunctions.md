# 04 Step Functions：手順を組み立てる

[← 03 EventBridge](03-eventbridge.md) ｜ [目次](../README.md) ｜ [次へ：05 失敗に備える →](05-retry-catch.md)

## この章のゴール

- **Workflow Studio** で、**Task・Choice・Wait** を使ったステートマシンを作った
- **Lambda を使わずに**、ステートマシンから DynamoDB に書き込んだ
- **Map** と **Parallel** の違いを、実行のグラフを見ながら説明できる
- **実行履歴** で、各ステートの入力・出力・かかった時間を調べられる

---

## 1. ステートの種類

![ステートの種類](../images/state-types.svg)

この章では、Task・Choice・Wait・Map・Parallel を使います。Pass と Fail は 05 章、Succeed は 06 章で使います。

## 2. 材料を用意する

### 2-1. DynamoDB テーブル

依頼を記録する台帳です。

1. **DynamoDB** → **テーブル** → **テーブルの作成** を押します。
2. テーブル名 `komorebi-requests`、**パーティションキー** `request_id`（文字列）、**ソートキー** `record`（文字列）を入れます。
3. **デフォルト設定**（オンデマンド）のまま、**テーブルの作成** を押します。

1 つの依頼が、次のように何行かに分かれて入ります。

| request_id | record | 中身 |
|---|---|---|
| KR-1002 | `REQUEST` | お客さん・金額・状態（`status`） |
| KR-1002 | `ROOM#1`、`ROOM#2` … | 部屋ごとの作業票 |
| KR-1002 | `SUPPLIES` | 予約した道具 |

DynamoDB のキーの考え方は、入門編「[DynamoDB の教材](../../dynamodb-basics/README.md)」でくわしく扱います。

### 2-2. 班を決める Lambda 関数

1. **Lambda** → **関数の作成** → **一から作成** を選びます。
2. 関数名 `komorebi-assign-staff`、ランタイム **Python 3.12**、ロールは **基本的な Lambda アクセス権限で新しいロールを作成** のまま、**関数の作成** を押します。
3. コードを [lambda/assign_staff/app.py](../lambda/assign_staff/app.py) の中身に置きかえます。コンソールのファイル名は `lambda_function.py` なので、**ランタイム設定** の **ハンドラ** を `lambda_function.handler` に変えます。
4. **Deploy** を押します。
5. **設定** → **環境変数** → **編集** で、キー `REPAIRED`、値 `false` を追加して保存します。
6. **テスト** タブで次の JSON を実行し、`ひなた班` が返ることを確かめます。

   ```json
   { "request_id": "TEST", "area": "north", "minutes": 80 }
   ```

> [!NOTE]
> この関数は、`simulate` という項目で **わざと失敗** できます（05 章で使います）。班の予定表をプログラムの中に書いているのは、学習用の簡略化です。

### 2-3. ステートマシンのロール

ステートマシンは、**IAM ロール** の権限で DynamoDB や Lambda を呼びます。

1. **IAM** → **ロール** → **ロールを作成** で **カスタム信頼ポリシー** を選び、[policies/flow-trust-policy.json](../policies/flow-trust-policy.json) を貼り付けて **次へ** を押します。
2. 許可ポリシーは何も選ばずに **次へ** を押し、ロール名を `komorebi-flow-role` にして作成します。
3. できたロールを開き、**許可を追加** → **インラインポリシーを作成** → **JSON** で、[policies/flow-permissions.json](../policies/flow-permissions.json) を貼り付けます。
4. ポリシー名を `komorebi-flow-policy` にして作成します。

このポリシーで許可しているのは、次の 4 つだけです。

- `komorebi-requests` への書き込み（`PutItem`・`UpdateItem`）
- `komorebi-assign-staff` の呼び出し
- `komorebi-approval` トピックへの発行（06 章で使う）
- `komorebi-bus` へのイベントの発行（06 章で使う）

> [!TIP]
> コンソールでは、ステートマシンの定義から **ロールを自動で作る** こともできます。便利ですが、ログや X-Ray の権限も付き、定義を変えるたびに権限の見直しが必要です。この教材では、何を許可しているかが見えるように自分で作ります。

## 3. Workflow Studio で最初のステートマシンを作る

作るのは、次の 4 つのステートです。

`SaveRequest`（記録）→ `CheckAmount`（3 万円以上？）→ 高額なら `HoldForReview`（10 秒待つ）→ `ConfirmRequest`（確定）

### 3-1. 画面を開く

1. **Step Functions** → **ステートマシン** → **ステートマシンの作成**（Create state machine）を押します。
2. **空白から作成**（Create from blank）を選びます。名前を聞かれたら `komorebi-request-flow`、タイプは **標準**（Standard）にします。

画面の上で、3 つのモードを切り替えられます。

| モード | 使い方 |
|---|---|
| **設計**（Design） | 左の **アクション**・**フロー** から、中央のキャンバスにドラッグする |
| **コード**（Code） | ASL（JSON）を直接書く |
| **設定**（Config） | 名前・タイプ・ロール・ログ |

### 3-2. 記録する（Task）

1. **アクション** タブで `PutItem` を検索し、**DynamoDB: PutItem** をキャンバスにドラッグします。
2. 右のパネルで、**状態名** を `SaveRequest` にします。
3. **引数と出力**（Arguments & Output）で、引数を次の内容にします。

   ```json
   {
     "TableName": "komorebi-requests",
     "Item": {
       "request_id": { "S": "{% $states.input.request_id %}" },
       "record": { "S": "REQUEST" },
       "status": { "S": "RECEIVED" },
       "customer": { "S": "{% $states.input.customer %}" },
       "amount": { "N": "{% $string($states.input.amount) %}" }
     }
   }
   ```

4. **変数**（Variables）で、次の内容を割り当てます。依頼の全体を `$req` という名前で覚えておき、後ろのステートで使います。

   ```json
   { "req": "{% $states.input %}" }
   ```

> [!NOTE]
> `{% … %}` の中は **JSONata** という式の言葉です。`$states.input` は「このステートへの入力」です。以前からの **JSONPath**（`$.amount` のような書き方）で書かれた資料も多くありますが、新しく作るものは JSONata が標準です。

### 3-3. 分ける（Choice）・待つ（Wait）

1. **フロー** タブから **Choice** を `SaveRequest` の下に置き、名前を `CheckAmount` にします。
2. **Rule #1** の条件（Condition）を `{% $req.amount >= 30000 %}` にします。
3. Rule #1 の行き先に **Wait** を置き、名前を `HoldForReview`、待ち時間を **10 秒** にします（06 章で、本物の承認待ちに置きかえます）。

### 3-4. 確定する（Task）

1. Choice の **Default** の行き先に **DynamoDB: UpdateItem** を置き、名前を `ConfirmRequest` にします。引数は [statemachine/01-first.asl.json](../statemachine/01-first.asl.json) の `ConfirmRequest` の `Arguments` を貼り付けます。
2. `HoldForReview` の **次の状態**（Next state）を `ConfirmRequest` にします。
3. `ConfirmRequest` の次の状態は **終了に移動**（Go to end）にします。

### 3-5. コードと見比べて、作成する

1. **コード** モードに切り替え、[statemachine/01-first.asl.json](../statemachine/01-first.asl.json) と見比べます。
2. うまくいかないところがあれば、**ファイルの中身を全部貼り付けて** 構いません。設計モードに戻ると、図に反映されます。ファイルのほうには、地区や訪問日などの項目も入っているので、**最後はファイルの内容にそろえて** ください。
3. **設定** モードで、名前 `komorebi-request-flow`、タイプ **標準**、実行ロールに **既存のロール** の `komorebi-flow-role` を選びます。
4. **作成** を押します。

> [!WARNING]
> **名前とタイプ（標準・Express）は、作ったあとで変えられません**。

## 4. 実行して、履歴を見る

1. **実行を開始**（Start execution）を押し、入力に [events/input-small.json](../events/input-small.json)（12,000 円）を貼り付けて開始します。
2. **グラフビュー** で、通ったステートに色が付きます。`HoldForReview` は通っていません。
3. もう一度、今度は [events/input-large.json](../events/input-large.json)（48,000 円）で実行します。`HoldForReview` で 10 秒止まってから、確定に進みます。
4. DynamoDB の **項目を探索** で `komorebi-requests` を開き、`status` が `CONFIRMED` になっていることを確かめます。

実行の画面では、次のところを見ます。

| 見るところ | わかること |
|---|---|
| **グラフビュー** | どの道を通ったか、どこで失敗したか |
| **テーブルビュー** | 各ステートのかかった時間（タイムライン） |
| **イベントビュー** | 起きたことが 1 つずつ、時刻の順に並ぶ |
| ステートを押したときの **入力**・**出力** | 何を受け取り、何を渡したか |

スクリプトでも見られます。

```bash
python flow_status.py
python flow_status.py --detail KR-1002
```

```text
02/01 10:20:11  成功  KR-1002  10.6 秒
      0.0 秒  → SaveRequest
      0.2 秒  → CheckAmount
      0.2 秒  → HoldForReview
     10.2 秒  → ConfirmRequest
     10.6 秒  ■ ExecutionSucceeded
```

（時刻と秒数は例です）

> [!NOTE]
> Wait で待っている間、サーバーも Lambda も動いていません。標準ワークフローの料金は **ステートの移動の回数** で決まり、待ち時間には料金がかかりません。Lambda の中で `sleep` すると、その間も料金がかかります。

## 5. Map と Parallel を足す

`komorebi-request-flow` を開いて **編集** を押し、**コード** モードの中身を [statemachine/02-parallel-map.asl.json](../statemachine/02-parallel-map.asl.json) に **全部置きかえて** 保存します。設計モードで図を見ると、2 つのステートが増えています。

| ステート | 種類 | していること |
|---|---|---|
| `MakeRoomSheets` | **Map** | `rooms` の **件数分**、同じ処理（作業票の記録）をくり返す |
| `ArrangeVisit` | **Parallel** | **違う処理** を同時に進める（班の割り当てと、道具の予約）。両方終わったら次へ |

1. [events/input-large.json](../events/input-large.json) で実行します。部屋は 3 つです。
2. グラフで `MakeRoomSheets` を選び、くり返しごとの入力と出力を見ます。
3. DynamoDB に `ROOM#1`〜`ROOM#3` と `SUPPLIES` の行が増え、`REQUEST` の行に `team`（こかげ班）が入ったことを確かめます。

Map の結果は配列で返ります。`$sum($states.result.minutes)` で合計の作業時間を計算し、`$total_minutes` に入れて、班を決める Lambda に渡しています。

> [!NOTE]
> この Map は **インラインモード**（同時に最大 40 件ほど）です。S3 に置いた大量のデータを処理するときは、子の実行に分ける **分散モード**（Distributed Map、最大 10,000 並列）を使います。数は執筆時点のものです。

## 6. Lambda なしで AWS のサービスを呼ぶ

このステートマシンで Lambda を使うのは、班を決めるところだけです。DynamoDB への書き込みは、**Step Functions が直接** 行っています。呼び方は 2 種類あります。

| 種類 | Resource の書き方 | 特徴 | この教材では |
|---|---|---|---|
| **最適化された統合** | `arn:aws:states:::dynamodb:putItem` | よく使うサービス向けに、使いやすく整えてある | `SaveRequest`・`ConfirmRequest` |
| **AWS SDK 統合** | `arn:aws:states:::aws-sdk:dynamodb:putItem` | 400 を超えるサービス（執筆時点）の、ほとんどの API を呼べる | `ReserveSupplies` |

> [!IMPORTANT]
> 同じ DynamoDB でも、エラー名の始まりが違います。最適化された統合は **`DynamoDB.`**、AWS SDK 統合は **`DynamoDb.`**（最後の b が小文字）です。05 章の Catch で名前を書くときに、間違えやすいところです。

「データを書くだけ」の Lambda をなくすと、コードの管理・実行時間の料金・コールドスタートがなくなります。**計算や判断が必要なところだけ、Lambda にする** のが目安です。

また、呼んだあとの待ち方にも 3 種類あります。

| 待ち方 | 書き方 | 意味 |
|---|---|---|
| リクエストレスポンス | （何も付けない） | API の返事が来たら次へ |
| ジョブの実行 | `.sync` | ECS のタスクや Glue のジョブが **終わるまで** 待つ |
| コールバック | `.waitForTaskToken` | **だれかが返事をするまで** 待つ（06 章） |

---

## ✅ チェックリスト

- [ ] 12,000 円と 48,000 円の依頼で、通る道が違うことを見た
- [ ] DynamoDB に、作業票と道具の行が入った
- [ ] Map と Parallel の違いを言える
- [ ] 実行の画面で、`FindStaff` の入力と出力を見つけた

## 💡 考えてみよう

- 部屋が 100 ある依頼で、相手のシステムが「同時に 5 件まで」しか受けられないとき、Map のどの設定を使いますか。
- `ArrangeVisit` の片方の枝が失敗すると、もう片方はどうなるでしょうか。

<details>
<summary>解答例</summary>

- **`MaxConcurrency`** を 5 にします。この教材の定義では 3 にしています。
- Parallel は、**1 つの枝が失敗すると全体が失敗** になり、ほかの枝は止められます。ただし、**すでに終わった書き込みは元に戻りません**。05 章で、この「中途半端に残ったデータ」を見ます。

</details>

## 📝 SAA 試験のポイント

- **Choice** は分岐、**Parallel** は違う処理の並列、**Map** は配列の件数分のくり返し、**Wait** は待つ。
- Step Functions は **Lambda なしで** DynamoDB・SNS・SQS・ECS などを直接呼べる。「コードを減らしたい」の正解になりやすい。
- 長い待ち時間は Lambda（執筆時点で最大 30 分。試験や問題集では 15 分が多い）ではなく、**Step Functions の Wait** に任せる。
- ジョブの完了を待つなら **`.sync`**、外部や人の返事を待つなら **`.waitForTaskToken`**。
- ステートマシンには **IAM ロール** が必要。呼び出す API だけを許可する。

[← 03 EventBridge](03-eventbridge.md) ｜ [目次](../README.md) ｜ [次へ：05 失敗に備える →](05-retry-catch.md)
