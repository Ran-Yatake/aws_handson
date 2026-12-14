# 06 OpenSearch で検索・集計しよう

[← 05 AI で分析](05-analyze.md) ｜ [目次](../README.md) ｜ [次へ：07 ダッシュボード →](07-visualize.md)

## この章のゴール

- OpenSearch Dashboards に **ログイン** できる
- **転置インデックス** と **形態素解析 (kuromoji)** のしくみを説明できる
- **Dev Tools** で、検索 (query) と集計 (aggregation) のクエリを書ける

---

## 1. OpenSearch Dashboards にログインする

![OpenSearch へのアクセスのしかた](../images/opensearch-security.svg)

OpenSearch には、**きめ細かなアクセス制御 (FGAC)** を設定しています。Lambda も学生も、ユーザー名 `admin` とパスワードでログインします。パスワードは Secrets Manager に保存されています。

### パスワードを取り出す

```bash
aws secretsmanager get-secret-value --secret-id trend-bot/opensearch-admin --query SecretString --output text
```

```json
{"password":"Ab3#xY...","username":"admin"}
```

> [!CAUTION]
> このパスワードは **管理者のパスワード** です。チャットやスクリーンショットで共有しないでください。

### ログインする

1. 03 章でメモした **`DashboardsUrl`**（`https://search-trend-bot-….es.amazonaws.com/_dashboards`）をブラウザで開きます。
2. ユーザー名 `admin` と、取り出したパスワードでログインします。
3. 最初に「テナントの選択」が表示された場合は **Private** を選びます（自分だけが使う作業スペースです）。

## 2. インデックスとマッピング

OpenSearch では、データ（**ドキュメント**）を **インデックス** という箱に入れて保存します。今回のインデックス名は `posts` です。データベースの「テーブル」に近いものです。

インデックスには、各項目をどう扱うかを決める **マッピング** があります。`lambda/trend/os_client.py` の `INDEX_DEFINITION` を見てみましょう。

| 項目 | 型 | 使い方 |
|---|---|---|
| `text` | **text**（`kuromoji` で解析） | 単語に分けて **全文検索** する |
| `keyPhrases`、`sentiment`、`source` | **keyword** | 値をそのまま使って **集計・完全一致** で検索する |
| `publishedAt`、`collectedAt` | **date** | 期間で絞り込む、時間ごとに集計する |
| `sentimentScore.*` | **float** | 数値で並べ替える、平均を出す |

## 3. 転置インデックスと kuromoji

![転置インデックスのしくみ](../images/opensearch-index.svg)

OpenSearch が速く検索できる秘密は **転置インデックス** です。本の巻末にある「索引」と同じで、**単語 → その単語を含むドキュメント** の対応表をあらかじめ作っておきます。「サーバー」で検索すると、表を引くだけで一瞬で該当のドキュメントが分かります。

英語は単語がスペースで区切られていますが、日本語は区切られていません。そこで **形態素解析** で単語に分けます。今回は日本語用の **kuromoji** を使っています。kuromoji は「落ちた」を基本形の「落ちる」に直してから登録するので、「落ちる」で検索しても「落ちた」を含む投稿が見つかります。

Dashboards の左上のメニュー（☰）から **Dev Tools** を開き、左側に次のクエリを入れて ▶（実行）をクリックしてみましょう。

```json
GET posts/_analyze
{
  "field": "text",
  "text": "新作ゲームのサーバーが落ちた"
}
```

`新作`、`ゲーム`、`サーバー`、`落ちる` のように、単語に分かれた結果（**トークン**）が返ってきます。助詞の「の」「が」は検索に役立たないので取り除かれます。

## 4. Dev Tools で検索してみよう

以降のクエリも、Dev Tools で 1 つずつ実行して結果を確かめましょう。

### 件数を数える

```json
GET posts/_count
```

### 全文検索：「サーバー」を含む投稿

