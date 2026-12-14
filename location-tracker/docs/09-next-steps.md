# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

---

## 1. 発展課題

難易度：★ かんたん ／ ★★ ふつう ／ ★★★ チャレンジ

| # | 課題 | 難易度 | ヒント |
|---|---|---|---|
| 1 | 自分の学校や駅にジオフェンスを追加する | ★ | `geofences.json` に追加して `python geofences.py put`。シミュレーターの `ROUTE` も書き換えて通らせてみよう |
| 2 | 多角形のジオフェンスを作る | ★ | `Geometry` を `{"Polygon": [[[経度, 緯度], ...]]}` にする。最初と最後の点は同じにし、反時計回りに並べる |
| 3 | 配送バイクを 2 台にする（`delivery-02`） | ★★ | CDK で `CfnThing` を追加 → `register_device.py --thing delivery-02` → `simulator.py --thing delivery-02`。ダッシュボードで 2 台を表示するには JavaScript の変更が必要 |
| 4 | GPS のブレで通知がばたつく問題を解決する | ★★ | `simulator.py --jitter 30` でブレを再現 → トラッカーの `positionFiltering` を `DistanceBased` に変えて比較する |
| 5 | 「到着から 5 分以上滞在したら配達完了」と判定する | ★★ | `geofence_handler` で、EXIT のときに同じジオフェンスの直前の ENTER を DynamoDB から探し、時刻の差を計算する |
| 6 | API キーにリファラー制限を付ける | ★★ | CDK の `restrictions.allowReferers` に、ダッシュボードを置く URL を指定する（HTML を S3 + CloudFront で公開する必要がある） |
| 7 | 次のお客様までの道順と到着予定時刻を出す | ★★★ | Amazon Location の **Routes**（`CalculateRoutes`）を使う。Lambda に `geo-routes` の権限を追加する |
| 8 | 住所からジオフェンスを作る | ★★★ | Amazon Location の **Places**（ジオコーディング）で住所を緯度・経度に変換する |
| 9 | スマホの GPS から位置を送る | ★★★ | ブラウザの `navigator.geolocation` で位置を取得し、Amazon Cognito の ID プールで一時的な認証情報をもらって、`BatchUpdateDevicePosition` を直接呼ぶ |
| 10 | 現在地をリアルタイムで受け取る | ★★★ | トラッカーの `eventBridgeEnabled` で位置更新イベントを受け取り、API Gateway の WebSocket API でブラウザに配信する |

> [!WARNING]
> 追加したサービス（Places、Routes、CloudFront など）にも料金がかかります。終わったら必ず削除しましょう。

## 2. 実機で動かす（GPS モジュール）

シミュレーターを本物の GPS に置き換えてみましょう。

**必要なもの（例）**

- Raspberry Pi（Wi-Fi やモバイル回線に接続できるもの）
- USB またはシリアル接続の GPS モジュール（NMEA 形式で出力するもの）

**手順の概要**

1. GPS モジュールを接続し、`gpsd` などで位置が取得できることを確認します。
2. この教材の `device` フォルダを Raspberry Pi にコピーし、仮想環境を作ってパッケージをインストールします。
3. `simulator.py` の `read_gps()` を、GPS モジュールから緯度・経度を読み取るコードに書き換えます。戻り値の形（`lat`、`lon`、`speed`、`battery`）だけを守れば、他の部分は変更不要です。
4. 証明書は **Raspberry Pi 上で** `register_device.py` を実行して作るのがおすすめです（秘密鍵をコピーして持ち運ばずに済みます）。

> [!TIP]
> GPS は屋内ではほとんど受信できません。窓際や屋外で試しましょう。

> [!CAUTION]
> 実際の位置情報は **個人情報** です。自分以外の人の位置を記録する場合は、必ず本人の同意を得てください。データの保存期間（今回は 30 日）や、誰が見られるかも意識しましょう。

## 3. トラブルシューティング

### デバイスが接続できない

| 症状・エラー | 原因と対処 |
|---|---|
| `AWS_IO_SOCKET_TIMEOUT` などでつながらない | ネットワークでポート 8883 が塞がれている可能性があります。`python simulator.py --port 443` を試してください |
| 接続直後に切断される／`AWS_ERROR_MQTT_UNEXPECTED_HANGUP` | ポリシーで拒否されています。クライアント ID がモノの名前と一致しているか、証明書にモノとポリシーが紐づいているかを確認します |
| `register_device.py` で `ResourceNotFoundException` | CDK のデプロイが終わっていないか、リージョンが違います。`aws configure get region` を確認します |
| `config.delivery-01.json が既にあります` | すでに登録済みです。作り直す場合は `unregister_device.py` を先に実行します |

### トラッカーに位置が入らない

上流から順番に確認していきます。

1. **IoT Core に届いているか**：MQTT テストクライアントで `tracker/#` を購読して確認
2. **ルールが失敗していないか**：CloudWatch のロググループ `/location-tracker/iot-rule-errors` を確認
3. **トラッカーに入っているか**：`aws location get-device-position --tracker-name DeliveryTracker --device-id delivery-01`

`ResourceNotFoundException`（デバイスが見つからない）の場合は、ルールの経度・緯度の指定や、メッセージの項目名（`lat`、`lon`、`ts`）を確認しましょう。

### 到着・出発のメールが届かない

| 確認すること | 方法 |
|---|---|
| ジオフェンスが登録されているか | `python geofences.py list` |
| トラッカーとジオフェンスが関連付けられているか | コンソールのトラッカーの詳細で、リンクされたジオフェンスコレクションを確認 |
| Lambda が呼ばれているか | `aws logs tail /aws/lambda/location-tracker-geofence-handler --follow` |
| メールの購読を承認したか | 03 章の **Confirm subscription**。迷惑メールフォルダも確認 |

### 地図が表示されない

| 症状 | 対処 |
|---|---|
| 地図の部分が真っ白・グレーのまま | API キーが間違っている、またはリージョンが違います。ブラウザの開発者ツール（F12）の **コンソール** と **ネットワーク** タブで、`403` エラーが出ていないか確認します |
| `取得に失敗しました: Failed to fetch` | `ApiUrl` が間違っている可能性があります。末尾に `/positions` などを付けずに貼り付けます |
| 地図は出るが軌跡がない | シミュレーターが止まっているか、期間が短すぎます。「直近 1 時間」で試します |

### デプロイ・削除のエラー

| 症状 | 対処 |
|---|---|
| `This stack uses assets, so the toolkit stack must be deployed` | 02 章の `npx cdk bootstrap` を実行します |
| `DeliveryTracker already exists` などの名前の衝突 | 同じアカウント・リージョンに、すでに同じ名前のリソースがあります。前回の削除漏れがないか確認します |
| `cdk destroy` が失敗する | [08 後片付け](08-cleanup.md) の「うまく削除できないとき」を参照します |

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
