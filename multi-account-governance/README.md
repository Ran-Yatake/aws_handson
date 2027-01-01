# 複数アカウントを安全に管理しよう 〜Organizations・SCP・IAM Identity Center・ログの集約〜

![表紙](images/cover.svg)

1 つの AWS アカウントに、本番も、開発も、ログも、全部入れていませんか。この教材では、アカウントを役割ごとに分けて、まとめて安全に管理する方法を学びます。

- **題材**：架空の文房具のネットショップ「すずかけ文具」。開発者がまちがえて本番のテーブルを消し、調べようとしたらログも止まっていました。同じことが起きない仕組みを作ります
- **レベル**：応用編。[IAM 入門](../iam-basics/README.md) の内容（ロール・ポリシー・明示的な Deny）が分かっている人向け
- **2 つのコース**：自分専用のアカウントで **実際に作る A コース** と、AWS を使わずに手元の道具で学ぶ **B コース**（料金 0 円）。**B コースだけでも、確認テストまで進めます**

> [!CAUTION]
> **A コースを始める前に、必ず [02 章](docs/02-setup.md) を読んでください。** 組織を作ると、次のことが起きます。
> - **無料プランは有料プランに変わり**、無料利用枠のクレジットは使えなくなります。元には戻りません
> - 作ったアカウントは、閉じてから **約 90 日残ります**。その間は、組織も削除できません
> - **学校・会社のアカウントや、すでに組織に入っているアカウントでは、行わないでください**
>
> 迷ったら、B コースを選んでください。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何が起きるか | 使う AWS サービス |
|---|---|---|
| 1 | 1 回のサインインで、許可されたアカウントと役割を選んで入る | IAM Identity Center |
| 2 | 管理アカウントで決めた「上限」が、OU を通じて各アカウントに効く | Organizations（SCP・RCP・宣言型ポリシー） |
| 3 | 全アカウントの操作の記録が、1 か所に集まる | CloudTrail（組織の証跡） |
| 4 | 監査の担当者が、メンバーからは消せない場所に置いた記録を、読むだけの権限で調べる | S3 |
| 5 | いつもの入口が壊れたときだけ、緊急用の入口から入る | IAM（ブレークグラス） |
| 6 | 全アカウントの請求が、1 枚にまとまる | 一括請求・コスト配分タグ |

A コースで実際に作るアカウントは、**管理** と **開発** の 2 つだけです。ログ用と本番用のアカウントは、図と手元の道具で学びます。

## この教材で学べること

- アカウントを分ける理由と、OU の設計のしかた
- SCP・RCP・境界・ID ベースのポリシーが重なったときの、判定の順番
- SCP が **効かない相手**（管理アカウントなど）と、だから気をつけること
- 自分や仲間を締め出さずに、ルールを広げる順番と、戻し方
- IAM Identity Center の許可セット・グループ・一時的な認証情報（`aws sso login`）
- 組織の証跡でログを集め、「だれが・どこで・何をしたか」を調べる方法
- 委任管理者、ルートアクセスの一元管理、緊急用の入口（ブレークグラス）の設計
- 一括請求とタグ、AWS Control Tower との使い分け

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | A コース | B コース |
|---|---|---|---|
| [01 全体像](docs/01-overview.md) | 分ける理由、言葉の地図、コースの違い | 30 分 | 30 分 |
| [02 始める前に](docs/02-setup.md) | **大きな注意**、アカウントの確認、道具の準備 | 60 分 | 20 分 |
| [03 ポリシーの重なり](docs/03-policy-lab.md) | 手元の道具で 18 問。自分でもポリシーを書く | 100 分 | 100 分 |
| [04 組織と OU](docs/04-organization-ou.md) | 組織・OU・メンバーアカウント、OU の設計演習 | 50 分 | 40 分 |
| [05 サインインを 1 つに](docs/05-identity-center.md) | Identity Center、許可セット、`aws sso login` | 60 分 | 40 分 |
| [06 ルールを安全に広げる](docs/06-rollout-guardrails.md) | SCP・RCP・宣言型ポリシー、戻し方 | 80 分 | 40 分 |
| [07 ログを 1 か所に](docs/07-central-logs.md) | 組織の証跡、「消したのはだれ？」の調査 | 60 分 | 40 分 |
| [08 ルート・緊急用・請求](docs/08-root-breakglass-billing.md) | ブレークグラス、一括請求、Control Tower | 50 分 | 40 分 |
| [09 後片付け](docs/09-cleanup.md) | 消す順番、90 日の待ち期間 | 45 分 | 5 分 |
| [10 まとめと発展課題](docs/10-next-steps.md) | 道具の選び方、発展課題 | 20 分 | 20 分 |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択 10 問 | 20 分 | 20 分 |

