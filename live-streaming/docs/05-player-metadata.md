# 05 視聴ページと Timed Metadata（投票・応援）

[← 04 配信してみる](04-first-stream.md) ｜ [目次](../README.md) ｜ [次へ：06 チャットとモデレーション →](06-chat-moderation.md)

## この章のゴール

- IVS Player SDK で、ビルドなしの Web ページに配信を埋め込む方法を説明できる
- **Timed Metadata** で、映像と同じタイミングにデータを届けられる
- PutMetadata の **制限（1 秒に 5 回・1 KB）** を守るために、データを **まとめて間引く** 設計を説明できる

---

## 1. IVS Player SDK を読み込む

`web/index.html` を開きます。プレイヤーは、**CDN から `<script>` で読み込むだけ** で使えます（npm やビルドは不要）。

```html
<script src="https://player.live-video.net/1.59.0/amazon-ivs-player.min.js"></script>
```

> [!NOTE]
> URL の `1.59.0` は、IVS Player SDK（Web）の **版** です。新しい版は、IVS の **Player SDK: Web Guide** のページで確認できます。版を固定しておくと、SDK の更新で突然動きが変わることを防げます。

`web/js/viewer.js` の `startPlayer()` で、プレイヤーを作っています。

| コード | 意味 |
|---|---|
| `IVSPlayer.isPlayerSupported` | このブラウザで再生できるか |
| `IVSPlayer.create()` | プレイヤーを作る |
| `player.attachHTMLVideoElement(video)` | `<video>` 要素につなぐ |
| `player.load(playbackUrl)` → `player.play()` | 再生 URL を読み込んで再生 |
| `PlayerState.PLAYING` / `ENDED` | 再生が始まった / 配信が終わった |
| `PlayerEventType.ERROR` | エラー（配信していないときもここに来る。10 秒後に読み直す） |
| `PlayerEventType.TEXT_METADATA_CUE` | **Timed Metadata が届いた** |
| `player.getLiveLatency()` | いまの遅延の見積もり（秒） |
| `player.getQuality()` | いまの画質（BASIC なら届いたまま 1 種類） |

> [!TIP]
> `<video>` には `playsinline` と `muted` を付けています。スマートフォンで全画面にならずに再生するため、そしてブラウザが **音ありの自動再生を止める** ためです。音を出すときは、視聴者が自分で音量ボタンを押します。

## 2. Timed Metadata とは

![Timed Metadata](../images/timed-metadata.svg)

**PutMetadata** API を呼ぶと、IVS は、渡した文字列（メタデータ）を **その時点の映像の流れの中に埋め込み** ます。視聴者のプレイヤーは、映像を再生しながら、**埋め込まれた場面にさしかかったとき** に `TEXT_METADATA_CUE` イベントを出します。

つまり、映像が 3 秒遅れている人には 3 秒後に、5 秒遅れている人には 5 秒後に、**映像と同じタイミング** で届きます。

まず、手で 1 つ送ってみましょう。**配信を始めてから**、`tools` フォルダで実行します。

```bash
python metadata.py send "まもなく投票を始めます！"
```

視聴ページの映像の下に、**お知らせの帯** が出ます。**届いた Timed Metadata** を開くと、「埋め込みから何秒後に届いたか」が表示されます。04 章で測った遅延と、だいたい同じになっているはずです。

> [!NOTE]
> 配信していないときに送ると、`ChannelNotBroadcasting` というエラーになります。Timed Metadata は **映像に埋め込む** ものなので、映像が流れていないと送れません。

## 3. PutMetadata の制限を確かめる

PutMetadata には、次の制限があります（最新の値は IVS の **Service Quotas** のページで確認してください）。

| 制限 | 値 | 変えられるか |
|---|---|---|
| 1 チャンネルあたりの呼び出しの速さ | 1 秒に 5 回 | いいえ |
| 1 回のメタデータの大きさ | 1 KB | いいえ |

試してみましょう。

```bash
python metadata.py burst --count 12
python metadata.py size "あいうえおかきくけこ"
```

`burst` は、間をあけずに続けて送ります。途中から **`ThrottlingException`（断られた）** が出るはずです。`size` は送らずに大きさだけを調べます。日本語は 1 文字 **3 バイト**（UTF-8）なので、300 文字ほどで 1 KB に近づきます。

視聴者が 100 人いて、全員が 1 秒に 1 回応援したら、そのたびに PutMetadata を呼ぶ設計では、すぐに上限を超えてしまいます。

## 4. まとめて間引く設計

![投票・応援が映像の上に出るまで](../images/interaction-flow.svg)

この教材では、**視聴者の操作を直接 PutMetadata にしない** で、次のように流します。

1. 視聴者が応援・投票すると、API の Lambda が **DynamoDB に書く**（ポイントを減らす・1 人 1 票を確かめる）
2. DynamoDB Streams が、書き込みを ⑧ の `metadata` Lambda に流す
3. イベントソースマッピングが **最大 3 秒ためて**（`maxBatchingWindow`）、まとめて 1 回 Lambda を起動する
4. Lambda は、**投票の現在の数・応援の最新 5 件・応援の合計** を 1 つの JSON にまとめ、**1 KB 以内** に収めて PutMetadata を 1 回呼ぶ

`lambda/metadata/app.py` が作る JSON は、次のような形です（キーを 1 文字にして、バイト数を節約しています）。

```json
{"t":"live",
 "poll":{"id":"p-1a2b3c","q":"次に見たい星座は？","o":["オリオン座","さそり座"],"c":[12,7],"s":"OPEN"},
 "cheers":[{"i":"7f3e…","n":"aoi","p":500,"s":"star"}],
 "total":4200,
 "ts":1796805049}
```

