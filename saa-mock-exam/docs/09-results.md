# 09 結果の見かたと分野別の復習計画

[← 08 解答と解説 第 3 部](08-answers-part3.md) ｜ [目次](../README.md) ｜ [次へ：10 間違いノート →](10-mistake-notes.md)

## この章のゴール

- 正答率を、本番の点数と取りちがえずに読める
- 間違いを 4 つの種類に分けられる
- 自分の弱い分野の復習計画を、日付つきで作れる

---

## 1. 点数の数え方

- 1 問 1 点で、65 点満点です。「2 つ選ぶ」問題は、2 つとも合ったときだけ 1 点です。1 つだけ合っても 0 点です。
- 答えていない問題は 0 点です。
- **まぐれで当たった問題** には、別の印（△）を付けておきます。点数には入れますが、復習の対象です。

正答率は「正解した数 ÷ 65 × 100」で計算します。アプリは自動で計算します。

> [!CAUTION]
> **この正答率は、本番の点数（100〜1,000 点）にも、合否にも換算できません。** 理由は 3 つあります。
>
> 1. 本番の点数は、試験の回ごとの難しさをならした「スケールスコア」です。計算のしかたは公開されていません。
> 2. 本番では、65 問のうち 15 問が採点されません。
> 3. この教材の問題は、作者が作ったオリジナルです。本番と同じ難しさだと確かめる方法がありません。
>
> 「72 % だから 720 点」という計算はできません。**どこが弱いかを見つける道具** として使ってください。

## 2. 正答率ごとの、次にすること

この教材の作者が決めた、復習の目安です。合格の見込みを表すものではありません。

| 分野の正答率 | 見立て | 次にすること |
|---|---|---|
| 80 % 以上 | 身に付いている | 間違えた問題と △ の問題だけを復習する |
| 60〜79 % | もう少し | 間違えた問題の復習リンクを読み、練習モードで解き直す |
| 59 % 以下 | 土台から | 復習リンクの教材で、**もう一度手を動かす**。そのあとで解き直す |

