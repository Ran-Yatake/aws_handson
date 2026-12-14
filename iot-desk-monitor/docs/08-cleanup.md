# 08 後片付け（必ず実施）

[← 07 Device Shadow](07-device-shadow.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 作成したリソースを **すべて削除** し、課金を止める

> [!WARNING]
> **Kinesis Data Streams のシャードは、データを送っていなくても時間単位で課金されます。**
> 実習が終わったら、その日のうちに必ずこの章を実施してください。

---

## 削除の順番

![後片付けの手順](../images/cleanup.svg)

**順番が大切です。** 証明書がモノやポリシーにつながったままだと、`cdk destroy` が失敗します。

### 1. シミュレーターを止める

シミュレーターのターミナルで `Ctrl + C` を押します。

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

`Are you sure you want to delete: DeskMonitorStack (y/n)?` と聞かれたら `y` を入力します。数分で完了します。

このコマンドで、次のリソースがまとめて削除されます。

- Kinesis Data Streams、DynamoDB テーブル（**保存したデータも消えます**）
- Lambda 関数、API Gateway、SNS トピック
- IoT のモノ、ポリシー、ルール
- IAM ロール、ロググループ

### 4. 削除できたか確認する

```bash
aws cloudformation describe-stacks --stack-name DeskMonitorStack
```

`Stack with id DeskMonitorStack does not exist` というエラーが出れば、削除できています。

念のため、コンソールでも次の点を確認しましょう（リージョンは **東京**）。

- [ ] Kinesis → データストリームに `desk-monitor-stream` がない
- [ ] IoT Core → セキュリティ → 証明書に、今回作った証明書が残っていない

最後に、**Billing and Cost Management** の請求ページで、想定外の料金が発生していないか確認してください（料金の反映には 1 日ほどかかることがあります）。

## 残るもの

次のものは削除されませんが、基本的に料金はかかりません（またはごくわずかです）。

| 残るもの | 説明 |
|---|---|
| CDK ブートストラップのリソース (`CDKToolkit` スタック) | 他の CDK プロジェクトでも使うので残してかまいません。保存されたファイル分の S3 料金がわずかにかかります |
| SNS のメール購読確認 | トピックが削除されたので、もうメールは届きません |
| AWS Budgets の予算 | そのまま残しておくのがおすすめです |

## うまく削除できないとき

| 症状 | 対処 |
|---|---|
| `cdk destroy` で `DELETE_FAILED`（IoT のポリシーやモノ） | 証明書がつながったままです。手順 2 を実行してから、もう一度 `npx cdk destroy` を実行します |
| `unregister_device.py` で `config.desk-01.json が見つかりません` | すでに削除済みか、別のフォルダで登録しています。コンソールの **IoT Core → セキュリティ → 証明書** で、証明書を **デタッチ → 無効化 → 削除** します |
| ロググループが残っている | **CloudWatch → ロググループ** で `/aws/lambda/desk-monitor-*` や `/desk-monitor/*` を削除します |

---

おつかれさまでした！ 🎉
もっと発展させたい人は、[09 発展課題](09-next-steps.md) に進みましょう（そのときは、もう一度 03 章からデプロイしてください）。

[← 07 Device Shadow](07-device-shadow.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
