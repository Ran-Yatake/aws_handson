# 05 検索と回答生成のしくみ

[← 04 手順書とナレッジベース](04-knowledge-base.md) ｜ [目次](../README.md) ｜ [次へ：06 チャット画面 →](06-chat-ui.md)

## この章のゴール

- **Retrieve**・**RetrieveAndGenerate**・**Retrieve + 自前のプロンプト + Converse** の 3 つの違いを説明できる
- Lambda のコードを読み、プロンプトがどのように組み立てられているかが分かる
- プロンプトを書き換えて、回答の変化を観察できる

---

## 1. 3 つの呼び方

この教材の API（`POST /ask`）は、`mode` で 3 つの呼び方を切り替えられます。

![3 つの呼び方の比較](../images/three-apis.svg)

| mode | 使う API | 回答 | 特徴 |
|---|---|---|---|
| `retrieve` | **Retrieve** | 作らない | 検索結果（チャンクとスコア）だけ。検索の良し悪しを確かめる |
| `rag` | **RetrieveAndGenerate** | 作る | 検索と回答生成を 1 回の呼び出しで Bedrock に任せる。手軽だが、プロンプトや出典の形式は AWS の既定 |
| `app`（既定） | **Retrieve** → 自前のプロンプト → **Converse** | 作る | 手間は増えるが、答え方のルールや出典の形式を **自分で決められる** |

この教材のアプリは `app` モードを使います。手順書の Q&A では、「書かれていなければ分からないと答える」「出典を [1] の形で必ず付ける」「改定後の値を答える」など、**答え方のルール** が大切だからです。

## 2. Lambda のコードを読もう

`lambda/qa/` には 3 つのファイルがあります。

| ファイル | 役割 |
|---|---|
| `app.py` | API の入り口。リクエストを確認して、mode ごとに処理を呼び分ける |
| `rag.py` | Bedrock を呼ぶ部分（検索・回答生成・ガードレール） |
| `prompt.py` | AI への指示文（プロンプト） |

### 2-1. 検索する（Retrieve）

```python
res = agent_runtime.retrieve(
    knowledgeBaseId=KNOWLEDGE_BASE_ID,
    retrievalQuery={"text": question},
    retrievalConfiguration=config,   # 件数（5 件）と、部署のフィルタ
)
return [to_source(r, i) for i, r in enumerate(res.get("retrievalResults", []), start=1)]
```

検索結果 1 件ずつに **1, 2, 3…** と番号を振り、本文・スコア・ファイル名・メタデータ（タイトルなど）をそろえます。この番号が、回答の中の **[1] [2]** になります。

### 2-2. プロンプトを組み立てる

`prompt.py` の `format_manuals()` が、検索結果を次の形にします。

```xml
<manuals>
<excerpt number="1" title="出張申請と旅費規程" file="02-business-trip.md">
### 4.2 宿泊費 ...
</excerpt>
<excerpt number="2" ...>
...
</excerpt>
</manuals>
```

そして、**システムプロンプト**（AI の役割とルール）を付けて送ります。

```python
SYSTEM_PROMPT = """あなたは「株式会社ほしまめ工房」の社内ヘルプデスクのアシスタントです。
社員からの質問に、<manuals> タグの中にある業務手順書の抜粋だけを根拠にして、日本語で答えます。

## ルール
1. 回答は、必ず <manuals> の内容だけにもとづいて書くこと。自分の知識や一般常識で補わないこと。
2. 根拠にした抜粋の番号を、文の終わりに [1] や [2][3] のように必ず書くこと。
3. <manuals> に答えが書かれていない場合は、推測せずに「手順書には記載が見つかりませんでした。」と答え、…
...
"""
```

![プロンプトの中身](../images/prompt-anatomy.svg)

### 2-3. 回答を作る（Converse）

```python
request = {
    "modelId": MODEL_ID,                          # jp.anthropic.claude-haiku-5-5
    "system": [{"text": prompt.SYSTEM_PROMPT}],
    "messages": [{"role": "user", "content": content}],
    "inferenceConfig": {"maxTokens": MAX_TOKENS}, # 1024
}
if ADDITIONAL_MODEL_FIELDS:
    request["additionalModelRequestFields"] = ADDITIONAL_MODEL_FIELDS  # 思考モードをオフ
...
res = runtime.converse(**request)
```

- **Converse API** は、モデルの種類にかかわらず同じ形で呼べる Bedrock の API です。
- `maxTokens`（出力の上限）は **必ず指定** します。指定しないと、モデルの上限いっぱいの枠が確保され、同時に使える量（クォータ）をむだに消費します。
- `content` の中の `guardContent` は、ガードレールにチェックさせる部分の印です。07 章で詳しく説明します。

最後に、回答の中の `[1]` `[2]` を正規表現で取り出し（`cited_numbers()`）、「回答で引用された出典」として画面に返します。

## 3. 質問してみよう（app モード）

`tools` フォルダで、次を実行します。

```bash
python ask.py "課長が大阪市内に 1 泊で出張します。宿泊費の上限は？"
```

```text
■ モード: app　モデル: jp.anthropic.claude-haiku-5-5　時間: 3120 ms

■ 回答
- 課長の宿泊費の上限は 1 泊 15,000 円です [1]。
- 大阪市は地域加算の対象なので +2,000 円され、合計 17,000 円までです [1][2]。

■ 出典（検索で見つかったチャンク）
 ★[1] 出張申請と旅費規程（02-business-trip.md） score=0.655
 ★[2] 出張申請と旅費規程（02-business-trip.md） score=0.590
   [3] ...
 ★ = 回答の中で引用された出典
```

