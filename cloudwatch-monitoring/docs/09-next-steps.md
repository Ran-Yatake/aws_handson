# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- この教材の次に学ぶとよい監視の機能（異常検出・Application Signals・ログの長期保存など）を知る
- うまくいかないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!WARNING]
> 発展課題で作ったものも、**費用がかかるもの** があります。試したら、08 章と同じように必ず削除してください。

### 課題 1：異常検出（anomaly detection）のアラーム

しきい値を「70%」のように **自分で決める** のではなく、CloudWatch が過去のデータから **ふだんの範囲（バンド）** を学習し、そこから外れたら ALARM にする **異常検出** のアラームがあります。アラームの作成の画面で、**しきい値の種類** を **異常検出** にして、`Http5xxCount` や `NetworkIn` で試してみましょう。「平日の昼は多く、夜は少ない」ような、**時間で変わる値** に向いています。

### 課題 2：State Manager で「新しいサーバーにも自動で」エージェントを入れる

04 章の Run Command は「いま動いているサーバー」にしか効きません。**Systems Manager の State Manager** で、`AWS-ConfigureAWSPackage` と `AmazonCloudWatch-ManageAgent` を **関連付け**（association）として登録し、ターゲットを **タグ**（例：`Role=yunoka-web`）にすると、あとから起動したサーバーにも **自動で** エージェントが入ります。Auto Scaling と組み合わせるときの定番です。

### 課題 3：ログを S3 に流して長く保存する

**サブスクリプションフィルター** → **Amazon Data Firehose** → **S3** の流れを作り、アクセスログを S3 に保存してみましょう。S3 のライフサイクルで **Glacier** に移せば、何年分でも安く残せます。S3 に保存したログは **Athena** で SQL を使って分析できます（応用編「[Web アクセスログの分析基盤](../../web-log-dwh/README.md)」）。

### 課題 4：ALB と Auto Scaling のメトリクスを監視する

入門編「[ALB と Auto Scaling で落ちない Web サイトにしよう](../../alb-autoscaling/README.md)」の構成では、**ALB のメトリクス**（`HTTPCode_Target_5XX_Count`・`TargetResponseTime`・`UnHealthyHostCount`）が自動で取れます。サーバーのログからメトリクスフィルターで作った 5xx の数と、ALB のメトリクスを比べてみましょう。また、CPU のアラームで **Auto Scaling のポリシー** を動かすしくみ（ターゲット追跡スケーリングも、裏ではアラームを使っています）も確かめてみましょう。

### 課題 5：アプリの中まで見る（Application Signals・X-Ray）

この教材の監視は「サーバー」と「ログ」が中心でした。**CloudWatch Application Signals** や **AWS X-Ray**（OpenTelemetry）を使うと、リクエストが **どのサービスのどの処理で遅くなったか** を、トレース（処理の足あと）で追えます。応用編「[わざと壊して学ぶ障害訓練](../../chaos-drill/README.md)」で扱っています。

> [!NOTE]
> 執筆時点で、**X-Ray の SDK とデーモン** はサポートの終了が発表されていて、**OpenTelemetry** ベースの方法（ADOT など）への移行が推奨されています。また、**Amazon DevOps Guru** は新規受付の停止とサポートの終了が発表されています。新しく学ぶときは、CloudWatch の **異常検出** や **Application Signals** を中心にするとよいでしょう。

### 課題 6：チャットに通知する・複数のアカウントをまとめて見る

- SNS のトピックを **Amazon Q Developer in chat applications**（旧 AWS Chatbot）につなぐと、アラームを **Slack や Microsoft Teams** に通知できます。
- **CloudWatch のクロスアカウントオブザーバビリティ** を使うと、複数のアカウントのメトリクス・ログを **1 つの監視用アカウント** でまとめて見られます（AWS Organizations と組み合わせる）。

### 課題 7：請求アラーム

**米国東部 (バージニア北部)** リージョンの CloudWatch で、`AWS/Billing` の **EstimatedCharges** のアラームを作ってみましょう（**Billing の設定** で「CloudWatch 請求アラートを受信する」を有効にする必要があります）。AWS Budgets との違いを考えてみましょう。

## 2. トラブルシューティング

