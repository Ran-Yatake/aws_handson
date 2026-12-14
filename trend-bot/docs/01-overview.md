# 01 全体像をつかもう

[← 目次](../README.md) ｜ [次へ：02 事前準備 →](02-setup.md)

## この章のゴール

- データが **どこからどこへ流れ、どう変身していくのか** を説明できる
- 使う AWS サービスそれぞれの **役割** を一言で説明できる

> [!TIP]
> OpenSearch のドメインの作成には約 20 分かかります。先に 02・03 章を進めてデプロイを始め、待っている間にこの章を読むのもおすすめです。

---

## 1. データの流れ

![全体構成図](../images/architecture.svg)

1. **EventBridge Scheduler** が、15 分ごとに **Lambda (collector)** を起動します。
2. collector が、Hacker News などのデータソースから記事・投稿を集めます。
3. 集めたデータを、共通の形式にそろえて **Kinesis Data Streams** に送ります。架空の SNS 投稿は、学生の PC から `post_samples.py` で直接 Kinesis に送ります。
4. **Lambda (analyzer)** が、Kinesis からデータをまとめて受け取ります。
5. analyzer が **Amazon Comprehend** を呼び出し、**感情**（ポジティブ・ネガティブなど）と **キーフレーズ** を分析します。
6. 分析結果を付けて、**OpenSearch Service** に保存します。OpenSearch のパスワードは **Secrets Manager** から取り出します。
7. **OpenSearch Dashboards** や、自作の **トレンドページ**（API Gateway + Lambda 経由）で可視化します。

## 2. 1 件のデータの「変身」を追いかける

![1 件のデータの変身](../images/data-pipeline.svg)

| 段階 | 形 | 誰が作るか |
|---|---|---|
| (a) 元データ | Hacker News の記事 JSON など、ソースごとにバラバラ | データソース |
| (b) 共通形式 | `id`、`source`、`lang`、`text`、`url`、`publishedAt` にそろえる | collector |
| (c) Kinesis のレコード | (b) を base64 にしたもの + パーティションキー | Kinesis |
| (d) 分析結果つき | (b) に `sentiment`、`sentimentScore`、`keyPhrases` を追加 | analyzer + Comprehend |
| (e) 検索できるドキュメント | `_id` = 投稿の `id` で保存 | OpenSearch |

**データソースごとの違いを、最初の collector で吸収している** のがポイントです。後ろの処理は、データがどこから来たかを気にせずに済みます。新しいデータソースを追加するときも、collector に収集の関数を 1 つ足すだけです。

## 3. 登場するサービスと役割

| サービス | 一言でいうと | この教材での役割 |
|---|---|---|
| **Amazon EventBridge Scheduler** | 高機能な「目覚まし時計」 | 15 分ごとに collector を起動する |
| **AWS Lambda** | 呼ばれたときだけ動く「関数」 | 収集 (collector)、分析 (analyzer)、集計 API (api) |
| **Amazon Kinesis Data Streams** | データを順番に流す「ベルトコンベア」 | 収集と分析の間のバッファ |
| **Amazon Comprehend** | 文章を読み取る「AI」 | 感情分析・キーフレーズ抽出 |
| **Amazon OpenSearch Service** | 高速な「検索エンジン」兼「集計エンジン」 | 投稿の保存・全文検索・集計 |
| **OpenSearch Dashboards** | OpenSearch の「可視化ツール」 | グラフ・ダッシュボードの作成 |
| **AWS Secrets Manager** | パスワードの「金庫」 | OpenSearch の管理者パスワードを保管 |
| **Amazon API Gateway** | Web API の「受付窓口」 | トレンドページからの集計リクエストを受ける |

## 4. なぜ Kinesis を挟むの？

![Kinesis をバッファにする理由](../images/kinesis-buffer.svg)

collector から analyzer を直接呼ぶこともできますが、間に Kinesis を挟むと次の利点があります。

1. **収集と分析を切り離せる**：分析が遅くても、エラーで止まっても、収集は止まりません。
2. **まとめて処理できる**：analyzer は最大 100 件をまとめて受け取り、Comprehend を **25 件ずつのバッチ** で呼べます。1 件ずつ呼ぶより速く、効率的です。
3. **やり直せる**：Kinesis はデータを 24 時間保持します。分析のロジックを直したら、巻き戻してもう一度処理できます。
4. **送り手を増やせる**：collector だけでなく、`post_samples.py` のような別の送り手も同じストリームに送れます。

## 5. なぜ OpenSearch を使うの？

DynamoDB などのデータベースは「キーを指定して 1 件を取り出す」のが得意です。一方、今回やりたいのは次のようなことです。

- 「サーバー」という **単語を含む投稿を探す**（全文検索）
- **キーワードごとの出現回数** や **感情ごとの件数** を数える（集計）
- **1 時間ごとの投稿数** の推移を出す（時系列の集計）

こうした **検索と集計** が得意なのが、検索エンジンの **OpenSearch** です。詳しくは 06 章で説明します。

---

## ✅ 確認クイズ

1. Hacker News の記事が OpenSearch に保存されるまでに通るサービスを、順番に挙げてください。
2. データソースごとの形式の違いは、どこで吸収していますか？ それはなぜ便利なのでしょうか？
3. analyzer が 1 時間止まっていました。その間に collector が集めたデータはどうなりますか？

<details>
<summary>解答例</summary>

1. EventBridge Scheduler → Lambda (collector) → Kinesis Data Streams → Lambda (analyzer) →（Comprehend で分析）→ OpenSearch Service
2. collector で共通形式にそろえています。後ろの処理（分析・保存・集計）は、データソースが増えても変更せずに済みます。
3. Kinesis に 24 時間残っているので、analyzer が復旧すると、止まっていた間のデータから順番に処理されます。

</details>

[← 目次](../README.md) ｜ [次へ：02 事前準備 →](02-setup.md)
