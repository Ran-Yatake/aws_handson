# 08 後片付け（必ず実施）

[← 07 直して強くする](07-improve.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)

## この章のゴール

- 動いている実験・アクセスを止めた
- スタックの外で作ったもの（**SLO**・CloudWatch investigations の調査グループ）を消した
- `npx cdk destroy` でスタックを削除し、**消し残りがない** ことを確かめた
- 翌日に、費用が増えていないことを確かめる

---

> [!CAUTION]
> この教材の **Fargate のタスク・ALB・パブリック IPv4 アドレス** は、**動かしていなくても、時間ごとに費用がかかります**。特に、07 章の改善後の構成（タスク 6 つ以上）は、改善前の 2 倍以上の速さで費用がかかります。**実習が終わったら、その日のうちに** この章を実施してください。

![後片付けの流れ](../images/cleanup.svg)

## 1. 動いているものを止める

1. `load.py`・`status.py --watch`・`experiment.py watch` を動かしているターミナルで、**Ctrl + C** を押して止めます。
2. 動いている FIS の実験がないことを確かめます。

```bash
python experiment.py status
```

「実行中」の実験があれば、止めます。

```bash
python experiment.py stop
```

3. スイッチを元に戻しておきます（スタックを消すので必須ではありませんが、次の人が使うときのために）。

```bash
python switch.py reset
```

## 2. スタックの外で作ったものを消す

### 2.1 SLO

04 章で `slo.py` で作った SLO は、CDK のスタックの外にあるので、**先に消します**。

```bash
python slo.py delete
```

```text
消しました: chaos-drill-products-availability
消しました: chaos-drill-products-latency
```

### 2.2 CloudWatch investigations の調査グループ（使った場合）

06 章で CloudWatch investigations を使い、**調査グループ** を作った場合は、コンソールの **CloudWatch** → **AI オペレーション**（または **調査**）→ **設定** から、調査グループを削除します。

## 3. スタックを削除する

`infra` フォルダで実行します。

```bash
npx cdk destroy
```

確認が表示されたら `y` を入力します。**10〜20 分** ほどかかります（ECS のサービス・Cloud Map・ALB・VPC を順に消すため）。

`cdk destroy` で、次のものが消えます。

- VPC・サブネット・セキュリティグループ・ALB・Cloud Map の名前空間
- ECS のクラスター・サービス・タスク（タスク定義は「登録解除」の状態になります）
- DynamoDB のテーブル 2 つ・Parameter Store の設定 2 つ
- ECR のリポジトリ（イメージごと）・CodeBuild のプロジェクト
- FIS の実験テンプレート・アラーム・ダッシュボード・SNS のトピック・ランブック
- 教材で作ったロググループ（アプリ・サイドカー・FIS・CodeBuild・Lambda。保存期間 1 週間・`RemovalPolicy.DESTROY`）

> [!NOTE]
> 削除が `DELETE_FAILED` で止まった場合は、09 章のトラブルシューティングを見てください。多くの場合、少し待ってから `npx cdk destroy` をもう一度実行すると消えます。

## 4. 消し残りを確かめる

### 4.1 SSM のマネージドインスタンス

FIS のために SSM に登録したタスクは、タスクが止まるときに自分で登録を消します。ただし、**AZ 障害の実験** などでネットワークが切れたまま止まったタスクは、**登録が残る** ことがあります（状態が `ConnectionLost`）。

```bash
python cleanup_ssm.py
```

残っているものがあれば、消します。

```bash
python cleanup_ssm.py --yes
```

> [!NOTE]
> 残った登録やアクティベーション（登録用の合言葉。24 時間で期限切れ）に費用はかかりませんが、一覧が散らかり、次の実習でまぎらわしいので消しておきます。

### 4.2 コンソールで確かめる

東京リージョンで、次の画面を開き、`chaos-drill` の名前のものが **残っていない** ことを確かめます。

