# 学習ロードマップ

この教材集は、入門編 19 本、応用編 24 本、総合演習 2 本、模擬試験 1 本の **全 46 本** です。このページでは、どの順番で進めるとよいかを目的別に案内します。

- **AWS がはじめての人**：下の「基本コース」を STEP 1 から順に進めてください。
- **SAA の試験を受ける人**：「[SAA の出題分野から選ぶ](#saa-の出題分野から選ぶ)」で、弱い分野の教材を選べます。自分の弱い分野は、[SAA 模擬試験](saa-mock-exam/README.md) で確かめられます。
- **作りたいものがある人**：「[作りたいものから選ぶ](#作りたいものから選ぶ)」から、応用編と、その前にやっておくとよい入門編が分かります。

> [!CAUTION]
> 教材の手順を実行すると AWS の料金が発生します。**1 本終わるごとに「後片付け」の章まで進めてから**、次の教材に移ってください。

## 全体の流れ

```mermaid
flowchart TD
  S1["STEP 1<br>土台を作る<br>IAM・EC2・VPC"] --> S2["STEP 2<br>Web システムの定番<br>ALB・RDS・S3・CloudFront"]
  S2 --> S3["STEP 3<br>データの置き場所<br>EFS・S3・DynamoDB"]
  S3 --> S4["STEP 4<br>サーバーを持たない作り方<br>Lambda・SQS・Step Functions・Fargate"]
  S4 --> S5["STEP 5<br>安全に、むだなく運用する<br>CloudWatch・KMS・コスト"]
  S5 --> S6["STEP 6<br>ネットワークを広げる<br>Route 53・VPC 間接続"]
  S6 --> S7["STEP 7<br>構成をコードで育てる<br>CDK"]
  S7 --> T["総合演習 1<br>壊れた環境を直す"]
  T --> C["総合演習 2<br>要件から設計して作る"]
  C --> A["応用編へ"]
  C --> E["SAA 模擬試験<br>65 問で実力を測る"]
```

## 基本コース（入門編 19 本）

入門編は 1 本 3〜5 時間が目安です。ECS と Fargate の教材は 5 時間 20 分ほど、CDK 入門は 5〜6 時間ほどと、少し長めです。1 日 1 本のペースなら、1 か月弱で一通り終わります。

### STEP 1：土台を作る

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 1 | [IAM で安全な権限設計を学ぼう](iam-basics/README.md) | 安全なサインインと、最小権限の考え方 |
| 2 | [はじめての EC2 で Web サイトを公開しよう](ec2-web-hosting/README.md) | サーバーを立てて公開し、消すまでの一連の流れ |
| 3 | [VPC とネットワークの基本を作って学ぼう](vpc-network-basics/README.md) | パブリックとプライベートの分け方、通信の経路 |

> [!TIP]
> IAM が難しく感じたら、先に 2 の EC2 から始めてもかまいません。ルートユーザーの保護と予算アラートの設定は、どの教材でも 02 章で案内しています。

### STEP 2：Web システムの定番の形を作る

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 4 | [ALB と Auto Scaling で落ちない Web サイトにしよう](alb-autoscaling/README.md) | 複数の AZ で動かし、自動で復旧・拡張する形 |
| 5 | [EC2 と RDS で 2 層構成の Web アプリを作ろう](rds-two-tier/README.md) | アプリとデータベースの分離、バックアップ |
| 6 | [S3 と CloudFront で静的サイトを世界に配信しよう](s3-cloudfront-site/README.md) | サーバーなしの配信とキャッシュ |

### STEP 3：データの置き場所を選べるようになる

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 7 | [EBS・EFS・S3 を比べて共有ストレージを作ろう](efs-shared-storage/README.md) | ブロック・ファイル・オブジェクトの使い分け |
| 8 | [S3 を使いこなそう](s3-storage-management/README.md) | 保存費用の下げ方と、消してしまったときの備え |
| 9 | [DynamoDB のテーブル設計を学ぼう](dynamodb-basics/README.md) | 使い方から逆算するキーとインデックスの設計 |

### STEP 4：サーバーを持たない作り方を覚える

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 10 | [Lambda と API Gateway ではじめるサーバーレス API](serverless-api-basics/README.md) | サーバーなしの Web API |
| 11 | [SQS と SNS でシステムを疎結合にしよう](sqs-sns-decoupling/README.md) | 一部が止まっても全体が止まらない作り |
| 12 | [EventBridge と Step Functions で業務を自動化しよう](eventbridge-stepfunctions-basics/README.md) | 定期実行、分岐、再試行、人の承認 |
| 13 | [ECS と Fargate ではじめるコンテナ](ecs-fargate-basics/README.md) | コンテナの動かし方と、Lambda・EC2 との使い分け |

### STEP 5：安全に、むだなく運用する

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 14 | [CloudWatch で監視とアラートを始めよう](cloudwatch-monitoring/README.md) | 異常に気づくしくみ |
| 15 | [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](kms-secrets-basics/README.md) | 鍵とパスワードの正しい扱い |
| 16 | [AWS のコストを見える化して減らそう](cost-optimization-basics/README.md) | 料金の読み方と、むだの見つけ方 |

### STEP 6：ネットワークを広げる

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 17 | [Route 53 と ACM で独自ドメインと HTTPS を使おう](route53-acm-https/README.md) | DNS、証明書、ルーティングポリシー |
| 18 | [VPC 同士をつなごう](vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink の選び方 |

> [!NOTE]
> 17 は、自分のドメインがなくても進められるコースがあります。18 は時間課金のリソースを使うので、まとまった時間が取れる日に行ってください。

### STEP 7：構成をコードで育てる

| 順番 | 教材 | ここで身につくこと |
|---|---|---|
| 19 | [CDK 入門：AWS の構成をコードで育てよう](cdk-basics/README.md) | 差分を読んで安全に変える方法、テスト、開発用と本番用の分け方 |

> [!TIP]
> この教材だけは、コンソールではなく、はじめからコード（TypeScript）で進めます。文法は必要な分だけ説明しています。10 の Lambda と API Gateway を終えていれば、先に取り組んでもかまいません。

### 仕上げ：総合演習と模擬試験

学んだことを、手順書なしで使います。先に「直す」、次に「作る」の順がおすすめです。SAA を受ける人は、最後に「測る」で仕上げます。

**1. 直す**

[トラブルシューティング演習：壊れた AWS を直そう](troubleshooting-drill/README.md) は、架空の運用代行会社の新人として、問い合わせ票だけを手がかりに故障を直す演習です。初級から上級まで 10 本と、故障が重なった総合問題があります。1 本 30〜75 分で、好きな番号だけ選べます。全体では 15〜18 時間ほどです。STEP の途中でも、[番号ごとの前提](troubleshooting-drill/README.md#対象と前提になる入門編) を終えていれば挑戦できます。

**2. 作る**

[総合演習：要件から設計して作ろう](capstone-challenge/README.md) は、入門編の卒業課題です。架空の市民ホールの要件書を読み、チケット予約サイトを自分で設計して作ります。手順書はありませんが、段階的なヒント、受け入れテスト、2 つの案の模範解答があります。全体で 16〜22 時間ほどなので、何日かに分けて進めてください。AWS に作らず、設計だけを練習する進め方もあります。

**3. 測る**

[SAA 模擬試験：65 問で実力を測ろう](saa-mock-exam/README.md) は、本番と同じ 65 問・130 分の、この教材集オリジナルの問題です。ブラウザで動くアプリが、分野ごとに採点します。すべての選択肢に解説があり、復習する章へのリンクも付いています。AWS の料金はかかりません。

## 時間がない人の最短コース（6 本）

代表的な構成だけを先に体験したいときは、次の 6 本を順に進めてください。

1. [EC2](ec2-web-hosting/README.md)
2. [VPC](vpc-network-basics/README.md)
3. [ALB と Auto Scaling](alb-autoscaling/README.md)
4. [RDS](rds-two-tier/README.md)
5. [S3 と CloudFront](s3-cloudfront-site/README.md)
6. [Lambda と API Gateway](serverless-api-basics/README.md)

## SAA の出題分野から選ぶ

2026 年 12 月時点の試験コードは SAA-C03 です。出題分野と割合は変わることがあるので、受験の前に[公式の試験ガイド](https://docs.aws.amazon.com/aws-certification/latest/solutions-architect-associate-03/solutions-architect-associate-03.html)を確かめてください。

| 分野（割合） | 中心になる教材 |
|---|---|
| セキュアなアーキテクチャの設計（30%） | [IAM](iam-basics/README.md)・[KMS と Secrets Manager](kms-secrets-basics/README.md)・[VPC](vpc-network-basics/README.md)・[Route 53 と ACM](route53-acm-https/README.md) |
| 弾力性に優れたアーキテクチャの設計（26%） | [ALB と Auto Scaling](alb-autoscaling/README.md)・[RDS](rds-two-tier/README.md)・[SQS と SNS](sqs-sns-decoupling/README.md)・[EventBridge と Step Functions](eventbridge-stepfunctions-basics/README.md)・[CloudWatch](cloudwatch-monitoring/README.md) |
| 高パフォーマンスなアーキテクチャの設計（24%） | [DynamoDB](dynamodb-basics/README.md)・[S3 と CloudFront](s3-cloudfront-site/README.md)・[EBS・EFS・S3](efs-shared-storage/README.md)・[ECS と Fargate](ecs-fargate-basics/README.md)・[VPC 間の接続](vpc-connectivity/README.md) |
| コストを最適化したアーキテクチャの設計（20%） | [コスト最適化](cost-optimization-basics/README.md)・[S3 の使いこなし](s3-storage-management/README.md)・[EC2](ec2-web-hosting/README.md)・[Lambda と API Gateway](serverless-api-basics/README.md) |

1 つの教材が複数の分野にまたがることもあります。表では、いちばん関係の深い分野に入れています。

**試験前の使い方**：入門編の各教材には 10 問の確認テスト（`docs/quiz.md`）があります。先に確認テストだけを解き、間違えた教材の本文に戻ると、弱いところを短い時間で補えます。全体の力は、[SAA 模擬試験](saa-mock-exam/README.md) で測ってください。

## 作りたいものから選ぶ

応用編は主に CDK でインフラを作ります。CDK がはじめてなら、先に [CDK 入門](cdk-basics/README.md) を終えておくと楽です。

### Web アプリを作りたい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [認証付きのチームボード](serverless-auth-app/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |
| [画像投稿アプリの非同期処理パイプライン](image-pipeline/README.md) | [S3 の使いこなし](s3-storage-management/README.md)・[EventBridge と Step Functions](eventbridge-stepfunctions-basics/README.md) |
| [コンテナで動く Web アプリと CI/CD](container-cicd/README.md) | [ECS と Fargate](ecs-fargate-basics/README.md)・[ALB と Auto Scaling](alb-autoscaling/README.md) |
| [ライブ配信とリアルタイムチャット](live-streaming/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |
| [オンライン対戦のマッチングとリーダーボード](game-matchmaking/README.md) | [VPC](vpc-network-basics/README.md)・[Lambda と API Gateway](serverless-api-basics/README.md) |

### AI で業務を楽にしたい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [社内手順書 Q&A アシスタント](manual-qa-assistant/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[IAM](iam-basics/README.md) |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](ai-agent-assistant/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[IAM](iam-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |
| [書類の自動読み取りと承認ワークフロー](document-workflow/README.md) | [EventBridge と Step Functions](eventbridge-stepfunctions-basics/README.md) |
| [AI コールセンター](ai-contact-center/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |

### データを集めて分析したい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [Web アクセスログの分析基盤](web-log-dwh/README.md) | [S3 の使いこなし](s3-storage-management/README.md) |
| [ゲームのプレイログ分析基盤](game-log-analytics/README.md) | [S3 の使いこなし](s3-storage-management/README.md)・[IAM](iam-basics/README.md) |
| [リアルタイム株価風ダッシュボード](market-dashboard/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |
| [SNS トレンド分析ボット](trend-bot/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md) |

### IoT や位置情報を扱いたい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [デスク環境モニター](iot-desk-monitor/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md) |
| [位置情報トラッキング](location-tracker/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[DynamoDB](dynamodb-basics/README.md) |
| [工場ラインの異常検知シミュレーション](factory-digital-twin/README.md) | 先に応用編の[デスク環境モニター](iot-desk-monitor/README.md) |

### デプロイや構成の管理を自動化したい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [GitHub Actions で自動デプロイしよう](github-actions-cicd/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[IAM](iam-basics/README.md)・[CDK 入門](cdk-basics/README.md) |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](terraform-basics/README.md) | [Lambda と API Gateway](serverless-api-basics/README.md)・[CDK 入門](cdk-basics/README.md) |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](eks-basics/README.md) | [ECS と Fargate](ecs-fargate-basics/README.md)・[VPC](vpc-network-basics/README.md) |

> [!WARNING]
> EKS は、クラスターを置いておくだけで 1 時間ごとに料金がかかります。1 日で後片付けまで終えられる日に始めてください。

### 止まらない・安全な運用をしたい

| 応用編 | 先にやっておくとよい入門編 |
|---|---|
| [わざと壊して学ぶ障害訓練](chaos-drill/README.md) | [ECS と Fargate](ecs-fargate-basics/README.md)・[CloudWatch](cloudwatch-monitoring/README.md) |
| [セキュリティ監視と自動対処](security-auto-remediation/README.md) | [IAM](iam-basics/README.md)・[EventBridge と Step Functions](eventbridge-stepfunctions-basics/README.md) |
| [複数アカウントを安全に管理しよう](multi-account-governance/README.md) | [IAM](iam-basics/README.md)（AWS に何も作らずに学べる B コースもあります） |
| [バックアップと災害復旧（DR）訓練](backup-dr-drill/README.md) | [Route 53 と ACM](route53-acm-https/README.md)・[DynamoDB](dynamodb-basics/README.md)・[Lambda と API Gateway](serverless-api-basics/README.md) |
| [古いサーバーを AWS へ引っ越そう](onprem-migration/README.md) | [VPC とネットワーク](vpc-network-basics/README.md)・[EC2 と RDS](rds-two-tier/README.md)（1 日で続けて進める教材です。時間ごとの料金がかかります） |

## 進めるときのコツ

- **先に費用の節を読む**：各教材の README に費用の目安があります。時間課金のものを使う教材は、続けて作業できる日に始めてください。
- **途中でやめるときも片付ける**：次の作業まで日が空くなら、いったん「後片付け」まで行い、次は CDK 版で作り直すと早く戻れます。
- **「考えてみよう」は先に答えを出す**：解答を開く前に、自分の言葉で理由まで書いてみてください。
- **画面が違っても慌てない**：コンソールの表示は変わることがあります。手順の「何をしたいか」を手がかりに、近い名前の項目を探してください。

[教材一覧に戻る](README.md)
