# トラブルシューティング演習：壊れた AWS を直そう 〜症状から原因にたどり着く〜

![トラブルシューティング演習：壊れた AWS を直そう](images/cover.svg)

> [!IMPORTANT]
> この教材は、**入門編を終えた人の実践演習** です（SAA を学習中の人向け）。わざと間違えて設定した環境を自分でデプロイし、直します。**必ず自分専用の学習用の AWS アカウント** で実習してください。
>
> **`infra/` フォルダと [06 章](docs/06-answers.md) には答えが書いてあります。** 直し終わるまで開かないでください。

## 概要

あなたは、架空の運用代行会社「**なぎさサポート**」の新人です。小さなお店や団体から、問い合わせ票が届きます。

> 「ホームページが開かないんです」「見積もりが、ときどきエラーになります」「アラームが鳴りませんでした」

票に書いてあるのは、**お客さんが見た症状だけ** です。画面とログから証拠を集め、原因の設定を見つけて直し、報告書にまとめます。

この演習で身につくことは、次のとおりです。

- 症状を正確に聞き取り、**正常な部分と異常な部分を分ける**
- 仮説を立て、**1 つずつ** 確かめる
- CloudWatch Logs、IAM、VPC の画面、開発者ツールを使い分ける
- 直した内容と再発防止を、人を責めない報告書に書く

## 進め方

![演習の進め方](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 切り分けの進め方](docs/01-how-to.md) | 7 つの手順、レイヤー順と変更から調べる方法 | 40 分 |
| [02 事前準備と道具箱](docs/02-toolbox.md) | 道具の早見表、ログとエラーの読み方 | 60 分 |
| [03 初級の問い合わせ票](docs/03-beginner.md) | 1〜3 番 | 2〜2.5 時間 |
| [04 中級の問い合わせ票](docs/04-intermediate.md) | 4〜7 番 | 3.5〜4 時間 |
| [05 上級の問い合わせ票](docs/05-advanced.md) | 8〜10 番 | 3〜3.5 時間 |
| [06 解答と解説](docs/06-answers.md) | ⚠️ **直してから**、その番号だけを読む | 1 本 10 分 |
| [07 仕上げの総合問題](docs/07-final-drill.md) | 故障が重なった構成を 90 分で直す。採点表つき | 2 時間 |
| [08 報告書を書く](docs/08-report.md) | ひな形と記入例、5 回のなぜ、振り返り | 1〜1.5 時間 |
| [09 後片付け（必ず実施）](docs/09-cleanup.md) | 消し忘れの確認 | 20 分 |
| [10 発展課題と逆引き表](docs/10-next-steps.md) | 症状から引ける表、故障を作る課題 | 自由 |
| [確認テスト](docs/quiz.md) | SAA 形式 10 問 | 30 分 |

全体で **15〜18 時間** ほどです。1 本ずつ、日を分けて進められます。

## シナリオの一覧

