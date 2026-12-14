# 06 到着・出発を通知しよう

[← 05 デバイスから位置を送る](05-device.md) ｜ [目次](../README.md) ｜ [次へ：07 地図ダッシュボード →](07-map-dashboard.md)

## この章のゴール

- ジオフェンスの **ENTER / EXIT イベント** がいつ発生するかを説明できる
- **EventBridge** のイベントパターンとルールのしくみを説明できる
- 到着・出発の **メール** を受け取り、**記録** を確認する

シミュレーターは動かしたままにしておいてください。

---

## 1. ENTER / EXIT イベントはいつ発生する？

![ジオフェンスイベントの発生タイミング](../images/geofence-events.svg)

イベントは、デバイスがジオフェンスの **境界をまたいだ瞬間だけ** 発生します。

| 状況 | イベント |
|---|---|
| 柵の外 → 中 | **ENTER**（到着） |
| 柵の中 → 外 | **EXIT**（出発） |
| 柵の中にいるまま（配達中の 30 秒間など） | **発生しない** |
| 柵の外にいるまま | **発生しない** |

シミュレーターが 1 周すると、次の 6 つのイベントが順番に発生します。

1. EXIT `depot`（配送センターを出発）
2. ENTER `customer-a`（お客様Aに到着）
3. EXIT `customer-a`
4. ENTER `customer-b`
5. EXIT `customer-b`
6. ENTER `depot`（配送センターに戻る）

> [!NOTE]
> シミュレーターは配送センターの中からスタートします。最初の位置が柵の中だった場合に `depot` への ENTER イベントが届くかどうかも、ログで確認してみましょう。

## 2. EventBridge のしくみ

![EventBridge から Lambda への流れ](../images/eventbridge-flow.svg)

Location Service は、ジオフェンスの出入りを次のような **イベント** として EventBridge に送ります（一部省略）。

```json
{
  "source": "aws.geo",
  "detail-type": "Location Geofence Event",
  "detail": {
    "EventType": "ENTER",
    "GeofenceId": "customer-a",
    "DeviceId": "delivery-01",
    "SampleTime": "2026-12-08T05:02:31.000Z",
    "Position": [139.756, 35.6735],
    "GeofenceProperties": { "name": "お客様A（日比谷公園）" }
  }
}
```

EventBridge の **ルール** は、イベントが **パターン** に合うかを調べ、合うものだけを **ターゲット**（今回は Lambda）に届けます。

```json
{
  "source": ["aws.geo"],
  "detail-type": ["Location Geofence Event"]
}
```

パターンに書いた項目が **すべて一致** したイベントだけが届きます。例えば、ENTER だけを受け取りたい場合は、次のように書けます。

```json
{
  "source": ["aws.geo"],
  "detail-type": ["Location Geofence Event"],
  "detail": { "EventType": ["ENTER"] }
}
```

## 3. Lambda (geofence_handler) の処理

`lambda/geofence_handler/index.py` を開いて、処理を追いかけてみましょう。

```python
detail = event["detail"]
event_type = detail["EventType"]                      # ENTER / EXIT
geofence_name = (detail.get("GeofenceProperties") or {}).get("name", geofence_id)
lon, lat = detail["Position"]                         # [経度, 緯度] の順！

table.put_item(Item={...})                            # 1. DynamoDB に記録
sns.publish(TopicArn=TOPIC_ARN, Subject=..., Message=...)  # 2. メールで通知
```

- 04 章でジオフェンスに付けた `name` プロパティが、イベントに入って届いています。だから、メールに「お客様A（日比谷公園）」と分かりやすい名前を書けます。
- `Position` を `lon, lat` の順に取り出しているところにも注目しましょう。

## 4. メールを確認する

シミュレーターを動かしてから 3〜4 分ほどで、お客様A に到着し、次のようなメールが届きます。

> **件名：** [配送トラッキング] delivery-01 が お客様A（日比谷公園） に到着しました
>
> delivery-01 が お客様A（日比谷公園） に到着しました
>
> 時刻: 2026-12-08 14:05:41（日本時間）
> 位置: 緯度 35.67412 / 経度 139.75621
> 地図: https://www.openstreetmap.org/?mlat=35.67412&mlon=139.75621#map=17/35.67412/139.75621

メール内のリンクを開くと、地図でその場所を確認できます。

**メールが届かないときは**

- 03 章の **Confirm subscription** をクリックしたか確認してください。
- Lambda のログを確認します。

  ```bash
  aws logs tail /aws/lambda/location-tracker-geofence-handler --follow
  ```

  `通知しました:` というログが出ていれば、Lambda までは正しく動いています。ログが何も出ていない場合は、ジオフェンスが登録されているか（04 章）、トラッカーに位置が届いているか（05 章）を確認しましょう。

## 5. 記録を確認する

1. **DynamoDB → 項目を探索 → TrackerGeofenceEvents** を開きます。
2. **クエリ** を選び、パーティションキー `deviceId` に `delivery-01` を入力して **実行** します。
3. `sampleTime` の順に、到着 (`ENTER`)・出発 (`EXIT`) の記録が並んでいることを確認します。

## 6. （発展）自分でイベントを起こしてみる

シミュレーターを使わずに、CLI でトラッカーに直接位置を書き込んで、イベントを起こすこともできます。

```bash
aws location batch-update-device-position --tracker-name DeliveryTracker --updates file://test-position.json
```

`device/test-position.json` を自分で作り、お客様B の中心付近の位置を書いてみましょう。

```json
[
  { "DeviceId": "test-01", "Position": [139.7630, 35.6751], "SampleTime": "2026-12-08T06:00:00Z" }
]
```

`SampleTime` は **現在時刻に近い時刻**（UTC）にしてください。`test-01` がお客様Bに到着したメールが届けば成功です。

---

## ✅ チェックリスト

- [ ] 到着メールと出発メールが届いた
- [ ] DynamoDB に ENTER / EXIT の記録が残っていることを確認した
- [ ] Lambda のログで、届いたイベントの中身を確認した

## 💡 考えてみよう

- 「お客様の場所に 5 分以上いたら、配達完了とみなす」機能を作るには、どうすればよいでしょうか？（ヒント：ENTER と EXIT の時刻の差）
- 「配送センターを出発したら、お客様にメールを送る」ように変えるには、どこを変更すればよいでしょうか？

[← 05 デバイスから位置を送る](05-device.md) ｜ [目次](../README.md) ｜ [次へ：07 地図ダッシュボード →](07-map-dashboard.md)
