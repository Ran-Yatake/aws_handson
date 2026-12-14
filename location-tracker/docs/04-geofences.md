# 04 ジオフェンスを作ろう

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 デバイスから位置を送る →](05-device.md)

## この章のゴール

- **ジオフェンス**（地図上の仮想の柵）を登録できる
- ジオフェンスの定義（中心・半径・プロパティ）を読み書きできる

---

## 1. 今回作るジオフェンス

![ジオフェンスと配送ルート](../images/geofence-events.svg)

配送バイクは、次のルートを周回します。

**配送センター（東京駅）→ お客様A（日比谷公園）→ お客様B（有楽町）→ 配送センター**

それぞれの場所を、**半径 150 m の円** で囲みます。

| ID | 名前 | 中心 [経度, 緯度] | 半径 |
|---|---|---|---|
| `depot` | 配送センター（東京駅） | [139.7671, 35.6812] | 150 m |
| `customer-a` | お客様A（日比谷公園） | [139.7560, 35.6735] | 150 m |
| `customer-b` | お客様B（有楽町） | [139.7630, 35.6751] | 150 m |

## 2. 定義ファイルを見てみよう

`device/geofences.json` を開きます。

```json
{
  "id": "customer-a",
  "name": "お客様A（日比谷公園）",
  "center": [139.7560, 35.6735],
  "radiusMeters": 150
}
```

`center` は **[経度, 緯度]** の順です（01 章の「順番の落とし穴」を思い出しましょう）。

`device/geofences.py` の `put()` では、これを Location Service の形式に変換して登録しています。

```python
entries.append({
    "GeofenceId": g["id"],
    "Geometry": {"Circle": {"Center": g["center"], "Radius": g["radiusMeters"]}},
    "GeofenceProperties": {"name": g["name"]},
})
geo.batch_put_geofence(CollectionName=COLLECTION_NAME, Entries=entries)
```

- **Geometry**：柵の形です。**円 (Circle)** のほかに、**多角形 (Polygon)** も使えます。
- **GeofenceProperties**：柵に付けるメモです。ここで付けた `name` は、06 章のイベントにも一緒に入って届きます。

## 3. ジオフェンスを登録する

`device` フォルダで、仮想環境を有効化してから実行します（02 章の手順 7）。

```bash
cd device
python geofences.py put
```

```text
登録しました: depot
登録しました: customer-a
登録しました: customer-b
```

登録できたか確認します。

```bash
python geofences.py list
```

```text
- depot        配送センター（東京駅）     円 中心=[139.7671, 35.6812] 半径=150.0m (ACTIVE)
- customer-a   お客様A（日比谷公園）      円 中心=[139.756, 35.6735] 半径=150.0m (ACTIVE)
- customer-b   お客様B（有楽町）          円 中心=[139.763, 35.6751] 半径=150.0m (ACTIVE)
合計 3 件
```

## 4. コンソールで地図に表示してみる

**Amazon Location Service → ジオフェンスコレクション → DeliveryGeofences** を開くと、登録したジオフェンスが地図上に表示されます。東京駅、日比谷公園、有楽町に円が描かれていることを確認しましょう。

> [!TIP]
> コンソールの地図上で、マウスで多角形を描いてジオフェンスを追加することもできます。

---

## ✅ チェックリスト

- [ ] `python geofences.py put` で 3 件登録できた
- [ ] `python geofences.py list` で `ACTIVE` になっていることを確認した
- [ ] コンソールの地図で、3 つの円の場所を確認した

## 💡 やってみよう

- 自分の学校や最寄り駅の緯度・経度を調べて、`geofences.json` にジオフェンスを追加してみましょう（地図アプリで場所を長押し・右クリックすると、緯度・経度が表示されることが多いです）。
- 半径を 50 m や 500 m に変えると、06 章の通知のタイミングはどう変わるでしょうか？

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 デバイスから位置を送る →](05-device.md)
