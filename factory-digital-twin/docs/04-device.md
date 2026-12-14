# 04 センサーをつなごう

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 SiteWise でモデル化 →](05-sitewise.md)

## この章のゴール

- **X.509 証明書** でゲートウェイを登録し、証明書を安全に扱える
- **MQTT** のトピックの設計と、IoT ルールによる振り分けを説明できる
- シミュレーターから IoT Core にデータを送り、**異常を注入** できる

---

## 1. ゲートウェイ 1 台が、ライン全体のデータを送る

![ゲートウェイと MQTT](../images/gateway-mqtt.svg)

実際の工場では、設備 1 台 1 台をインターネットにつなぐのではなく、ラインごとに **ゲートウェイ**（IoT 用の小さなコンピューター）を置き、近くの設備のセンサー値をまとめて送ることがよくあります。この教材では、学生の PC の `simulator.py` が、そのゲートウェイの役を演じます。

- ゲートウェイは、IoT Core に **モノ** `factory-twin-gateway` として登録されています（03 章の ④）。
- 送り先の **トピック** は、`factory/<ライン>/<設備>/telemetry` という階層にしています。設備が増えても、トピックを 1 つ足すだけで済みます。

## 2. 証明書を作って登録する

IoT デバイスにはキーボードがないので、ID とパスワードの代わりに **X.509 証明書**（身分証）と **秘密鍵**（印鑑）で本人確認をします。しくみの詳細は、姉妹教材の [デスク環境モニター 04 章](../../iot-desk-monitor/docs/04-device.md) でも説明しています。

仮想環境が有効になっていることを確認してから（02 章の手順 8）、`device` フォルダで実行します。

```bash
cd device
python register_device.py
```

このスクリプトは、次の 4 つを自動で行います。

1. IoT Core に **証明書と秘密鍵** を作ってもらい、`device/certs/factory-twin-gateway/` に保存する
2. 証明書に **ポリシー** (`FactoryTwinGatewayPolicy`) と **モノ** (`factory-twin-gateway`) を紐づける
3. **ルート CA 証明書**（接続先が本物の AWS かを確かめるためのもの）をダウンロードする
4. 接続先の **エンドポイント**（アカウントごとに異なる URL）を調べて、`config.factory-twin-gateway.json` に保存する

成功すると次のように表示されます。

```text
登録が完了しました！
  エンドポイント : xxxxxxxxxxxxxx-ats.iot.ap-northeast-1.amazonaws.com
  証明書 ID      : 3f2a9c1b7d4e...
  設定ファイル   : device/config.factory-twin-gateway.json
次は: python simulator.py
```

> [!CAUTION]
> 秘密鍵 (`private.pem.key`) が漏れると、誰でもあなたのゲートウェイになりすまして、ラインに偽のデータを送れてしまいます。`device/certs/` と `device/config.*.json` は `.gitignore` に入れてあります。**GitHub などにアップロードしたり、チャットに貼ったりしないでください。**

> [!IMPORTANT]
> 秘密鍵は、証明書を作成した **その瞬間の API 応答でしか取得できません**。ファイルを消してしまった場合は、`python unregister_device.py` で削除してから作り直してください。

コンソールの **IoT Core → 管理 → モノ → factory-twin-gateway → 証明書** タブを開くと、証明書が紐づいていることを確認できます。

## 3. MQTT テストクライアントで受信を待ち受ける

データが本当に届いているか、コンソールで「のぞき見」できるようにしておきます。

1. コンソールで **IoT Core → テスト → MQTT テストクライアント** を開きます。
2. **トピックをサブスクライブする** タブで、トピックのフィルターに `factory/#` と入力します。
3. **サブスクライブ** をクリックします。

`#` は「それ以下のすべての階層」にマッチするワイルドカードです。`factory/line-a/+/telemetry` のように `+`（1 階層分）を使えば、ライン A の全設備のテレメトリーだけを購読できます。

## 4. シミュレーターを起動する

`device` フォルダのまま実行します。

```bash
python simulator.py
```

```text
xxxxxxxxxxxxxx-ats.iot.ap-northeast-1.amazonaws.com に factory-twin-gateway として接続しています...
接続しました！
factory/line-a/<設備>/telemetry への送信を開始します（モード: normal、Ctrl+C で終了）
異常を注入するには、drift press-01 や spike motor-01 と入力して Enter を押します
[14:02:10] conveyor-01 35.2℃ 2.03mm/s 4.0A / press-01 55.4℃ 6.21mm/s 12.1A / motor-01 44.8℃ 2.95mm/s 8.1A
[14:02:15] conveyor-01 35.1℃ 1.96mm/s 3.9A / press-01 55.6℃ 5.74mm/s 11.8A / motor-01 44.9℃ 3.07mm/s 7.9A
```

MQTT テストクライアントに、5 秒ごとに 3 件ずつメッセージが表示されれば成功です！ 🎉

```json
{
  "ts": 1765180930123,
  "temperature": 55.4,
  "vibration": 6.21,
  "current": 12.1,
  "injected": "none"
}
```

- `ts`：測った時刻（1970 年からのミリ秒）
- `injected`：シミュレーターが注入中の異常（`none` / `drift` / `spike`）。**答え合わせ用** の情報で、異常検知には使いません

