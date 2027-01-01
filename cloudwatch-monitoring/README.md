# CloudWatch で監視とアラートを始めよう 〜メトリクス・ログ・アラーム・ダッシュボード〜

![CloudWatch で監視とアラートを始めよう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

山あいの町「ゆのか町」（架空の町）の観光協会は、観光案内サイト「**ゆのか温泉ナビ**」を EC2 1 台で動かしています。ある連休の日、「サイトが表示されない」という電話が観光協会にかかってきましたが、だれも **いつから・なぜ** 止まっていたのかわかりませんでした。

あなたは、観光協会から頼まれた **運用担当** です。「**お客さんより先に、異常に気づける**」ようにするため、**Amazon CloudWatch** を使って監視のしくみを 1 つずつ作ります。

- EC2 の **標準メトリクス**（CPU など）を読み、**基本モニタリング（5 分）** と **詳細モニタリング（1 分）** の違いを確かめる
- EC2 の標準メトリクスには **メモリとディスクの使用率が無い** ことを確かめ、**CloudWatch エージェント** を入れる（設定は **SSM パラメータストア**、インストールは **Run Command**）
- Apache の **アクセスログ・エラーログ** を **CloudWatch Logs** に送り、**保持期間** を決める
- **Logs Insights** で 404 や遅いリクエストを集計し、**メトリクスフィルター** で「5xx の数」をメトリクスにする
- **アラーム**（CPU 高・5xx 多発・ステータスチェック失敗で **EC2 の自動復旧**）と **SNS のメール通知**、**複合アラーム** を作る
- **ダッシュボード** に 1 枚にまとめ、（任意で）**Synthetics の canary** で外からサイトを見張る
- **EventBridge** で EC2 が止まったことを通知し、**CloudTrail** で「だれが止めたか」を調べる（**CloudWatch と CloudTrail の役割の違い**）

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 監視する Web サイトを、EC2 1 台で動かす | **Amazon EC2**（t3.micro・Amazon Linux 2023）・**user data**・**セキュリティグループ** |
| 2 | CPU などの標準メトリクスを見る・1 分ごとにする | **Amazon CloudWatch**（メトリクス・**詳細モニタリング**） |
| 3 | メモリ・ディスク使用率とログを集める | **CloudWatch エージェント**・**AWS Systems Manager**（パラメータストア・Run Command・Session Manager） |
| 4 | ログを保存し、調べ、数字にする | **CloudWatch Logs**（保持期間・**Logs Insights**・**メトリクスフィルター**） |
| 5 | 異常を知らせる・自動で直す | **CloudWatch アラーム**（**複合アラーム**・EC2 アクション）・**Amazon SNS** |
| 6 | 1 枚の画面にまとめる・外から見張る | **CloudWatch ダッシュボード**・**CloudWatch Synthetics**（任意） |
| 7 | できごとを通知する・操作の記録を調べる | **Amazon EventBridge**・**AWS CloudTrail**（イベント履歴） |
| 8 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- CloudWatch の 4 つの道具（**メトリクス・ログ・アラーム・ダッシュボード**）の役割
- メトリクスを特定する **名前空間・メトリクス名・ディメンション・統計・期間**
- **基本モニタリングと詳細モニタリング** の違い、EC2 で **メモリ・ディスク使用率が標準で取れない** 理由
- **CloudWatch エージェント** の入れ方（パラメータストア＋Run Command）と、必要な **IAM ロール**
- **ロググループ・ログストリーム**、**保持期間** と費用、**S3 へのエクスポート**
- **Logs Insights** のクエリ、**メトリクスフィルター** で作る **カスタムメトリクス**
- アラームの **3 つの状態（OK・ALARM・INSUFFICIENT_DATA）**、評価期間と **欠落データの扱い**
- **SNS** での通知、**EC2 の自動復旧（recover）**、**複合アラーム**
- **CloudWatch・CloudTrail・AWS Config** の違い、**EventBridge** によるイベント駆動の通知
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | IAM ロール（エージェントの権限）、Session Manager、CloudTrail による操作の記録、CloudWatch・CloudTrail・Config の使い分け | 03・04・06 |
| 弾力性に優れたアーキテクチャの設計 | ステータスチェックと EC2 の自動復旧、アラーム＋SNS、EventBridge のイベント駆動、外形監視（canary） | 06 |
| 高性能なアーキテクチャの設計 | 詳細モニタリング、カスタムメトリクス（メモリ・ディスク）、ログからボトルネック（遅いリクエスト）を探す | 03・04・05 |
| コストを最適化したアーキテクチャの設計 | ログの保持期間・ログクラス・エクスポート、詳細モニタリングとカスタムメトリクスの費用、予算アラート | 02・03・04・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、監視とは、CloudWatch の 4 つの道具、メトリクスの 5 つの要素、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない・MFA、作業用のユーザー、予算アラート、リージョン、CLI と Python（確認用） | 30 分 |
| [03 サイトを用意して標準メトリクスを見よう](docs/03-ec2-metrics.md) | IAM ロール・SG・EC2 の起動、標準メトリクスの読み方、基本と詳細モニタリング、メモリが無い！ | 40 分 |
| [04 CloudWatch エージェントでメモリとログを集めよう](docs/04-cloudwatch-agent.md) | パラメータストア、Run Command、CWAgent のメトリクス、ロググループ、保持期間と費用 | 50 分 |
| [05 ログを調べて数字にし、ダッシュボードにまとめよう](docs/05-logs-insights.md) | Logs Insights（404・遅いリクエスト）、メトリクスフィルター、カスタムメトリクス、ダッシュボード | 50 分 |
| [06 アラームと通知で異常に気づこう](docs/06-alarms.md) | SNS、アラームの 3 つの状態、CPU・5xx・自動復旧・複合アラーム、EventBridge、CloudTrail、（任意）canary | 70 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | CDK のコード ①〜⑭、エージェントの設定も SSM パラメータで、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | 異常検出・Application Signals・ログの長期保存への道、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
cloudwatch-monitoring/
├── README.md                         ← この教材の入り口
├── docs/                             ← 各章の手順書と確認テスト（quiz.md）
├── images/                           ← 図・イラスト
├── web/
│   ├── user-data.sh                  ← ゆのか温泉ナビを作る user data（03 章・07 章で使う）
│   └── cloudwatch-agent-config.json  ← CloudWatch エージェントの設定（04 章・07 章で使う）
├── infra/                            ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts                    ← 設定を読み、スタックを組み立てる
│   ├── lib/cloudwatch-monitoring-stack.ts ← VPC・EC2・ログ・アラーム・ダッシュボードなど（①〜⑭）
│   ├── canary/index.js               ← Synthetics の canary のスクリプト（任意）
│   └── cdk.json                      ← 設定値（通知先のメール・canary を作るか など）
└── tools/                            ← 学生の PC・サーバーで動かすスクリプト
    ├── requirements.txt              ← boto3
    ├── traffic.py                    ← 普通のアクセス・404・遅いリクエスト・5xx を送る（標準ライブラリだけ）
    ├── server-load.sh                ← サーバーの中で CPU・メモリ・ディスクに負荷をかける（user data で入る）
    └── leftovers.py                  ← 教材で作ったものの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> EC2 は **動かしている時間** に、**パブリック IPv4 アドレス** は **付けている時間** に費用がかかります。CloudWatch は **詳細モニタリング・カスタムメトリクス・アラーム・ダッシュボード（無料の枠を超えた分）・ログの取り込みと保存・Logs Insights のスキャン・canary の実行回数** に費用がかかります。特に **ログの保持期間の既定は「失効しない（ずっと保存）」**、**canary は止めるまで 5 分ごとに動き続けます**。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

概算（**執筆時点**・東京リージョン、CloudWatch は米国東部の公開例を目安に・1 ドル＝150 円で計算・税別）：

| もの | 1 時間あたり | 1 日放置した場合 | 1 か月放置した場合 |
|---|---|---|---|
| EC2 t3.micro（Linux）1 台 | 約 0.014 USD（約 2 円） | 約 0.33 USD（約 50 円） | 約 1,500 円 |
| パブリック IPv4 アドレス 1 個 | 約 0.005 USD（約 0.75 円） | 約 0.12 USD（約 18 円） | 約 550 円 |
| 詳細モニタリング（EC2 1 台・7 メトリクス） | ― | 約 0.07 USD（約 10 円） | 約 2.1 USD（約 300 円） |
| エージェントのカスタムメトリクス（2 個）＋メトリクスフィルター（1 個） | ― | 約 0.03 USD（約 5 円） | 約 0.9 USD（約 140 円） |
| アラーム（標準 3 個＋複合 1 個） | ― | 約 0.03 USD（約 4 円） | 約 0.8 USD（約 120 円） |
| canary（5 分ごと・任意） | 約 0.015 USD（約 2 円） | 約 0.35 USD（約 50 円） | 約 10 USD（約 1,500 円） |
| ログ（この教材の量：数 MB〜数十 MB） | ― | ほぼ 0 円 | 保持期間を決めなければ、少しずつ増え続ける |

- 実習の全体（03〜07 章を 1 日で行い、その日に後片付け）では、**数十円〜百数十円程度** が目安です。CloudWatch の費用は **月単位の料金を時間で割って** 計算されるものが多く、短い時間なら少額です。
- CloudWatch には **無料の枠** があります（**執筆時点**：カスタムメトリクスと詳細モニタリング合わせて 10 個、標準のアラーム 10 個、ダッシュボード 3 枚、ログ 5 GB、canary の実行 100 回 など／月）。ほかの教材で使っていると、枠を超えることがあります。
- **無料利用枠・クレジット** の仕組みは変わることがあります（**執筆時点**：2025 年 7 月 15 日以降に作ったアカウントは「無料プラン」とクレジット、それより前のアカウントは作ってから 12 か月の無料利用枠）。[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 料金は変わることがあり、リージョンによっても違います。正確な金額は [Amazon CloudWatch の料金](https://aws.amazon.com/cloudwatch/pricing/)、[Amazon EC2 の料金](https://aws.amazon.com/ec2/pricing/on-demand/)、[Amazon VPC の料金（パブリック IPv4 アドレス）](https://aws.amazon.com/vpc/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るものの名前（`yunoka-web`・`yunoka-alerts`・`/yunoka/web/access` など）と、CDK のリソース名（`cloudwatch-monitoring-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** で実習させてください。コンソール編と CDK 版は名前が違うので、同時にあってもぶつかりません。
- **デフォルト VPC が必要です**：コンソール編はデフォルト VPC を前提にしています（作り方は入門編「[はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md)」と同じ）。CDK 版は自分で VPC を作ります。
- **SSH・キーペアは使いません**：接続は Session Manager だけです。IAM ロールには **AmazonSSMManagedInstanceCore** と **CloudWatchAgentServerPolicy** を付けます。CloudWatchAgentServerPolicy で読める SSM パラメータは **名前が `AmazonCloudWatch-` で始まるものだけ** なので、パラメータの名前を変えさせないでください。
- **メールの通知**：SNS のメールの購読は、**届いた確認メールのリンクを押すまで「確認保留中」** で、通知は届きません。迷惑メールのフォルダに入ることがあります。教材の例では `you@example.com` と書いていますが、**学生は自分が受け取れるアドレス** を入れます。学校のメールが外部からのメールを受け取れない場合に注意してください。
- **メトリクス・ログが出るまでの時間**：エージェントのメトリクスやログ、メトリクスフィルターの値は、画面に出るまで **数分** かかります。アラームも 1 分ごとの評価なので、テストでは「待つ時間」を見込んでください（待ち時間に SAA のポイントを読ませると効率的です）。
- **自動復旧のアラームはテストしない**：`StatusCheckFailed_System` は AWS 側の障害でしか失敗しないので、実際には発火させられません。`aws cloudwatch set-alarm-state` で **このアラームを ALARM にすると、本当に復旧のアクションが動く** ので、テストは CPU のアラームで行わせています（06 章）。なお、t3 などの対応するインスタンスタイプでは **簡易自動復旧（simplified automatic recovery）** が既定で有効です（執筆時点）。
- **canary は任意**：Synthetics の canary は、裏で Lambda 関数・IAM ロール・S3 バケット・ロググループを作ります。08 章の手順で **削除したあとに残るもの**（S3 バケット・IAM ロールとポリシー・ロググループ）を消させてください。ランタイムのバージョンは頻繁に更新されます（執筆時点の最新は `syn-nodejs-puppeteer-19.0`）。CDK 版は `cdk.json` の `createCanary` が既定で `false` です。
- **カスタムメトリクスは削除できません**：メトリクスフィルターやエージェントを止めると、新しいデータが来なくなった時点で課金も止まり、メトリクスは一定の期間（最大 15 か月）がたつと見えなくなります。「一覧に残っている＝課金中」ではないことを説明してください。
- **CDK 版**：07 章は、学生の PC に Node.js（22 以上）と AWS CLI の認証情報が必要です。CDK 版は **エージェントを user data で入れます**（コンソール編の Run Command との違いを 07 章で説明しています）。エージェントの設定は **コンソール編と同じ JSON** を読み込み、ロググループの名前だけ置き換えて SSM パラメータ `AmazonCloudWatch-cloudwatch-monitoring` に入れます。`cdk synth` は AWS の認証情報なしでも動きます。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も、変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点は、実機で確かめてください。
  - `web/user-data.sh` の **JSON 形式のアクセスログ**（`%{ms}T`）と **CGI**（`/cgi-bin/konzatsu`）が、最新の AL2023 の AMI の Apache で動くか（`/var/log/cloud-init-output.log`・`apachectl configtest`）
  - Run Command のドキュメント `AWS-ConfigureAWSPackage`・`AmazonCloudWatch-ManageAgent` のパラメータの表示名
  - ディスクのメトリクスのディメンション（`path=/`・`fstype=xfs`）が CDK のダッシュボードの指定と一致するか
  - CloudWatch のコンソールのメニューの位置（Synthetics は「Application Signals」の下にあることがある）
  - canary のランタイム `syn-nodejs-puppeteer-19.0` と、新しい名前空間（`@aws/synthetics-puppeteer`）での CDK 版の canary の動作
- **最新情報の確認（2026 年 12 月時点）**：この教材で使うサービス（CloudWatch・CloudWatch Logs・CloudWatch エージェント・Systems Manager・SNS・EventBridge・CloudTrail）に提供終了の予定は見つかりませんでした。関連して次の変化があります。
  - **Synthetics のランタイム**：`syn-nodejs-puppeteer-7.0` 以前は 2026 年 1 月に非推奨（新規作成不可）になっています。`syn-nodejs-puppeteer-13.1` 以降は、スクリプトで使う名前空間が `Synthetics` から `@aws/synthetics-puppeteer` に変わりました（古い名前も当面は使えます）。
  - **CloudWatch エージェントのコンソール管理**：2025 年 11 月から EC2 のコンソールでエージェントを入れて管理する機能が、2026 年 4 月から画面で設定を作る機能が追加されています。この教材では、しくみ（パラメータストア＋Run Command）を理解するために従来の手順を使い、新しい方法は 04 章の TIP で紹介しています。
  - **Amazon DevOps Guru** は新規受付の停止とサポート終了が発表されています（09 章で触れる場合は、CloudWatch の異常検出を案内してください）。
  - **Amazon Linux 2 は 2026 年 6 月 30 日にサポートが終了** しています。古い資料を見て AL2 を選ばないよう注意させてください。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | IAM ユーザー・グループ・ロール・ポリシーと最小権限 |
| CloudWatch で監視とアラートを始めよう（この教材） | メトリクス・ログ・アラーム・ダッシュボード・CloudTrail との違い |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway・DynamoDB でサーバーなしの API |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・トピック・ファンアウト・デッドレターキュー |
| [EBS・EFS・S3 を比べて共有ストレージを作ろう](../efs-shared-storage/README.md) | ブロック・ファイル・オブジェクトストレージの使い分け |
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
| [総合演習：要件から設計して作ろう](../capstone-challenge/README.md) | 【総合演習】要件書だけから設計・構築・採点まで行う卒業課題 |
| [トラブルシューティング演習：壊れた AWS を直そう](../troubleshooting-drill/README.md) | 【総合演習】わざと壊した 10 の環境と総合問題を、症状から調べて直す |
| [SAA 模擬試験：65 問で実力を測ろう](../saa-mock-exam/README.md) | 【総合演習】自作の 65 問・130 分。採点と、弱点の復習まで |
