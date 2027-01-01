# 総合演習：要件から設計して作ろう 〜市民ホールのチケット予約サイト〜

![総合演習：要件から設計して作ろう](images/cover.svg)

> [!IMPORTANT]
> この教材は、**入門編を終えた人の卒業課題** です（SAA を学習中の人向け）。作り方の手順書は **ありません**。要件書を読み、サービスを自分で選び、作り、確かめます。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の「**ほたる市民ホール**」は、チケットの予約をずっと電話で受けてきました。発売日の朝は電話がつながらず、先月は **同じ席を 2 人に売ってしまう** 事故も起きました。館長からの依頼は、「Web で予約できるようにしてほしい。二重予約だけは、もう二度と起こしたくない」。あなたは、この予約サイトの **設計と構築を任された担当者** です。

この演習では、次のことを自分で行います。

- 依頼主の言葉から、**要件** を読み取る
- サービスを **比べて選び**、理由と費用を設計書に書く
- 作ったものを、**受け入れテスト** で確かめる
- 公開した後に届く **追加の依頼** に、設計を変えるか、変えないかを答える
- **わざと起こした障害** の原因を調べて、直す

> [!TIP]
> **答えは 1 つではありません**。サーバーレスでも、コンテナでも、EC2 でも構いません。要件を満たし、理由を説明できれば正解です。

## 作るもの

![依頼の概要](images/request-overview.svg)

「?」の中身を決めるのが、この演習です。どの設計でも、API の形（パス・入力・出力・状態コード）だけは [共通の約束](docs/02-requirements.md) に合わせます。だから、**同じ受け入れテストと同じ Web 画面が、だれの設計にも使えます**。

## 対象と、前提になる入門編

入門編を一通り終えていると、無理なく進められます。時間がない人は、少なくとも次の教材を終えてから始めてください。

| 役割 | 教材 |
|---|---|
| 全員 | [IAM](../iam-basics/README.md) ・ [S3 と CloudFront](../s3-cloudfront-site/README.md) ・ [CloudWatch](../cloudwatch-monitoring/README.md) ・ [SQS と SNS](../sqs-sns-decoupling/README.md) ・ [コスト](../cost-optimization-basics/README.md) |
| サーバーレスで作りたい人 | [Lambda と API Gateway](../serverless-api-basics/README.md) ・ [DynamoDB](../dynamodb-basics/README.md) |
| コンテナや EC2 で作りたい人 | [VPC](../vpc-network-basics/README.md) ・ [ALB と Auto Scaling](../alb-autoscaling/README.md) ・ [RDS](../rds-two-tier/README.md) ・ [ECS と Fargate](../ecs-fargate-basics/README.md) |

教材の全体は、[学習ロードマップ](../ROADMAP.md) を見てください。

## 進め方

![演習の進め方](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 進め方と採点のしかた](docs/01-how-to.md) | 時間の配分、ヒントの使い方、答えを先に見ない約束、手元で「正しい API」を触る | 30 分 |
| [02 要件書](docs/02-requirements.md) | 館長の話、機能要件と非機能要件、対象外、**共通の API の約束** | 30〜60 分 |
| [03 設計する](docs/03-design.md) | 設計書のひな形、選択肢の比べ方、費用の見積もり、壊れたらどうなるか | 3〜4 時間 |
| [04 ヒント集](docs/04-hints.md) | 9 分野 × 3 段階（方向 → サービス名 → 設定の要点） | 必要なときだけ |
| [05 作って確かめる](docs/05-build-and-verify.md) | 作る順番、4 つのチェックポイント、受け入れテスト | 5〜8 時間 |
| [06 追加の依頼](docs/06-change-requests.md) | 確認メール、二重送信、費用の削減、東京の障害への備え | 2〜3 時間 |
| [07 障害カード](docs/07-incident-cards.md) | わざと起こす 5 つの障害と、原因の調べ方 | 1.5〜2 時間 |
| [08 模範解答](docs/08-model-answers.md) | ⚠️ **自分の設計を終えてから**。2 つの案の比較、依頼とカードの解答例 | 1〜1.5 時間 |
| [09 自己採点と振り返り](docs/09-review.md) | 100 点の採点表、発表とレビュー、講師の観点 | 1.5〜2 時間 |
| [10 後片付け（必ず実施）](docs/10-cleanup.md) | どの設計でも使える確認の順番 | 30 分 |
| [確認テスト](docs/quiz.md) | SAA 形式の設計問題 10 問 | 30 分 |

