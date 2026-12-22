# 08 後片付け（必ず実施）

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- コンソールで作ったものを、**正しい順番で** すべて削除した
- CDK 版を `npx cdk destroy` で削除した
- **EC2・ロードバランサー・パブリック IPv4** が残っていないことを確かめた
- 翌日に、費用が増えていないことを確かめる

---

> [!CAUTION]
> **ALB と EC2 は、動いている間ずっと時間で課金** されます。**パブリック IPv4 アドレス** も同じです。実習が終わったら、**その日のうちに** この章を実施してください。

![後片付けの順番](../images/cleanup.svg)

## 1. コンソールで作ったものを消す

「**使う側から先に消す**」のが基本です。たとえば、ASG より先にインスタンスを終了しても、ASG が **また起動してしまいます**。次の順番で消してください。

### ① 負荷のコマンドを止める（実行中の場合）

**Systems Manager** → **Run Command** → **コマンド** タブで、状態が **進行中**（In Progress）のものがあれば、選んで **コマンドをキャンセル**（Cancel command）を押します（10 分たっていれば終わっています）。

### ② Auto Scaling グループを削除する

1. **EC2** → **Auto Scaling グループ** → **`hikari-asg`** に ✓ → **アクション** → **削除** を押し、`delete` と入力して削除します。
2. ASG が持っているインスタンスも **すべて終了** されます。数分かかります。スケーリングポリシー `cpu50` と、その CloudWatch のアラーム 2 つも一緒に消えます。

### ③ ロードバランサーを削除する

1. **EC2** → **ロードバランサー** → **`hikari-alb`** に ✓ → **アクション** → **ロードバランサーの削除** を押し、`確認`（または `confirm`）と入力して削除します。
2. **これで ALB の時間課金が止まります**。ALB のパブリック IPv4 も解放されます。

### ④ ターゲットグループを削除する

**EC2** → **ターゲットグループ** → **`hikari-web-tg`**（と、作った人は **`hikari-info-tg`**）に ✓ → **アクション** → **削除**。

### ⑤ 起動テンプレートと、残っているインスタンスを削除する

1. **EC2** → **起動テンプレート** → **`hikari-web-lt`** に ✓ → **アクション** → **テンプレートを削除**。
2. **EC2** → **インスタンス** で、`hikari-web-single` や `hikari-web-asg` が **実行中・停止済み** で残っていないか確かめます。残っていたら **インスタンスを終了** します（**終了済み**（terminated）の表示は、しばらくすると一覧から消えます。費用はかかりません）。

### ⑥（任意で作った人）アクセスログのバケットを削除する

1. **S3** → アクセスログのバケットを選び、**空にする**（Empty）を押して、`完全に削除` と入力して中身を消します。
2. バケットを選んで **削除** を押し、バケット名を入力して削除します。

> [!NOTE]
> 「空にする」は、バケットの中のログファイルを **完全に削除** します（元に戻せません）。教材のアクセスログ以外を入れていないことを確かめてから実行してください。

### ⑦ セキュリティグループと VPC を削除する

1. **EC2** → **セキュリティグループ** で、先に **`hikari-web-sg`**、次に **`hikari-alb-sg`** を削除します（`hikari-web-sg` が `hikari-alb-sg` を参照しているので、この順番です）。
2. **VPC** → **お使いの VPC** → **`hikari-vpc`** に ✓ → **アクション** → **VPC の削除** を押します。サブネット・ルートテーブル・インターネットゲートウェイも一緒に削除されることが表示されるので、`delete` と入力して削除します。

> [!TIP]
> SG や VPC の削除が「**使用中**」で失敗するときは、まだ消えていないもの（ALB・インスタンス・ネットワークインターフェイス）があります。ALB やインスタンスの削除は数分かかるので、少し待ってからもう一度試してください。

### ⑧ IAM ロール（任意）

**IAM** → **ロール** → **`hikari-web-ec2-role`** を削除します。IAM ロールに費用はかかりませんが、使わないものは消しておくとすっきりします。

### ⑨ CloudWatch（任意）

06 章でダッシュボードを作った人は、**CloudWatch** → **ダッシュボード** から削除します。**アラーム** に `TargetTracking-hikari-asg-` で始まるものが残っていないことも確かめます（ASG を消すと一緒に消えるはずです）。

## 2. CDK 版を削除する

07 章で CDK 版を作った人は、`infra` フォルダで実行します。

```bash
npx cdk destroy
```

確認が表示されたら `y` を入力します。**5〜10 分** ほどかかります。VPC・SG・IAM ロール・起動テンプレート・ASG（インスタンスごと）・ALB・ターゲットグループ・スケーリングポリシーが、すべて削除されます。

> [!NOTE]
> `enableAccessLogs=true` でデプロイした場合、アクセスログのバケットも **中身ごと** 削除されます（`autoDeleteObjects`）。そのために CDK が作る補助の Lambda 関数の **ロググループ**（`/aws/lambda/AlbAutoscalingStack-CustomS3AutoDeleteObjects...`）が残ることがあります。CloudWatch → **ロググループ** で見つけたら削除してください（保存する量がわずかなので、費用はほとんどかかりません）。