```json
GET posts/_search
{
  "query": { "match": { "text": "サーバー" } },
  "_source": ["text", "sentiment"]
}
```

結果の `_score` は「どれだけ検索語に合っているか」のスコアで、高い順に並んでいます。

### 条件を組み合わせる：「サーバー」を含む **ネガティブな** 投稿

```json
GET posts/_search
{
  "query": {
    "bool": {
      "must":   [ { "match": { "text": "サーバー" } } ],
      "filter": [ { "term": { "sentiment": "NEGATIVE" } } ]
    }
  },
  "_source": ["text", "sentimentScore.negative"]
}
```

- **`must`**：検索の条件。スコアの計算に使われる
- **`filter`**：絞り込みの条件。スコアには影響せず、結果がキャッシュされるので速い
- **`term`**：keyword 型の項目を **完全一致** で探す

## 5. 集計 (aggregation) をしてみよう

![集計のしくみ](../images/opensearch-aggregation.svg)

**集計 (aggregation)** は、SQL の `GROUP BY` に相当する機能です。

### 感情ごとの件数

```json
GET posts/_search
{
  "size": 0,
  "aggs": {
    "by_sentiment": { "terms": { "field": "sentiment" } }
  }
}
```

- `"size": 0`：ドキュメントそのものは返さず、集計結果だけを返す
- 結果の `aggregations.by_sentiment.buckets` に、感情ごとの件数（**バケット**）が入っています

SQL で書くと、次のような意味です。

```sql
SELECT sentiment, COUNT(*) FROM posts GROUP BY sentiment
```

### よく出てくるキーフレーズ 上位 10

```json
GET posts/_search
{
  "size": 0,
  "query": { "term": { "source": "sample-sns" } },
  "aggs": {
    "top_keywords": { "terms": { "field": "keyPhrases", "size": 10 } }
  }
}
```

架空の SNS 投稿の中で、どんな言葉がよく出てくるかが分かります。

### 1 時間ごと・感情ごとの件数（入れ子の集計）

```json
GET posts/_search
{
  "size": 0,
  "query": { "term": { "source": "sample-sns" } },
  "aggs": {
    "per_hour": {
      "date_histogram": { "field": "collectedAt", "fixed_interval": "1h", "time_zone": "Asia/Tokyo" },
      "aggs": {
        "sentiment": { "terms": { "field": "sentiment" } }
      }
    }
  }
}
```

集計の中に集計を入れる（**サブ集計**）と、「1 時間ごと」×「感情ごと」のような 2 段階の集計ができます。

架空の投稿では、**発売直後はネガティブ（サーバー障害、バグ）が多く、修正パッチの後はポジティブが増えていく** 様子が見えるはずです。

> [!TIP]
> これらの集計は、07 章のトレンドページが使っている `lambda/trend/api.py` のクエリとほぼ同じです。API の中身を読むときの参考にしてください。

---

## ✅ チェックリスト

- [ ] OpenSearch Dashboards にログインできた
- [ ] `_analyze` で、日本語が単語に分かれることを確認した
- [ ] 全文検索と、`bool` の組み合わせ検索ができた
- [ ] `terms` 集計と `date_histogram` 集計ができた

## 💡 やってみよう

- 「グラフィック」を含む投稿の感情の割合を集計してみましょう（`query` と `aggs` を組み合わせます）。
- `sentimentScore.negative` が 0.9 以上の投稿だけを探してみましょう（ヒント：`range` クエリ）。
- `avg` 集計を使って、データソースごとの `sentimentScore.positive` の平均を出してみましょう。

<details>
<summary>解答例（2 つ目）</summary>

```json
GET posts/_search
{
  "query": { "range": { "sentimentScore.negative": { "gte": 0.9 } } },
  "_source": ["text", "sentimentScore.negative"]
}
```

</details>

[← 05 AI で分析](05-analyze.md) ｜ [目次](../README.md) ｜ [次へ：07 ダッシュボード →](07-visualize.md)
