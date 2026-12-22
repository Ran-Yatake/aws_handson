# 08 後片付け（必ず実施）

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- CDK のスタックを `npx cdk destroy` で削除した
- コンソールで作ったもの（canary・アラーム・ダッシュボード・ルール・SNS・ログ・インスタンス・パラメータ・SG・ロール）を、**正しい順番で** 削除した
- `leftovers.py` やコンソールで、**消し残りがない** ことを確かめた
- 削除できない **カスタムメトリクス** の扱いを説明できる

---

> [!CAUTION]
> **インスタンス・詳細モニタリング・アラーム・canary・ログの保存** は、残っている間ずっと費用がかかります。特に **canary は 5 分ごとに動き続け**、**ログの保持期間を決めていないロググループはずっと残ります**。実習が終わったら、**その日のうちに** この章を実施してください。

![後片付けの流れ](../images/cleanup.svg)

作業の前に、コンソールの右上のリージョンが **アジアパシフィック (東京)** であることを確かめてください。

## 1. CDK のスタックを削除する

07 章でデプロイした人は、`infra` フォルダで実行します。

```bash
npx cdk destroy
```

`Are you sure you want to delete: CloudwatchMonitoringStack (y/n)?` と聞かれたら `y` を入力します。**4〜6 分** ほどで、次のものがまとめて消えます。

- EC2 インスタンス（EBS ごと）・VPC・SG・IAM ロール
- ロググループ 2 つ（`RemovalPolicy.DESTROY`）とメトリクスフィルター
- SSM パラメータ `AmazonCloudWatch-cloudwatch-monitoring`
- SNS トピックと購読・アラーム 3 つと複合アラーム・EventBridge のルール・ダッシュボード
- （`createCanary=true` の場合）canary・その Lambda 関数とレイヤー・S3 バケット（中身ごと）・アラーム

> [!NOTE]
> インスタンスが終了するときに、EventBridge のルールが「`terminated になりました`」のメールを送ることがあります（ルールが先に消えれば届きません）。また、**canary の Lambda 関数のロググループ**（`/aws/lambda/cwsyn-yunoka-cdk-top-…`）は残ることがあります。3 節の確認で見つかったら削除してください。

## 2. コンソールで作ったものを削除する（この順番で）

### ① canary を止めて削除する（作った人だけ）

1. **CloudWatch** → **Application Signals** → **Synthetics Canary** で `yunoka-top` を選び、**アクション** → **停止**（Stop）を押します。
2. 状態が **停止済み** になったら、**アクション** → **削除** を押します。**Lambda 関数とレイヤーも削除する** という選択肢が表示されたら、チェックを付けます。確認のため `Delete` などと入力して削除します。
3. canary が作った **残りもの** を消します。

   | もの | 場所 | 名前の例 |
   |---|---|---|
   | S3 バケット | **S3** → バケット（**空にする** → **削除**） | `cw-syn-results-123456789012-ap-northeast-1` |
   | IAM ロールとポリシー | **IAM** → ロール／ポリシー | `CloudWatchSyntheticsRole-yunoka-top-…`・`CloudWatchSyntheticsPolicy-yunoka-top-…` |
   | ロググループ | **CloudWatch** → ロググループ | `/aws/lambda/cwsyn-yunoka-top-…` |

> [!WARNING]
> `cw-syn-results-…` のバケットは、**同じアカウント・リージョンの canary が共通で使う** 名前です。ほかの教材や授業で canary を使っている場合は、講師に確認してから削除してください。

### ② アラームを削除する（複合アラームが先）

複合アラームが参照しているアラームは、先に複合アラームを消さないと削除できません。

1. **CloudWatch** → **アラーム** → **すべてのアラーム** で `yunoka-site-trouble`（複合）を選び、**アクション** → **削除** を押します。
2. 次に `yunoka-cpu-high`・`yunoka-5xx-high`・`yunoka-system-check-recover` を選び、**アクション** → **削除** を押します。

### ③ ダッシュボードを削除する

**CloudWatch** → **ダッシュボード** で `yunoka-ops` を選び、**削除** を押します。

### ④ EventBridge のルールを削除する

**EventBridge** → **ルール**（イベントバス **default**）で `yunoka-ec2-state` を選び、**削除** を押します（ルールの名前を入力して確認）。

