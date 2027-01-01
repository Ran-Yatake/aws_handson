# 03 道具を使うくり返しを書く

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 道具・権限・承認の設計 →](04-tools-approval.md)

## この章のゴール

- Bedrock の **Converse API** に、何を送り、何が返るかを説明できる
- 道具の呼び出しのくり返しを、**枠組みを使わずに** 読み書きできる
- `stopReason` を見て、次に何をするかを決められる
- まねのモデルと、本物のモデルの両方で動かした

---

> [!WARNING]
> 5 節からは本物のモデルを呼ぶので、料金がかかります。この章の分は、Claude Haiku 5.5 なら **1 円もかからない** 程度です。

## 1. いちばん小さなエージェント

`tools/first_loop.py` を、エディタで開いてください。道具が 1 つだけの、いちばん小さなエージェントです。まず、動かします。

```bash
python tools/first_loop.py
```

```text
あなた: プロジェクターの在庫はありますか？
[1 回目] stopReason = tool_use / usage = 325 + 98
   道具を使う: check_equipment({"keyword": "プロジェクター"})
[2 回目] stopReason = end_turn / usage = 616 + 31
アシスタント: プロジェクターは 3 個あります。
```

1 つの質問に、モデルを **2 回** 呼びました。1 回目は「道具を使いたい」、2 回目は「結果を見たので答える」です。

![道具を使うくり返し](../images/loop.svg)

## 2. Converse API に送るもの

**Converse API** は、Bedrock のモデルと会話するための API です。モデルを作った会社が違っても、**同じ形** で呼べます。だから、この教材では、コードを変えずにモデルを取りかえられます。

```python
response = model.converse(
    modelId=model_id,
    system=[{"text": "社内の備品係です。在庫は必ず道具で調べます。…"}],
    messages=messages,
    toolConfig={"tools": TOOLS},
    inferenceConfig={"maxTokens": 1000},
)
```

| 送るもの | 意味 |
|---|---|
| `modelId` | モデル ID か、推論プロファイルの ID |
| `system` | **システムプロンプト**。役割や守ることを書く、モデルへの指示 |
| `messages` | これまでの会話。`user`（利用者の側）と `assistant`（モデル）が、交互に並ぶ |
| `toolConfig` | 使ってよい道具の説明 |
| `inferenceConfig` | 答えの長さの上限など |

> [!IMPORTANT]
> **モデルは、前のことを覚えていません。** 2 回目の呼び出しでも、最初の質問・自分の返事・道具の説明を、すべて送り直します。会話が長くなるほど、送る量（＝料金）が増えるのは、このためです。

> [!TIP]
> `maxTokens` は、必ず書きます。書かないと、モデルの最大の長さが使われます。Bedrock は、1 分あたりに使えるトークンの枠を、この値で先に押さえるので、ほとんど使っていないのに **「混み合っています」**（`ThrottlingException`）となる原因になります。

## 3. 道具を説明する

モデルには、道具のプログラムそのものは見えません。見えるのは、**名前・説明・入力の形** だけです。

```python
TOOLS = [{"toolSpec": {
    "name": "check_equipment",
    "description": "備品の在庫の数を調べる。keyword は備品の名前の一部。省くと、すべての備品を返す。",
    "inputSchema": {"json": {"type": "object", "properties": {"keyword": {"type": "string"}}}},
}}]
```

`inputSchema` は **JSON Schema**（JSON の形を決める書き方）です。道具の実体は、すぐ下にある、ふつうの Python の関数です。

```python
def check_equipment(keyword: str = "") -> dict:
    items = [{"name": n, "available": c} for n, c in STOCK.items() if …]
    return {"ok": bool(items), "items": items}
```

## 4. 返ってきたものを見る

`--show` を付けると、中身が全部見えます。

```bash
python tools/first_loop.py "カメラの在庫は？" --show
```

![会話の履歴の伸び方](../images/messages.svg)

### 4-1. 1 回目：モデルの返事

```json
{
  "role": "assistant",
  "content": [
    { "toolUse": { "toolUseId": "mock-1", "name": "check_equipment", "input": { "keyword": "カメラ" } } }
  ]
}
```

`toolUse` は「この道具を、この値で使いたい」という申し込みです。`toolUseId` は、申し込みの番号です。このとき、`stopReason` は `tool_use` になります。