| 画面 | 確かめるもの |
|---|---|
| ECS → クラスター | `chaos-drill-cluster` |
| EC2 → ロードバランサー | `chaos-drill-alb` |
| VPC → お使いの VPC | `chaos-drill-vpc` |
| DynamoDB → テーブル | `chaos-drill-orders`・`chaos-drill-stock` |
| ECR → リポジトリ | `chaos-drill-app` |
| CloudWatch → Application Signals → SLO | `chaos-drill-products-*` |
| CloudWatch → ロググループ | `/ecs/chaos-drill/*`・`/aws/fis/chaos-drill`・`/aws/codebuild/chaos-drill-image`・`/aws/lambda/chaos-drill-*` |
| FIS → 実験テンプレート | `chaos-drill-*` |

> [!NOTE]
> CDK が内部で作る補助の Lambda（カスタムリソースの仕組み）のロググループが、`/aws/lambda/ChaosDrillStack-...` という名前で残ることがあります。残っていたら、ロググループを選んで **削除** してください（少額ですが、保存の費用がかかります）。

### 4.3 残しておいてよいもの

| もの | 理由 |
|---|---|
| Application Signals の有効化（サービスにリンクされたロール） | 有効にしただけでは費用はかからない。データを送らなければ課金されない |
| CDK のブートストラップ（`CDKToolkit` スタック） | ほかの CDK の教材でも使う。S3 に少しファイルが残る |
| FIS の実験の履歴 | 費用はかからない（しばらくすると見えなくなる） |
| ECS のタスク定義（登録解除の状態） | 費用はかからない |

## 5. 翌日に費用を確かめる

費用は、すぐには請求の画面に反映されません。**翌日以降** に、次の画面で確かめます。

1. **Billing and Cost Management** → **Cost Explorer** を開きます。
2. 期間を実習した日から今日まで、**グループ化** を「サービス」にします。
3. **ECS（Fargate）・EC2-その他（ロードバランサー・パブリック IPv4）・FIS** が、実習した日のあと **増えていない** ことを確かめます。

> [!TIP]
> 増え続けている場合は、まだ何かが残っています。4.2 の表をもう一度確かめ、見つからなければ講師に相談してください。

---

## ✅ チェックリスト

- [ ] `load.py` などのスクリプトを止め、動いている実験がないことを確かめた
- [ ] `python slo.py delete` で SLO を消した
- [ ] （使った場合）CloudWatch investigations の調査グループを消した
- [ ] `npx cdk destroy` が完了した
- [ ] `python cleanup_ssm.py` で、SSM の登録の消し残りがないことを確かめた
- [ ] コンソールで、`chaos-drill` のリソースが残っていないことを確かめた
- [ ] 翌日に Cost Explorer で、費用が増えていないことを確かめる（予定を入れた）

## 💡 考えてみよう

- SLO を CDK のスタックの中で作らず、スクリプトで作ったのはなぜでしょうか。スタックの中で作るには、何がわかっている必要があるでしょうか。
- 「消し忘れ」を防ぐしくみには、どんなものがあるでしょうか。

<details>
<summary>解答例</summary>

- SLO を作るには、Application Signals が見つけた **サービスを表す値**（キー属性：サービス名・環境の名前など）と **操作の名前**（`GET /api/products` など）を、正確に指定する必要があります。これらは、アプリが動いてトレースを送り始めてから決まるので、この教材では、**動いているサービスを調べてから** SLO を作るスクリプトにしました。値がわかっていれば、CDK の `CfnServiceLevelObjective` でスタックの中に作れます（09 章の課題）。スタックの中で作れば、`cdk destroy` でいっしょに消えるので、消し忘れがなくなります。
- たとえば、① **AWS Budgets の予算アラート**（02 章）、② リソースに **タグ**（`Project=chaos-drill` など）を付け、タグで残っているものを探す、③ スタックの外で作るものを **できるだけ減らす**（IaC にまとめる）、④ 学習用のアカウントなら、**決まった時刻にリソースを消すしくみ**（AWS Nuke のようなツールや、スケジュールされた Lambda）、⑤ 後片付けの **チェックリスト** を作り、2 人で確かめる、などがあります。

</details>

[← 07 直して強くする](07-improve.md) ｜ [目次](../README.md) ｜ [次へ：09 発展課題 →](09-next-steps.md)
