# 04 署名付き URL でアップロードしよう

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 EventBridge と Step Functions →](05-eventbridge-stepfunctions.md)

## この章のゴール

- 画像を API ではなく **S3 に直接** アップロードする理由を説明できる
- 署名付き URL の **PUT** と **POST ポリシー** の違いを説明できる
- 大きさ・種類の制限を **どこで・どうかけるか** と、その **限界** を説明できる
- 画面から画像を投稿し、状態が変わっていく様子を確かめる

---

## 1. なぜ S3 に直接アップロードするのか

画像を API（API Gateway + Lambda）に送って、Lambda から S3 に置く方法もあります。しかし、次の理由で向いていません。

| | API を通す | S3 に直接（この教材） |
|---|---|---|
| 大きさの上限 | API Gateway のリクエストの大きさ（10 MB）、Lambda に渡せる大きさ（6 MB）に縛られる | S3 は 1 回の POST で最大 5 GB |
| 費用と負荷 | 画像の転送の間ずっと Lambda が動く | Lambda は「URL を作る」一瞬だけ |
| 速さ | API を経由する分だけ遠回り | S3 に直接届く |

そこで、API は **「このファイルを、この場所に、この条件で置いてよい」という許可証（署名付き URL）** だけを発行し、画像そのものはブラウザから S3 に直接送ります。

![署名付き URL（POST ポリシー）でのアップロード](../images/presigned-post.svg)

1. 画面が `POST /api/uploads` に、タイトル・投稿者・**種類（Content-Type）**・**大きさ** を送る
2. API の Lambda が、種類と大きさを確かめ、DynamoDB に **「アップロード待ち」** の項目を作る
3. Lambda が、**条件付きの署名付き URL（POST ポリシー）** を作って返す
4. 画面が、受け取った値と画像を **S3 に直接 POST** する。S3 が **条件と署名** を確かめる
5. S3 が「オブジェクトができた」イベントを出す（05 章へ）

## 2. 署名付き URL：PUT と POST ポリシー

S3 の署名付きの許可証には、2 つの形があります。

| | 署名付き URL（PUT） | 署名付き POST（POST ポリシー） |
|---|---|---|
| 送り方 | URL に、ファイルの中身をそのまま `PUT` する | フォーム（`multipart/form-data`）で、決められた値 + ファイルを `POST` する |
| 作り方（boto3） | `generate_presigned_url('put_object', ...)` | `generate_presigned_post(...)` |
| 大きさの範囲を決める | **できない**（`Content-Length` を固定する方法はあるが、範囲は指定できない） | **できる**（`content-length-range`） |
| 種類を決める | 署名に `Content-Type` を含めれば、同じ値で送る必要がある | 条件に書ける（完全一致・前方一致） |
| 向いている場面 | サーバーやスクリプトからのアップロード、マルチパートアップロード | **ブラウザのフォームからのアップロード** |

この教材では、**大きさの上限を S3 に守らせたい** ので **POST ポリシー** を使います。

`lambda/api/app.py` の `create_upload` を開いてみましょう。

```python
post = s3.generate_presigned_post(
    Bucket=BUCKET_NAME,
    Key=key,                                         # uploads/<画像 ID>.jpg（API が決める）
    Fields={"Content-Type": content_type},
    Conditions=[
        {"Content-Type": content_type},                 # 申告した種類と同じであること
        ["content-length-range", 1, MAX_UPLOAD_BYTES],  # 大きさの上限
    ],
    ExpiresIn=UPLOAD_URL_EXPIRES,                    # 300 秒
)
```

返ってくる値は、次のような形です（値は短くしています）。

```json
{
  "url": "https://<バケット名>.s3.ap-northeast-1.amazonaws.com/",
  "fields": {
    "Content-Type": "image/jpeg",
    "key": "uploads/1765265000000-1a2b3c4d.jpg",
    "x-amz-algorithm": "AWS4-HMAC-SHA256",
    "x-amz-credential": "ASIA.../20261209/ap-northeast-1/s3/aws4_request",
    "x-amz-date": "20261209T010203Z",
    "x-amz-security-token": "IQoJb3JpZ2luX2Vj...",
    "policy": "eyJleHBpcmF0aW9uIjogIjIwMjYtMTIt...",
    "x-amz-signature": "8f3c..."
  }
}
```

- `policy` は、**条件の一覧**（バケット・キー・種類・大きさの範囲・有効期限）を Base64 にしたものです。
- `x-amz-signature` は、その policy に **Lambda の権限で署名** したものです。policy を 1 文字でも書き換えると、署名が合わなくなります。
- **キー（保存する場所）は API が決めます**。利用者が好きな名前で、ほかの人の画像を上書きすることはできません。