時間は目安です。A コースは 2 日に分けることをおすすめします（02 章）。

## フォルダ構成

```text
multi-account-governance/
├─ README.md
├─ docs/                     章ごとの手順書と確認テスト
├─ images/                   図（SVG）
├─ policies/                 ポリシーの JSON（手元の道具と CDK が、同じファイルを使う）
│  ├─ scp/                   SCP（悪い例・許可リストの例も入っている）
│  ├─ rcp/                   RCP
│  ├─ declarative/           EC2 の宣言型ポリシー
│  ├─ tag/                   タグポリシーの例
│  ├─ identity/              許可セット・境界・緊急用ユーザーのポリシー
│  └─ resource/              バケットポリシーの例
├─ lab/
│  ├─ organization.json      すずかけ文具の組織の形
│  ├─ scenarios.json         練習問題 18 問
│  └─ sample-logs/           調査に使うサンプルのログ（作りもの）
├─ tools/
│  ├─ policy_lab.py          ポリシーの重なりを判定する（AWS に接続しない）
│  ├─ trail_report.py        CloudTrail のログを読む（AWS に接続しない）
│  ├─ leftovers.py           後片付けの確認（A コース。読むだけ）
│  ├─ requirements.txt       leftovers.py だけに必要
│  └─ tests/                 道具のテスト
└─ infra/                    CDK（TypeScript）
   ├─ bin/app.ts
   └─ lib/
      ├─ policy-stack.ts     SCP・RCP・宣言型ポリシー（us-east-1）
      └─ log-stack.ts        組織の証跡とログのバケット（東京）
```

## 費用について（必ず読んでください）

> [!WARNING]
> - **B コース**：AWS を使わないので、**0 円** です。
> - **A コース**：この教材の手順で作るものに、**1 時間ごとに料金がかかるものはありません**。かかるのは、ログを置く S3 と CDK のバケットの保存料で、月に **数円〜数十円ほど** です（東京リージョン・執筆時点・1 USD＝150 円で計算）。1 日放置しても、1 円前後です。
> - ただし、組織を作ると **無料プランが有料プランに変わります**。そのあとほかの教材で使った分には、ふつうに料金がかかります。
> - **メンバーアカウントの料金も、管理アカウントに請求されます**。02 章の予算アラートを、必ず設定してください。
> - AWS Control Tower・AWS Config・GuardDuty は、料金がかかり続けるので、この教材では **作りません**。

| もの | 料金（執筆時点） |
|---|---|
| Organizations・SCP・RCP・宣言型ポリシー・IAM Identity Center | 無料 |
| 組織の証跡（管理イベントの 1 つ目の記録） | 無料 |
| すでにほかの証跡がある場合の、2 つ目の記録 | 10 万件あたり 2.00 USD |
| ログの保存（S3） | 保存した量の分 |

## 講師向けメモ

- **実際の AWS では確かめていません。** CDK は型の検査と `cdk synth`（既定の設定と、全部を有効にした設定）まで、`leftovers.py` は moto（AWS をまねる部品）での実行までです。`policy_lab.py` と `trail_report.py` は、AWS を使わずに動くことを確かめ、テストも付けてあります。
- **授業は B コースを基本にしてください。** 学校のアカウントや、学生の無料プランのアカウントでは、A コースを行わないでください。A コースを見せたいときは、講師の専用アカウントで 1 回だけ行い、画面を見せる形をおすすめします。
- **授業の前に、講師が確かめること**
  - 02 章の「組織を作ると変わること」「閉鎖の待ち期間」「数の上限」が、公式ドキュメントの今の内容と合っているか（2026 年 12 月に確かめた内容です）
  - コンソールの日本語の画面名。公式の日本語ドキュメントに合わせましたが、実際の画面とは違うことがあります（「許可セット」と「権限セット」など）
  - 06 章の 5 つのコマンドの、付ける前と後のエラーの文
  - `aws login` の認証情報を、CDK と `boto3` がそのまま読めるか（02 章に、読めないときの方法があります）
  - 組織のポリシーのスタックを us-east-1 にデプロイできるか