> [!NOTE]
> `npx cdk bootstrap` で作られた **`CDKToolkit` スタック**（CDK 用の S3 バケットなど）は、ほかの CDK のアプリでも使うので、そのまま残してかまいません。もう CDK を使わない場合は、CloudFormation から `CDKToolkit` スタックを削除し、残った `cdk-` で始まる S3 バケットを空にして削除します。

## 3. 消し忘れを確かめる

東京リージョンで、次の画面を開いて確かめます。

| 画面 | 確かめること |
|---|---|
| **EC2** → **インスタンス** | **実行中・停止済み** のインスタンスがない（終了済みは OK） |
| **EC2** → **ロードバランサー** | `hikari-alb`・`alb-autoscaling-alb` がない |
| **EC2** → **Auto Scaling グループ** | 何もない |
| **EC2** → **Elastic IP** | 使っていない Elastic IP がない（この教材では作っていない） |
| **EC2** → **ボリューム** | **使用可能**（available）のまま残ったボリュームがない |
| **VPC** → **お使いの VPC** | `hikari-vpc`・`alb-autoscaling-vpc` がない |
| **CloudFormation** → **スタック** | `AlbAutoscalingStack` がない（`CDKToolkit` は残ってよい） |

CLI での確認（確認用）：

```powershell
# PowerShell
aws ec2 describe-instances --region ap-northeast-1 --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" --query "Reservations[].Instances[].[InstanceId,Tags[?Key=='Name']|[0].Value]" --output table
aws elbv2 describe-load-balancers --region ap-northeast-1 --query "LoadBalancers[].LoadBalancerName" --output table
aws autoscaling describe-auto-scaling-groups --region ap-northeast-1 --query "AutoScalingGroups[].AutoScalingGroupName" --output table
```

```bash
# bash
aws ec2 describe-instances --region ap-northeast-1 \
  --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query "Reservations[].Instances[].[InstanceId,Tags[?Key=='Name']|[0].Value]" --output table
aws elbv2 describe-load-balancers --region ap-northeast-1 --query "LoadBalancers[].LoadBalancerName" --output table
aws autoscaling describe-auto-scaling-groups --region ap-northeast-1 --query "AutoScalingGroups[].AutoScalingGroupName" --output table
```

どれも **空の表**（教材のものが出てこない）なら OK です。

## 4. 翌日に費用を確かめる

料金の反映には時間がかかるので、**翌日** に次を確かめます。

1. **請求とコスト管理** → **請求書**（Bills）で、今月の **Elastic Compute Cloud**（EC2）・**Elastic Load Balancing**・**Virtual Private Cloud**（パブリック IPv4）の金額を見ます。
2. **Cost Explorer** で、**日別**・**サービス別** のグラフにし、後片付けをした日の **翌日以降に、EC2・ELB の費用が増えていない** ことを確かめます。
3. 予算アラートのメールが届いていないかも確かめます。

> [!IMPORTANT]
> 翌日以降も EC2 や ELB の費用が増えている場合は、**消し忘れ** があります。リージョンを **東京** にして、3. の表をもう一度確かめてください。ほかのリージョンで作ってしまっていないかも見ましょう。

---

## ✅ チェックリスト

- [ ] ASG → ALB → ターゲットグループ → 起動テンプレート → SG → VPC の順に削除した
- [ ] （CDK 版を作った人）`npx cdk destroy` が完了した
- [ ] 実行中・停止済みのインスタンス、ロードバランサー、ASG が残っていない
- [ ] （翌日）Cost Explorer で、EC2・ELB の費用が増えていないことを確かめた

## 💡 考えてみよう

- ASG を削除する前に、インスタンスを 1 台ずつ手で終了すると、どうなるでしょうか。
- 「ASG の希望・最小・最大を **すべて 0** にする」のは、削除とどう違うでしょうか。

<details>
<summary>解答例</summary>

- 05 章の実験 A と同じで、ASG が「希望する容量に足りない」と判断して、**新しいインスタンスを起動し直します**。いつまでたっても消えません。ASG の配下のインスタンスは、**ASG ごと削除する**（または台数を 0 にする）のが正しい片付け方です。
- 台数を 0 にすると、**インスタンスはすべて終了** し、EC2 の費用は止まります。ASG・起動テンプレート・スケーリングポリシーの **設定は残る** ので、あとで希望を 2 に戻せばすぐ再開できます（ASG 自体に費用はかかりません）。ただし、**ALB は残っていれば課金され続けます**。授業を数日に分けるときに「EC2 だけ止めておく」方法として使えますが、ALB の費用を考えると、この教材では **全部消して、次回は CDK で作り直す** ほうが安く済みます。

</details>

## 📝 SAA 試験のポイント

- **リソースの依存関係**：ASG → インスタンス、ALB → ターゲットグループ、SG の参照、VPC の中のリソース。削除は「使う側から」。CloudFormation（CDK）は依存関係を知っているので、正しい順で消してくれる。
- **時間課金のリソース**：EC2（実行中）、ALB・NLB、NAT ゲートウェイ、**パブリック IPv4 アドレス**（2024 年 2 月から、使っているものも含めて課金）。停止中の EC2 でも **EBS ボリューム** の料金はかかる。
- **コストの確認**：請求書・**Cost Explorer**（日別・サービス別の分析）・**AWS Budgets**（予算の通知）。タグ（`Project` など）を **コスト配分タグ** にすると、教材ごとの費用を分けて見られる。

[← 07 答え合わせ（CDK）](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
