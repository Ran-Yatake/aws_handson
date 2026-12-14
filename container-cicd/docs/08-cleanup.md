# 08 後片付け（必ず実施）

[← 07 運用](07-operations.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)

## この章のゴール

- この教材で作ったリソースを **すべて削除** し、費用がかからない状態に戻す
- `cdk destroy` で **消えるもの** と **残るもの** を説明できる
- コンソールで、消し忘れがないことを確かめられる

---

> [!CAUTION]
> この教材の構成は、**使っていなくても時間で費用がかかる** リソースを含みます（ALB・Fargate のタスク・パブリック IPv4 アドレス・ElastiCache Serverless・Aurora のストレージ・Secrets Manager のシークレット）。実習が終わったら、**その日のうちに** この章を実施してください。作り直しは `cdk deploy` 1 回（30 分ほど）でできます。

## 1. 費用のかかり方をふり返る

![後片付けの流れ](../images/cleanup.svg)

| リソース | 費用のかかり方 | 放置したとき |
|---|---|---|
| ALB | 動いている時間 + 処理量（LCU） | **かかり続ける** |
| Fargate のタスク（2 つ） | vCPU とメモリ × 動いている時間 | **かかり続ける** |
| パブリック IPv4 アドレス（ALB とタスク） | アドレス 1 つごとの時間課金 | **かかり続ける** |
| ElastiCache Serverless | 保存しているデータの量（**最低の量がある**）+ ECPU | **かかり続ける** |
| Aurora Serverless v2 | ACU × 時間（一時停止中は 0）+ **ストレージ** | ストレージ代は **かかり続ける** |
| Secrets Manager | シークレット 1 つごとの月額 | **かかり続ける** |
| ECR | 保存しているイメージの量 | わずかに続く |
| CodeBuild・CodePipeline | 動いた時間（無料枠あり） | 動かなければほぼ 0 |
| CloudWatch Logs | 取り込んだ量 + 保存の量 | わずかに続く（1 週間で消える設定） |

> [!NOTE]
> 1 日あたりの費用は、使い方によって **数百円程度** になることがあります（料金はリージョンや時期によって変わります。正確な額は **Billing and Cost Management** → **請求書** や **Cost Explorer** で確かめてください。反映には 1 日ほどかかります）。

## 2. 動かしているものを止める

1. `status.py --watch`・`traffic.py` を動かしているターミナルで、**`Ctrl + C`** を押して止めます。
2. 呼び出しボードなど、アプリを開いているブラウザのタブを閉じます。
3. パイプラインが **実行中でない** ことを確かめます（`python status.py pipeline`）。実行中なら、終わるまで待ちます（デプロイの途中で削除すると、ECS のサービスの削除に時間がかかることがあります）。

## 3. スタックを削除する

`infra` フォルダで、次を実行します。

```bash
cd infra
npx cdk destroy
```

`Are you sure you want to delete: ContainerCicdStack (y/n)?` と聞かれたら、`y` を入力します。

> [!IMPORTANT]
> 削除には **15〜25 分ほど** かかります。ターミナルを閉じないでください。特に、**ECS のサービス**（タスクを止める）、**Aurora**（DB クラスターの削除）、**ElastiCache**、**VPC**（Fargate のネットワークインターフェイスが消えるのを待つ）に時間がかかります。

`✅  ContainerCicdStack: destroyed` と表示されれば成功です。

### 削除に失敗したとき

| 表示 | 原因 | 対処 |
|---|---|---|
| `DELETE_FAILED`（ECR のリポジトリ） | ほかの人や手作業で、ポリシーなどを変えた | コンソールの ECR でリポジトリを手で削除してから、もう一度 `npx cdk destroy` |
| `DELETE_FAILED`（サブネット・セキュリティグループ） | ネットワークインターフェイスがまだ残っている | 数分待ってから、もう一度 `npx cdk destroy` |
| `DELETE_FAILED`（S3 バケット） | 中身を消すカスタムリソースが失敗した | コンソールの S3 でバケットを空にしてから、もう一度 `npx cdk destroy` |

もう一度実行しても失敗する場合は、**CloudFormation** → `ContainerCicdStack` → **イベント** タブで、失敗したリソースと理由を確かめてください（09 章のトラブルシューティングも参照）。

## 4. 何が消えて、何が残るか

この教材では、学習用に **削除ポリシー**（`removalPolicy: DESTROY`）や `emptyOnDelete`・`autoDeleteObjects` を付けているので、ほとんどのものが `cdk destroy` で消えます。

| リソース | `cdk destroy` で |
|---|---|
| VPC・サブネット・セキュリティグループ | 消える |
| ALB・ターゲットグループ | 消える |
| ECS のクラスター・サービス・タスク | 消える |
| ECS のタスク定義 | **CDK が作ったリビジョンは「登録解除」**。パイプラインが作ったリビジョンは **ACTIVE のまま残る**（費用はかからない） |
| Aurora（DB・データ） | 消える（**スナップショットも残らない**） |
| Secrets Manager のシークレット | 消える（「削除の予定」の状態がしばらく表示されることがある。その間は費用がかからない） |
| ElastiCache Serverless | 消える |
| CodeCommit のリポジトリ（コードと履歴） | 消える（**`work/app` のローカルの clone は残る**） |
| ECR のリポジトリ（イメージ） | 消える |
| CodeBuild・CodePipeline・成果物の S3 バケット | 消える |
| Lambda と、教材で作ったロググループ | 消える |
| CDK が自動で作る Lambda のロググループ（S3 の中身を消す Lambda など） | **残ることがある** |
| CDK の準備（`cdk bootstrap`）で作ったもの | **残る**（ほかの CDK の教材でも使う） |

