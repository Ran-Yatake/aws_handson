# 04 データを集めよう

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 AI で分析 →](05-analyze.md)

## この章のゴール

- **EventBridge Scheduler** の `rate` 式と `cron` 式を説明できる
- collector が Hacker News から記事を集めて Kinesis に送るしくみを理解する
- **架空の SNS 投稿** を Kinesis に送れる

---

## 1. EventBridge Scheduler とは

![EventBridge Scheduler](../images/scheduler.svg)

**EventBridge Scheduler** は、決まった時刻や間隔で AWS のサービスを呼び出す「目覚まし時計」です。

| 書き方 | 例 | 意味 |
|---|---|---|
| `rate` 式 | `rate(15 minutes)` | 15 分ごと |
| `cron` 式 | `cron(0 9 * * ? *)` | 毎日 9:00（タイムゾーンの指定がなければ UTC） |
| `at` 式 | `at(2026-12-24T18:00:00)` | 指定した日時に 1 回だけ |

- **タイムゾーン** を指定できます（例：`Asia/Tokyo`）。「毎朝 9 時（日本時間）」のような指定が簡単です。
- **フレックスタイムウィンドウ** を使うと、実行時刻を少しずらして、多くの処理が同じ時刻に集中するのを防げます。

> [!NOTE]
> 以前は EventBridge の「ルール」でも定期実行をしていました。Scheduler はその後継で、タイムゾーンの指定、1 回だけの実行、大量のスケジュールの管理などが得意です。

## 2. collector のしくみ

`lambda/trend/collector.py` を開いてみましょう。

```python
def handler(event, context):
    for source in SOURCES:
        posts = COLLECTORS[source["type"]](source)   # ソースの種類ごとの収集関数を呼ぶ
        for post in posts:
            post["collectedAt"] = now                # 集めた時刻を記録
        put_to_kinesis(posts, partition_key=source["name"])
```

### Hacker News から集める

[Hacker News](https://news.ycombinator.com/) は、IT エンジニアに人気の英語のニュースサイトです。誰でも使える **公式 API**（認証なし）が公開されています。

```python
ids = fetch_json(f"{HN_API}/topstories.json")[:30]                  # 人気記事の ID 一覧
with ThreadPoolExecutor(max_workers=8) as pool:                       # 8 並列で
    items = list(pool.map(lambda i: fetch_json(f"{HN_API}/item/{i}.json"), ids))  # 各記事を取得
```

- 記事を 1 件ずつ順番に取ると時間がかかるので、**8 件ずつ並列** で取得しています。
- 取得した記事は、**共通形式**（`id`、`source`、`lang`、`text`、`url`、`publishedAt`）に変換します。

### 2 つの時刻

| 項目 | 意味 |
|---|---|
| `publishedAt` | 元の記事・投稿が **公開された** 時刻 |
| `collectedAt` | このボットが **集めた** 時刻 |

人気記事の中には、数日前に公開されたものもあります。「**今** 話題になっているもの」を集計したいので、トレンドの集計には `collectedAt` を使います。

## 3. 手動で collector を動かす

15 分待たなくても、CLI で collector をすぐに実行できます。

```bash
aws lambda invoke --function-name trend-bot-collector response.json
```

```json
{
    "StatusCode": 200,
    "ExecutedVersion": "$LATEST"
}
```

`response.json` に、送った件数が書かれています。

```json
{"sent": 30}
```

ログも見てみましょう。

```bash
aws logs tail /aws/lambda/trend-bot-collector
```

```text
hackernews: 30 件を Kinesis に送りました
```

## 4. 架空の SNS 投稿を送る

実在の SNS（X など）の API は、有料だったり利用規約が厳しかったりします。そこでこの教材では、**架空のゲーム「スターフォージ」の発売前後の SNS 投稿（48 件）** を用意しています。

`samples/posts_ja.json` を開いて、どんな投稿があるか見てみましょう。

```json
{"user": "tsukimi_play", "text": "スターフォージ、発売日なのにサーバーが落ちて全然ログインできない…"},
{"user": "pixel_neko", "text": "スターフォージのオープニングムービー、鳥肌立った。グラフィックが最高すぎる！"},
```

発売日のサーバー障害、セーブデータのバグ、修正パッチ、グラフィックや BGM の評判など、**評判が時間とともに変わっていく** 様子が入っています。

`tools` フォルダで、仮想環境を有効化してから実行します（02 章の手順 7）。

```bash
cd tools
python post_samples.py
```

```text
48 件を trend-bot-stream に送りました
```

投稿の時刻（`publishedAt`・`collectedAt`）は、**直近 12 時間** に均等に散らばるように設定されます。

> [!TIP]
> `python post_samples.py --interval 3` とすると、3 秒ごとに 1 件ずつ送ります。後の章で、ダッシュボードがリアルタイムに変化する様子を見るときに使ってみましょう。

## 5. Kinesis にデータが届いたか確認する

1. **Kinesis → データストリーム → trend-bot-stream** を開きます。
2. **データビューアー** タブで、シャード `shardId-000000000000`、開始位置 **Trim horizon** を選んで **レコードを取得** をクリックします。
3. Hacker News の記事と、架空の SNS 投稿が並んでいることを確認します。**パーティションキー** が `hackernews` と `sample-sns` になっていることにも注目しましょう。

---

## ✅ チェックリスト

- [ ] `aws lambda invoke` で collector を実行し、`sent` の件数を確認した
- [ ] `post_samples.py` で 48 件を送った
- [ ] Kinesis のデータビューアーで、両方のデータを確認した

## 💡 考えてみよう

- 収集の間隔を 1 分にすると、何が良くなり、何が困るでしょうか？（ヒント：データの新しさ、Lambda や Comprehend の呼び出し回数、データソースへの負荷）
- 「平日の 9 時から 18 時まで、1 時間ごとに収集する」には、どんな `cron` 式を書けばよいでしょうか？

<details>
<summary>解答例</summary>

- 良くなる点：トレンドの変化をすぐに捉えられる。困る点：Lambda の実行回数が増える、同じ記事を何度も取得してデータソースに負荷をかける（マナー違反になることも）。
- `cron(0 9-18 ? * MON-FRI *)` にして、タイムゾーンを `Asia/Tokyo` に指定します。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 AI で分析 →](05-analyze.md)
