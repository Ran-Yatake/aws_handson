# Route 53 と ACM で独自ドメインと HTTPS を使おう 〜DNS・証明書・ルーティングポリシー〜

![Route 53 と ACM で独自ドメインと HTTPS を使おう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。
>
> **ドメインを買わなくても、A コースだけで教材として完結します。**

## 概要

架空の「**やまびこキャンプ場**」のシステム担当として、サイトに **覚えやすい名前** と **安全な通信（HTTPS）** を用意し、**DNS で行き先を切り替える** 方法を学びます。

| コース | だれが行うか | 体験すること |
|---|---|---|
| **A コース** | **全員**（ドメイン不要） | VPC の中だけで有効な **プライベートホストゾーン** を作り、EC2 から `dig` で、レコード・TTL・エイリアス・**6 つのルーティングポリシー**・**ヘルスチェック** を観察する |
| **B コース** | 自分のドメインを持っている人だけ | **公開ホストゾーン** と委任、**ACM** の DNS 検証、**CloudFront + S3** の HTTPS、HTTP → HTTPS のリダイレクト |

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 | コース |
|---|---|---|---|
| 1 | VPC の中だけの名前を作る | **Amazon Route 53**（プライベートホストゾーン・A・CNAME・TXT・エイリアス） | A |
| 2 | 名前を調べる場所を用意する | **Amazon VPC**・**Amazon EC2**・**Session Manager** | A |
| 3 | 条件で答えを変える | **Route 53 のルーティングポリシー**（加重・レイテンシー・位置情報・複数値回答・フェイルオーバー） | A |
| 4 | 故障を見つけて切り替える | **Route 53 のヘルスチェック**・**Amazon CloudWatch** アラーム | A |
| 5 | 自分のドメインと証明書を用意する | **Route 53**（公開ホストゾーン）・**AWS Certificate Manager**（us-east-1） | B |
| 6 | HTTPS で公開する | **Amazon CloudFront**・**Amazon S3**（OAC） | B |
| 7 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） | A・B |

## この教材で学べること

- **DNS のしくみ**：リゾルバー、**委任** と NS レコード、レコードの種類、**TTL** とキャッシュ
- **公開ホストゾーン** と **プライベートホストゾーン** の違いと、VPC に必要な 2 つの DNS の設定
- **エイリアス** と **CNAME** の違い、ゾーンの **頂点** に CNAME を作れない理由
- **ルーティングポリシー** の選び方と、`dig` で見る実際の動き
- プライベートな行き先を **CloudWatch アラーム** で見張る **ヘルスチェック** と **フェイルオーバー**
- **ACM** の DNS 検証と自動更新、**CloudFront の証明書は us-east-1** という決まり
- **CloudFront と ALB** の HTTPS 化とリダイレクトの違い
- ドメインを登録するときの **WHOIS のプライバシー保護・自動更新・返金なし** の注意と、安全な後片付け

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | 通信の暗号化（TLS）、ACM の証明書、HTTPS へのリダイレクト、非公開の S3 と OAC、ルートユーザーと MFA | 02・05・06 |
| 弾力性に優れたアーキテクチャの設計 | ヘルスチェックとフェイルオーバー、複数値回答、加重での段階的な切り替え、TTL の設計 | 01・04 |
| 高性能なアーキテクチャの設計 | レイテンシールーティング、CloudFront、位置情報との使い分け | 04・06 |
| コストを最適化したアーキテクチャの設計 | ホストゾーンの月額と 12 時間のルール、エイリアスの無料の問い合わせ、予算アラート | 02・03・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | コース | 目安時間 |
|---|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | DNS のしくみ、委任、レコード、TTL、コースの選び方 | 全員 | 30 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーと MFA、予算アラート、リージョン、CloudShell | 全員 | 20 分 |
| [03 プライベートホストゾーンを作って dig で調べよう](docs/03-private-zone.md) | VPC と EC2、レコード、TTL の実験、頂点とエイリアス | A | 60 分 |
| [04 ルーティングポリシーを体験しよう](docs/04-routing-policies.md) | 5 つのポリシーとヘルスチェック、フェイルオーバー | A | 60 分 |
| [05 公開ホストゾーンと ACM の証明書](docs/05-domain-and-acm.md) | ドメインの登録の注意、委任、DNS 検証、自動更新 | B（A は読むだけ） | 40 分 |
| [06 CloudFront と独自ドメインで HTTPS にしよう](docs/06-https.md) | 代替ドメイン名、リダイレクト、エイリアス、ALB の場合 | B（A は読むだけ） | 50 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | コード ①〜⑱、synth、デプロイ、割合の変更 | 全員（B の部分は任意） | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | 消す順番、乗っ取りを防ぐ注意、消し残りの確認 | 全員 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | Resolver エンドポイント・DNSSEC など、困ったときの対処 | 全員 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 全員 | 20 分 |

合計は、**A コースが約 4 時間**、B コースは **さらに約 1 時間半** です（証明書の発行などの待ち時間を除く）。

## フォルダ構成

```text
route53-acm-https/
├── README.md                     ← この教材の入り口
├── docs/                         ← 各章の手順書と確認テスト（quiz.md）
├── images/                       ← 図・イラスト
├── web/user-data.sh              ← 確認用の EC2 の初期設定（03 章で貼り付け、CDK でも使う）
├── site/                         ← 公開するサイトのファイル（B コース）
├── infra/                        ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                ← 設定を読み、スタックを組み立てる
│   ├── lib/private-dns-stack.ts  ← A コース（①〜⑫）。いつも作る
│   ├── lib/public-site-stack.ts  ← B コース（⑬〜⑱）。ドメイン名とゾーン ID を渡したときだけ
│   └── cdk.json                  ← 設定値
└── tools/
    ├── requirements.txt          ← boto3
    ├── dig_count.sh              ← 同じ名前を何度も調べて、答えを数える（EC2 で実行）
    ├── check_https.py            ← リダイレクト・証明書・HTTPS を調べる（B コース）
    └── leftovers.py              ← この教材のリソースの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> - **EC2 とパブリック IPv4 アドレスは時間課金**、**ホストゾーンは月額** です。
> - ホストゾーンの月額は **日割りになりません** が、**作ってから 12 時間以内に削除すれば課金されません**。03〜04・07 章を同じ日に行い、**その日のうちに** [08 後片付け](docs/08-cleanup.md) まで済ませましょう。
> - ドメインの登録料は **返金されず**、AWS のクレジットも使えません。

東京リージョンの目安（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 料金の決まり方 | この教材での目安 |
|---|---|---|
| ホストゾーン（公開・プライベート） | 1 つにつき月 0.50 USD（25 個まで） | 12 時間以内に削除：**0 円**。過ぎると 1 つ **約 75 円** |
| DNS の問い合わせ | 公開ゾーンは 100 万回で 0.40 USD から。プライベートゾーンと、AWS のリソース宛てのエイリアスは無料 | **ほぼ 0 円** |
| ヘルスチェック（CloudWatch アラーム型） | 1 つ月 0.50 USD。AWS のエンドポイントは 50 個まで無料枠 | **0 円〜数円** |
| EC2 t3.micro ＋ EBS 8 GiB | 1 時間 約 0.014 USD ＋ 保存の量 | 4 時間で **約 10 円**（1 日放置で約 55 円） |
| パブリック IPv4 アドレス | 1 つ 1 時間 0.005 USD | 4 時間で **約 3 円**（1 日放置で約 18 円） |
| CloudWatch のアラームとメトリクス | 1 つごとの月額（無料枠あり） | **0 円〜数円** |
| ACM のパブリック証明書 | CloudFront や ALB で使うものは無料 | **0 円** |
| CloudFront・S3（B コース） | 使った分。無料枠あり | **ほぼ 0 円** |
| ドメインの登録（任意） | 年額。種類によって違う | **受講者の負担**（[料金表](https://aws.amazon.com/route53/pricing/) で確認） |

- **A コースを 1 日で終え、12 時間以内に片付けると、数十円程度** が目安です（CDK 版の EC2 も含む）。
- **作らないもの**：プライベートエンドポイントのヘルスチェック（ソースが 1 日で約 9 USD）、Advanced 階層のホストゾーン（月約 5 USD の追加）、Resolver エンドポイント、ALB、WAF。
- 料金は変わることがあります。正確な金額は [Route 53](https://aws.amazon.com/route53/pricing/)・[EC2](https://aws.amazon.com/ec2/pricing/on-demand/)・[ACM](https://aws.amazon.com/certificate-manager/pricing/)・[CloudFront](https://aws.amazon.com/cloudfront/pricing/) の公式ページで確認してください。

## 講師向けメモ

- **授業は A コースを基本に**：ドメインの購入は **受講者の自己負担** で、氏名や住所の登録も伴います。必修にしないでください。B コースは、講師が自分のドメインで見せる方法もあります。
- **1 人 1 つの学習用アカウントで**：コンソール編は `yamabiko-*`、CDK 版は `route53-acm-https-*` の固定の名前です。IAM ロールなどの名前が重なるので、**1 つのアカウントに 1 人 1 セット** で実習させてください。
- **12 時間のルール**：2 日に分けて行う場合は、1 日目の終わりにホストゾーンを消して作り直すか、月額（1 つ約 75 円）を見込んでください。
- **先に dig させない**：レコードを作る前に調べると、「無い」という答えが最大 15 分キャッシュされます。つまずきの多い点なので、03 章の初めに口頭でも伝えてください。
- **プライベートゾーンで使えるルーティングポリシー**：執筆時点の公式ドキュメントでは、**IP ベース以外** が使えます。古い資料では、もっと少なく書かれています。
- **証明書の有効期間**：ACM のパブリック証明書は 198 日になっています（以前は 395 日）。古い問題集の「13 か月」という説明とは違います。
- **CDK 版**：Node.js 22 以上と AWS CLI の認証情報が必要です。`cdk synth` は認証情報なしでも動きます（`fromLookup` を使っていません）。B コースは us-east-1 のブートストラップも必要です。
- **実機で未確認の部分**：この教材の CDK は、`cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。出力例も、仕様から書いた見本です。授業の前に、講師のアカウントで一度通して試してください。特に次の点は、実機で確かめてください。
  - 位置情報（`guide`）で、東京の VPC からの問い合わせが **日本** と判定されること（公式ドキュメントには、プライベートゾーンでの判定の細かい説明が見つかりませんでした）
  - フェイルオーバー（`desk`）が切り替わるまでの時間と、1 回の `put-metric-data` で足りるか
  - TTL の減り方と、加重の結果のばらつき
  - Route 53・ACM・CloudFront の画面の項目名（階層の選択、「エクスポートを許可」、「ドメインを追加」など）
  - CDK 版を消したあとに、検証用の CNAME が残るか
  - 無料プランのアカウントで、ドメインを登録できるか
- 2026 年 12 月時点で、この教材で使うサービスに提供終了の予定は見つかりませんでした。ただし、ACM の **E メール検証** は 2027 年中に廃止の予定です（この教材は DNS 検証を使います）。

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
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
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