> [!WARNING]
> 学習用に、DB のデータもスナップショットを残さずに消しています。本番では、`removalPolicy` を `SNAPSHOT` や `RETAIN` にし、**データが消えないように** します。

## 5. 残ったものを確かめる

コンソールで、リージョンが **東京** になっていることを確かめてから、次を見てください。

- [ ] **CloudFormation**：`ContainerCicdStack` がない（または「削除済み」）
- [ ] **Elastic Container Service** → **クラスター**：`container-cicd-cluster` がない
- [ ] **EC2** → **ロードバランサー**：`container-cicd-alb` がない
- [ ] **VPC** → **お使いの VPC**：`container-cicd-vpc` がない
- [ ] **VPC** → **Elastic IP** / **ネットワークインターフェイス**：教材で作ったものが残っていない
- [ ] **Aurora and RDS** → **データベース**：`container-cicd-db` がない
- [ ] **ElastiCache** → **Valkey キャッシュ**：`container-cicd-cache` がない
- [ ] **Elastic Container Registry**：`container-cicd-app` がない
- [ ] **CodeCommit** / **CodeBuild** / **CodePipeline**：`container-cicd-...` がない
- [ ] **CloudWatch** → **アラーム**：`container-cicd-target-5xx` と、オートスケーリングの `TargetTracking-service/container-cicd-cluster/...` がない

**CloudWatch** → **ロググループ** で `container-cicd` や `ContainerCicdStack` を検索し、残っているものがあれば、選んで **アクション** → **ロググループの削除** で消します（中身はわずかで費用もほぼかかりませんが、片付けておきましょう）。

> [!TIP]
> 07 章で Container Insights を有効にした場合、`/aws/ecs/containerinsights/container-cicd-cluster/performance` のロググループが残っていることがあります。これも削除します。

## 6. 自分の PC の片付け

- `work/app`（clone したリポジトリ）は、リモート（CodeCommit）がなくなったので、もう push できません。いらなければ、エクスプローラーや Finder でフォルダごと削除します。コードを手元に残したい場合は、そのままでかまいません。
- 09 章の課題で **GitHub** にリポジトリを作った場合は、GitHub の **CodeConnections の接続**（AWS コンソールの **デベロッパー用ツール** → **設定** → **接続**）も削除し、GitHub の **Settings** → **Applications** → **Installed GitHub Apps** から、AWS Connector for GitHub のアクセスを外します（リポジトリそのものを残すかどうかは自分で決めます）。
- **AWS Budgets** の予算（02 章）は、費用がかからないので、そのまま残しておくと安心です。

## 7. 翌日に費用を確かめる

次の日に、**Billing and Cost Management** → **Cost Explorer** を開き、**サービスごと** の費用を見てください。削除した日のあとに、教材のサービス（Elastic Load Balancing・EC2 - Other・Elastic Container Service・ElastiCache・RDS など）の費用が **増え続けていない** ことを確かめます。

---

## ✅ チェックリスト

- [ ] `status.py` と `traffic.py` を止め、ブラウザのタブを閉じた
- [ ] `npx cdk destroy` が成功した
- [ ] コンソールで、5 節のリストをすべて確かめた
- [ ] 残っていたロググループを削除した
- [ ] （GitHub を使った場合）CodeConnections の接続と GitHub のアプリのアクセスを外した
- [ ] 翌日、Cost Explorer で費用が増え続けていないことを確かめる予定を立てた

## 💡 考えてみよう

- この教材では、DB を `DESTROY`（スナップショットなし）にしています。学園祭の本番が終わって、「注文のデータは来年の参考に残したいが、費用はかけたくない」とき、どうすればよいでしょうか？
- CodeCommit のリポジトリも `cdk destroy` で消えます。インフラ（スタック）とアプリのコード（リポジトリ）の **寿命** は同じでよいでしょうか？

<details>
<summary>解答例</summary>

- 削除の前に、**手動のスナップショット** を作っておく方法があります（スナップショットのストレージ代はかかりますが、DB を動かすより小さい）。来年は、そのスナップショットから DB を復元できます。もっと安くしたい場合は、`orders.py` のような方法でデータを CSV などに書き出し、S3 に保存する（低頻度アクセスのストレージクラスなど）方法もあります。本番の構成なら、CDK で `removalPolicy: SNAPSHOT` にしておくと、削除のときに自動で最後のスナップショットが残ります。
- ふつうは **違う** ほうがよいです。アプリのコードは何年も使い続ける大切な資産ですが、インフラは作り直したり、別の構成に移したりすることがあります。同じスタックに入れていると、インフラを消すときにコードの履歴まで消えてしまいます。本番では、リポジトリは GitHub などの別の場所（または別のスタックで `RETAIN`）に置き、インフラのスタックからは **参照するだけ** にするのが一般的です（09 章の課題 1）。

</details>

[← 07 運用](07-operations.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題とトラブルシューティング →](09-next-steps.md)