全体で **16〜22 時間** ほどです。

## フォルダ構成

```text
capstone-challenge/
├── README.md               ← この教材の入り口
├── docs/                   ← 各章と確認テスト（08 は最後に読む）
├── templates/              ← 設計書・変更の判断・障害の記録のひな形
│   ├── design.md
│   ├── change.md
│   └── incident.md
├── app/                    ← Web 画面。config.js の API の URL だけを変えて使う
├── tools/
│   ├── requirements.txt    ← boto3
│   ├── acceptance_test.py  ← 受け入れテスト（どの設計にも使える）
│   ├── local_api.py        ← PC の中だけで動く練習用の API（AWS に接続しない）
│   ├── seats.json          ← 公演と席のデータ（架空）
│   ├── seed_seats.py       ← 席データを CSV にする／DynamoDB に入れる
│   ├── staff_list.py       ← スタッフ用の一覧（模範解答の案 A 用・読むだけ）
│   └── leftovers.py        ← 消し残りを調べる（どの設計にも使える・読むだけ）
├── images/                 ← 図（模範解答の図も入っています）
├── infra/                  ← ⚠️ 模範解答 案 A の CDK（TypeScript）
└── lambda/                 ← ⚠️ 模範解答 案 A の Lambda（Python）
```

⚠️ の付いたものは、設計書を書き終えるまで開かないでください。

## 費用について（必ず読んでください）

> [!WARNING]
> 費用は、**あなたの設計で大きく変わります**。ALB・Fargate・EC2・RDS・NAT ゲートウェイ・パブリック IPv4 アドレスは、**使っていなくても、消すまで時間課金** されます。日をまたぐときは、時間課金のものを消してください。終わったら、**その日のうちに** [10 後片付け](docs/10-cleanup.md) を実施してください。

東京リージョンの目安（**執筆時点**・1 USD ＝ 150 円で計算・税別）：

| 作り方 | 実習で 8 時間 動かした場合 | 1 か月 放置した場合 |
|---|---|---|
| サーバーレス（API Gateway・Lambda・DynamoDB） | 数円〜数十円 | 数十円〜数百円（呼ばれた量による） |
| コンテナと RDS（ALB・Fargate 2 つ・RDS マルチ AZ） | 約 1 USD（150 円ほど） | **約 92 USD（14,000 円ほど）** |
| 上に NAT ゲートウェイを 1 つ足した場合 | さらに約 0.5 USD | さらに **約 45 USD** |
| AWS WAF を足した場合 | 日割りでわずか | さらに 6〜8 USD |

