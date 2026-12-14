# 07 異常を見つけよう（3D ビューと通知）

[← 06 異常検知モデル](06-sagemaker.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- センサー値が届いてから「異常」と判定されるまでの流れを、順番に説明できる
- 3D ビュー（デジタルツイン）で、ラインの状態をひと目で確認できる
- 異常を注入して、**3D ビュー・SiteWise・メール** の 3 か所で検知を確かめられる

> [!IMPORTANT]
> 04 章のシミュレーターを **動かしたまま** にしておきます。止めてしまった場合は、`device` フォルダで `python simulator.py` を実行し直してください。

---

## 1. 異常判定の流れ

![通知までの流れ](../images/alert-flow.svg)

1 件のセンサー値が届くと、次の順番で処理されます。

1. **IoT ルール** が、センサー値を SiteWise に書き込むのと同時に、Lambda **scorer** を呼び出します。
2. scorer は、06 章と同じ方法で値を **標準化** し、SageMaker AI のエンドポイント `factory-twin-rcf` に送ります。
3. 返ってきた **異常スコア** を、2 か所に書き込みます。
   - SiteWise の測定値 `anomaly_score`（→ 変換 `anomaly_flag`・メトリクス `anomaly_count_5m` が自動で計算される）
   - CloudWatch のカスタムメトリクス `FactoryTwin / AnomalyScore`（設備ごと）
4. **CloudWatch アラーム**（設備ごとに 1 つ）が、1 分間の最大スコアがしきい値を超えたら `ALARM` 状態になり、SNS トピック `factory-twin-alerts` 経由で **メール** を送ります。平常に戻ると `OK` のメールも届きます。

`lambda/twin/scorer.py` を開いて、2. と 3. の部分を確認してみましょう。

```python
response = sagemaker_runtime.invoke_endpoint(
    EndpointName=ENDPOINT_NAME,
    ContentType="text/csv",
    Accept="application/json",
    Body=",".join(f"{v:.4f}" for v in features),
)
score = float(json.loads(response["Body"].read())["scores"][0]["score"])
```

> [!NOTE]
> 当初は異常判定に **AWS IoT Events** を使う予定でしたが、IoT Events は 2026 年 5 月にサポートが終了しました。この教材では、代わりに **CloudWatch アラーム + SNS** を使っています（01 章の 6. を参照）。

scorer のログで、異常スコアが計算されていることを確認しておきます。

```bash
aws logs tail /aws/lambda/factory-twin-scorer --follow
```

（確認できたら `Ctrl + C` で止めます。）

## 2. 3D ビューを開く

![3D ビューの画面](../images/twin-view.svg)

`dashboard/index.html` をブラウザで開きます（エクスプローラーでダブルクリック、または ブラウザにドラッグ＆ドロップ）。

1. 03 章の出力 `ApiUrl` を、上の入力欄に貼り付けます。忘れた場合は、次のコマンドで確認できます。
   ```bash
   aws cloudformation describe-stacks --stack-name FactoryTwinStack --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text
   ```
2. **表示** を押すと、5 秒ごとに最新の値が読み込まれます（URL はブラウザに保存されるので、次回からは貼り付け不要です）。

| 画面の部分 | 表示されるもの | データの出どころ（SiteWise） |
|---|---|---|
| 3D ビュー | 3 台の設備。色が状態を表す | `anomaly_score` と しきい値 |
| 設備の状態 | 温度・振動・電流・消費電力・異常スコア | 測定値・変換 |
| ライン全体 | 直近 5 分の最大振動・異常の回数 | ラインのメトリクス |
| 履歴 | 選んだ設備の振動と異常スコアのグラフ（30 分） | 測定値の履歴 |

設備の色は、異常スコアで次のように変わります。

| 色 | 状態 | 条件 |
|---|---|---|
| 緑 | 正常 | スコアが しきい値 × 0.7 以下 |
| オレンジ | 注意 | しきい値 × 0.7 を超えた |
| 赤（点滅して揺れる） | 異常 | しきい値を超えた |
| 灰色 | スコアなし | まだ異常スコアが届いていない |

設備をクリックすると、その設備の履歴が下のグラフに表示されます。ドラッグで回転、ホイールで拡大・縮小できます。

> [!TIP]
> **デモモード（AWS なし）** を押すと、AWS につながずに、ブラウザの中だけで作った架空のデータで画面を試せます。デプロイ前の予習や、授業での説明に使えます。

> [!WARNING]
> この 3D ビュー用の API には **認証がありません**。URL を知っていれば誰でも、架空工場のセンサー値を読めます（書き込みはできません）。学習用の簡略化です。URL を SNS などに公開しないでください。本番では、09 章で紹介する Cognito などで認証をかけます。

> [!NOTE]
> 3D 表示に **AWS IoT TwinMaker** を使わず、Three.js で自作しているのは、TwinMaker のシーンをブラウザで見るために Amazon Managed Grafana（IAM Identity Center とユーザーごとのライセンスが必要）や 3D モデルの準備が必要で、教材として手順が重くなるためです（01 章の 6. を参照）。「SiteWise のアセットを、3D の設備と結び付けて表示する」という考え方は同じです。

## 3. 異常を注入して、検知を確かめる

### drift（じわじわ上昇）

シミュレーターのターミナルで、次のように入力して Enter を押します。

```text
drift press-01
```

3D ビューで press-01（プレス機）を選び、履歴のグラフを見ながら待ちます。

1. 振動（青い線）が少しずつ上がっていきます。
2. 異常スコア（赤い線）も上がり、プレス機が **オレンジ（注意）** になります。
3. スコアが しきい値（赤い点線）を超えると、プレス機が **赤く点滅** します。

**値そのものが急に跳ねたわけではないのに、「いつもと違う組み合わせ」になった時点で検知できる** のが、異常検知モデルを使う良いところです。

### spike（一瞬の跳ね上がり）

```text
spike motor-01
```

motor-01（駆動モーター）が、10 秒ほどだけ赤くなります。3D ビューは 5 秒ごとの更新なので、見逃さないように注目していてください。見逃しても、履歴のグラフに跳ね上がりが残ります。

確認できたら、`normal` と入力して平常に戻します。

> [!TIP]
> どちらの異常も、シミュレーターの出力にある `[drift]` / `[spike]` の印が「答え」です。3D ビューの判定と答えが合っているか、見比べてみましょう。

## 4. SiteWise で確かめる

SiteWise のコンソールで **アセット → line-a → press-01 → 測定値／変換／メトリクス** を開きます。

| プロパティ | drift 中に見えること |
|---|---|
| `anomaly_score`（測定値） | しきい値を超えた値が並ぶ |
| `anomaly_flag`（変換） | スコアがしきい値（属性 `anomaly_threshold`）を超えると `1`、それ以外は `0` |
| `anomaly_count_5m`（メトリクス） | 直近 5 分間の `anomaly_flag` の合計 = **異常と判定された回数** |

ライン `line-a` の **メトリクス** `line_anomaly_count_5m` を見ると、ライン全体での異常の回数が分かります。

> [!NOTE]
> メトリクスは **5 分ごと** に計算されます。異常を注入してから、値が増えるまで最大 5 分ほど待ちましょう。

## 5. アラームとメールを確かめる

CloudWatch のコンソールで **アラーム → すべてのアラーム** を開き、`factory-twin-anomaly-press-01` を探します。drift を注入していた間、状態が **アラーム状態** になっていたはずです（グラフで、しきい値の線を超えた部分が分かります）。

03 章で `notifyEmail` を設定し、購読を確認していれば、次のような件名のメールが届きます。

```text
ALARM: "factory-twin-anomaly-press-01" in Asia Pacific (Tokyo)
OK: "factory-twin-anomaly-press-01" in Asia Pacific (Tokyo)
```

本文の **Alarm Description** に、`プレス機 (press-01) の異常スコアがしきい値 … を超えました` と書かれています。

> [!TIP]
> コマンドで状態を確認することもできます。
> ```bash
> aws cloudwatch describe-alarms --alarm-name-prefix factory-twin-anomaly --query "MetricAlarms[].[AlarmName,StateValue]" --output table
> ```

## 6. 練習：デジタルツインだけを見て、異常を当てる

最後に、本番の監視の練習をします。

1. シミュレーターを `Ctrl + C` で止め、**mixed モード** で起動し直します。
   ```bash
   python simulator.py --mode mixed
   ```
2. シミュレーターのターミナルは **見ないように**（隣の人に隠してもらうなど）して、3D ビューだけを見ます。
3. 2〜5 分ごとに、ランダムな設備に drift か spike が起きます。**どの設備に、どちらの異常が起きたか** をメモしていきます。
4. 15 分ほど続けたら、シミュレーターの出力（`[drift]` / `[spike]` の印）と答え合わせをします。

> [!NOTE]
> mixed モードの drift は、6 分たつと自動で「メンテナンス完了」になり、平常に戻ります。

---

## ✅ チェックリスト

- [ ] センサー値 → scorer → SageMaker → SiteWise / CloudWatch → アラーム → メール の流れを説明できる
- [ ] `dashboard/index.html` に ApiUrl を設定し、3 台の設備が表示された
- [ ] `drift press-01` で、プレス機が オレンジ → 赤 に変わった
- [ ] `spike motor-01` で、モーターの跳ね上がりを履歴のグラフで確認した
- [ ] SiteWise で `anomaly_flag` と `anomaly_count_5m` の値を確認した
- [ ] CloudWatch アラームが アラーム状態 になったこと（メールを設定した人はメール）を確認した
- [ ] mixed モードで、3D ビューだけを見て異常を当てる練習をした

## 💡 考えてみよう

- spike は 10 秒ほどで終わりますが、CloudWatch アラームはアラーム状態になってメールが届きました。もし「2 回連続でしきい値を超えたときだけ通知したい」なら、アラームのどの設定を変えればよいでしょうか？ それで何が良くなり、何が悪くなるでしょうか？
- 3 台の設備に同時に drift が起きたとします。これは「3 台がたまたま同時に壊れた」のでしょうか？ ほかにどんな原因が考えられるでしょうか？

<details>
<summary>解答例</summary>

- `infra/lib/factory-twin-stack.ts` の ⑦ で、`evaluationPeriods` と `datapointsToAlarm` を 2 にします（2 分連続でしきい値を超えたらアラーム）。一瞬だけの跳ね上がり（誤報になりやすいもの）でメールが来なくなり、通知が減ります。その代わり、通知が届くのが遅くなり、本当に一瞬だけ起きる異常（異物の噛み込みなど）は通知されなくなります。どちらが良いかは、その設備で何を見逃したくないかで決めます。
- ライン全体に関わる原因が考えられます。たとえば、工場の電源の電圧が下がった、室温（空調）が上がった、生産する製品が変わって負荷が上がった、などです。センサーそのものや、データを集めるゲートウェイの故障の可能性もあります。こういうときに、ライン全体のメトリクス（`line_anomaly_count_5m`）や、ライン → 設備 という **階層** が役に立ちます。

</details>

[← 06 異常検知モデル](06-sagemaker.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