> [!NOTE]
> 署名付きの許可証は、**作った人（API の Lambda）の権限を超えられません**。有効期限（この教材では 300 秒）を過ぎると使えなくなります。Lambda の一時的な認証情報（`x-amz-security-token`）の期限が先に切れた場合も、そこで使えなくなります。

### 「アップロード待ち」の項目を先に作る理由

API は、URL を返す前に DynamoDB に `status = WAITING_UPLOAD` の項目を作っています。ワークフローは、**この項目があるときだけ** 処理を進めます（05 章の `ClaimImage`）。

- API を通さずに置かれたファイル（だれかが自分の権限で直接置いたもの）は処理しない
- 同じ画像で 2 回起動されても、2 回目は処理しない（**冪等性**、07 章）
- 画面は、アップロードの直後から状態を表示できる

1 日たってもアップロードされなかった項目は、**TTL**（`expiresAt`）で DynamoDB が自動で消します。

## 3. 画面を開く

画面は、自分の PC で小さな Web サーバーを動かして開きます。新しいターミナルを開き、教材フォルダで次を実行します。

```bash
cd web
python -m http.server 8000
```

ブラウザで **http://localhost:8000/** を開きます。上の欄に、03 章で書き出した `web/config.json` の API の URL が表示されていれば準備完了です。

> [!TIP]
> `config.json` を作っていない場合は、03 章の出力の `ApiUrl` を上の欄に貼り付けて **保存** を押してください（ブラウザの localStorage に保存されます）。
> Web サーバーを止めるときは、そのターミナルで `Ctrl + C` を押します。

## 4. 画像を投稿してみる

1. **タイトル**（例：夕焼けの山）と **ニックネーム** を入れます。
2. **画像** で `tools/samples/landscape.jpg` を選び、**投稿する** を押します。
3. 「自分の投稿」に、**アップロード待ち → 処理中 → 公開** と、バッジと横の帯が変わっていく様子を見ます（10 秒ほど）。
4. 公開されると、サムネイルと **ラベル**（Rekognition が付けたタグ）が表示され、右の **新着ギャラリー** にも出てきます。

`pet.png` も投稿してみましょう。

### 開発者ツールで通信を見る

ブラウザの開発者ツール（`F12`）の **ネットワーク** タブを開いてから、もう一度投稿してみましょう。

| 順番 | リクエスト | 相手 | 応答 |
|---|---|---|---|
| 1 | `POST /api/uploads` | API Gateway | `201`（署名付き URL） |
| 2 | `POST /`（`OPTIONS` が先に出ることもある） | **S3**（`<バケット名>.s3.ap-northeast-1.amazonaws.com`） | `204`（成功、本文なし） |
| 3 | `GET /api/images/<画像 ID>` | API Gateway | `200`。2 秒ごとに何回も呼ばれる（**ポーリング**） |

2 番目が **API ではなく S3 に直接** 送られていることを確かめてください。

### スクリプトからも投稿できる

`tools` フォルダ（venv を有効にした状態）で、画面と同じ手順を Python で行えます。

```bash
python upload.py samples/flowers.jpg --title "花だん" --owner aoi
```

```text
[1] 署名付き URL をもらう: flowers.jpg（54,019 バイト, image/jpeg, testMode=none）
    imageId=1765265012345-9f8e7d6c  key=uploads/1765265012345-9f8e7d6c.jpg  有効期限=300 秒
[2] S3 に直接アップロードする（POST ポリシー）
    → 204（成功）
[3] 状態が変わるのを待つ（ポーリング）
    0.3 秒  WAITING_UPLOAD
    1.6 秒  PROCESSING
    6.2 秒  PUBLISHED  labels=Flower,Plant,...
```

（ラベルの中身と時間は、実行のたびに少し違います。）

## 5. 制限を試す：どこで止まるか

制限は **3 か所** にかけています。わざと条件に合わないものを送って、どこで止まるかを確かめましょう。

![制限をかける場所と、その限界](../images/upload-guards.svg)

| 場所 | 確かめること | 破れるか |
|---|---|---|
| ① 画面の JS | 種類（JPEG / PNG）・大きさ（5 MB） | **簡単に破れる**（親切のため） |
| ② API の Lambda | 申告された種類・大きさ・タイトル | **申告にうそをつけば** すり抜けられる |
| ③ S3 の POST ポリシー | キー・種類（申告と同じ）・**実際の大きさ**・有効期限・署名 | 破れない（S3 が確かめる） |

