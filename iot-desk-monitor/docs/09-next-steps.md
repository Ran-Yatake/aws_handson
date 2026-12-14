# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

---

## 1. 発展課題

難易度：★ かんたん ／ ★★ ふつう ／ ★★★ チャレンジ

| # | 課題 | 難易度 | ヒント |
|---|---|---|---|
| 1 | アラートのしきい値（1000 / 800 ppm）を変更する | ★ | `desk-monitor-stack.ts` の `CO2_ALERT_PPM` などの環境変数を変えて、`npx cdk deploy` |
| 2 | デバイスを 2 台に増やす（`desk-02`） | ★★ | CDK で `CfnThing` を追加 → `register_device.py --thing desk-02` → `simulator.py --thing desk-02`。ポリシーとルールは変更不要なことを確認しよう |
| 3 | 温度が 28℃ を超えたらアラートを出す | ★★ | `check_co2()` を参考に、状態の項目を分けて実装する |
| 4 | アラートのしきい値を Device Shadow で管理する | ★★ | `desired.co2AlertPpm` を追加し、デバイス側で判定してみる（エッジ処理） |
| 5 | Kinesis Data Firehose で S3 にも保存し、Athena で SQL 分析する | ★★★ | 同じストリームに 2 つ目の読み手を追加する体験。Parquet 形式への変換にも挑戦 |
| 6 | ダッシュボード API に認証を付ける | ★★★ | Amazon Cognito ユーザープールと HTTP API の JWT オーソライザー |
| 7 | 1 時間ごとの平均値を集計する | ★★★ | Managed Service for Apache Flink のウィンドウ集計、または EventBridge Scheduler + Lambda |
| 8 | Lambda をテストする | ★★ | `to_item()` と `check_co2()` の単体テストを `pytest` で書く（DynamoDB はモックにする） |

> [!WARNING]
> 課題 5・7 で追加するサービス（Firehose、Flink など）にも料金がかかります。終わったら必ず削除しましょう。

## 2. 実機で動かす（Raspberry Pi + CO2 センサー）

シミュレーターを本物のセンサーに置き換えてみましょう。

**必要なもの（例）**

- Raspberry Pi（Wi-Fi に接続できるもの）
- CO2 センサー **SCD41**（CO2・温度・湿度を測れる。I2C 接続）
- ジャンパーワイヤー

**手順の概要**

1. Raspberry Pi で I2C を有効にし（`sudo raspi-config` → Interface Options → I2C）、センサーを配線します（3.3V、GND、SDA、SCL）。
2. この教材の `device` フォルダを Raspberry Pi にコピーし、仮想環境を作ります。
3. センサー用のライブラリをインストールします。

   ```bash
   pip install -r requirements.txt adafruit-circuitpython-scd4x
   ```

4. `simulator.py` の `read_sensor()` を、次のように書き換えます。

   ```python
   import board
   import adafruit_scd4x

   i2c = board.I2C()
   scd4x = adafruit_scd4x.SCD4X(i2c)
   scd4x.start_periodic_measurement()  # 約 5 秒ごとに測定される

   def read_sensor():
       while not scd4x.data_ready:
           time.sleep(0.5)
       return {
           "temperature": round(scd4x.temperature, 1),
           "humidity": round(scd4x.relative_humidity, 1),
           "co2": scd4x.CO2,
       }
   ```

5. 証明書は **Raspberry Pi 上で** `register_device.py` を実行して作るのがおすすめです（秘密鍵をコピーして持ち運ばずに済みます）。

> [!TIP]
> コードの他の部分（接続、Shadow、送信）は **一切変更不要** です。「センサーの読み取り」と「クラウドとの通信」を分けて書いておくと、こうした差し替えが簡単になります。

## 3. トラブルシューティング

### デバイスが接続できない

| 症状・エラー | 原因と対処 |
|---|---|
| `AWS_IO_SOCKET_TIMEOUT` などでつながらない | ネットワークでポート 8883 が塞がれている可能性があります。`python simulator.py --port 443` を試してください |
| 接続直後に切断される／`AWS_ERROR_MQTT_UNEXPECTED_HANGUP` | ポリシーで拒否されています。クライアント ID がモノの名前と一致しているか、証明書にモノとポリシーが紐づいているかを確認します（IoT Core → セキュリティ → 証明書） |
| `TLS` 関連のエラー | 証明書ファイルのパスが正しいか、`config.desk-01.json` のエンドポイントが **自分のアカウント・リージョン** のものかを確認します |
| `register_device.py` で `ResourceNotFoundException` | CDK のデプロイが終わっていないか、リージョンが違います。`aws configure get region` を確認します |
| `config.desk-01.json が既にあります` | すでに登録済みです。作り直す場合は `unregister_device.py` を先に実行します |

### データが DynamoDB に入らない

上流から順番に確認していきます。

1. **IoT Core に届いているか**：MQTT テストクライアントで `desk/#` を購読して確認
2. **ルールが失敗していないか**：CloudWatch のロググループ `/desk-monitor/iot-rule-errors` を確認
3. **Kinesis に入っているか**：Kinesis のデータビューアー、またはモニタリングの `Incoming records`
4. **Lambda がエラーになっていないか**：`aws logs tail /aws/lambda/desk-monitor-processor --follow`

> [!TIP]
> 「データが流れる経路を、上流から 1 段ずつ確認する」のは、データ基盤のトラブル対応の基本です。

### ダッシュボードに何も表示されない

| 症状 | 対処 |
|---|---|
| `取得に失敗しました: Failed to fetch` | URL が間違っている可能性があります。`ApiUrl` を `…/readings` まで含めて貼り付けたか確認します |
| `0 件のデータ` | シミュレーターが止まっているか、期間が短すぎます。「直近 1 時間」で試します。デバイス ID が `desk-01` か確認します |
| `HTTP 500` | `aws logs tail /aws/lambda/desk-monitor-api` でエラーを確認します |

### デプロイ・削除のエラー

| 症状 | 対処 |
|---|---|
| `This stack uses assets, so the toolkit stack must be deployed` | 02 章の `npx cdk bootstrap` を実行します |
| `desk-monitor-stream already exists` などの名前の衝突 | 同じアカウント・リージョンに、すでに同じ名前のリソースがあります。前回の削除漏れがないか確認します |
| `cdk destroy` が失敗する | [08 後片付け](08-cleanup.md) の「うまく削除できないとき」を参照します |

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