| 番号 | お客さん | 症状 | 主なサービス | 難易度 | 目安時間 | 費用 |
|---|---|---|---|---|---|---|
| [1](docs/03-beginner.md#問い合わせ-1かもめベーカリー) | かもめベーカリー | サイトが開かない | EC2・VPC | 初級 | 30〜45 分 | ⚠️ 時間課金 |
| [2](docs/03-beginner.md#問い合わせ-2しおかぜ写真館) | しおかぜ写真館 | トップが 403、写真も出ない | S3・CloudFront | 初級 | 45〜60 分 | 数円以下 |
| [3](docs/03-beginner.md#問い合わせ-3こもれび文庫) | こもれび文庫 | 棚で探すと失敗する | Lambda・DynamoDB | 初級 | 30 分 | 数円以下 |
| [4](docs/04-intermediate.md#問い合わせ-4みなと食堂) | みなと食堂 | 待たされて、エラーの画面 | ALB・EC2 | 中級 | 60〜75 分 | ⚠️ **時間課金（最も高い）** |
| [5](docs/04-intermediate.md#問い合わせ-5とびうお便) | とびうお便 | ときどきエラーになる | API Gateway・Lambda | 中級 | 45 分 | 数円以下 |
| [6](docs/04-intermediate.md#問い合わせ-6まつぼっくり弁当) | まつぼっくり弁当 | 同じ伝票が何枚も出る | SQS・Lambda | 中級 | 45 分 | 数円以下 |
| [7](docs/04-intermediate.md#問い合わせ-7あおぞら体操クラブ) | あおぞら体操クラブ | 画面からだけ申し込めない | API Gateway・Lambda | 中級 | 45 分 | 数円以下 |
| [8](docs/05-advanced.md#問い合わせ-8潮騒資料館) | 潮騒資料館 | 集計が動かない | VPC・Lambda・S3 | 上級 | 60〜75 分 | 数円以下 |
| [9](docs/05-advanced.md#問い合わせ-9ひだまり町内会) | ひだまり町内会 | 帳簿を開けない | IAM・KMS・S3 | 上級 | 60 分 | 1 日 約 5 円 |
| [10](docs/05-advanced.md#問い合わせ-10ゆきうさぎアイス) | ゆきうさぎアイス | アラームが鳴らない | CloudWatch・SNS | 上級 | 60〜75 分 | 数円以下 |
| [総合](docs/07-final-drill.md) | つばめ文具店 | 注文が 1 件もできない | API Gateway・Lambda・SQS・S3・KMS | 総合 | 90 分 | 数円〜十数円 |

時間があまりない人は、**3 → 5 → 7 → 8 → 総合** の順がおすすめです（時間課金のものが入りません）。

## 対象と、前提になる入門編

| 番号 | 先に終えておくとよい教材 |
|---|---|
| 全部 | [IAM](../iam-basics/README.md) ・ [CloudWatch](../cloudwatch-monitoring/README.md) |
| 1・8 | [VPC](../vpc-network-basics/README.md) |
| 2 | [S3 と CloudFront](../s3-cloudfront-site/README.md) |
| 3 | [Lambda と API Gateway](../serverless-api-basics/README.md) ・ [DynamoDB](../dynamodb-basics/README.md) |
| 4 | [ALB と Auto Scaling](../alb-autoscaling/README.md) |
| 5・7 | [Lambda と API Gateway](../serverless-api-basics/README.md) |
| 6・総合 | [SQS と SNS](../sqs-sns-decoupling/README.md) |
| 9・総合 | [KMS と Secrets Manager](../kms-secrets-basics/README.md) |

教材の全体は、[学習ロードマップ](../ROADMAP.md) を見てください。

## 費用について（必ず読んでください）

> [!WARNING]
> **1 番（EC2）と 4 番（ALB と EC2）は、使っていなくても、消すまで時間課金されます。** 解決したら、その場で `cdk destroy` してください。

東京リージョンの目安（**執筆時点**・1 USD ＝ 150 円で計算・税別）：

| 番号 | 1 時間あたり | 1 日 放置した場合 |
|---|---|---|
| 1 | 約 0.02 USD（3 円ほど） | 約 0.5 USD（70 円ほど） |
| 4 | 約 0.06 USD（9 円ほど） | **約 1.3〜1.5 USD（200 円ほど）** |
| 9・総合 | ほぼ 0 円 | 約 0.03 USD（5 円ほど。KMS のキー） |
| 10 | ほぼ 0 円 | 約 0.01 USD（2 円ほど。メトリクスとアラーム） |
| 2・3・5・6・7・8 | ほぼ 0 円 | ほぼ 0 円（使った量だけ） |

- 1 本ずつデプロイし、消してから次へ進めば、全部で **1 USD（150 円）以下** の見込みです。
- **有料の調べる道具**（Reachability Analyzer は 1 回 0.10 USD、VPC フローログはログの量）は、使わなくても全部解けます。
- 料金は変わることがあります。[AWS Pricing Calculator](https://calculator.aws/) と各サービスの料金ページで確かめてください。無料利用枠は、アカウントを作った時期で違います。
- 予算アラートを、月 5 USD ほどで設定しておきます。

> [!CAUTION]
> 2・5・7 番と総合問題の URL は、**だれでも開ける練習用の環境** です（API にはスロットリングを付けています）。URL を公開せず、本物の個人情報を入れないでください。**お店の本番環境では、絶対にデプロイしないでください。**

## 使い方の早見

```bash
cd infra
npm ci
npx cdk bootstrap        # 初めてのときだけ
npx cdk deploy -c scenario=3 --require-approval never

cd ../tools
pip install -r requirements.txt
python check.py 3        # 症状が直ったかを判定（原因は言わない）

cd ../infra
npx cdk destroy -c scenario=3
```

くわしくは [02 章](docs/02-toolbox.md) を見てください。

### check.py に必要な権限

作業用ユーザーが管理者相当なら、そのまま動きます。絞りたいときは、次の権限で足ります。設定を変える権限は要りません。

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "cloudformation:DescribeStacks",
      "Resource": "arn:aws:cloudformation:ap-northeast-1:123456789012:stack/NagisaDrill*/*"
    },
    {
      "Effect": "Allow",
      "Action": "lambda:InvokeFunction",
      "Resource": "arn:aws:lambda:ap-northeast-1:123456789012:function:nagisa-*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "elasticloadbalancing:DescribeTargetGroups",
        "elasticloadbalancing:DescribeTargetHealth",
        "cloudwatch:DescribeAlarms"
      ],
      "Resource": "*"
    }
  ]
}
```

`123456789012` は、自分のアカウント ID に置きかえます。`check.py` は、確かめるために関数を数回動かし、サイトと API に数回アクセスします。6 番ではテストの伝票、総合問題ではテストの注文を 1 件送り、10 番ではテストの温度を送ります。

## フォルダ構成

```text
troubleshooting-drill/
├── README.md               ← この教材の入り口
├── docs/                   ← 各章と確認テスト（⚠️ 06 は直した後に読む）
├── templates/              ← 調査メモ・障害報告書・振り返りのひな形
│   ├── investigation.md
│   ├── report.md
│   └── review.md
├── my-notes/               ← 自分で作るメモの置き場所（git には入らない）
├── tools/
│   ├── requirements.txt    ← boto3
│   ├── check.py            ← 直ったかの判定（設定は変えない）
│   ├── serve_page.py       ← 7 番の申し込みページを、自分の PC で開く
│   ├── page/               ← 7 番の申し込みページ
│   └── leftovers.py        ← 消し残りを調べる（読むだけ）
├── images/                 ← 図
├── infra/                  ← ⚠️ 環境を作る CDK（TypeScript）。答えが書いてある
├── lambda/                 ← Lambda のコード（Python）。故障はコードにはない
└── site/                   ← サイトと、読み込むデータ（架空）
```

## この教材で扱う SAA の出題範囲

| 分野 | この演習で扱うこと | 章 |
|---|---|---|
| セキュアなアーキテクチャの設計 | IAM の評価、暗号化と権限、S3 の非公開配信、最小の許可 | 03・05・07 |
| 弾力性に優れたアーキテクチャの設計 | ヘルスチェック、キューと再試行、監視とアラーム | 04・05・07 |
| 高パフォーマンスなアーキテクチャの設計 | Lambda の設定、DynamoDB の検索、配信 | 03・04 |
| コストを最適化したアーキテクチャの設計 | 時間課金の見分け方、無料で使える接続方法、道具の選び方 | 02・05・09 |

## 講師向けメモ

> [!NOTE]
> この節には、答えは書いていません。答えは 06 章と `infra/lib/settings.ts` にあります。

### 出題の順番

| 形 | 出し方 |
|---|---|
| 90 分 × 8 回 | 1：01・02 ／ 2：3 番と 1 番 ／ 3：2 番と解説 ／ 4：5 番と 6 番 ／ 5：4 番 ／ 6：7 番と 8 番の再現 ／ 7：8・9 番から 1 本 ／ 8：総合問題。08 章と 10 番は宿題 |
| 1 日（6 時間） | 01・02 → 3 番（全員で）→ 5 番 → 7 番 → 8 番 → 振り返り |
| 作らない版 | 問い合わせ票だけを配り、「お客さんに何を聞くか」「最初にどの画面を見るか」を話し合う。AWS の料金はかからない |

最初の 1 本は、**3 番を全員で** 行い、講師が考えを声に出しながら調べる様子を見せると、その後が進みやすくなります。

### 時間を区切る進め方

1. **5 分**：票を読み、聞きたいことを書き出す（講師がお客さんの役で答える。設定の話は「分かりません」と答える）
2. **25 分**：1 人か 2 人で調べる。**直すのは禁止**
3. **5 分**：仮説と証拠を、隣の組と見せ合う
4. **20 分**：直して、`check.py` で確かめる
5. **10 分**：解説と、片付け

2 人組では、操作する人とメモを書く人を分け、10 分ごとに交代します。

### 答えの扱い

- ヒントは「1 つ開く前に、いまの仮説を口に出す」を約束にします。
- デプロイは時間がかかります（2・4 番は 5〜10 分）。授業の前に始めさせてください。
- 早く終わった人には、答えを教えるのではなく、「お客さんに説明する文」を書いてもらいます。
- 採点は、直った速さよりも **証拠と記録** を重くします（[07 章の採点表](docs/07-final-drill.md#7-採点表100-点)）。

### 環境についての注意

- リソースの名前が固定なので、**1 つのアカウントの 1 つのリージョンに、1 人分** しか作れません。1 人 1 アカウントを用意してください。
- 作者は、CDK のテンプレートの生成と、手元でのまねによる動作確認まで行っています。**実際の AWS へのデプロイは確認していません**。授業の前に、使う番号を必ず一度通してください。
- 直した後の `cdk destroy` が失敗したときの対処は、[09 章](docs/09-cleanup.md) にあります。

## 姉妹教材

進める順番は [学習ロードマップ](../ROADMAP.md) を見てください。

**総合演習**

| 教材 | 主なテーマ |
|---|---|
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
| [複数アカウントを安全に管理しよう](../multi-account-governance/README.md) | Organizations × SCP × IAM Identity Center × ログの集約 |
| [GitHub Actions で自動デプロイしよう](../github-actions-cicd/README.md) | OIDC（鍵を置かない連携）× CDK × 承認 × ロールバック |
| [古いサーバーを AWS へ引っ越そう](../onprem-migration/README.md) | 移行計画 × AWS DMS × RDS × 切り替えリハーサル |
| [社内の頼みごとを引き受ける AI エージェントを作ろう](../ai-agent-assistant/README.md) | Bedrock × AgentCore × 人の承認 × 評価 |
| [Terraform 入門：同じ構成を CDK と比べながら作ろう](../terraform-basics/README.md) | state・plan・モジュール × CDK との比較 |
| [EKS 入門：ECS で作ったアプリを Kubernetes で動かそう](../eks-basics/README.md) | EKS Auto Mode × Pod・Service × 自動復旧 |