- SCP の文字数の上限は、Organizations のドキュメントでは 10,240 文字ですが、CloudFormation のドキュメントには 5,120 文字と書かれていました（執筆時点）。この教材の SCP は、どれも 1,000 文字以下です。
- `policy_lab.py` は、実際の評価の **一部だけ** をまねた勉強用の道具です。ロールの信頼ポリシー、KMS のキーポリシー、VPC エンドポイントのポリシー、ポリシー変数などは扱いません。対応していない書き方のときは、判定せずに止まります。
- 07 章のサンプルのログは作りものです。本物の CloudTrail の記録より、項目を減らしてあります。
- アカウント ID は、AWS のドキュメントで使われる例示用の番号だけを使っています。ログ用アカウントの ID は、番号ではなく `LOG-ACCOUNT-ID` と書いています。
- 「すずかけ文具」と、`mio`・`aoi`・`ren`・`sora` は架空の会社・人物です。

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習・模擬試験**

| 教材 | 主なテーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 要件書だけから設計・構築・採点まで行う卒業課題 |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 自作の 65 問・130 分。採点と、弱点の復習まで |

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | EBS・EFS・S3 の違い・マウントターゲット・スナップショット |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway（HTTP API）・DynamoDB |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | ユーザー・グループ・ロール・ポリシーと最小権限 |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・DLQ・FIFO・ファンアウト・再試行 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |

**応用編**

| 教材 | 主なテーマ |
|---|---|
| [デスク環境モニター](../iot-desk-monitor/README.md) | AWS IoT 入門 |
| [位置情報トラッキング](../location-tracker/README.md) | Amazon Location Service 入門 |
| [SNS トレンド分析ボット](../trend-bot/README.md) | ストリーム処理 × AI × 検索エンジン |
| [ゲームのプレイログ分析基盤](../game-log-analytics/README.md) | ストリーム処理 × データウェアハウス |
| [リアルタイム株価風ダッシュボード](../market-dashboard/README.md) | Kinesis × Managed Service for Apache Flink × AppSync Events |
| [工場ラインの異常検知シミュレーション](../factory-digital-twin/README.md) | IoT × デジタルツイン × 機械学習 |
| [Web アクセスログの分析基盤](../web-log-dwh/README.md) | データレイク vs DWH |
| [社内手順書 Q&A アシスタント](../manual-qa-assistant/README.md) | Amazon Bedrock で RAG 入門 |
| [オンライン対戦のマッチングとリーダーボード](../game-matchmaking/README.md) | GameLift Servers × ElastiCache for Valkey |
| [認証付きのチームボード](../serverless-auth-app/README.md) | Cognito × API Gateway（JWT）× DynamoDB |
| [画像投稿アプリの非同期処理パイプライン](../image-pipeline/README.md) | S3 署名付き URL × EventBridge × Step Functions × Rekognition |
| [コンテナで動く Web アプリと CI/CD](../container-cicd/README.md) | ECS on Fargate × CodePipeline × ブルー/グリーンデプロイ |
| [ライブ配信とリアルタイムチャット](../live-streaming/README.md) | Amazon IVS × IVS Chat × MediaConvert |
| [書類の自動読み取りと承認ワークフロー](../document-workflow/README.md) | Textract × Bedrock × Step Functions |
| [AI コールセンター](../ai-contact-center/README.md) | Amazon Connect × Lex × Contact Lens |
| [わざと壊して学ぶ障害訓練](../chaos-drill/README.md) | Application Signals × AWS FIS |
| [セキュリティ監視と自動対処](../security-auto-remediation/README.md) | GuardDuty・Config × EventBridge × 自動修復 |
| [バックアップと災害復旧（DR）訓練](../backup-dr-drill/README.md) | AWS Backup × クロスリージョン × Route 53 フェイルオーバー |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
