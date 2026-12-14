# 08 後片付け（必ず実施）

[← 07 SQL で分析・可視化](07-analyze-visualize.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

> [!CAUTION]
> **Managed Service for Apache Flink（実行中）と Kinesis Data Streams のシャードは、使っていなくても 1 時間ごとに料金がかかります。** Flink を動かしたまま放置すると 1 日で数百円〜千円程度、1 か月で数万円になることがあります。Kinesis のシャード 2 本だけでも、1 か月で数千円かかります。
> **Quick Sight にサインアップした人は、解約しない限り毎月の料金がかかり続けます。**
> 授業が終わったら、**その日のうちに** この章の手順を実施してください。

## この章のゴール

- 作ったリソースを **すべて削除** できる
- `cdk destroy` で **消えないもの** を手動で削除できる
- 削除できたことを **自分の目で確認** できる

---

## 1. 削除の流れと、削除されるもの

![後片付けの流れ](../images/cleanup.svg)

![お金がかかるしくみ](../images/cost-meter.svg)

`cdk destroy` を実行すると、スタック `GameLogAnalyticsStack` で作ったリソースがまとめて削除されます。

| リソース | 削除されると… |
|---|---|
| Flink アプリ `game-log-flink` | 実行中でも停止して削除されます |
| Kinesis ストリーム `game-log-events`、`game-log-hot-areas` | 残っていたデータも消えます |
| Firehose `game-log-to-s3` | S3 への保存が止まります |
| S3 バケット `game-log-lake-<アカウント ID>` | **中のファイル（生ログ）もすべて消えます** |
| Lambda `game-log-hot-area-writer`、DynamoDB `game-log-hot-areas` | 集計結果も消えます |
| Glue データベース `game_log_raw` | 外部テーブルとパーティションの定義も消えます |
| Redshift Serverless の名前空間 `game-log-ns`・ワークグループ `game-log-wg` | **作ったテーブル・データもすべて消えます**。管理者パスワードのシークレットも消えます |
| VPC・セキュリティグループ・IAM ロール・ロググループ | ― |

`cdk destroy` では **消えないもの** もあります。

| 消えないもの | どうするか |
|---|---|
| Quick Sight のサブスクリプション・VPC 接続・データセットなど | 手順 3 で手動で削除・解約する（使った人だけ） |
| S3 の自動削除用 Lambda のロググループ（`/aws/lambda/GameLogAnalyticsStack-CustomS3AutoDelete…`） | 手順 6 で削除する（少量なので料金はほぼかからない） |
| CDK のブートストラップ用のリソース（`CDKToolkit` スタック） | 他の教材でも使うので **残してよい** |

## 2. 動いているものを止める

1. `game_simulator.py` と `watch_hot_areas.py` を動かしている場合は、ターミナルで `Ctrl + C` を押して止めます。
2. Flink アプリが **停止している** ことを確認します（05 章で停止済みのはずです）。

```bash
aws kinesisanalyticsv2 describe-application --application-name game-log-flink --query "ApplicationDetail.ApplicationStatus" --output text
```

`READY` なら停止済みです。`RUNNING` の場合は停止します。

```bash
aws kinesisanalyticsv2 stop-application --application-name game-log-flink
```

## 3. Quick Sight を使った人だけ：削除と解約

Quick Sight にサインアップしていない人は、この手順を飛ばして 4 に進みます。

> [!IMPORTANT]
> **Quick Sight の VPC 接続は、必ず `cdk destroy` の前に削除してください。** VPC 接続は VPC の中にネットワークインターフェイスを作るので、残っていると VPC を削除できず、`cdk destroy` が失敗します。

1. Quick Sight で、作った **分析**・**ダッシュボード**・**データセット**・**データソース** を削除します。
2. 右上のメニュー → **管理** → **VPC 接続の管理** で、`game-log-vpc` を **削除** します。状態が消えるまで数分待ちます。
3. 試用で使っただけで、今後使わない場合は **サブスクリプションを解約** します。**管理** → **アカウント設定** で、アカウントの削除（解約）を行います。削除の保護（終了保護）が有効になっている場合は、先に無効にします。

> [!CAUTION]
> 解約の手順や画面の名前は変わることがあります。分からない場合は、**そのままにせず** 講師に相談してください。講師のアカウントで他の授業でも使っている場合は、勝手に解約せず、講師の指示に従ってください。

## 4. 残したい結果を保存する

S3 のログや Redshift のテーブルは、`cdk destroy` で **すべて消えます**。

- クエリエディタ v2 のグラフは、画像として保存しておきましょう（07 章）。
- SQL は教材の `sql/` フォルダにあるので、自分で書き換えたものはファイルに保存しておきます。

## 5. スタックを削除する

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: GameLogAnalyticsStack (y/n)?` と聞かれたら `y` を入力します。

- **完了まで 10〜20 分** ほどかかります（Redshift Serverless のワークグループ・名前空間と、Flink アプリの削除に時間がかかります）。
- `✅  GameLogAnalyticsStack: destroyed` と表示されれば完了です。

## 6. 削除できたことを確認する

コンソールで、リージョンが **東京** になっていることを確認してから、次を確認します。

| コンソール | 確認すること |
|---|---|
| CloudFormation | `GameLogAnalyticsStack` が一覧にない（または `DELETE_COMPLETE`） |
| Managed Apache Flink → アプリケーション | `game-log-flink` がない |
| Kinesis → データストリーム | `game-log-events`、`game-log-hot-areas` がない |
| Amazon Data Firehose | `game-log-to-s3` がない |
| Amazon Redshift → サーバーレスダッシュボード | `game-log-wg`、`game-log-ns` がない |
| S3 | `game-log-lake-<アカウント ID>` がない |

CLI でも確認できます。

```bash
aws kinesisanalyticsv2 list-applications --query "ApplicationSummaries[].ApplicationName"
aws kinesis list-streams --query "StreamNames"
aws firehose list-delivery-streams
aws redshift-serverless list-workgroups --query "workgroups[].workgroupName"
aws redshift-serverless list-namespaces --query "namespaces[].namespaceName"
```

`game-log-` で始まる名前が含まれていなければ OK です。

> [!NOTE]
> Redshift Serverless や Flink は、削除の処理中もしばらく一覧に表示されることがあります（ステータスが **削除中 (Deleting)**）。数分おいてから、もう一度確認してください。

最後に、`cdk destroy` で消えない **S3 の自動削除用 Lambda のロググループ** を削除しておきます。CloudWatch → **ロググループ** で `GameLogAnalyticsStack` を検索し、見つかったロググループを選んで **アクション** → **ロググループの削除** を実行します。

## 7. 料金を確認する

数日後に、**Billing and Cost Management** → **請求書 (Bills)** で、Managed Service for Apache Flink・Kinesis・Redshift・Quick Sight の料金が **増え続けていない** ことを確認しましょう。02 章で設定した予算アラートのメールが届いていないかも確認します。

## 8. うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` が `DELETE_FAILED` で止まった | CloudFormation の **イベント** タブで、失敗したリソースと理由を確認します。原因を取り除いてから、もう一度 `npx cdk destroy` を実行します |
| VPC やサブネット、セキュリティグループの削除で失敗する（`has dependencies` など） | Quick Sight の **VPC 接続** が残っている可能性があります。手順 3 で削除してから、もう一度 `npx cdk destroy` を実行します |
| Redshift のワークグループの削除で失敗する | ワークグループが **変更中 (Modifying)** などの場合は、数分待ってから再実行します。クエリエディタ v2 で実行中のクエリがあれば止めます |
| 認証の期限が切れていた（`ExpiredToken` など） | 02 章の方法で再ログインしてから、もう一度 `npx cdk destroy` を実行します |
| `cdk` コマンドが見つからない | `infra` フォルダで `npm install` を実行してから、もう一度試します |

> [!WARNING]
> どうしても `cdk destroy` がうまくいかない場合は、**そのままにせず** 講師に相談してください。最低限、コンソールで次の 3 つだけは先に削除すると、大きな料金の発生を防げます。
> - **Managed Apache Flink** → `game-log-flink` → 停止してから **削除**
> - **Kinesis** → `game-log-events` と `game-log-hot-areas` → **削除**
> - **Amazon Redshift** → サーバーレスダッシュボード → ワークグループ `game-log-wg` → **削除**（その後、名前空間 `game-log-ns` も削除）

## 9. 学生の PC のファイル

不要であれば、次のフォルダ・ファイルも削除してかまいません（どれも作り直せます）。

- `infra/node_modules`、`infra/cdk.out`
- `tools/.venv`
- `flink/lib/*.jar`（02 章でダウンロードしたコネクタ）
- `sample.json`（04 章でダウンロードしたファイル）

---

## ✅ チェックリスト

- [ ] シミュレーターと `watch_hot_areas.py` を止めた
- [ ] （Quick Sight を使った人）VPC 接続を削除し、サブスクリプションを解約した
- [ ] `npx cdk destroy` が完了した
- [ ] Flink アプリ・Kinesis ストリーム 2 本・Redshift のワークグループが消えたことを確認した
- [ ] 数日後に、料金が増えていないことを確認する（予定を入れておく）

## 💡 考えてみよう

- この教材で、`cdk destroy` を忘れたときに **一番料金がかかる** のはどのリソースでしょうか？ それはなぜでしょうか？
- 本番のシステムで、S3 のデータレイクを `autoDeleteObjects: true` にしてはいけないのはなぜでしょうか？

<details>
<summary>解答例</summary>

- Flink アプリを **実行中のまま** にした場合が一番高くなります。KPU は処理をしていなくても、実行中の間ずっと課金されるからです（停止していれば KPU の料金はかかりません）。次が Kinesis のシャードで、データを送っていなくても、存在するだけで課金されます。Redshift Serverless はクエリを実行していなければ RPU の料金はかからず、ストレージの料金だけです。
- 生ログは、後から分析し直したり、新しい分析を始めたりするための **大切な元データ** だからです。スタックを作り直したときやミスで削除したときに、何年分ものログが一瞬で消えてしまいます。本番では `RemovalPolicy.RETAIN` にし、さらにバージョニングやバックアップで守ります。

</details>

[← 07 SQL で分析・可視化](07-analyze-visualize.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
