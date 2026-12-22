# 04 CloudWatch エージェントでメモリとログを集めよう

[← 03 標準メトリクス](03-ec2-metrics.md) ｜ [目次](../README.md) ｜ [次へ：05 ログを調べて数字にする →](05-logs-insights.md)

## この章のゴール

- **CloudWatch エージェント** が何をするもので、なぜ必要かを説明できる
- エージェントの設定を **SSM パラメータストア** に置き、**Run Command** でインストール・起動した
- `CWAgent` の名前空間に **メモリ使用率・ディスク使用率** が届いたことを確かめた
- Apache のログが **CloudWatch Logs** に届き、**保持期間** を 1 週間に設定した
- ログの費用のしくみ（取り込み・保存・スキャン）と、**エクスポート** の方法を説明できる

---

## 1. CloudWatch エージェントとは

**CloudWatch エージェント** は、サーバーの **中** で動くプログラムです。OS の中の情報（メモリ・ディスク・プロセスなど）を測って **カスタムメトリクス** として送ったり、ログのファイルを読んで **CloudWatch Logs** に送ったりします。

![CloudWatch エージェントの入れ方](../images/agent-setup.svg)

この章では、次の 3 つの **Systems Manager**（サーバーの管理をまとめるサービス）の機能を使います。

| 機能 | 何に使うか |
|---|---|
| **パラメータストア**（Parameter Store） | エージェントの **設定（JSON）** を 1 か所に置く。サーバーが何台あっても、同じ設定を読める |
| **Run Command** | サーバーにログインせずに、**コマンドを送って実行** させる。何台にでも同時に送れる |
| **Session Manager** | 結果を確かめるために、サーバーにつなぐ（03 章と同じ） |

> [!NOTE]
> サーバーの中で `amazon-cloudwatch-agent-config-wizard`（質問に答えると設定を作るウィザード）を使う方法や、**EC2 のコンソールからエージェントを入れて画面で設定する方法**（2025〜2026 年に追加された機能。執筆時点）もあります。この教材では、**何台のサーバーにも同じ手順で入れられる** しくみを理解するために、パラメータストア＋Run Command の方法を使います。

## 2. エージェントの設定を読む

[`web/cloudwatch-agent-config.json`](../web/cloudwatch-agent-config.json) を開きましょう。大きく 3 つの部分に分かれています。

```json
"agent":   { "metrics_collection_interval": 60, "run_as_user": "root" },
"metrics": {
  "namespace": "CWAgent",
  "append_dimensions": { "InstanceId": "${aws:InstanceId}" },
  "metrics_collected": {
    "mem":  { "measurement": ["mem_used_percent"] },
    "disk": { "measurement": ["used_percent"], "resources": ["/"], "drop_device": true }
  }
},
"logs": { … "file_path": "/var/log/httpd/access_log", "log_group_name": "/yunoka/web/access", "log_stream_name": "{instance_id}" … }
```

| 設定 | 意味 |
|---|---|
| `metrics_collection_interval: 60` | **60 秒ごと** に測る |
| `run_as_user: root` | root で動かす（Apache のログ `/var/log/httpd/` は root しか読めないため） |
| `namespace: CWAgent` | メトリクスの **名前空間**（エージェントの既定の名前） |
| `append_dimensions` | すべてのメトリクスに **InstanceId** のディメンションを付ける（どのサーバーの値かわかるように） |
| `mem_used_percent` | **メモリ使用率**（%） |
| `disk` の `used_percent`・`resources: ["/"]` | ルート（`/`）の **ディスク使用率**（%）。`drop_device` で、ディメンションからデバイス名を外す |
| `logs` の `collect_list` | どのファイルを、どの **ロググループ** の、どの **ログストリーム** に送るか。`{instance_id}` はインスタンス ID に置き換わる |

## 3. 設定をパラメータストアに置く

1. コンソールの検索欄で `Systems Manager` を開き、左のメニューの **パラメータストア**（Parameter Store）→ **パラメータの作成**（Create parameter）を押します。
2. 次のように入力します。

   | 項目 | 入力・選択 |
   |---|---|
   | 名前 | `AmazonCloudWatch-yunoka-web` |
   | 説明 | `CloudWatch agent config for yunoka-web` |
   | 利用枠 | **標準**（Standard） |
   | タイプ | **文字列**（String） |
   | データ型 | **text** |
   | 値 | [`web/cloudwatch-agent-config.json`](../web/cloudwatch-agent-config.json) の中身を **すべて** 貼り付ける |

