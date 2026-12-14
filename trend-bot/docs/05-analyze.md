# 05 AI で分析しよう

[← 04 データを集める](04-collect.md) ｜ [目次](../README.md) ｜ [次へ：06 OpenSearch →](06-opensearch.md)

## この章のゴール

- **Amazon Comprehend** の感情分析とキーフレーズ抽出を説明できる
- analyzer が **料金を節約しながら** バッチで分析するしくみを理解する
- **冪等（べきとう）** の意味を説明できる

---

## 1. Amazon Comprehend とは

![Amazon Comprehend でできること](../images/comprehend-overview.svg)

**Amazon Comprehend** は、文章の意味を読み取る **自然言語処理 (NLP)** の AI サービスです。AWS が **学習済みのモデル** を用意しているので、私たちは **API を呼ぶだけ** で使えます。自分でデータを集めてモデルを学習させる必要はありません。

今回使う機能は 2 つです。

| 機能 | 何が分かるか | 例 |
|---|---|---|
| **感情分析** (DetectSentiment) | 文章の感情を 4 種類に分類し、それぞれの確からしさ（スコア）を返す | `NEGATIVE`（ネガティブ 0.93） |
| **キーフレーズ抽出** (DetectKeyPhrases) | 文章の中の重要な語句を取り出す | 「スターフォージ」「発売日」「サーバー」 |

感情は次の 4 種類です。4 つのスコアを合計すると 1 になります。

| 感情 | 意味 |
|---|---|
| `POSITIVE` | ポジティブ（肯定的） |
| `NEGATIVE` | ネガティブ（否定的） |
| `NEUTRAL` | ニュートラル（どちらでもない、事実の説明など） |
| `MIXED` | 混在（良い点と悪い点の両方を含む） |

> [!NOTE]
> Comprehend には、人名や地名を取り出す **エンティティ抽出**、言語を判定する **言語検出**、個人情報を見つける **PII 検出**、自分のデータで分類を学習させる **カスタム分類** などもあります。

## 2. コンソールで試してみよう

1. コンソールで **Amazon Comprehend → リアルタイム分析** を開きます。
2. **入力テキスト** に、次の文章を入れて **分析** をクリックします。

   ```text
   スターフォージ、発売日にサーバーが落ちて全然遊べない…
   ```

3. 下の **インサイト** で、**感情** タブと **キーフレーズ** タブを確認します。

自分で考えた文章もいろいろ試してみましょう。

- 「スターフォージのグラフィックは最高だけど、ロード時間が長い」→ `MIXED` になるでしょうか？
- 「スターフォージは 12 月 8 日に発売されます」→ `NEUTRAL` になるでしょうか？
- 皮肉（「さすが、また落ちてるね」）は正しく判定できるでしょうか？

> [!TIP]
> AI の判定は **いつも正しいわけではありません**。皮肉や、文脈がないと分からない表現は苦手です。「AI の結果は確率的な推定」と理解して使いましょう。

## 3. analyzer のしくみ

![analyzer の処理](../images/analyzer-flow.svg)

`lambda/trend/analyzer.py` を開いて、処理の流れを追いかけてみましょう。

### ① デコード

Kinesis のレコードは base64 になっているので、元の JSON に戻します。同じバッチの中で `id` が重複していたら、1 件にまとめます。

### ② 分析済みをスキップ（料金の節約）

```python
result = os_client.request("POST", f"/{INDEX_NAME}/_mget", {"ids": [p["id"] for p in posts]})
analyzed = {doc["_id"] for doc in result.get("docs", []) if doc.get("found")}
```

Hacker News の人気記事は、15 分後もまだランキングに残っていることが多く、**同じ記事を何度も収集** します。Comprehend は分析した文字数に応じて課金されるので、毎回分析すると無駄になります。

そこで、OpenSearch の **`_mget`**（複数の id をまとめて取得する API）で「すでに保存されている＝分析済み」の投稿を調べ、スキップしています。

