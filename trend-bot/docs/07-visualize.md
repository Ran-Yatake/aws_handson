# 07 ダッシュボードで可視化しよう

[← 06 OpenSearch](06-opensearch.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **OpenSearch Dashboards** で、グラフとダッシュボードを作れる
- 自作の **トレンドページ** が、API Gateway と Lambda 経由で集計結果を表示するしくみを説明できる
- 投稿が増えると、グラフが **リアルタイムに変化する** ことを確かめる

---

## 1. OpenSearch Dashboards でグラフを作る

![完成イメージ](../images/dashboards-mock.svg)

コードを書かずに、画面の操作だけでグラフを作ってみましょう。06 章と同じように、`admin` でログインしておきます。

### ① インデックスパターンを作る

Dashboards が「どのインデックスを、どの時刻の項目で扱うか」を登録します。

1. 左上のメニュー（☰）→ **Dashboards Management** → **Index patterns** → **Create index pattern** を開きます。
2. **Index pattern name** に `posts*` と入力して **Next step**。
3. **Time field** に **`collectedAt`** を選んで **Create index pattern**。

> [!NOTE]
> 04 章で説明したとおり、「今」話題になっているものを見たいので、時刻の項目には `publishedAt` ではなく `collectedAt` を使います。

### ② Discover でデータを眺める

1. メニュー → **Discover** を開きます。
2. 右上の期間を **Last 24 hours** にします。
3. 投稿が時系列に並び、上に件数のグラフが表示されます。
4. 検索バーに `sentiment:NEGATIVE and text:サーバー` と入力して、絞り込んでみましょう（**DQL** という書き方です）。
5. 左の項目一覧から `sentiment` をクリックすると、値の割合（上位 5 件）がすぐに分かります。

### ③ グラフ (Visualization) を作る

メニュー → **Visualize** → **Create visualization** から、次の 3 つを作ります。データソースはどれも `posts*` を選びます。

| グラフ | 種類 | 設定 |
|---|---|---|
| 感情の割合 | **Pie** | Buckets → Split slices → Aggregation: **Terms**、Field: `sentiment` |
| キーワード | **Tag Cloud** | Buckets → Tags → Aggregation: **Terms**、Field: `keyPhrases`、Size: `30` |
| 時間ごとの投稿数 | **Vertical Bar** | X-axis → **Date Histogram**（`collectedAt`）、Split series → **Terms**（`sentiment`） |

設定したら右下の **Update** で表示を確かめ、右上の **Save** で名前を付けて保存します。

> [!TIP]
> 06 章の Dev Tools で書いた集計クエリと見比べてみましょう。Dashboards の画面も、裏では同じ **terms 集計** や **date_histogram 集計** を OpenSearch に送っています。

### ④ ダッシュボードにまとめる

1. メニュー → **Dashboards** → **Create new dashboard** を開きます。
2. **Add an existing** で、③で保存した 3 つのグラフを追加します。
3. ドラッグで配置や大きさを整えて、「**SNS トレンド**」という名前で **Save** します。

上部の検索バーに `source:sample-sns` と入れると、ダッシュボード全体が架空の SNS 投稿だけに絞り込まれます。

## 2. 自作のトレンドページ

![トレンドページのしくみ](../images/trend-page-flow.svg)

OpenSearch Dashboards は高機能ですが、OpenSearch のログイン情報が必要です。「集計結果だけを、誰でも簡単に見られるページ」を作りたい場合は、**API を経由して必要な結果だけを返す** のが一般的です。

| 順番 | 処理 |
|---|---|
| ① | ブラウザの `dashboard/index.html` が、API Gateway の `GET /trends?hours=24&source=all` を呼ぶ |
| ② | API Gateway が Lambda (api) を起動する |
| ③ | api が Secrets Manager のパスワードで OpenSearch にログインし、集計クエリを送る |
| ④ | 集計結果（キーワード、感情、時系列、最近のネガティブな投稿）を JSON で返す |
| ⑤ | ページが Chart.js でグラフを描く |

**OpenSearch のパスワードはブラウザに渡らない** のがポイントです。

### 開いてみよう

1. エクスプローラー（Mac は Finder）で `dashboard/index.html` をダブルクリックして、ブラウザで開きます。
2. 一番上の入力欄に、03 章でメモした **`ApiUrl`**（`https://….execute-api.ap-northeast-1.amazonaws.com/trends`）を貼り付けます。
3. 期間とデータソースを選んで **表示** をクリックします。

キーワードランキング、感情の割合、時間ごとの投稿数、最近のネガティブな投稿の 4 つが表示されれば成功です。ページは **60 秒ごとに自動で更新** されます。

> [!NOTE]
> 入力した `ApiUrl` は、ブラウザの **localStorage** に保存されます。次にページを開いたときは、入力しなくても表示されます。

### API の結果を直接見る

ページが受け取っている JSON を、ブラウザで直接見ることもできます。`ApiUrl` の後ろに `?hours=3` を付けて開いてみましょう。

```text
https://….execute-api.ap-northeast-1.amazonaws.com/trends?hours=3
```

```json
{
  "hours": 3,
  "total": 42,
  "keywords": [{"key": "スターフォージ", "count": 18}, ...],
  "sentiment": [{"key": "NEGATIVE", "count": 15}, ...],
  ...
}
```

> [!WARNING]
> この API には **認証がありません**。URL を知っていれば誰でも結果を見られるので、URL を SNS などに公開しないでください。本番では、Cognito などでログインした人だけが呼べるようにします（09 章）。

## 3. リアルタイムに変化する様子を見よう

トレンドページ（または Dashboards）を開いたまま、ターミナルで架空の投稿を **3 秒ごとに 1 件ずつ** 送ってみましょう。

```bash
cd tools
python post_samples.py --interval 3
```

送られた投稿は、次のように流れていきます。

```text
post_samples.py → Kinesis → analyzer（Comprehend で分析）→ OpenSearch → api → トレンドページ
```

1〜2 分ほど待ってから **表示** をクリック（または 60 秒の自動更新を待つ）すると、件数やグラフが増えていく様子が分かります。Dashboards では、右上の **Refresh** の横で自動更新の間隔（例：10 秒）を設定できます。

> [!TIP]
> 送り終わるまでに約 2 分半かかります。途中でやめるときは `Ctrl + C` を押します。

---

## ✅ チェックリスト

- [ ] インデックスパターン `posts*` を、時刻の項目 `collectedAt` で作った
- [ ] Pie・Tag Cloud・Vertical Bar の 3 つのグラフを作り、ダッシュボードにまとめた
- [ ] トレンドページに `ApiUrl` を入れて、4 つの表示を確認した
- [ ] `--interval 3` で投稿を送り、グラフが変化することを確認した

## 💡 考えてみよう

- トレンドページで、OpenSearch に直接アクセスせず **API を経由する** のはなぜでしょうか？ 2 つ以上挙げてみましょう。
- 「キーワードランキング」に、「スターフォージ」のように **いつも上位にいる言葉** ばかりが並んでしまいます。「**急に増えた** 言葉」を見つけるには、どうすればよいでしょうか？

<details>
<summary>解答例</summary>

- ① OpenSearch のパスワードをブラウザに渡さずに済む。② 必要な集計結果だけを返すので、データ量が少なく、見せたくない項目を隠せる。③ どんなクエリを実行できるかを API 側で制限できる（重いクエリや削除の操作を防げる）。
- 「直近 1 時間」と「その前の 24 時間」の出現回数を比べ、増えた割合が大きいものを上位にします。OpenSearch には、このような「いつもより目立つ言葉」を見つける **significant_terms** という集計もあります。

</details>

[← 06 OpenSearch](06-opensearch.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
