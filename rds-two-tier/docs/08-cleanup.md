# 08 後片付け（必ず実施）

[← 07 答え合わせ](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

## この章のゴール

- この教材で作ったものを、**正しい順番で、残さず** 削除できる
- RDS を削除するときの **最終スナップショット** と **自動バックアップの保持** の意味を説明できる
- 費用が止まったことを確かめられる

---

## 1. 消す順番

![後片付けの順番](../images/cleanup.svg)

**「使っている側」から先に消します**。たとえば、RDS が残っていると DB サブネットグループや SG は消せません。EC2 が残っていると、VPC は消せません。

> [!WARNING]
> RDS・EC2・パブリック IPv4 アドレスは、**消すまで時間課金が続きます**。手動スナップショットも、**置いておくだけで保存料金** がかかります。この章は **その日のうちに** 必ず行ってください。

## 2. 復元した RDS を削除する

1. RDS コンソールの **データベース** で、`hoshizora-db-pitr`（と、残っていれば `hoshizora-db-snap`・CLI で作った `hoshizora-db-pitr2`）を選びます。
2. **アクション** → **削除** を押し、次のように選んで **削除** を押します。

| 項目 | 値 |
|---|---|
| 最終スナップショットを作成 | **チェックを外す** |
| 自動バックアップを保持 | **チェックを外す** |
| 確認のチェック | チェックを入れる |
| 確認の入力欄 | `delete me` |

> [!NOTE]
> 06 章 8-4 節で `hoshizora-db-pitr` を Secrets Manager の管理にした人は、そのシークレットも RDS の削除と一緒に削除されます。

## 3. 元の RDS（hoshizora-db）を削除する

1. 06 章でマルチ AZ を試した人は、**単一 AZ に戻っているか** を確かめます（戻っていなくても削除はできます）。
2. `hoshizora-db` を選び、**アクション** → **削除** を押します。2 節と同じように、**最終スナップショットなし・自動バックアップを保持しない** で削除します。
3. **ステータス** が **削除中** になり、数分で一覧から消えます。

| 削除のときの選択 | 何が残るか | いつ選ぶか |
|---|---|---|
| 最終スナップショットを作成 | 手動スナップショットが 1 つ残る（**消すまで保存料金**） | 本番の DB を消すとき（**必ず作る**） |
| 自動バックアップを保持 | 自動バックアップが **保持期間が終わるまで** 残る（PITR もできる） | 消したあと、しばらく戻せるようにしたいとき |
| どちらも選ばない | **何も残らない**（二度と戻せない） | 学習用の DB を消すとき（今回） |

> [!CAUTION]
> 最終スナップショットも自動バックアップも残さずに消した DB は、**二度と戻せません**。本番の DB では、必ず最終スナップショットを作ってください（**削除保護** を有効にしておけば、そもそも間違って消せません）。

> [!NOTE]
> RDS が管理していた **Secrets Manager のシークレット（`rds!db-…`）は、DB インスタンスと一緒に削除されます**。自分で消す必要はありません。

## 4. 手動スナップショットを削除する

1. 左メニュー **スナップショット** → **手動** タブを開きます。
2. `hoshizora-snap-1`（と、作った人は最終スナップショット）を選び、**アクション** → **スナップショットの削除** → **削除** を押します。
3. **システム（System）** タブ（自動バックアップのスナップショット）に `hoshizora-db` のものが残っていないことも確かめます（DB を消したときに一緒に消えます）。
4. 左メニュー **自動バックアップ（Automated backups）** の **保持（Retained）** タブに、何も残っていないことを確かめます。

## 5. EC2 を終了する

1. EC2 コンソールの **インスタンス** で `hoshizora-web` を選び、**インスタンスの状態** → **インスタンスを終了（削除）** → **終了（削除）** を押します。
2. **インスタンスの状態** が **終了済み** になるまで待ちます（1〜2 分）。EBS ボリュームとパブリック IP も一緒に解放されます。

## 6. 残りの設定と VPC を削除する

次の順番で削除します。

| 順番 | 場所 | 削除するもの |
|---|---|---|
| 1 | RDS → **サブネットグループ** | `hoshizora-db-subnets` |
| 2 | RDS → **パラメータグループ** | `hoshizora-mysql84` |
| 3 | EC2 → **セキュリティグループ** | `hoshizora-db-sg` → `hoshizora-web-sg`（db-sg が web-sg を参照しているので、db-sg が先） |
| 4 | IAM → **ロール** | `hoshizora-web-role`（インラインポリシーも一緒に消える） |
| 5 | VPC → **お使いの VPC** | `hoshizora-vpc` → **アクション** → **VPC の削除**（サブネット・ルートテーブル・IGW・S3 エンドポイントも一緒に消える。確認の入力欄に `delete`） |

> [!TIP]
> VPC が消せないときは、まだ何かが VPC を使っています。EC2 が **終了済み** になっているか、RDS が消えたか、SG が残っていないか（ネットワークインターフェイスの一覧）を確かめます。

## 7. CDK 版を削除する（07 章でデプロイした人だけ）

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: RdsTwoTierStack (y/n)?` に `y` と入力します。15 分ほどで、VPC・RDS・EC2・IAM ロールなどがまとめて消えます。

- `cdk.json` の `snapshotOnDelete` を `true` にしてデプロイした人は、**最終スナップショット（`RdsTwoTierStack-…-snapshot-…` のような名前）が残る** ので、4 節と同じ手順で削除します。
- CloudFormation コンソールで、`RdsTwoTierStack` が **DELETE_COMPLETE** になった（一覧から消えた）ことを確かめます。
- `npx cdk bootstrap` で作った `CDKToolkit` スタックは、ほかの CDK の教材でも使うので **残しておいてかまいません**（中の S3 バケットには少しだけ保存料金がかかります）。

## 8. 消し忘れがないか確かめる

**PowerShell**

```powershell
aws rds describe-db-instances --query "DBInstances[].DBInstanceIdentifier"
aws rds describe-db-snapshots --snapshot-type manual --query "DBSnapshots[].DBSnapshotIdentifier"
aws rds describe-db-instance-automated-backups --query "DBInstanceAutomatedBackups[].DBInstanceIdentifier"
aws ec2 describe-instances --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" --query "Reservations[].Instances[].InstanceId"
aws ec2 describe-addresses --query "Addresses[].PublicIp"
aws secretsmanager list-secrets --query "SecretList[?starts_with(Name, 'rds!')].Name"
aws ec2 describe-vpcs --filters "Name=tag:Name,Values=hoshizora-vpc,rds-two-tier-vpc" --query "Vpcs[].VpcId"
```

**bash**

```bash
aws rds describe-db-instances --query "DBInstances[].DBInstanceIdentifier"
aws rds describe-db-snapshots --snapshot-type manual --query "DBSnapshots[].DBSnapshotIdentifier"
aws rds describe-db-instance-automated-backups --query "DBInstanceAutomatedBackups[].DBInstanceIdentifier"
aws ec2 describe-instances --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" --query "Reservations[].Instances[].InstanceId"
aws ec2 describe-addresses --query "Addresses[].PublicIp"
aws secretsmanager list-secrets --query "SecretList[?starts_with(Name, 'rds!')].Name"
aws ec2 describe-vpcs --filters "Name=tag:Name,Values=hoshizora-vpc,rds-two-tier-vpc" --query "Vpcs[].VpcId"
```

この教材のものが、どれも **`[]`（空）** になっていれば OK です（ほかの教材や自分の作業で作ったものが表示されることはあります）。

> [!NOTE]
> 削除した直後は、Secrets Manager のシークレットや RDS が **削除中** のことがあります。数分おいて、もう一度確かめてください。

## 9. 費用を確かめる

1. 翌日以降に、**Billing and Cost Management** → **請求書（Bills）** または **Cost Explorer** を開きます。
2. サービス別の費用で、**Relational Database Service**・**EC2**・**VPC**（パブリック IPv4）・**Secrets Manager** の費用が **増え続けていない** ことを確かめます。
3. 02 章で作った予算アラートは、ほかの教材でも役に立つので残しておきましょう。

---

## 📝 SAA 試験のポイント

- RDS の削除時：**最終スナップショット**（手動スナップショットとして残る）、**自動バックアップの保持**（保持期間まで残る）、**削除保護**（有効なら削除できない）。
- **手動スナップショットは DB を消しても残る**。不要なものは消さないと保存料金がかかり続ける（ライフサイクルの管理には **AWS Backup** も使える）。
- **パブリック IPv4 アドレスは時間課金**（EC2 で使っているものも、Elastic IP で使っていないものも）。
- CloudFormation（CDK）のスタックを消すと、`DeletionPolicy` に従ってリソースが消える（`Snapshot` なら最終スナップショット、`Retain` なら残る）。

## ✅ チェックリスト

- [ ] `hoshizora-db`・`hoshizora-db-pitr`・`hoshizora-db-snap` を **最終スナップショットなし・自動バックアップを保持しない** で削除した
- [ ] 手動スナップショット `hoshizora-snap-1` を削除した
- [ ] `hoshizora-web` を終了した
- [ ] DB サブネットグループ・パラメータグループ・SG 2 つ・IAM ロール・VPC を削除した
- [ ] （CDK 版をデプロイした人）`npx cdk destroy` が完了した
- [ ] 8 節のコマンドで、この教材のものが残っていないことを確かめた

## 💡 考えてみよう

- 本番の DB を、プロジェクトの終了に合わせて削除することになりました。「あとで監査で必要になるかもしれない」と言われています。どう消すのがよいでしょうか。
- 「1 週間、実習を休む」ときに、DB をどう扱うのがよいでしょうか（削除・停止・そのまま）。

<details>
<summary>解答例</summary>

- **最終スナップショットを作ってから削除** します。必要なら、スナップショットを **別のリージョンや別のアカウントにコピー** しておくと、さらに安全です。長く残すなら、保存期間を決めて **AWS Backup** で管理したり、データを **S3 にエクスポート**（スナップショットのエクスポート機能・Parquet 形式）して、S3 のライフサイクルで安い保存クラスに移したりします。
- **1 週間なら削除（または手動スナップショットを取ってから削除）** がおすすめです。RDS は **最大 7 日間停止** できますが、**7 日たつと自動で起動** して時間課金が再開し、停止中もストレージの料金はかかります。学習用なら、次に使うときに作り直す（またはスナップショットから復元する）方が、費用の消し忘れも防げます。

</details>

[← 07 答え合わせ](07-cdk.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)