### ③ 言語ごとに分ける

Comprehend は、1 回の呼び出しで **1 つの言語** しか扱えません。そこで、`lang`（`ja`、`en` など）ごとにグループに分けます。

### ④ 25 件ずつ分析する

```python
sentiment = comprehend.batch_detect_sentiment(TextList=texts, LanguageCode=lang)
phrases = comprehend.batch_detect_key_phrases(TextList=texts, LanguageCode=lang)
```

**Batch API** を使うと、1 回の呼び出しで最大 25 件をまとめて分析できます。1 件ずつ呼ぶより、通信の回数が減って速くなります。

キーフレーズは、集計しやすいように整えています（`clean_phrases()`）。

- 英語は小文字にそろえ、先頭の `the`・`a`・`an` を取る（「The game」と「game」を同じものとして数えるため）
- 数字だけのもの、1 文字のものを除く
- スコアの高い順に、最大 10 個まで

### ⑤ まとめて保存する

```python
lines.append(json.dumps({"index": {"_index": INDEX_NAME, "_id": post["id"]}}))
lines.append(json.dumps(post, ensure_ascii=False))
os_client.request("POST", "/_bulk", ndjson="\n".join(lines) + "\n")
```

OpenSearch の **`_bulk`** API で、たくさんのドキュメントを 1 回のリクエストで保存します。「操作の指示」と「ドキュメント本体」を 1 行ずつ交互に並べる、**NDJSON**（改行区切りの JSON）という形式です。

### 冪等（べきとう）とは

ドキュメントの `_id` に投稿の `id`（例：`hn-4242`）を使っているので、**同じ投稿を何度保存しても、OpenSearch の中では 1 件のまま**（上書き）になります。

このように「何回実行しても、1 回実行したときと同じ結果になる」性質を **冪等** と呼びます。Kinesis や Lambda では、エラー時の再試行などで **同じデータが 2 回以上処理されることがある** ので、冪等に作っておくことがとても大切です。

## 4. ログで確認する

```bash
aws logs tail /aws/lambda/trend-bot-analyzer
```

```text
インデックス posts を作成します
受信: 78 件
未分析: 78 件
OpenSearch に 78 件保存しました
```

最初の 1 回だけ、OpenSearch に **インデックス**（データを入れる箱）が作られます（06 章で説明します）。

もう一度 collector を動かしてから、ログを見てみましょう。

```bash
aws lambda invoke --function-name trend-bot-collector response.json
aws logs tail /aws/lambda/trend-bot-analyzer --since 5m
```

```text
受信: 30 件
未分析: 2 件
OpenSearch に 2 件保存しました
```

30 件届いても、新しい記事 2 件だけが分析されていることが分かります。これが ② のスキップの効果です。

---

## ✅ チェックリスト

- [ ] Comprehend のリアルタイム分析で、感情とキーフレーズを確認した
- [ ] analyzer のログで、「受信」「未分析」「保存」の件数を確認した
- [ ] 2 回目の収集で、分析済みの投稿がスキップされることを確認した

## 💡 考えてみよう

- `_mget` によるスキップをやめると、1 日あたり何回分の分析が無駄になるでしょうか？（15 分ごとに 30 件を収集し、そのうち新しい記事は平均 3 件とします）
- 英語の記事を日本語として（`LanguageCode="ja"`）分析すると、どうなるでしょうか？

<details>
<summary>解答例</summary>

- 1 日は 96 回（24 時間 × 4 回）の収集です。毎回 27 件が無駄になるので、96 × 27 = **2,592 件分** の分析が無駄になります。
- 正しい結果が得られないことが多いです。言語が分からないデータを扱う場合は、先に Comprehend の **言語検出** (DetectDominantLanguage) で言語を判定してから分析します。

</details>

[← 04 データを集める](04-collect.md) ｜ [目次](../README.md) ｜ [次へ：06 OpenSearch →](06-opensearch.md)
