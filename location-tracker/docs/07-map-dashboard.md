# 07 地図ダッシュボード

[← 06 到着・出発を通知](06-geofence-events.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **API キー** で Amazon Location の地図を表示できる
- 地図の上に **ジオフェンス・走った軌跡・現在地・到着出発の記録** を表示する
- API キーの **制限** の考え方を説明できる

---

## 1. ダッシュボードのしくみ

![地図ダッシュボードのしくみ](../images/dashboard-flow.svg)

ダッシュボード（`dashboard/index.html`）は、2 つの経路でデータを集めます。

| 経路 | 何を取得するか | どこから |
|---|---|---|
| **A. 地図タイル** | 背景の地図の画像・スタイル | Amazon Location の **Maps API**（API キーで直接） |
| **B. データ** | 位置の履歴、ジオフェンス、到着・出発の記録 | **API Gateway → Lambda (api)** → トラッカー / ジオフェンス / DynamoDB |

地図の表示には、オープンソースの **MapLibre GL JS** を使っています。

## 2. API キーとは

![API キーのしくみ](../images/map-api-key.svg)

地図はブラウザから直接 Amazon Location に取りに行くので、ブラウザに「鍵」を持たせる必要があります。そこで使うのが **API キー** です。

- API キーは HTML に書いて使うので、**ページを見た人は誰でもキーを見られます**。
- そのため、キーには「**できること**」を最小限に絞った **制限** を付けます。

03 章の CDK では、次のように制限しました。

| 制限 | 設定 | 意味 |
|---|---|---|
| 許可する操作 | `geo-maps:GetTile`, `geo-maps:GetStaticMap` | 地図の取得 **だけ** できる。位置の書き込みや削除はできない |
| 許可するリソース | `provider/default` | 標準の地図だけ |
| 有効期限 | なし (`noExpiry`) | 学習用のため。本番では期限を設定する |
| 許可するリファラー | 未設定 | どのサイトからでも使える。09 章の発展課題で設定する |

> [!CAUTION]
> AWS のアクセスキー（IAM のキー）は、**絶対に** HTML や JavaScript に書いてはいけません。ブラウザで使ってよいのは、このように制限した API キーだけです。

## 3. API キーの値を取得する

キーの値は、CDK の Outputs には表示されません（秘密の値を画面やログに残さないため）。次のコマンドで取得します。

```bash
aws location describe-key --key-name DeliveryMapKey --query Key --output text
```

`v1.public.` で始まる長い文字列が表示されます。これが API キーです。

## 4. ダッシュボードを表示する

1. `dashboard/index.html` をブラウザで開きます（ダブルクリック、またはブラウザにドラッグ＆ドロップ）。
2. 次の値を入力します。

   | 入力欄 | 値 |
   |---|---|
   | ApiUrl | 03 章の `ApiUrl`（`https://…amazonaws.com`） |
   | 地図の API キー | 手順 3 で取得した `v1.public.…` |
   | リージョン | `ap-northeast-1`（そのまま） |
   | デバイス ID | `delivery-01`（そのまま） |

3. **表示** をクリックします。

東京駅周辺の地図に、次のものが表示されます。

- 紫の点線の円：**ジオフェンス**（配送センター、お客様A、お客様B）
- オレンジの線：**走った軌跡**（トラッカーに保存された位置の履歴）
- 🛵：**現在地**（5 秒ごとに更新）
- 右側のリスト：**到着・出発の記録**（DynamoDB）

🛵 が円の中に入ると、少し遅れて右側のリストに「到着」が追加され、メールも届きます。

> [!TIP]
> 軌跡の点は約 30 秒ごとになっています。これは、05 章で説明したトラッカーの **TimeBased フィルタリング** で、位置の保存が 30 秒に 1 回に間引かれているためです。

## 5. コードを読んでみよう

### 地図の作成

```js
const styleUrl = `https://maps.geo.${region}.amazonaws.com/v2/styles/Standard/descriptor?key=${apiKey}&color-scheme=Light`;
map = new maplibregl.Map({
  container: 'map',
  style: styleUrl,
  center: [139.7615, 35.6775], // [経度, 緯度] の順！
  zoom: 14.5,
});
```

- `style` に、Amazon Location の **地図スタイルの URL** を指定しています。スタイルとは、「道路は何色で、文字はどのフォントで…」という地図の見た目の定義です。
- MapLibre でも、座標は **[経度, 緯度]** の順です。

### 円を描く

Location Service のジオフェンスは「中心と半径」で表されますが、地図に描けるのは多角形です。そこで、`circleToPolygon()` で円周上の 64 個の点を計算し、多角形に変換しています。

```js
const dLat = (radiusMeters * Math.sin(angle)) / 111320;
const dLon = (radiusMeters * Math.cos(angle)) / (111320 * Math.cos(lat * Math.PI / 180));
```

緯度 1 度は約 111,320 m です。経度 1 度の長さは、緯度が高くなる（北に行く）ほど短くなるため、`cos(緯度)` で補正しています。

### データの取得

```js
const [pos, ev] = await Promise.all([
  api('/positions', { deviceId, minutes: form.minutes.value }),
  api('/events', { deviceId }),
]);
```

位置の履歴とイベントの記録を **同時に** 取得し、5 秒ごとに更新しています。

## 6. API を直接たたいてみる

ブラウザのアドレスバーに次の URL を入れて、API が返す JSON を見てみましょう（`ApiUrl` の後ろにパスを付けます）。

```text
https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/geofences
https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/positions?deviceId=delivery-01&minutes=5
https://xxxxxxxxxx.execute-api.ap-northeast-1.amazonaws.com/events?deviceId=delivery-01
```

> [!WARNING]
> この API には **認証がありません**。URL と API キーを公開しないでください。
> また、地図ダッシュボードを **開きっぱなしにすると、地図タイルの取得と API の呼び出しで料金がかかり続けます**。使い終わったらタブを閉じましょう。

---

## ✅ チェックリスト

- [ ] `aws location describe-key` で API キーを取得した
- [ ] ダッシュボードに地図・ジオフェンス・軌跡・現在地が表示された
- [ ] 到着・出発の記録がリストに表示された

## 💡 考えてみよう

- API キーの「許可する操作」に `geo-places:*`（場所の検索）を追加すると、何ができるようになり、どんなリスクが増えるでしょうか？
- 現在地の更新を 5 秒ごとのポーリング（定期的な問い合わせ）ではなく、リアルタイムで受け取るには、どんな方法があるでしょうか？（ヒント：WebSocket、AWS IoT Core のブラウザからの購読）

[← 06 到着・出発を通知](06-geofence-events.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
