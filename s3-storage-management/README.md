# S3 を使いこなそう 〜ストレージクラス・ライフサイクル・バージョニング・レプリケーション〜

![S3 を使いこなそう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**なみおと写真館**」では、撮影した写真を S3 に保管しています。ところが、見ない写真の費用は増え続け、スタッフはまちがえて写真を消し、災害への備えもなく、お客さんへの渡し方にも困っています。あなたは写真館の **システム担当** として、S3 の機能だけでこの 4 つの悩みを解決します。

- **ストレージクラス** を、保存の単価だけでなく、**取り出しの時間・料金・最低保存期間** から選ぶ
- **バージョニング** で、まちがえた上書きと削除から写真を戻す
- **ライフサイクルルール** で、古い写真・古い版・途中で止まったアップロードを自動で片付ける
- **クロスリージョンレプリケーション** で、東京の写真を大阪にも置く
- **署名付き URL** で、非公開のまま、期限つきで写真を渡す・受け取る
- **マルチパートアップロード** と **イベント通知** を試し、**Storage Lens** などで使い方を見る

写真は、Python で作る **ダミー画像** を使います。静的サイトの配信（CloudFront）は「[S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md)」で扱っています。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 写真を、使い方に合った種類で置く | **Amazon S3** のストレージクラス（Standard・IA・Glacier など） |
| 2 | 上書き・削除した写真を戻す | **S3 バージョニング**・削除マーカー |
| 3 | 古い写真を安く、不要なものを自動で消す | **S3 ライフサイクルルール** |
| 4 | 別のリージョンにもコピーを置く | **S3 クロスリージョンレプリケーション**（東京 → 大阪）・**IAM ロール** |
| 5 | お客さんと安全に受け渡しする | **署名付き URL**（ダウンロード・アップロード） |
| 6 | 写真が届いたら知らせる | **S3 イベント通知**・**Amazon SQS** |
| 7 | 大きな動画を送る | **マルチパートアップロード** |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript・2 つのリージョン） |

**オブジェクトロック** は説明だけです。設定によっては消せなくなるため、作りません。

## この教材で学べること

- ストレージクラスの **比較と選び方**、アーカイブからの **復元**
- 「単価が安いのに高くつく」理由（**最低保存期間・最小の課金サイズ・取り出し料金・リクエスト料金**）
- **削除マーカー** と、バージョンを指定した **完全な削除** の違い
- ライフサイクルの **移行・有効期限・非現行バージョン・未完了のマルチパートアップロード**
- レプリケーションで **複製されるもの・されないもの**（既存のオブジェクト・削除マーカー・ルール自体）
- **署名付き URL** の期限と権限の考え方
- **ガバナンスモードとコンプライアンスモード** の違い
- **バージョニングが有効なバケットを、正しく空にする** 方法

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 非公開のバケット、署名付き URL、オブジェクトロック、MFA Delete、送信先のリソースベースのポリシー、HTTPS の強制 | 02・04・06・07 |
| 弾力性に優れたアーキテクチャの設計 | 耐久性と可用性、バージョニング、クロスリージョンレプリケーション、イベント通知と SQS | 01・04・05・06 |
| 高性能なアーキテクチャの設計 | マルチパートアップロード、Transfer Acceleration、取り出し時間によるクラスの選択 | 03・06 |
| コストを最適化したアーキテクチャの設計 | ストレージクラス、ライフサイクル、最低保存期間、Storage Lens、見えない費用（古い版・未完了のアップロード） | 03・04・06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 写真館の 4 つの困りごと、S3 のおさらい、耐久性と可用性、完成する構成 | 15 分 |
| [02 事前準備](docs/02-setup.md) | MFA、作業用のユーザー、予算アラート、CLI と Python、ダミー写真の作成 | 30 分 |
| [03 ストレージクラスを使い分けよう](docs/03-storage-classes.md) | バケットの作成、クラスの比較と選び方、アーカイブからの復元、費用の計算 | 50 分 |
| [04 まちがいから戻す・自動で片付ける](docs/04-versioning-lifecycle.md) | バージョニング、削除マーカー、ライフサイクルルール 3 つ、オブジェクトロックの説明 | 50 分 |
| [05 大阪に自動でコピーしよう](docs/05-replication.md) | 大阪のバケット、レプリケーションルール、既存のオブジェクトと削除の扱い | 40 分 |
| [06 安全に渡す・受け取る・知らせる](docs/06-share-notify.md) | 署名付き URL、イベント通知、マルチパートアップロード、Storage Lens とアクセスログ | 60 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | 2 つのリージョンのスタック、コード ①〜⑨、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 全バージョンを空にする、レプリカ側、最低保存期間の課金、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 次の課題、名前だけ知っておきたい機能、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
s3-storage-management/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 東京と大阪の 2 つのスタックを組み立てる
│   ├── lib/names.ts              ← バケットの名前（2 つのスタックで共通）
│   ├── lib/photo-main-stack.ts   ← 東京：バケット・ライフサイクル・レプリケーション・通知
│   ├── lib/photo-replica-stack.ts ← 大阪：レプリカのバケット
│   └── cdk.json                  ← 設定値（リージョン・ライフサイクルの日数）
└── tools/                        ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt          ← boto3
    ├── make_photos.py            ← ダミーの写真と動画を作る（AWS に接続しない）
    ├── compare_cost.py           ← ストレージクラスの費用を比べる（AWS に接続しない）
    ├── s3_versions.py            ← バージョンの一覧・復元
    ├── replication_status.py     ← 複製の状態を見る（読むだけ）
    ├── presign.py                ← 署名付き URL を作る・確かめる
    ├── read_events.py            ← S3 の通知を SQS から読む
    ├── multipart.py              ← マルチパートアップロードを試す・中止する
    ├── empty_bucket.py           ← バージョニング中のバケットを空にする（元に戻せない）
    └── leftovers.py              ← 消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> S3 は、**置いた量と日数** で課金されます。バージョニングを使うと、**消したつもりの古い版にも課金が続き**、レプリケーションを使うと **大阪の分も** かかります。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) で、東京と大阪の両方を空にしてください。