本番を受けるかどうかは、この模擬試験だけで決めず、公式の練習問題も使って決めてください。[AWS Skill Builder](https://skillbuilder.aws/) に、公式の練習問題集があります（無料のものと、有料のものがあります）。

## 3. 分野とタスクごとの問題番号

紙で解いた人は、この表で、分野ごとの正解の数を数えます。**タスク** は、公式の試験ガイドで決められた、分野の中の小さな区分です。

<!-- BEGIN: 問題番号の表（tools/build.py が作ります） -->

| 分野 | タスク | 問題番号 | 数 |
|---|---|---|---|
| **セキュア** | 1.1 AWS リソースへの安全なアクセスを設計する | 11・18・20・32・35・51 | 6 |
|  | 1.2 安全なワークロードとアプリケーションを設計する | 7・9・25・41・43・46・58・60 | 8 |
|  | 1.3 適切なデータ保護の方法を決める | 13・30・38・48・62 | 5 |
| **弾力性** | 2.1 スケーラブルで疎結合なアーキテクチャを設計する | 14・16・22・29・42・52・55 | 7 |
|  | 2.2 高可用・耐障害のアーキテクチャを設計する | 2・6・12・24・34・36・45・50・57・64 | 10 |
| **高性能** | 3.1 高パフォーマンスでスケーラブルなストレージを決める | 26・31・61 | 3 |
|  | 3.2 高パフォーマンスで伸縮自在なコンピューティングを設計する | 37・56・65 | 3 |
|  | 3.3 高パフォーマンスなデータベースを決める | 3・17・21・44 | 4 |
|  | 3.4 高パフォーマンスでスケーラブルなネットワークを決める | 5・28・40 | 3 |
|  | 3.5 高パフォーマンスなデータの取り込みと変換を決める | 19・53・63 | 3 |
| **コスト** | 4.1 コストを最適化したストレージを設計する | 23・27・54・59 | 4 |
|  | 4.2 コストを最適化したコンピューティングを設計する | 4・15・47・49 | 4 |
|  | 4.3 コストを最適化したデータベースを設計する | 1・39 | 2 |
|  | 4.4 コストを最適化したネットワークを設計する | 8・10・33 | 3 |

<!-- END: 問題番号の表 -->

## 4. 間違いを 4 つの種類に分ける

同じ「×」でも、直し方が違います。間違えた問題に、次の記号を付けてください。

| 記号 | 種類 | こんなとき | 直し方 |
|---|---|---|---|
| **知** | 知らなかった | サービスや機能を知らなかった | 復習リンクの章を読み、できれば動かす |
| **混** | 混ざっていた | 似たサービスの違いがあいまいだった | 違いを **1 行ずつの表** にする |
| **読** | 読み落とした | 要件や「最も〜」の言葉を見落とした | [02 章](02-how-to-read.md) の読む順番に戻る。問題文に線を引く練習をする |
| **時** | 時間が足りなかった | 最後の問題を急いで選んだ | 1 周目の「2 分で印を付けて進む」を守る |

**「知」が多い人** は教材に戻るのが近道です。**「読」と「時」が多い人** は、知識を増やすより、解き方を練習するほうが早く伸びます。

## 5. 分野別の復習計画

弱い分野から、上の行を順に進めます。「手を動かすこと」は、本を読むだけで終わらせないための課題です。

### 分野 1：セキュア

| タスク | 読む教材 | 手を動かすこと |
|---|---|---|
| 1.1 アクセス | [IAM 05](../../iam-basics/docs/05-evaluation-logic.md) ・ [IAM 06](../../iam-basics/docs/06-roles-and-audit.md) ・ [複数アカウント](../../multi-account-governance/README.md) | 許可と拒否が重なったときの結果を、試す前に予想して書く |
| 1.2 ワークロード | [VPC 05](../../vpc-network-basics/docs/05-endpoints-nat.md) ・ [VPC 06](../../vpc-network-basics/docs/06-sg-nacl-flowlogs.md) ・ [認証アプリ 05](../../serverless-auth-app/docs/05-protect-api.md) | セキュリティグループとネットワーク ACL で、同じ通信を 1 回ずつ止めてみる |
| 1.3 データ保護 | [KMS と Secrets 04](../../kms-secrets-basics/docs/04-s3-encryption.md) ・ [S3 ストレージ管理 04](../../s3-storage-management/docs/04-versioning-lifecycle.md) | 権限はあるのに「復号できない」状態を作り、直す |

まぎらわしいもの：SCP とアクセス許可の境界 ／ GuardDuty と Macie と Inspector ／ KMS のキーのローテーションとパスワードのローテーション

### 分野 2：弾力性

| タスク | 読む教材 | 手を動かすこと |
|---|---|---|
| 2.1 疎結合 | [SQS と SNS 04](../../sqs-sns-decoupling/docs/04-dlq-fifo.md) ・ [SQS と SNS 05](../../sqs-sns-decoupling/docs/05-lambda-consumer.md) ・ [Step Functions 06](../../eventbridge-stepfunctions-basics/docs/06-approval.md) | わざと失敗するメッセージを送り、デッドレターキューに入るまでを見る |
| 2.2 高可用 | [ALB 05](../../alb-autoscaling/docs/05-auto-scaling.md) ・ [RDS 06](../../rds-two-tier/docs/06-backup-restore.md) ・ [DR 訓練 01](../../backup-dr-drill/docs/01-overview.md) | インスタンスを 1 台こわし、入れかわるまでの時間を計る |

まぎらわしいもの：マルチ AZ とリードレプリカ ／ SQS と SNS と EventBridge ／ パイロットライトとウォームスタンバイ

### 分野 3：高性能

| タスク | 読む教材 | 手を動かすこと |
|---|---|---|
| 3.1 ストレージ | [EFS 05](../../efs-shared-storage/docs/05-efs.md) ・ [EFS 06](../../efs-shared-storage/docs/06-efs-options-s3.md) | EBS・EFS・S3・FSx の違いを、何も見ずに表に書く |
| 3.2 コンピューティング | [Lambda と API 03](../../serverless-api-basics/docs/03-first-lambda.md) ・ [ALB 06](../../alb-autoscaling/docs/06-scaling.md) | Lambda のメモリを 3 通りに変えて、時間を比べる |
| 3.3 データベース | [DynamoDB 05](../../dynamodb-basics/docs/05-write-and-capacity.md) ・ [DynamoDB 06](../../dynamodb-basics/docs/06-ttl-streams-pitr.md) ・ [RDS 06](../../rds-two-tier/docs/06-backup-restore.md) | 身近なアプリを 1 つ選び、パーティションキーを考える |
| 3.4 ネットワーク | [VPC 接続 05](../../vpc-connectivity/docs/05-transit-gateway.md) ・ [VPC 接続 06](../../vpc-connectivity/docs/06-privatelink.md) | 「VPC が 3 個」「30 個」「他社の VPC」で、つなぎ方を選び分ける |
| 3.5 データの取り込み | [株価風ダッシュボード 04](../../market-dashboard/docs/04-ticker.md) ・ [ログ分析 06](../../web-log-dwh/docs/06-format-compare.md) | 同じ SQL を JSON と Parquet で実行し、スキャンの量を比べる |

まぎらわしいもの：DAX と ElastiCache ／ Kinesis Data Streams と Data Firehose と SQS ／ CloudFront と Global Accelerator ／ DataSync と Storage Gateway

### 分野 4：コスト

| タスク | 読む教材 | 手を動かすこと |
|---|---|---|
| 4.1 ストレージ | [S3 ストレージ管理 03](../../s3-storage-management/docs/03-storage-classes.md) ・ [EFS 04](../../efs-shared-storage/docs/04-ebs.md) | 「どれくらい見るか」「どれくらい待てるか」の 2 つの軸で、ストレージクラスを並べる |
| 4.2 コンピューティング | [コスト最適化 03](../../cost-optimization-basics/docs/03-visualize.md) ・ [コスト最適化 04](../../cost-optimization-basics/docs/04-pricing-options.md) | 同じ EC2 を、オンデマンド・Savings Plans・スポットで見積もる |
| 4.3 データベース | [DynamoDB 05](../../dynamodb-basics/docs/05-write-and-capacity.md) ・ [RDS 09](../../rds-two-tier/docs/09-next-steps.md) | 「いつも一定」と「ときどき急増」で、どちらのモードが安いかを計算する |
| 4.4 ネットワーク | [コスト最適化 06](../../cost-optimization-basics/docs/06-redesign.md) ・ [VPC 05](../../vpc-network-basics/docs/05-endpoints-nat.md) | NAT ゲートウェイの料金を、「時間」と「量」に分けて計算する |

まぎらわしいもの：Compute Savings Plans と EC2 Instance Savings Plans ／ Glacier の 3 つのクラス ／ ゲートウェイ型とインターフェイス型のエンドポイント

## 6. この 65 問で扱っていない話題

65 問では、試験の範囲を全部は入れられません。次の話題は、別に確かめてください。右の教材がないものは、公式ページで「何をするサービスか」を 1 文で言えるようにします。

| 話題 | 学べる教材 |
|---|---|
| Amazon Redshift、AWS Glue | [ログ分析 07](../../web-log-dwh/docs/07-redshift.md) ・ [ログ分析 05](../../web-log-dwh/docs/05-athena.md) |
| Amazon OpenSearch Service | [SNS トレンド分析ボット](../../trend-bot/README.md) |
| 機械学習のサービス（Rekognition、Textract、Lex など） | [画像投稿アプリ](../../image-pipeline/README.md) ・ [書類の自動読み取り](../../document-workflow/README.md) ・ [AI コールセンター](../../ai-contact-center/README.md) |
| ブルー／グリーンデプロイ | [コンテナと CI/CD 06](../../container-cicd/docs/06-blue-green.md) |
| AWS Config、AWS Control Tower | [自動修復 04](../../security-auto-remediation/docs/04-detect-config.md) ・ [複数アカウント](../../multi-account-governance/README.md) |
| AWS Batch、AWS Elastic Beanstalk、Amazon EMR、AWS Lake Formation | – |
| Amazon MQ、Amazon MSK、Amazon AppFlow、AWS Transfer Family | – |
| Amazon DocumentDB、Amazon Keyspaces、Amazon Neptune | – |
| AWS Network Firewall、AWS Firewall Manager、AWS CloudHSM、AWS Directory Service | – |
| AWS Outposts、AWS Wavelength、Amazon EKS | – |

> [!NOTE]
> 公式の [範囲に入るサービスの一覧](https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-associate-03/saa-03-in-scope-services.html) には、2026 年 12 月の時点で、新しい利用の受け付けが終わったもの（AWS Snow ファミリーなど）も残っています。名前と役割は知っておき、これから作る構成では、今使えるサービスを選びます。この教材では、そうしたサービスを正解にしていません。

## 7. 日程の例

### 2 週間のとき

| 日 | すること |
|---|---|
| 1 日目 | 本番モードで 65 問。採点と、4 つの記号付け |
| 2〜3 日目 | 間違えた問題の解説を読み、[間違いノート](10-mistake-notes.md) を書く |
| 4〜8 日目 | いちばん弱い分野の教材で、手を動かす |
| 9 日目 | 練習モードの「解く範囲」でその分野を選び、解き直す |
| 10〜12 日目 | 2 番目に弱い分野を、同じように進める |
| 13 日目 | 練習モードの「前に間違えた問題」 |
| 14 日目 | 公式の練習問題で、はじめて見る問題を解く |

### 3 日しかないとき

| 日 | すること |
|---|---|
| 1 日目 | 本番モードで 65 問と採点 |
| 2 日目 | 「混」と「読」の間違いだけを直す。似たサービスの表を作る |
| 3 日目 | 「前に間違えた問題」を解き直し、早く寝る |

自分の計画は、[復習計画のひな形](../templates/review-plan.md) を `my-notes/` にコピーして書きます。

## 8. 2 回目を解くとき

- **1 週間以上あけます。** 答えの記号を覚えているうちに解いても、点数は上がりますが、実力は分かりません。
- 2 回目の点数は、1 回目より高くなるのがふつうです。**点数ではなく、理由を言えた数** を数えます。
- 選択肢の順番は、いつも同じです。「B だった」と思い出したときは、ほかの選択肢が違う理由を全部言ってから答えます。

---

## ✅ チェックリスト

- [ ] 分野ごとの正答率を書き出した
- [ ] 間違えた問題に「知・混・読・時」の記号を付けた
- [ ] いちばん弱い分野と、その復習の教材を決めた
- [ ] 日付の入った復習計画を作った
- [ ] この正答率から、本番の点数を計算しないと約束した

## 💡 考えてみよう

ある人の結果は、セキュア 58 %、弾力性 82 %、高性能 63 %、コスト 85 % でした。間違いの種類は、セキュアが「知」ばかり、高性能が「読」ばかりです。最初の 1 週間で何をしますか。

<details>
<summary>解答例</summary>

セキュアを先にします。割合が 30 % でいちばん大きく、しかも「知らなかった」が原因なので、教材に戻れば伸びやすいからです。IAM と KMS の章で手を動かし、終わったら練習モードでセキュアの問題を解き直します。

高性能は「読み落とし」が原因なので、教材を読み直すよりも、問題文の要件に線を引いてから解く練習をします。1 日 3〜5 問でも続けられるので、セキュアの復習と並べて進められます。弾力性とコストは、間違えた問題だけを見ます。

</details>

## 📝 SAA 試験のポイント

- 本番の結果でも、分野ごとに「足りているか」の目安が示されることがある。分野の割合と合わせて、復習の順番を決める。
- 似たサービスの違いを 1 文で言えるようにすると、2 つに絞った後の迷いが減る。
- 解けた問題の数よりも、「誤答を消した理由」を増やす。

[← 08 解答と解説 第 3 部](08-answers-part3.md) ｜ [目次](../README.md) ｜ [次へ：10 間違いノート →](10-mistake-notes.md)