`tools` フォルダで、次のシナリオを順に実行します。

```bash
python scenarios.py wrong-type
python scenarios.py too-big
python scenarios.py type-mismatch
```

| シナリオ | 何をするか | 結果 |
|---|---|---|
| `wrong-type` | 種類を `image/gif` と申告する | ② の API が **400** で断る |
| `too-big` | 大きさを **1000 バイトとうそをついて** URL をもらい、6 MB のファイルを送る | ② はすり抜けるが、③ の S3 が **400（`EntityTooLarge`）** で断る |
| `type-mismatch` | `image/jpeg` で URL をもらい、フォームの `Content-Type` を `text/html` に書き換えて送る | ③ の S3 が **403（`AccessDenied`）**。policy の条件と合わない |

画面でも試せます。**学習用：わざと失敗させる** を開いて **画面のチェックをしないで送る** に印を付け、`too_big.jpg` を投稿すると、① をすり抜けても ③ で止まることが分かります。

> [!IMPORTANT]
> **画面のチェックは「親切」、本当の守りはサーバー側** です。画面の JS は、開発者ツールで書き換えたり、スクリプトから API を直接呼んだりすれば、簡単に飛ばせます。

## 6. 制限の「限界」

POST ポリシーでも、守れないことがあります。

- **`Content-Type` は「申告」にすぎない**：S3 が確かめるのは「申告した値と同じか」だけで、**ファイルの中身が本当に画像か** は確かめません。`image/jpeg` と申告して、中身がでたらめなファイル（`broken.jpg`）を送ることはできます。
- **画素数は分からない**：ファイルが小さくても、展開すると巨大になる画像（`huge_pixels.png`。白一色の 8000 × 8000）は送れてしまいます。
- **何回でも送れる**：有効期限の間なら、同じ許可証で何回も送れます（同じキーに上書きされるだけ）。

そこで、**中身の確認はアップロードのあとのワークフローで行います**。サムネイルの Lambda が実際に画像として開けるか・画素数が上限を超えていないかを確かめ、だめなら「失敗」にします（07 章）。

> [!TIP]
> 「入口で安く止められるものは入口で止め、中身を見ないと分からないものは後ろで確かめる」のが、ファイルのアップロードの基本の考え方です。

## 7. S3 と DynamoDB を見る

- **S3** → バケット → `uploads/` に元の画像、`thumbnails/` にサムネイル（320 px の JPEG）があります。`too-big` で送ったファイルは **ありません**。
- **DynamoDB** → **テーブル** → `image-pipeline-images` → **項目を探索**：`IMG#...` の項目の `status`・`labelsJson`・`executionArn` を見てみましょう。`wrong-type` で断られたものは項目自体がなく、`too-big` で断られたものは `WAITING_UPLOAD` のまま残っています（1 日後に TTL で消えます）。

---

## ✅ チェックリスト

- [ ] 画像を S3 に直接アップロードする理由を説明できる
- [ ] PUT と POST ポリシーの違いを説明できる
- [ ] 画面から投稿し、アップロード待ち → 処理中 → 公開 の変化を見た
- [ ] 開発者ツールで、画像が S3 に直接送られていることを確かめた
- [ ] `wrong-type`・`too-big`・`type-mismatch` で、どこで止まるかを確かめた
- [ ] POST ポリシーでは守れないこと（中身・画素数）を説明できる

## 💡 考えてみよう

- 署名付き URL の有効期限を 1 週間のように長くすると、どんな困ったことが起きるでしょうか？
- `key`（保存する場所）を、API ではなく利用者が決められるようにすると、どんな困ったことが起きるでしょうか？

<details>
<summary>解答例</summary>

- URL（フォームの値）が漏れたとき、長い間 **だれでも** その場所にアップロードできてしまいます。画面のログや、ブラウザの履歴、共有したスクリーンショットなどから漏れることがあります。有効期限は、アップロードに必要な時間より少し長いくらい（数分）にするのが基本です。なお、署名に使った一時的な認証情報の期限が先に切れると、URL の有効期限が長くてもそこで使えなくなります。
- ほかの人の画像と同じキーを指定して **上書き** したり、`thumbnails/` に偽のサムネイルを置いたり、ワークフローの起動の条件（`uploads/`）を外れた場所に置いて検査をすり抜けたりできてしまいます。キーは、API が **推測しにくい ID** で決め、ポリシーの条件に入れて固定するのが安全です。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 EventBridge と Step Functions →](05-eventbridge-stepfunctions.md)
