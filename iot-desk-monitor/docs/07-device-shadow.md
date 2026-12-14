# 07 Device Shadow で遠隔設定

[← 06 アラートとダッシュボード](06-alert-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **Device Shadow** の desired / reported / delta を説明できる
- クラウドからデバイスの **送信間隔** を変更できる

---

## 1. Device Shadow とは

IoT デバイスは、電池切れや電波の状態で **オフラインになることがよくあります**。オフラインのデバイスに「設定を変えて」と直接命令しても、届きません。

そこで IoT Core は、モノごとに **Device Shadow**（デバイスの影）という JSON ドキュメントを持っています。

![Device Shadow のしくみ](../images/device-shadow.svg)

| 項目 | 書く人 | 意味 |
|---|---|---|
| `desired` | アプリ・人 | デバイスに **こうなってほしい** 状態 |
| `reported` | デバイス | デバイスの **今の** 状態 |
| `delta` | IoT Core が自動で計算 | desired と reported の **差分**。デバイスに通知される |

流れはこうです。

1. 学生の PC から `desired.intervalSec = 5` を書き込む
2. `reported.intervalSec` は 10 のままなので、IoT Core が **delta** `{"intervalSec": 5}` をデバイスに送る
3. デバイスが送信間隔を 5 秒に変える
4. デバイスが `reported.intervalSec = 5` を報告する → 差分がなくなり、delta は消える

デバイスがオフラインでも desired は保存されているので、次に起動したときに受け取れます（シミュレーターは起動時に `shadow/get` で Shadow を取得しています）。

## 2. 今の Shadow を見てみる

コンソールで **IoT Core → 管理 → モノ → desk-01 → Device Shadow** タブを開き、**Classic Shadow** を選びます。シミュレーターが起動時に報告した `reported` が表示されます。

```json
{
  "state": {
    "reported": {
      "intervalSec": 10
    }
  }
}
```

## 3. CLI から送信間隔を変える

Shadow の更新には **IoT のデータ用エンドポイント** を指定します。まず、エンドポイントを調べます。

```bash
aws iot describe-endpoint --endpoint-type iot:Data-ATS
```

```json
{ "endpointAddress": "xxxxxxxxxxxxxx-ats.iot.ap-northeast-1.amazonaws.com" }
```

`device` フォルダで、次のコマンドを実行します。`<エンドポイント>` は、上で表示された値に置き換えてください。

```bash
aws iot-data update-thing-shadow --thing-name desk-01 --cli-binary-format raw-in-base64-out --payload file://shadow/desired-5s.json --endpoint-url https://<エンドポイント> shadow-result.json
```

- `--payload file://shadow/desired-5s.json`：送る内容をファイルから読み込みます。中身は `{"state": {"desired": {"intervalSec": 5}}}` です。
- 最後の `shadow-result.json` は、結果を保存するファイル名です。

シミュレーターのターミナルを見てみましょう。

```text
Shadow の delta を受信しました: {'intervalSec': 5}
送信間隔を 10 秒 → 5 秒に変更します
[14:20:05] 送信: 温度 24.3℃ / 湿度 45.2% / CO2 702 ppm （次は 5 秒後）
```

コマンドを実行した **すぐ後に**、デバイスの動きが変わりました！ 🎉

コンソールの Device Shadow タブを更新すると、`desired` と `reported` が両方 5 になっていることを確認できます。

元に戻すときは、`desired-10s.json` を使います。

```bash
aws iot-data update-thing-shadow --thing-name desk-01 --cli-binary-format raw-in-base64-out --payload file://shadow/desired-10s.json --endpoint-url https://<エンドポイント> shadow-result.json
```

## 4. オフラインのときの動きを確かめる

1. シミュレーターを `Ctrl + C` で止めます（デバイスがオフラインになります）。
2. `desired-5s.json` で Shadow を更新します。
3. コンソールの Shadow を見ると、`desired` は 5、`reported` は 10 のままで、**delta** が残っています。
4. シミュレーターを起動し直します。

```text
Shadow を取得しました: desired={'intervalSec': 5} reported={'intervalSec': 10}
送信間隔を 10 秒 → 5 秒に変更します
```

起動したときに、オフライン中の変更を受け取れました。

## 5. しくみをコードで確認する

`device/simulator.py` の `DeskDevice` クラスを読んでみましょう。

| トピック | 方向 | 用途 |
|---|---|---|
| `$aws/things/desk-01/shadow/get` | デバイス → IoT Core | Shadow をください |
| `$aws/things/desk-01/shadow/get/accepted` | IoT Core → デバイス | Shadow の中身 |
| `$aws/things/desk-01/shadow/update/delta` | IoT Core → デバイス | desired と reported の差分 |
| `$aws/things/desk-01/shadow/update` | デバイス → IoT Core | reported を報告 |

`$aws/` で始まるトピックは、AWS が予約している特別なトピックです。03 章のポリシーで、これらのトピックへのアクセスを許可していました。

---

## ✅ チェックリスト

- [ ] CLI で desired を更新し、シミュレーターの送信間隔が変わった
- [ ] オフライン中に desired を変更し、起動時に反映されることを確認した

## 💡 考えてみよう

- desired に `{"intervalSec": 0}` や `{"intervalSec": "abc"}` を書き込むと、どうなるでしょうか？（`apply_interval()` を読んで予想してから試してみましょう）
- 送信間隔のほかに、Device Shadow で管理すると便利な設定には何があるでしょうか？（例：アラートのしきい値、LED の色、ファームウェアのバージョン）

[← 06 アラートとダッシュボード](06-alert-dashboard.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