- 1 KB を超えそうなときは、`build_payload()` が **古い応援から削り**、それでも大きければ **質問文を短く** します。
- 配信していないとき（`ChannelNotBroadcasting`）は、やり直しても同じなので **ログだけ残して終わり** ます。
- `ThrottlingException` などのときは **例外にして**、Lambda に同じまとまりを **もう一度** 送ってもらいます（`retryAttempts: 2`）。
- 応援には ID（`i`）が付いていて、画面は **同じ ID を 2 回表示しない** ようにしています（再送で 2 回届いても大丈夫）。

> [!NOTE]
> 「数」は Lambda が数えるのではなく、API が DynamoDB の **アトミックな加算**（`counts.#opt = counts.#opt + 1`）で数えています。Lambda は、そのときの数を **読んで送るだけ** です。Timed Metadata が 1 回届かなくても、次に届いたものに最新の数が入っているので、画面はいずれ正しい数になります。

## 5. 投票を動かす

配信中に、`tools` フォルダで投票を始めます。

```bash
python poll.py start "次に見たい星座は？" オリオン座 さそり座 カシオペヤ座
```

数秒後（まとめる 3 秒 + 映像の遅延）、視聴ページの映像の左上に **投票** が出ます。**投票** ボタンを押すと、また数秒後に数が増えます。

ブラウザのウィンドウを **シークレットウィンドウ** でもう 1 つ開くと、別の視聴者として投票できます（視聴者 ID はブラウザごとに作られるため）。

```bash
python poll.py status   # いまの数（ターミナルにはすぐ出る）
python poll.py close    # 締め切る（画面は「結果」になる）
python poll.py clear    # 画面から消す
```

> [!TIP]
> `poll.py status` の数はすぐ変わるのに、映像の上の数は数秒遅れて変わります。これが「**映像に合わせて** 出す」ということです。配信者が「締め切ります！」と言った場面と、画面の「結果」が同時に出ることを確かめましょう。

## 6. 応援（投げ銭風）を動かす

視聴ページの **応援する** で、ポイントとスタンプを選んで送ります。

- 最初に **3000 pt**（架空）が配られます（`GET /api/wallet`）。
- 応援すると、API は **トランザクション**（`TransactWriteItems`）で、次の 3 つを **まとめて** 書きます。どれか 1 つでも失敗したら、全部なかったことになります。
  1. 財布の残りを減らす（**残りが足りないときは失敗** させる条件つき）
  2. 応援を 1 件記録する
  3. 応援の合計を増やす
- 数秒後、映像の上を **応援の帯** が流れ、合計が増えます。

> [!IMPORTANT]
> ポイントは **架空のもの** で、実際のお金とは一切つながっていません。残りがなくなったら、1 日たつと財布が消えて、また 3000 pt から始まります。

> [!WARNING]
> **学習用の簡略化**：この API には認証がなく、視聴者 ID はブラウザの localStorage に保存したランダムな値です。ブラウザの保存データを消せば、別人としてまた 3000 pt をもらえます。本物の通貨や、お金で買うアイテムを扱うときは、**ログイン・決済サービス・不正の検知・返金の手順・法律（資金決済法など）** の検討が必要で、この教材の作りのままでは使えません。

## 7. ログで確かめる

CloudWatch Logs の **`/aws/lambda/live-streaming-metadata`** を開くと、次のような行があります。

```text
{"sent": true, "records": 7, "cheers": 5, "bytes": 412}
```

`records` が 2 以上なら、**複数の書き込みを 1 回の PutMetadata にまとめた** ということです。シークレットウィンドウを増やして、続けて応援してみましょう。

---

## ✅ チェックリスト

- [ ] IVS Player SDK を CDN から読み込み、`TEXT_METADATA_CUE` で受け取るしくみを説明できる
- [ ] `metadata.py send` で送ったお知らせが、映像の遅延と同じだけ遅れて届いた
- [ ] `metadata.py burst` で `ThrottlingException` を見た
- [ ] 投票を始め、2 つのウィンドウから投票して、数が増えるのを見た
- [ ] 応援を送り、映像の上を流れる帯と合計を見た
- [ ] metadata の Lambda のログで、複数の書き込みが 1 回にまとめられたことを確かめた

## 💡 考えてみよう

- 応援の **数が多すぎて**、3 秒の間に 100 件来たら、この設計ではどうなるでしょうか？ 視聴者にとって問題はありますか？
- Timed Metadata は、録画（07 章）を **あとから再生したとき** にも出るでしょうか？

<details>
<summary>解答例</summary>

- PutMetadata は 3 秒に 1 回のままで、送られる応援は **最新の 5 件だけ** です（1 KB に収めるため）。合計の金額（`total`）は正しく増えますが、95 件の応援の帯は画面に出ません。人気の配信では「全部の応援を出す」のは現実的でないので、**高額の応援を優先する**、**「ほか 95 件」と数だけ出す**、**帯はチャット（WebSocket）で出し、映像に合わせる必要があるものだけ Timed Metadata にする** などの工夫が考えられます。
- IVS の自動録画では、Timed Metadata は HLS のセグメントの中（ID3 タグ）に入って保存されます。そのため、録画の HLS を IVS Player で再生すれば、同じ場面でメタデータが出ます（ただし、07 章で作る MP4 は、MediaConvert の設定によってはメタデータを含みません）。「投票の結果を、見逃し配信でも見せたい」なら、どの形式で残すかを考える必要があります。

</details>

[← 04 配信してみる](04-first-stream.md) ｜ [目次](../README.md) ｜ [次へ：06 チャットとモデレーション →](06-chat-moderation.md)