### 4-2. 道具の結果を返す

```json
{
  "role": "user",
  "content": [
    { "toolResult": { "toolUseId": "mock-1", "content": [ { "json": { "ok": true, "items": [ … ] } } ] } }
  ]
}
```

気を付けることが 3 つあります。

- 結果は、**`user` の発言として** 返します。会話が `user` と `assistant` の交互になるようにするためです。
- `toolUseId` は、申し込みと **同じ番号** にします。
- 1 回の返事に `toolUse` が **2 つ以上** 入ることがあります。その場合は、全部を実行し、結果を **1 つのメッセージにまとめて** 返します。1 つでも返し忘れると、次の呼び出しがエラーになります。

### 4-3. stopReason で、次を決める

| `stopReason` | 意味 | この教材での動き |
|---|---|---|
| `end_turn` | 言い終わった | 答えを見せて終わる |
| `tool_use` | 道具を使いたい | 実行して、結果を返し、もう 1 回呼ぶ |
| `max_tokens` | 長さの上限で切れた | 止めて、そのことを伝える |
| `guardrail_intervened` | ガードレールが止めた（Converse に付けたとき） | 止める |
| そのほか | 使える長さを超えた、形のおかしな道具の呼び出し、など | 止める |

`end_turn` と `tool_use` 以外は、**まとめて「止める」** にしておきます。知らない値が増えても、安全な側に倒れるからです。

くり返しの全体は、これだけです。

```python
for step in range(1, 6):                       # 多くても 5 回
    response = model.converse(…)               # 呼ぶ
    messages.append(response["output"]["message"])   # 返事を、そのまま履歴に足す
    if response["stopReason"] != "tool_use":
        break                                  # 終わり
    results = […]                              # 道具を全部実行する
    messages.append({"role": "user", "content": results})
```

## 5. 本物のモデルで動かす

AWS にサインインしていることを確かめてから、`--model haiku` を付けます。

```bash
python tools/first_loop.py "プロジェクターと三脚は、それぞれいくつありますか？" --model haiku --show
```

> [!NOTE]
> はじめての呼び出しでは、`AccessDeniedException` が出ることがあります。裏で契約の手続きが進んでいるので、数分待って、もう一度実行してください（最大で 15 分ほど）。それでも出るときは、09 章の表を見てください。

まねのモデルと、比べてみてください。

- 答えの文が、毎回少しずつ違います。
- 道具の使い方も変わります。`keyword` を 1 つずつ変えて 2 回呼ぶことも、`keyword` を省いて 1 回で済ませることもあります。1 回の返事に、`toolUse` が 2 つ入ることもあります。**どれも正解です。** 「決まった順番で動くはず」と考えてコードを書くと、ここでつまずきます。
- `content` に、`reasoningContent` という部分が入ることがあります。モデルが答える前に **考えた過程** です。

> [!IMPORTANT]
> `reasoningContent` は、読んだり直したりせず、**返ってきたまま** 履歴に入れます。考えた過程には印（署名）が付いていて、変えたり、前の部分をけずったりすると、次の呼び出しがエラーになります。この教材のコードが `messages.append(message)` と、返事を丸ごと足しているのは、このためです。

ほかのモデルでも試せます。

```bash
python tools/first_loop.py "カメラはいくつ残っていますか？" --model nova
```

コードは 1 行も変えていません。Converse API の、うれしいところです。

> [!TIP]
> モデルによって、使えない設定があります。たとえば、Claude Sonnet 5.6 は `temperature`（答えのばらつき）を変えられません。この教材では、どのモデルでも動くように、`maxTokens` 以外の設定を送っていません。

## 6. 本番向けのくり返しを読む

`agent/facility/loop.py` を開いてください。骨組みは `first_loop.py` と同じです。コメントの ①〜⑥ に沿って、足したものを見ます。

| 番号 | していること | 足した理由 |
|---|---|---|
| ① | 文の長さ・今日の使用量・悪い指示を、**モデルを呼ぶ前に** 確かめる | だめなものに、料金をかけない |
| ② | モデルを呼ぶ回数と、かかった時間の上限 | 終わらないくり返しを止める |
| ③ | モデルを呼ぶ。失敗したら、利用者向けの短い文にする | エラーの中身を、外に見せない |
| ④ | 返事を **そのまま** 履歴に入れる | `reasoningContent` を壊さない |
| ⑤ | 道具を全部実行する。回数の上限も見る | 1 回の返事で、大量に頼まれることがある |
| ⑥ | 結果を 1 つのメッセージで返す | Converse API の決まり |