3. **パラメータを作成** を押します。

> [!IMPORTANT]
> 名前は必ず **`AmazonCloudWatch-` で始めて** ください。03 章でロールに付けた `CloudWatchAgentServerPolicy` は、**この名前で始まるパラメータだけ** を読めるようになっています（最小権限）。別の名前にすると、エージェントが設定を読めずに失敗します。

> [!NOTE]
> パラメータストアの **標準** のパラメータは、執筆時点で **追加の費用なし** で使えます（4 KB まで）。パスワードのような秘密の値は **SecureString**（KMS で暗号化）にしますが、エージェントの設定は秘密ではないので **String** にします。

## 4. Run Command でエージェントをインストールする

1. **Systems Manager** の左のメニューの **Run Command** → **コマンドを実行**（Run command）を押します。
2. **コマンドドキュメント** の検索欄に `AWS-ConfigureAWSPackage` と入れ、選びます。
3. **コマンドのパラメータ** を次のようにします。

   | 項目 | 入力・選択 |
   |---|---|
   | Action | **Install** |
   | Installation Type | **Uninstall and reinstall**（既定のまま） |
   | Name | `AmazonCloudWatchAgent` |
   | Version | `latest`（空欄のままでも最新） |

4. **ターゲット** で **インスタンスを手動で選択する** を選び、`yunoka-web` にチェックを付けます（一覧に出ないときは、03 章のロールが付いているか、数分待ってから再読み込み）。
5. **出力オプション** の **S3 バケットへの書き込みを有効にします** のチェックを **外します**（この教材では、結果は画面で見ます）。
6. **実行** を押します。**コマンドのステータス** が **成功**（Success）になるまで待ちます（1 分ほど）。

> [!TIP]
> **ターゲット** で **インスタンスタグを指定する**（例：`Role=web`）を選ぶと、同じタグの付いたサーバー **全部** に一度に入れられます。サーバーが 100 台あっても、手順は同じです。これが Run Command を使う理由です。

## 5. Run Command で設定を読ませて起動する

1. もう一度 **Run Command** → **コマンドを実行** を押します。
2. **コマンドドキュメント** で `AmazonCloudWatch-ManageAgent` を選びます。
3. **コマンドのパラメータ** を次のようにします。

   | 項目 | 入力・選択 |
   |---|---|
   | Action | **configure** |
   | Mode | **ec2** |
   | Optional Configuration Source | **ssm** |
   | Optional Configuration Location | `AmazonCloudWatch-yunoka-web` |
   | Optional Restart | **yes** |

4. ターゲット・出力オプションは 4 節と同じにして、**実行** を押します。**成功** になるまで待ちます。

うまくいったかは、**Session Manager** でつないで確かめます。

```bash
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status
```

```text
{
  "status": "running",
  "starttime": "2026-12-22T01:23:45+00:00",
  "configstatus": "configured",
  "version": "…"
}
```

`status` が `running`、`configstatus` が `configured` なら OK です。うまくいかないときは、エージェントのログを見ます。

```bash
sudo tail -n 30 /opt/aws/amazon-cloudwatch-agent/logs/amazon-cloudwatch-agent.log
```

> [!NOTE]
> `AccessDenied` が出ていたら、IAM ロールに `CloudWatchAgentServerPolicy` が付いているか、パラメータの名前が `AmazonCloudWatch-` で始まっているかを確かめます。

## 6. メモリ・ディスクのメトリクスを見る

1. **CloudWatch** → **メトリクス** → **すべてのメトリクス** → **参照** タブを開きます。数分たつと、**カスタム名前空間** に **CWAgent** が現れます。
2. **CWAgent** → **InstanceId** を開き、`mem_used_percent` にチェックを付けます。
3. もう一度 **CWAgent** に戻り、**InstanceId, fstype, path** を開いて、`disk_used_percent`（`path` が `/`）にチェックを付けます。

> [!NOTE]
> ディスクのメトリクスには、`InstanceId` のほかに **`path`（どこにマウントされたディスクか）** と **`fstype`（ファイルシステムの種類。AL2023 は `xfs`）** のディメンションが付きます。ディメンションの組み合わせが違うと **別のメトリクス** になるので、アラームやダッシュボードでは、この 3 つをそろえて選びます。