| 困ったこと | 確かめること |
|---|---|
| ページが表示されない | `http://`（`https://` ではない）か。SG の 80 番。Session Manager で `sudo tail -n 50 /var/log/cloud-init-output.log`（user data の結果）・`sudo apachectl configtest`・`sudo systemctl status httpd` |
| 混雑状況が「取得できませんでした」 | Session Manager で `curl -i localhost/cgi-bin/konzatsu`。`ls -l /var/www/cgi-bin/konzatsu`（実行権限 `755`）。`sudo tail /var/log/httpd/error_log` |
| Session Manager の「接続」が押せない | IAM ロールが付いているか（`AmazonSSMManagedInstanceCore`）。数分待つ。SG のアウトバウンドが許可されているか。インスタンスにパブリック IP があるか |
| Run Command の一覧にインスタンスが出ない | 上と同じ（Systems Manager の **フリートマネージャー** に出ているか） |
| Run Command が「失敗」になる | 結果の **出力** を開いてエラーを読む。`AmazonCloudWatch-ManageAgent` の失敗は、パラメータの名前・JSON の形（貼り付けのときに欠けていないか）を確かめる |
| `CWAgent` のメトリクスが出ない | `amazon-cloudwatch-agent-ctl -a status` が `running` か。`/opt/aws/amazon-cloudwatch-agent/logs/amazon-cloudwatch-agent.log` に `AccessDenied` がないか（ロールに `CloudWatchAgentServerPolicy`）。数分待つ |
| ロググループができない・ログが来ない | エージェントのログを確かめる。`sudo ls -l /var/log/httpd/`（ファイルがあるか）。設定の `file_path` の書き間違い |
| Logs Insights で `status` などの項目が出ない | ログが JSON になっているか（`/var/log/httpd/access_log` を見る）。ロググループと時間の範囲が正しいか |
| `Http5xxCount` が出ない | メトリクスフィルターを作った **あと** に 5xx を送ったか。フィルターパターンのテストで一致するか。名前空間を `Yunoka/Web` で探しているか |
| アラームがずっと INSUFFICIENT_DATA | メトリクスとディメンションの選び間違い。期間が 1 分なのに詳細モニタリングが無効（EC2 のメトリクスが 5 分ごとにしか来ない）。インスタンスが止まっている |
| メールが届かない | SNS の購読が **確認済み** か。迷惑メールのフォルダ。アラームの **アクション** に SNS が設定されているか（**履歴** タブでアクションの実行を確認） |
| EventBridge のメールが届かない | ルールの **イベントパターン**（インスタンス ID・状態）。SNS のトピックのアクセスポリシーに `events.amazonaws.com` があるか。ルールの **モニタリング** の `FailedInvocations` |
| canary が失敗する | サイトが開けるか。URL が新しいパブリック IP になっているか（停止・開始で変わる）。canary の **実行** の **ログ**・**スクリーンショット** を見る |
| `cdk deploy` で失敗する | `npx cdk bootstrap` をしたか。同じ名前のリソース（`cloudwatch-monitoring-*`）が残っていないか。CloudFormation の **イベント** タブで、最初に失敗したリソースを見る |
| CDK 版でエージェントのメトリクスが出ない | Session Manager で `/var/log/cloud-init-output.log` の最後（`dnf install` と `fetch-config` の結果）を見る |

---

## ✅ チェックリスト

- [ ] 発展課題を 1 つ選んで試した（または、試す計画を立てた）
- [ ] うまくいかないときに、**user data のログ・エージェントのログ・アラームの履歴・CloudFormation のイベント** のどれを見ればよいかわかる

## 💡 考えてみよう

- 観光協会のサイトが、来年からサーバー 1 台ではなく **ALB ＋ Auto Scaling（2〜4 台）** になります。この教材で作った監視のうち、そのまま使えるもの・作り直しが必要なものは何でしょうか。

<details>
<summary>解答例</summary>

- **そのまま使えるもの**：ロググループ（ログストリームが台数分に増えるだけ）・メトリクスフィルター（5xx の数は全台の合計になる）・Logs Insights のクエリ・SNS トピック・Synthetics canary（URL を ALB の DNS 名にする）。**作り直しが必要なもの**：**インスタンス ID を指定したアラーム**（CPU・ステータスチェック）は、サーバーが入れ替わると意味がなくなるので、**Auto Scaling グループ全体のメトリクス**（`AutoScalingGroupName` のディメンション）や **ALB のメトリクス**（`UnHealthyHostCount`・`TargetResponseTime`）で作り直します。自動復旧の役割は、**ALB のヘルスチェック＋ Auto Scaling の置き換え** が担います。エージェントは **起動テンプレートの user data** か **State Manager** で、新しいサーバーにも自動で入るようにします。

</details>

## 📝 SAA 試験のポイント

- **異常検出** のアラームは、過去のデータからふだんの範囲を学習する（季節性・時間帯で変わる値に向く）。
- Auto Scaling の **ターゲット追跡スケーリング** は、裏で CloudWatch のアラームを自動で作って使う。
- ログの長期保存・分析は **S3 ＋ Athena**。リアルタイムの配送は **サブスクリプションフィルター**（Kinesis・Firehose・Lambda）。
- 複数のアカウントの監視は **クロスアカウントオブザーバビリティ**。チャットへの通知は SNS → **Amazon Q Developer in chat applications**。
- 分散したアプリの遅延の調査は **X-Ray / Application Signals（トレース）**。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)