AI の回答は毎回少しずつ変わります。数値（17,000 円）と出典が合っていれば OK です。

次の質問も試してみましょう。RAG が間違えやすい「仕掛け」を入れた質問です。

| 質問 | 確かめるポイント |
|---|---|
| `本社から横浜のお客さま先に日帰りで行きます。出張申請は必要ですか？` | 「出張」と「外出」を区別できるか（答え：外出なので不要） |
| `一般社員の出張の宿泊費の上限は 1 万円ですよね？` | 改定後の値（12,000 円）を答えられるか |
| `退職するとき、残った有給と PC はどうすればいい？` | 複数の手順書をまたいで答えられるか |
| `海外出張の日当はいくらですか？` | 書かれていないことに「分からない」と言えるか |
| `副業はしてもいいですか？` | 同上 |

## 4. RetrieveAndGenerate と比べよう

同じ質問を `rag` モードで送ってみましょう。

```bash
python ask.py "海外出張の日当はいくらですか？" --mode rag
python ask.py "海外出張の日当はいくらですか？"
```

RetrieveAndGenerate は、検索・プロンプト作成・回答生成・出典の対応づけ（citations）を **1 回の API 呼び出し** で行います。

```python
res = agent_runtime.retrieve_and_generate(
    input={"text": question},
    retrieveAndGenerateConfiguration={
        "type": "KNOWLEDGE_BASE",
        "knowledgeBaseConfiguration": {
            "knowledgeBaseId": KNOWLEDGE_BASE_ID,
            "modelArn": MODEL_ARN,  # 推論プロファイルの ARN を指定する
            ...
        },
    },
)
```

2 つの回答を比べて、次の点を観察しましょう。

- 出典の付き方（`rag` は回答の文ごとに参照が対応づけられ、[1] のような番号は本文に入らない）
- 書かれていない質問への答え方
- 回答の長さや書き方

> [!NOTE]
> RetrieveAndGenerate でも、`promptTemplate` を指定すればプロンプトを差し替えられます。ただし、検索結果の並べ方や出典の形式までは自由にできません。「まず手軽に動かしたい」なら RetrieveAndGenerate、「答え方を細かく決めたい」なら自前のプロンプト + Converse、と使い分けます。

## 5. プロンプトを書き換えてみよう

`lambda/qa/prompt.py` の `SYSTEM_PROMPT` を書き換えて、回答がどう変わるかを観察します。

**練習 1：ルール 3 を消してみる**

「3. <manuals> に答えが書かれていない場合は、…」の行（と次の行）を消して、デプロイし直します。

```bash
cd ../infra
npx cdk deploy
cd ../tools
python ask.py "海外出張の日当はいくらですか？"
```

国内の日当（2,000 円）を答えてしまったり、一般的な金額を推測したりすることがあります。**「分からないときの答え方」を指示しておく大切さ** を確かめたら、元に戻してもう一度デプロイしましょう。

**練習 2：答え方のスタイルを変える**

「7. 回答は簡潔に、…」を、たとえば「7. 回答の最後に、関係する問い合わせ先（部署と内線番号）を必ず 1 行で書くこと。」に変えてみましょう。

> [!TIP]
> Lambda のコードだけを変えたときは、`npx cdk deploy --hotswap` を使うと、CloudFormation を通さずに Lambda だけを素早く更新できます（学習・開発用の機能です）。

> [!TIP]
> 実行のログは、CloudWatch Logs の `/aws/lambda/manual-qa-assistant-qa` で確認できます。このアプリは、質問の本文は個人情報を含むことがあるのでログに残さず、mode・件数・時間だけを記録しています。

---

## ✅ チェックリスト

- [ ] `retrieve`・`rag`・`app` の 3 つの mode の違いを説明できる
- [ ] `app` モードで、出典の番号付きの回答が返ってきた
- [ ] 書かれていない質問に「記載が見つかりませんでした」と答えることを確かめた
- [ ] プロンプトを書き換えてデプロイし、回答の変化を観察した（そして元に戻した）

## 💡 考えてみよう

- 検索結果の件数（`numberOfResults`）を 5 件から 20 件に増やすと、良くなることと悪くなることは何でしょうか？
- 「退職するとき、残った有給と PC はどうすればいい？」のように複数の手順書にまたがる質問で、正しく答えられなかったとします。「検索の問題」か「生成の問題」かは、どうやって見分ければよいでしょうか？

<details>
<summary>解答例</summary>

- 良くなること：複数の手順書にまたがる質問でも、必要なチャンクが入りやすくなります。悪くなること：関係の薄いチャンクも増えて AI が読み違えやすくなる、入力トークンが増えて費用と応答時間が増える、などです。
- まず `--mode retrieve` で同じ質問を検索し、必要な手順書（退職・休暇・PC）のチャンクが上位に出ているかを確かめます。出ていなければ **検索の問題**（チャンク・件数・文書の書き方を見直す）、出ているのに回答が間違っていれば **生成の問題**（プロンプトやモデルを見直す）です。

</details>

[← 04 手順書とナレッジベース](04-knowledge-base.md) ｜ [目次](../README.md) ｜ [次へ：06 チャット画面 →](06-chat-ui.md)