負荷をかけて、値が動くことを確かめましょう。Session Manager で：

```bash
yunoka-load mem 5      # メモリを約 400 MiB、5 分間使う
```

```bash
yunoka-load disk       # 2 GiB のファイルを作る（df -h / の結果も表示される）
```

数分後、`mem_used_percent` と `disk_used_percent` のグラフが上がることを確かめます。確かめたら、**ディスクのファイルは消して** おきます。

```bash
yunoka-load clean
```

> [!WARNING]
> エージェントのメトリクスは **カスタムメトリクス** なので、1 つごとに費用がかかります（執筆時点で 1 メトリクスあたり月 0.30 USD 程度、無料の枠は 10 個まで）。`"measurement"` に何でも並べると、すぐに数十個になります。**本当に見るものだけ** を選ぶのが大切です。

## 7. ログを見る

![CloudWatch Logs のしくみ](../images/log-groups.svg)

| 用語 | 意味 | この教材では |
|---|---|---|
| **ロググループ** | ログの **入れ物**。保持期間・権限・メトリクスフィルターは、ロググループごとに設定する | `/yunoka/web/access`・`/yunoka/web/error` |
| **ログストリーム** | 1 つの **出どころ** から届いたログの並び | インスタンス ID（`i-0abc…`） |
| **ログイベント** | ログの **1 行**（時刻＋メッセージ） | `{"path":"/","status":200,…}` |

1. **CloudWatch** → 左のメニューの **ログ** → **ロググループ** を開きます。`/yunoka/web/access` と `/yunoka/web/error` があることを確かめます（エージェントが自動で作りました）。
2. `/yunoka/web/access` → ログストリーム（インスタンス ID の名前）を開き、JSON の行が並んでいることを確かめます。
3. 自分の PC から、404 を起こすアクセスを送ってみます。

   ```bash
   python traffic.py http://<パブリック IP>/ --mode notfound --count 10
   ```

4. ログストリームの画面で **再開**（Resume）または再読み込みをして、`"status":404` の行が増えることを確かめます（数秒〜数十秒かかります）。

> [!TIP]
> ロググループを選んで **Live Tail を開始**（Start tailing）を押すと、届いたログを **その場で流れるように** 見られます（無料の枠を超えると、使った時間に応じて費用がかかります。執筆時点）。

## 8. 保持期間（retention）を設定する

ロググループの **保持期間** の列を見てください。**失効しない**（Never expire）になっています。エージェントが自動で作ったロググループは、**ずっと保存されたまま** になり、**保存の費用がずっとかかります**。

1. **ロググループ** の一覧で `/yunoka/web/access` にチェックを付けます。
2. **アクション** → **保持設定を編集**（Edit retention setting(s)）を押します。
3. **保持期間** で **1 週間（7 日）** を選び、**保存** を押します。
4. `/yunoka/web/error` も同じように **1 週間** にします。

> [!WARNING]
> **保持期間の既定は「失効しない」** です。ログは少しずつでも増え続けるので、**ロググループを作ったら、すぐに保持期間を決める** 習慣をつけましょう。本番では、法律や社内のルール（例：アクセスログは 1 年）に合わせて決めます。

確認用の CLI（PowerShell・bash 共通）：

```bash
aws logs describe-log-groups --log-group-name-prefix /yunoka/ --query 'logGroups[].[logGroupName,retentionInDays,storedBytes]' --output table
aws logs put-retention-policy --log-group-name /yunoka/web/access --retention-in-days 7
```

## 9. ログの費用と、長く取っておく方法