- 無料利用枠やクレジットのしくみは、アカウントを作った時期によって違います。[AWS 無料利用枠](https://aws.amazon.com/free/) で確かめてください。
- 料金は変わることがあります。設計のときは [AWS Pricing Calculator](https://calculator.aws/) で、自分で計算してください。
- 予算アラートを、月 5〜10 USD ほどで設定しておきます。

> [!CAUTION]
> できあがる API は、**だれでも予約を送れる練習用の環境** です。スロットリングを必ず付け、URL を公開せず、**公開したままにしない** でください。お名前には、「テスト太郎」のようなダミーだけを入れます。受け入れテストは、**自分が作った環境だけ** に使ってください。

## この教材で扱う SAA の出題範囲

| 分野 | この演習で扱うこと | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | 最小権限、公開とスタッフ用の分離、暗号化、個人情報の最小化 | 02・03・05 |
| 弾力性に優れたアーキテクチャの設計 | 二重予約の防止、マルチ AZ、疎結合と DLQ、冪等性、RPO と RTO | 03・06・07 |
| 高パフォーマンスなアーキテクチャの設計 | 発売直後の集中、キーの設計、配信とキャッシュ | 03・08 |
| コストを最適化したアーキテクチャの設計 | 見積もり、使わない時間の費用、購入オプション、要件とのつり合い | 03・06・08 |

## 講師向けメモ

### 授業での分け方の例

| 形 | 分け方 |
|---|---|
| 90 分 × 12 回 | 1：01・02 ／ 2〜3：03 ／ 4：設計レビュー ／ 5〜8：05 ／ 9：06 ／ 10：07 ／ 11：08 と自己採点 ／ 12：発表。**毎回の最後の 10 分を片付け** にする |
| 3 日の集中 | 1 日目：01〜03 とレビュー ／ 2 日目：05 ／ 3 日目：06・07・発表・片付け |
| 作らない版（1 日） | 01〜03、06、08、09。AWS の料金をかけずに、設計だけを練習できる |

- **設計レビューを必ず入れてください**。作る前に、「二重予約をどう防ぐか」を 1 人ずつ口頭で聞くと、作り直しが大きく減ります。
- 依頼主への質問には、講師が館長の役で答えてください。書いていないことは、自由に決めて構いません（全員に同じ答えを共有します）。

### チームでの進め方（3〜4 人）

| 役割 | 主な担当 |
|---|---|
| API | 予約の API と、受け入れテスト |
| データ | 席と予約の記録、席データの投入、復元 |
| 入口と権限 | 配信、IAM、スタッフ用の一覧 |
| 運用と費用 | 監視、見積もり、後片付けの確認 |

設計書は、**全員で 1 つ** 書きます。06 章では担当を入れ替え、07 章は別のチームと、起こす係・調べる係を交代すると盛り上がります。1 つのアカウントを共有する場合は、作るものの名前に `hotaru-<チーム名>-` を付けさせてください。

### 知っておいてほしいこと

- **模範解答はリポジトリの中にあります**（08 章、`infra/`、`lambda/`、一部の図）。隠したい場合は、配布の前に取り除いてください。ただし、`local_api.py` は `lambda/reservation_api/app.py` を使って動くので、`lambda/` を取り除くと 01 章の 4 が動きません。
- **CDK は、1 つのアカウント・1 つのリージョンに 1 セット** です（名前が固定のため）。学生は `hotaru-`、CDK は `capstone-challenge-` と名前を分けてあるので、同時に置けます。
- **受け入れテストの上限**（同時 8 件、全部で 150 件）は、コードの中で決めています。負荷試験の道具ではありません。テスト用の公演がない宛先には、予約を送らずに止まります。
- **新しいアカウントは、Lambda の同時実行数の上限が小さいことがあります**。同時の申し込みは 8 件にしてありますが、429 や 503 が続くときは、Service Quotas を確かめてください。
- **実機で未確認の部分**：模範解答の CDK は、AWS の認証情報なしで `cdk synth` まで確かめ、Lambda は手元の代わりのテーブルで受け入れテストを通していますが、**AWS へのデプロイはしていません**。授業の前に、講師のアカウントで 08 章の 3 と 10 章を一度通してください。特に、CloudFront の `/api/*` から API Gateway のステージ `api` へのつながりと、07 章のカードの症状を確かめてください。
- 案 B は設計の説明だけで、コードはありません。金額は公開されている単価からの計算で、実際の請求では確かめていません。

## 姉妹教材
進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習**

| 教材 | 主なテーマ |
|---|---|
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | わざと壊した 10 の環境と総合問題を、症状から調べて直す |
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
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