### ⑤ SNS のトピックを削除する

1. **SNS** → **サブスクリプション** で、`yunoka-alerts` のメールの購読を選び、**削除** を押します。
2. **SNS** → **トピック** で `yunoka-alerts` を選び、**削除** を押します（`これを削除` と入力して確認）。

### ⑥ メトリクスフィルターとロググループを削除する

1. **CloudWatch** → **ロググループ** → `/yunoka/web/access` → **メトリクスフィルター** タブで `yunoka-5xx` を選び、**削除** を押します。
2. **ロググループ** の一覧で `/yunoka/web/access` と `/yunoka/web/error` にチェックを付け、**アクション** → **ロググループの削除** を押します。

> [!NOTE]
> 先にロググループを消すと、中のメトリクスフィルターも一緒に消えます。この教材では、「何を作ったか」を確かめるために 1 つずつ消しています。

### ⑦ インスタンスを終了する

1. **EC2** → **インスタンス** で `yunoka-web` を選びます。
2. **インスタンスの状態** → **インスタンスを終了 (削除)** → **終了 (削除)** を押します。
3. **終了済み** になるまで待ちます。ルートの EBS も一緒に消え、**詳細モニタリングの課金も止まります**。

> [!TIP]
> ⑥ より先にインスタンスを終了してもかまいません。ただし、エージェントが動いている間にロググループを消すと、エージェントが **ロググループを作り直す** ことがあります。この教材では、ロググループを消した直後にインスタンスを終了するので、もし作り直されていたら、最後の確認でもう一度消してください。

### ⑧ SSM パラメータを削除する

**Systems Manager** → **パラメータストア** で `AmazonCloudWatch-yunoka-web` を選び、**削除** を押します。

### ⑨ セキュリティグループと IAM ロールを削除する

この 2 つは **課金されません** が、残しておくと、次にこの教材をやり直すときに **名前がぶつかります**。

1. **EC2** → **セキュリティグループ** で `yunoka-web-sg` を選び、**アクション** → **セキュリティグループを削除** を押します（インスタンスが終了済みになってから）。
2. **IAM** → **ロール** で `yunoka-ec2-cwagent-role` を選び、**削除** を押します。

> [!CAUTION]
> **デフォルト VPC は削除しないでください**。ほかの実習でも使います。

## 3. 消し残りを確かめる

### leftovers.py で確かめる

02 章で用意した仮想環境を有効にして、`tools` フォルダで実行します（AWS の認証情報が必要です。**読むだけで、何も削除しません**）。

```bash
python leftovers.py
```

すべて消えていれば、次のように表示されます。

```text
■ リージョン: ap-northeast-1

■ EC2 インスタンス（終了済みは除く・動いている間は時間課金）

■ CloudWatch アラーム（1 つごとに月額の費用）

■ CloudWatch ダッシュボード（無料の枠を超えると月額）

■ CloudWatch Logs のロググループ（保存量に費用）

■ Synthetics の canary（実行 1 回ごとに費用）

■ S3 バケット（canary の結果の置き場・保存量に費用）

■ SNS トピック（費用はほぼかからないが、名前がぶつかる）

■ EventBridge のルール（デフォルトのイベントバス）

■ SSM パラメータストア（エージェントの設定）

教材で作ったものは見つかりませんでした。おつかれさまでした。
```

`★` の付いた行が残っていたら、上の手順に戻って削除してください。

### コンソールで確かめる

- [ ] **EC2** → **インスタンス**：`yunoka-web`・`cloudwatch-monitoring-web` が **終了済み**（またはもう表示されない）
- [ ] **CloudWatch** → **アラーム**：`yunoka-*`・`cloudwatch-monitoring-*` がない
- [ ] **CloudWatch** → **ダッシュボード**：`yunoka-ops`・`cloudwatch-monitoring-ops` がない
- [ ] **CloudWatch** → **ロググループ**：`/yunoka/…`・`/cloudwatch-monitoring/…`・`/aws/lambda/cwsyn-…` がない
- [ ] **Synthetics**：canary がない（作った人）。**S3** に `cw-syn-results-…` がない
- [ ] **CloudFormation**：`CloudwatchMonitoringStack` がない
- [ ] **IAM** → **ロール**：`yunoka-ec2-cwagent-role`・`CloudWatchSyntheticsRole-…` がない

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws cloudwatch describe-alarms --alarm-types MetricAlarm CompositeAlarm --query '[MetricAlarms[].AlarmName, CompositeAlarms[].AlarmName]' --output text
aws cloudwatch list-dashboards --query 'DashboardEntries[].DashboardName' --output text
aws logs describe-log-groups --query 'logGroups[].logGroupName' --output text
aws synthetics describe-canaries --query 'Canaries[].Name' --output text
```

## 4. カスタムメトリクスは消せない（でも大丈夫）

**メトリクス** の画面には、`CWAgent`・`Yunoka/Web`・`Yunoka/CDK` などの名前空間が **しばらく残ります**。

- CloudWatch のメトリクスは、**自分で削除する方法がありません**。
- カスタムメトリクスの費用は、**値が送られている間** にかかります。エージェント（インスタンス）とメトリクスフィルターを消した時点で、新しい値は来なくなり、**課金も止まります**。
- 古いデータは保存の期間がたつと順に消え、メトリクスは画面に出なくなります（最大 15 か月）。

## 5. 翌日に費用を確かめる

費用の反映には時間がかかるので、**翌日** に確かめます。

1. **Billing and Cost Management** → **Cost Explorer** を開きます。
2. **サービス** ごとに、**CloudWatch**・**EC2-Instances**・**EC2-Other**・**VPC**（パブリック IPv4 アドレス）の費用が、**増え続けていない** ことを確かめます。

---

## ✅ チェックリスト

- [ ] `npx cdk destroy` が成功した（07 章をやった人）
- [ ] canary を止めて削除し、S3 バケット・IAM ロール・ロググループも消した（作った人）
- [ ] 複合アラーム → 3 つのアラームの順に削除した
- [ ] ダッシュボード・EventBridge のルール・SNS のトピックと購読を削除した
- [ ] メトリクスフィルター・ロググループ 2 つを削除した
- [ ] インスタンスを終了し、SSM パラメータ・SG・IAM ロールを削除した（デフォルト VPC は残した）
- [ ] `leftovers.py` かコンソールで、消し残りがないことを確かめた
- [ ] 翌日に Cost Explorer を見る予定を立てた

## 💡 考えてみよう

- 監視のしくみ（アラーム・ダッシュボード・ロググループ）は、本番でも「サーバーを消したら一緒に消す」べきでしょうか。
- canary を削除し忘れて 1 か月たちました。何が起きるでしょうか。どうすれば早く気づけるでしょうか。

<details>
<summary>解答例</summary>

- **アラーム・ダッシュボード** は、見張る相手（サーバー）がいなくなれば意味がないので、一緒に消すのが自然です（残すと INSUFFICIENT_DATA のアラームが並び、本当の問題が見えにくくなります）。一方、**ログ** は、サーバーを消したあとでも「何が起きていたか」を調べるために **残す** ことがあります。本番では、保持期間を決めたうえで、監査のためのログは S3 に長く保存するなど、**ログの扱いはサーバーとは別に** 決めます。
- 5 分ごとに 1 か月動き続けると、およそ 8,600 回の実行になり、canary の費用（執筆時点の公開例で 10 USD 前後）に加えて、Lambda・S3・ログの費用もかかります。対象のサイトを消していれば **毎回失敗** し、失敗のスクリーンショットやログが増え続けます。**予算アラート**、**Cost Explorer**、`leftovers.py` のような定期的な棚卸し、**タグ**（`Project`）での費用の集計で気づけます。CDK で作れば、`cdk destroy` で一緒に消えるので消し忘れにくくなります。

</details>

## 📝 SAA 試験のポイント

- CloudWatch Logs の **保持期間の既定は「失効しない」**。後片付けやコスト最適化では、**保持期間の設定** と **不要なロググループの削除** が基本。
- **カスタムメトリクスは削除できない**。値を送らなくなれば課金は止まり、データは期間がたつと消える（最長 15 か月）。
- canary の実体は **Lambda 関数**。結果は **S3**、ログは **CloudWatch Logs**、権限は **IAM ロール**。消すときは関連するリソースも。
- 複合アラームが参照しているアラームは、**先に複合アラームを消さないと** 削除できない。
- 費用の見える化は **Cost Explorer**・**AWS Budgets**・**コスト配分タグ**。

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