東京リージョンの目安（**2026 年 12 月時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| 保存（Standard） | 1 GB・1 か月あたり 約 0.025 USD。大阪も同じくらい | 東京と大阪で合わせて約 0.1 GB：**1 円未満** |
| 保存（IA・Glacier） | 単価は安いが、**30 日・90 日の最低保存期間** がある | 約 400 KB を 3 枚：**ほぼ 0 円** |
| リクエスト | PUT 1,000 回あたり 約 0.0047 USD（Standard）。IA や Glacier は高い | 数百回：**1 円未満** |
| 迅速取り出し（Glacier Flexible Retrieval） | 1 回 約 0.011 USD ＋ 1 GB 約 0.033 USD | 1 回：**約 2 円** |
| リージョン間のデータ転送（東京 → 大阪） | 送った GB に応じて課金。単価は公式の料金ページで確認 | 約 0.05 GB：**数円以内** |
| SQS | 毎月 100 万リクエストまでは無料枠（執筆時点） | **ほぼ 0 円** |

- 実習の全体では、**数円〜十数円程度** が目安です。
- **買わない・有効にしないもの**：Glacier の **プロビジョンドキャパシティ（PCU）**、Storage Lens の **高度なメトリクス**、**レプリケーション時間のコントロール（RTC）**、**S3 バッチレプリケーション**（1 ジョブ 0.25 USD から）。
- **大きなファイルを Glacier に置いて試さない** でください。すぐ消しても、90 日分・180 日分の料金がかかります。
- 正確な金額は [Amazon S3 の料金](https://aws.amazon.com/s3/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソール編のバケット名は世界で一意なので、学生ごとに `<自分の文字>` を変えさせてください。SQS のキュー `namioto-upload-queue` の名前は固定です。CDK 版はアカウント ID から名前を作るので、**1 アカウントに 1 セット** です。
- **オブジェクトロックは作らせない**：コンプライアンスモードの版は、期限まで **ルートユーザーでも消せません**。心配なら、SCP や権限で `s3:PutBucketObjectLockConfiguration`・`s3:PutObjectRetention` を拒否しておくと安全です。
- **待ち時間**：迅速取り出し（03 章）は 1〜5 分、レプリケーション（05 章）は数分〜15 分ほどです。ライフサイクルルールの結果と Storage Lens は、**当日中には見られません**。
- **バケット名の方式**：2026 年 3 月から、アカウント専用の名前空間（account regional namespace）でもバケットを作れます。この教材は、従来の、世界で一意の名前を使います。
- **最近変わったこと**（古い資料・問題集と違うところ）
  - Standard から IA へのライフサイクル移行の「30 日以上」の制限は、**2026 年 7 月** になくなりました（最低保存期間 30 日の課金は残っています）
  - 1 オブジェクトの上限は、**2025 年 12 月** に 5 TB から **50 TB** になりました
  - 128 KB 未満のオブジェクトは、**2024 年 9 月** から、既定ではライフサイクルで移行されません
  - S3 Select・S3 Object Lambda・単体の Amazon Glacier（ボールト）は、新規の受け付けを終えています
- **CDK 版**：Node.js 22 以上が必要です。**東京と大阪の両方** のブートストラップが要ります。`cdk synth` は、AWS の認証情報なしでも動きます。
- **実機で未確認の部分**：この教材の CDK は、認証情報なしの `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。スクリプトも、実際の AWS では動かしていません。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点を確かめてください。
  - ライフサイクル・レプリケーション・復元・署名付き URL の画面の、日本語の項目名と順番
  - レプリケーションの画面で自動で作られる IAM ロール・ポリシーの名前（`s3crr_role_for_…` としています）
  - コンソールの **空にする** で、未完了のマルチパートアップロードも消えるか（教材では `empty_bucket.py` で別に確かめています）
  - 東京から大阪へのデータ転送の単価

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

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
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |
