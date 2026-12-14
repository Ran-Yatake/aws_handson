# 08 後片付け（必ず実施）

[← 07 地図ダッシュボード](07-map-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 作成したリソースを **すべて削除** し、課金を止める

> [!WARNING]
> シミュレーターや地図ダッシュボードを動かしたままにすると、**位置の更新・ジオフェンスの判定・地図タイルの取得** の料金がかかり続けます。
> 実習が終わったら、その日のうちに必ずこの章を実施してください。

---

## 削除の順番

![後片付けの手順](../images/cleanup.svg)

**順番が大切です。** 証明書がモノやポリシーにつながったままだと、`cdk destroy` が失敗します。

### 1. シミュレーターとダッシュボードを止める

- シミュレーターのターミナルで `Ctrl + C` を押します。
- 地図ダッシュボードのブラウザのタブを閉じます。

### 2. 証明書を削除する

`device` フォルダで、仮想環境を有効化した状態で実行します。

```bash
python unregister_device.py
```

```text
1/4 モノから証明書を外しています...
2/4 ポリシーを証明書から外しています...
3/4 証明書を無効化して削除しています...
4/4 ローカルの証明書ファイルを削除しています...
削除が完了しました。次は infra フォルダで `npx cdk destroy` を実行してください。
```

### 3. スタックを削除する

```bash
cd ../infra
npx cdk destroy
```

`Are you sure you want to delete: LocationTrackerStack (y/n)?` と聞かれたら `y` を入力します。数分で完了します。

このコマンドで、次のリソースがまとめて削除されます。

- トラッカー（**位置の履歴も消えます**）、ジオフェンスコレクション（**登録したジオフェンスも消えます**）、API キー
- EventBridge のルール、Lambda 関数、API Gateway、SNS トピック、DynamoDB テーブル
- IoT のモノ、ポリシー、ルール
- IAM ロール、ロググループ

> [!NOTE]
> ジオフェンスだけを先に消したい場合は、`python geofences.py delete` を実行します（`cdk destroy` では不要です）。

### 4. 削除できたか確認する

```bash
aws cloudformation describe-stacks --stack-name LocationTrackerStack
```

`Stack with id LocationTrackerStack does not exist` というエラーが出れば、削除できています。

念のため、コンソールでも次の点を確認しましょう（リージョンは **東京**）。

- [ ] Amazon Location Service に `DeliveryTracker`、`DeliveryGeofences`、`DeliveryMapKey` が残っていない
- [ ] IoT Core → セキュリティ → 証明書に、今回作った証明書が残っていない

最後に、**Billing and Cost Management** の請求ページで、想定外の料金が発生していないか確認してください（料金の反映には 1 日ほどかかることがあります）。

## うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` で `DELETE_FAILED`（IoT のポリシーやモノ） | 証明書がつながったままです。手順 2 を実行してから、もう一度 `npx cdk destroy` を実行します |
| `unregister_device.py` で `config.delivery-01.json が見つかりません` | すでに削除済みか、別のフォルダで登録しています。コンソールの **IoT Core → セキュリティ → 証明書** で、証明書を **デタッチ → 無効化 → 削除** します |
| API キーの削除に失敗する | コンソールの **Amazon Location Service → API キー** で `DeliveryMapKey` を選び、削除します（「強制削除」を選びます） |
| ロググループが残っている | **CloudWatch → ロググループ** で `/aws/lambda/location-tracker-*` や `/location-tracker/*` を削除します |

---

おつかれさまでした！ 🎉
もっと発展させたい人は、[09 発展課題](09-next-steps.md) に進みましょう（そのときは、もう一度 03 章からデプロイしてください）。

[← 07 地図ダッシュボード](07-map-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