> [!TIP]
> **このシミュレーターは、以降の章でも動かしたままにしておきます。** 止めるときは `Ctrl + C` を押します。別の作業をするときは、新しいターミナルを開き、仮想環境を有効化してから使ってください。

> [!NOTE]
> 学校のネットワークなどで接続できない場合は、ポート 8883 が塞がれている可能性があります。`python simulator.py --port 443` を試してください。

## 5. 異常を注入してみよう

![2 種類の異常](../images/anomaly-patterns.svg)

シミュレーターを動かしているターミナルに、次のように **入力して Enter** を押すと、異常を注入できます。

| 入力 | 何が起きるか | 現実のたとえ |
|---|---|---|
| `drift press-01` | press-01 の振動と温度が、約 4 分かけてじわじわ上がる | 軸受け（ベアリング）の摩耗 |
| `spike motor-01` | motor-01 の電流と振動が、2 回分（約 10 秒）だけ跳ね上がる | 異物の噛み込み・衝撃 |
| `normal` | すべての設備を平常に戻す | メンテナンス完了 |

試しに `drift press-01` と入力してみましょう。

```text
drift press-01
＊ press-01（プレス機）に drift（じわじわ上昇）を注入しました
[14:05:20] conveyor-01 35.0℃ 2.01mm/s 4.0A / press-01 55.5℃ 6.35mm/s 12.2A [drift] / motor-01 ...
...
[14:08:40] conveyor-01 35.3℃ 1.98mm/s 4.1A / press-01 60.8℃ 9.12mm/s 13.4A [drift] / motor-01 ...
```

press-01 の振動が少しずつ上がっていくのが分かります。確認できたら `normal` と入力して元に戻しておきます。

> [!NOTE]
> `python simulator.py --mode mixed` で起動すると、2〜5 分ごとに **ランダムな設備に、ランダムな異常** が自動で注入されます。07 章で「どの設備に異常が起きたか、デジタルツインだけを見て当てる」練習に使います。

センサー値を作っているのは `device/factory_model.py` です。開いてみると、平常時の値が「生産の負荷」に合わせてゆっくり波打ち、温度が電流に少し遅れてついていく様子をまねていることが分かります。

## 6. IoT ルールが何をしているか

IoT Core に届いたメッセージは、ルール `FactoryTwinTelemetry` によって 2 か所に配られます（03 章の ⑥）。

```sql
SELECT *, topic(2) AS lineId, topic(3) AS equipmentId FROM 'factory/+/+/telemetry'
```

- `topic(2)`、`topic(3)`：トピックを `/` で区切った 2 番目・3 番目（`line-a`、`press-01`）
- メッセージ本体には設備 ID が入っていませんが、**トピックから取り出して付け足して** います

コンソールの **IoT Core → メッセージのルーティング → ルール → FactoryTwinTelemetry** を開くと、2 つのアクション（**IoT SiteWise** と **Lambda**）が確認できます。

### scorer のログを見てみる

この時点では、まだ SageMaker のエンドポイントがありません。scorer は「まだない」と記録して終わっています。確認してみましょう（新しいターミナルで実行します）。

```bash
aws logs tail /aws/lambda/factory-twin-scorer --since 5m
```

```text
エンドポイント factory-twin-rcf がまだありません（06 章で作成します）。60 秒後に再確認します。
```

これで正常です。06 章でエンドポイントを作ると、自動で異常スコアの計算が始まります。

> [!TIP]
> IoT ルールのアクションが失敗した場合（SiteWise に書き込めなかった、など）は、ロググループ `/factory-twin/iot-rule-errors` に記録されます。
> ```bash
> aws logs tail /factory-twin/iot-rule-errors --since 10m
> ```
> 何も表示されなければ、エラーは起きていません。

---

## ✅ チェックリスト

- [ ] `register_device.py` で証明書を作り、`device/certs/` に保存された
- [ ] MQTT テストクライアントで、3 台分のメッセージが 5 秒ごとに届いた
- [ ] `drift press-01` で、press-01 の振動が上がっていくことを確認した
- [ ] `normal` で平常に戻した
- [ ] scorer のログに「エンドポイントがまだありません」と出ていることを確認した

## 💡 考えてみよう

- 設備 1 台ごとに証明書を作る方法と、ゲートウェイ 1 台の証明書でまとめて送る方法には、それぞれどんな良いところ・弱いところがあるでしょうか？
- ポリシーで `iot:Subscribe`（購読）を許可していないのはなぜでしょうか？

<details>
<summary>解答例</summary>

- 設備ごとの証明書：1 台の鍵が漏れても被害がその 1 台に限られ、設備ごとに細かく権限を分けられます。一方で、証明書の発行・更新・削除の手間が台数分かかり、すべての設備にネットワーク機能が必要です。ゲートウェイでまとめる方法：管理する証明書が少なく、古い設備（ネットワーク機能がない）でもつなげます。一方で、ゲートウェイの鍵が漏れると、ライン全体の偽データを送られてしまいます。
- このゲートウェイは「送るだけ」で、何かを受け取る必要がないからです（**最小権限の原則**）。もし設定の変更を受け取る必要が出てきたら（姉妹教材のデバイスシャドウなど）、そのトピックだけを追加で許可します。

</details>

[← 03 インフラ構築](03-deploy-infra.md) ｜ [目次](../README.md) ｜ [次へ：05 SiteWise でモデル化 →](05-sitewise.md)