CloudWatch Logs の費用は、主に次の 3 つです（**執筆時点**・料金は [Amazon CloudWatch の料金](https://aws.amazon.com/cloudwatch/pricing/) で確認）。

| 何に | いつかかるか | 節約のしかた |
|---|---|---|
| **取り込み**（GB あたり） | ログを送ったとき | 不要なログを送らない・**ログクラス** を選ぶ |
| **保存**（GB・月あたり） | 保存している間ずっと | **保持期間** を決める・古いものは S3 へ |
| **Logs Insights のスキャン**（GB あたり） | クエリを実行したとき | **時間の範囲** と **ロググループ** をしぼる（05 章） |

| 方法 | 説明 |
|---|---|
| **ログクラス** | ロググループを作るときに **標準**（Standard）か **低頻度アクセス**（Infrequent Access）を選べる。低頻度アクセスは取り込みが安い代わりに、メトリクスフィルターや Live Tail など **使えない機能がある**。あとから変更はできない |
| **S3 へのエクスポート** | ロググループの **アクション** → **データを Amazon S3 にエクスポート** で、期間を決めて S3 に書き出す（1 回ずつの作業）。S3 なら、ライフサイクルで **Glacier** に移して安く長く保存できる |
| **サブスクリプションフィルター** | ログが届くたびに、**Kinesis Data Streams・Data Firehose・Lambda** などに **ほぼリアルタイムで** 流す。Firehose から S3 へ流し続けるのが、長期保存の定番 |

> [!NOTE]
> この教材のログの量はとても少ない（数 MB〜数十 MB）ので、費用はほぼかかりません。ただし、本番の Web サイトでは 1 日に数 GB〜数十 GB のアクセスログが出ることもあり、**ログは CloudWatch の費用でいちばん大きくなりやすい** ものです。

---

## ✅ チェックリスト

- [ ] パラメータストアに `AmazonCloudWatch-yunoka-web` を作った
- [ ] Run Command で `AWS-ConfigureAWSPackage`（Install）と `AmazonCloudWatch-ManageAgent`（configure）が **成功** した
- [ ] `amazon-cloudwatch-agent-ctl -a status` が `running` になった
- [ ] `CWAgent` の `mem_used_percent` と `disk_used_percent` がグラフで動いた
- [ ] `/yunoka/web/access` に JSON のアクセスログが届き、404 の行を見つけた
- [ ] 2 つのロググループの保持期間を **1 週間** にした
- [ ] `yunoka-load clean` でディスクのファイルを消した

## 💡 考えてみよう

- エージェントの設定を、各サーバーの中のファイルではなく **パラメータストア** に置くと、どんな良いことがあるでしょうか。
- サーバーが 3 台に増えたら、`/yunoka/web/access` の中はどうなるでしょうか。3 台分のアクセスログをまとめて調べるには？

<details>
<summary>解答例</summary>

- 設定が **1 か所** にあるので、(1) 全部のサーバーに **同じ設定** を使える、(2) 設定を変えたら、Run Command（`AmazonCloudWatch-ManageAgent` の configure）を送り直すだけで **全部に反映** できる、(3) 新しいサーバー（Auto Scaling で増えたものなど）も、起動時に同じパラメータを読めばよい、(4) パラメータストアには **変更の履歴（バージョン）** が残る、などの良いことがあります。
- ログストリームの名前を `{instance_id}` にしているので、ロググループの中に **インスタンスごとのログストリームが 3 つ** できます。ロググループは 1 つなので、05 章の **Logs Insights** でロググループを選べば、**3 台分をまとめて** 集計できます（`stats count(*) by @logStream` で、サーバーごとの数も出せます）。保持期間やメトリクスフィルターも、ロググループに 1 回設定すれば 3 台分に効きます。

</details>

## 📝 SAA 試験のポイント

- **メモリ使用率・ディスク使用率** を見るには **CloudWatch エージェント**（統合エージェント）。結果は **カスタムメトリクス**（既定の名前空間 `CWAgent`）。ログの送信も同じエージェントでできる。
- エージェントの権限は **IAM ロール**（`CloudWatchAgentServerPolicy`）。設定は **SSM パラメータストア** に置き、**Run Command** で多数のサーバーに配る。オンプレミスのサーバーにも入れられる（その場合は認証情報の設定が必要）。
- CloudWatch Logs は **ロググループ ＞ ログストリーム ＞ ログイベント**。**保持期間の既定は「失効しない」**（1 日〜10 年で設定）。
- ログを **長期・安く** 保存するなら **S3**（エクスポート、または **サブスクリプションフィルター → Data Firehose → S3**）。リアルタイムに処理するならサブスクリプションフィルター → Lambda・Kinesis。
- ロググループは **KMS で暗号化** でき、IAM でアクセスを制御できる。

[← 03 標準メトリクス](03-ec2-metrics.md) ｜ [目次](../README.md) ｜ [次へ：05 ログを調べて数字にする →](05-logs-insights.md)