もう 1 つ、大事な工夫があります。**途中で止めたら、履歴を、この頼みごとの前まで戻します。**

```python
if stopped:
    del session.messages[keep:]
```

`toolUse` だけがあって `toolResult` がない、中途半端な履歴が残ると、次の頼みごとが必ずエラーになるからです。

確かめてみましょう。モデルを呼ぶ回数の上限を 2 にして、3 回必要な頼みごとをします。

**Windows（PowerShell）**

```powershell
$env:MAX_MODEL_CALLS = "2"
python tools/chat.py --user staff-a
```

**Mac / Linux**

```bash
MAX_MODEL_CALLS=2 python tools/chat.py --user staff-a
```

```text
あなた> 明日の14時から15時まで、けやきを予約してください
  ・道具 get_room_schedule … 成功
  ・道具 request_room_booking … 成功
アシスタント> 手順が多くなりすぎたので、止めました。頼みごとを分けてください。ここまでに作った承認待ちは残っています。一覧で確かめてください。
  （途中で止めました: TOO_MANY_STEPS）
```

続けて `備品の一覧を見せて` と頼むと、ふつうに答えます。履歴が壊れていない証拠です。`/quit` で終わり、PowerShell の人は、設定を戻します。

```powershell
Remove-Item Env:MAX_MODEL_CALLS
```

> [!NOTE]
> 止めたときに、それまでの道具の実行は **元に戻りません**。だから「承認待ちが残っている」と伝えています。この教材では、道具がするのは「調べる」と「承認待ちを作る」だけなので、途中で止まっても、予約や在庫は変わりません。**途中で止まっても困らない道具にしておく** ことが、いちばんの備えです。

## 7. 今日が何日か、モデルは知らない

「明日」と言われても、モデルは今日の日付を知りません。`agent/facility/prompts.py` の `build` が、システムプロンプトの最後に、日付を付けています。

```python
return f"{PROMPTS[version]}\n\n今日は {now:%Y-%m-%d}（…曜日）、いまは {now:%H:%M} です。"
```

曜日も渡しているのは、「来週の金曜日」の計算のまちがいを減らすためです。

この文は、会話の最初に 1 回だけ作り、途中では変えません。先に書いたとおり、考えた過程の印は、その前にある文とつながっています。システムプロンプトを途中で変えると、エラーになることがあるのです。時間の計算を正しく守る仕事は、モデルではなく、道具の側のコード（04 章）が受け持ちます。

---

## ✅ チェックリスト

- [ ] `toolUse` と `toolResult` の `toolUseId` が同じになることを、`--show` で確かめた
- [ ] 道具の結果を、`user` の発言として返すことを知った
- [ ] 本物のモデルを 1 回以上呼んだ（05 章の準備にもなります）
- [ ] 同じ質問でも、道具の使い方が変わることを見た
- [ ] 回数の上限で止まったあとも、会話を続けられた

## 💡 考えてみよう

1. 会話が 10 往復続くと、1 回の頼みごとの料金はどうなりますか？ 減らす方法はありますか？
2. 道具の結果に、在庫の表を 1 万行そのまま入れると、何が起きるでしょうか？

<details>
<summary>解答例</summary>

1. 毎回、これまでの会話をすべて送るので、だんだん高くなります。減らす方法には、話題が変わったら新しい会話を始める、道具の結果を短くする、同じ前半部分を安く使い回す **プロンプトキャッシュ** を使う、などがあります。古い履歴を途中からけずる方法もありますが、`toolUse` と `toolResult` の組や、考えた過程を壊さないように気を付けます。
2. 入力のトークンが増えて、料金と待ち時間が増えます。モデルが読める長さを超えると、エラーになります。大事な情報がうもれて、答えもまちがえやすくなります。道具の側でしぼりこみ、必要な項目だけを返すのが基本です。

</details>

---

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 道具・権限・承認の設計 →](04-tools-approval.md)
