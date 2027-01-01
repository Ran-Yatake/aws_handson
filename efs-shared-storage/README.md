# EBS・EFS・S3 を比べて共有ストレージを作ろう 〜ブロック・ファイル・オブジェクトの違い〜

![EBS・EFS・S3 を比べて共有ストレージを作ろう](images/cover.svg)

> [!IMPORTANT]
> この教材は **入門編**（AWS を触り始めた人・AWS 認定ソリューションアーキテクト – アソシエイト（SAA）を勉強中の人向け）です。手順は **マネジメントコンソール（ブラウザの画面）** が中心で、最後に同じ構成を **コード（AWS CDK）** で作って答え合わせをします。**必ず自分専用の学習用の AWS アカウント** で実習してください。

## 概要

架空の港町「しおかぜ市」の地域新聞「**かもめ新報**」の編集部では、記者が書いた記事の下書きファイルを、**2 台のサーバー**（取材班用と校閲班用）で使っています。サーバーは、片方の AZ が止まっても困らないように **別々の AZ** に置いてあります。ところが、編集長からこんな注文が来ました。

> 「取材班のサーバーで書いた下書きを、校閲班のサーバーでも **すぐに、同じファイルとして** 開けるようにしてほしい。」

あなたは、編集部の **システム担当** です。AWS の 3 種類のストレージを実際に作って比べながら、「2 台のサーバーで同じファイルを共有する」しくみを作ります。

- **ブロック・ファイル・オブジェクト** の 3 種類のストレージの違いを知る
- **Amazon EBS** のボリュームを作り、**アタッチ → フォーマット → マウント** する。**別の AZ のサーバーには付けられない** ことを体験する
- **gp3** の **IOPS・スループット** を知り、**スナップショット** から **別の AZ にボリュームを作る**（＝コピーであって共有ではない）
- **Amazon EFS** のファイルシステムを作り、**2 つの AZ にマウントターゲット** を置く（セキュリティグループは **EC2 の SG からの 2049 番だけ**）
- **amazon-efs-utils** で 2 台にマウントし、**同時に読み書き** する。**/etc/fstab** で再起動しても自動でマウントされるようにする
- **ストレージクラスとライフサイクル**（EFS IA）、**スループットモード**、（任意）**アクセスポイント** を設定する
- **Amazon S3** にも同じファイルを置き（`aws s3 cp`）、**マウントせずに API でアクセスする** ことを比べる

最後に、同じ構成を **AWS CDK（TypeScript）** で作り、コンソールで作ったものと見比べます。

---

## 完成する構成

![全体構成図](images/architecture.svg)

| # | 何をするか | 使う AWS のサービス・機能 |
|---|---|---|
| 1 | 東京リージョンのデフォルト VPC の、**2 つの AZ**（1a・1c）のパブリックサブネットにサーバーを置く | **Amazon VPC**（デフォルト VPC） |
| 2 | 取材班用・校閲班用のサーバーを 1 台ずつ起動し、鍵なしでつなぐ | **Amazon EC2**（t3.micro × 2）・**AWS Systems Manager**（Session Manager）・**AWS IAM** |
| 3 | 取材班のサーバーに専用のディスクを足す。別の AZ には付けられないことを確かめる | **Amazon EBS**（gp3 1 GiB）・**スナップショット** |
| 4 | 2 台で同じファイルを読み書きできる共有フォルダを作る | **Amazon EFS**（マウントターゲット × 2 AZ）・**amazon-efs-utils** |
| 5 | 使われない下書きを安い保存場所へ自動で移す | **EFS のライフサイクル管理**（EFS 低頻度アクセス（IA）） |
| 6 | 同じファイルを「API でやり取りする置き場所」にも置いて比べる | **Amazon S3**（`aws s3 cp`） |
| 7 | 同じ構成をコードで作る（答え合わせ） | **AWS CDK**（TypeScript） |

## この教材で学べること

- **ブロック・ファイル・オブジェクト** の 3 種類のストレージの違いと、**EBS・EFS・S3** の使い分け
- **EBS は AZ の中のリソース**、**EFS はリージョンのリソース**（複数の AZ から使える）、**S3 はリージョンのリソースで API でアクセス** すること
- EBS の **アタッチ・フォーマット・マウント** と、Linux の `lsblk`・`mkfs`・`mount`・`/etc/fstab`
- **gp3** の **IOPS とスループット**（容量と別々に決められる）、**インスタンスストア** との違い
- **スナップショット**（増分で保存される）から、**別の AZ** にボリュームを作る方法
- EFS の **マウントターゲット** と、**セキュリティグループを参照するルール**（EC2 の SG からの NFS 2049 番だけ）
- EFS の **ストレージクラス**（Standard・IA・Archive）と **ライフサイクル**、**スループットモード**（Elastic など）、**アクセスポイント**
- **EBS マルチアタッチ**、**Amazon FSx**、**Mountpoint for Amazon S3**、**Amazon S3 Files** などの選択肢（紹介）
- コンソールで作ったものを **コード（CDK）** で書くと、どこが同じでどこが違うか

### この教材で扱う SAA の出題範囲

| SAA の分野（執筆時点の試験ガイド） | この教材で扱う内容 | 章 |
|---|---|---|
| 安全なアーキテクチャの設計 | SG を参照するルール（2049 番）、EBS・EFS の暗号化、転送中の暗号化（TLS）、IAM ロールと S3 の権限、アクセスポイント | 03・05・06 |
| 弾力性に優れたアーキテクチャの設計 | EBS は AZ 単位・EFS はマルチ AZ、スナップショットから別の AZ に復元、2 つの AZ のマウントターゲット | 04・05 |
| 高性能なアーキテクチャの設計 | EBS のボリュームタイプ（gp3・io2）と IOPS・スループット、インスタンスストア、EFS のスループットモードとパフォーマンスモード、FSx の種類 | 01・04・06 |
| コストを最適化したアーキテクチャの設計 | スナップショットの増分保存、EFS のライフサイクル（IA・Archive）、S3 のストレージクラス、使い分けによる費用の違い | 04・06・08 |

> [!NOTE]
> 試験ガイドの分野の名前や配分は改訂されることがあります。受験する前に、AWS 認定の公式ページで最新の試験ガイドを確認してください。

## 学習の流れ

![学習の流れ](images/roadmap.svg)

| 章 | 内容 | 目安時間 |
|---|---|---|
| [01 全体像をつかもう](docs/01-overview.md) | 題材、ブロック・ファイル・オブジェクト、EBS・EFS・S3 のちがい、完成する構成 | 20 分 |
| [02 事前準備](docs/02-setup.md) | ルートユーザーを使わない・MFA、作業用のユーザー、予算アラート、リージョン、CLI（確認用） | 20 分 |
| [03 2 つの AZ にサーバーを用意しよう](docs/03-two-servers.md) | デフォルト VPC の 2 つのサブネット、IAM ロール、SG（インバウンドなし）、EC2 を 2 台、Session Manager | 30 分 |
| [04 EBS：ブロックストレージを付けてみよう](docs/04-ebs.md) | ボリュームの作成・アタッチ・フォーマット・マウント、別の AZ には付けられない、gp3 の性能、スナップショットで別の AZ へ、マルチアタッチ（紹介） | 50 分 |
| [05 EFS：2 台で同じフォルダを共有しよう](docs/05-efs.md) | EFS 用の SG（2049 番）、ファイルシステムの作成、2 つの AZ のマウントターゲット、efs-utils で 2 台にマウント、同時に読み書き、/etc/fstab と再起動 | 50 分 |
| [06 EFS を使いこなし、S3 と比べよう](docs/06-efs-options-s3.md) | ストレージクラスとライフサイクル、スループットモード、（任意）アクセスポイント、S3 に置いて比べる、新しい選択肢（紹介）、使い分けのまとめ | 40 分 |
| [07 答え合わせ：同じ構成をコードで作る（CDK）](docs/07-cdk.md) | 2 つの AZ の VPC、CDK のコード ①〜⑪、user data で自動マウント、デプロイ、対応表 | 40 分 |
| [08 後片付け（必ず実施）](docs/08-cleanup.md) | コンソールで作ったものを消す順番、`cdk destroy`、消し残りの確認 | 20 分 |
| [09 発展課題とトラブルシューティング](docs/09-next-steps.md) | IAM 認可・バックアップ・One Zone・FSx・S3 Files を試す、困ったときの対処 | ― |
| [確認テスト](docs/quiz.md) | SAA 形式の 4 択問題 10 問（解答と解説つき） | 20 分 |

## フォルダ構成

```text
efs-shared-storage/
├── README.md                    ← この教材の入り口
├── docs/                        ← 各章の手順書と確認テスト（quiz.md）
├── images/                      ← 図・イラスト
├── scripts/                     ← サーバーの中で使うシェルスクリプト（Session Manager で貼り付ける）
│   ├── write-draft.sh           ← 下書きファイルを書く（05・06 章）
│   └── watch-drafts.sh          ← 共有フォルダを 2 秒ごとに見る（05 章）
├── infra/                       ← AWS CDK (TypeScript)：07 章の答え合わせ
│   ├── bin/app.ts               ← 設定を読み、スタックを組み立てる
│   ├── lib/efs-shared-storage-stack.ts ← VPC・SG・IAM ロール・EFS・S3・EC2 × 2・EBS（①〜⑪）
│   └── cdk.json                 ← 設定値（AZ・インスタンスタイプ・EBS を足すか・アクセスポイントを作るか など）
└── tools/                       ← 学生の PC で動かす Python スクリプト
    ├── requirements.txt         ← boto3
    └── leftovers.py             ← 課金が続くものの消し残りを調べる（読むだけ）
```

## 費用について（必ず読んでください）

> [!WARNING]
> EC2 は **動かしている時間** に、**パブリック IPv4 アドレス** は **付けている時間** に、**EBS・スナップショット・EFS・S3** は **保存している容量と期間** に費用がかかります。特に **どのサーバーにも付いていない EBS ボリューム** と **スナップショット**、**EFS のファイルシステム** は、サーバーを終了しても **自動では消えません**。実習が終わったら、**その日のうちに** [08 後片付け](docs/08-cleanup.md) を実施してください。

東京リージョンの概算（**執筆時点**・1 ドル＝150 円で計算・税別）：

| もの | 1 時間あたり | 1 日放置した場合 |
|---|---|---|
| EC2 t3.micro（Linux）1 台 | 約 0.014 USD（約 2 円） | 約 0.33 USD（約 50 円） |
| パブリック IPv4 アドレス 1 個 | 約 0.005 USD（約 0.75 円） | 約 0.12 USD（約 18 円） |
| EBS gp3 1 GiB（ルートの 8 GiB は別） | ― | 1 円未満 |
| EBS スナップショット（1 GiB 分。実際は使っている分だけ） | ― | 1 円未満 |
| EFS Standard（数 MB の下書き。読み書きの量に応じた料金も少し） | ― | 1 円未満 |
| S3 Standard（数 KB〜数 MB） | ― | 1 円未満 |

- この教材では **2 台** を同時に動かします（07 章の CDK 版を同時に動かすと 4 台）。2 台を **1 日放置すると 140 円前後、1 か月なら 4,000 円前後** になります。
- 実習の全体（03〜07 章を 1 日で行う）では、**数十円〜百円程度** が目安です。ストレージの費用は、この教材の小さなファイルなら **ほとんどかかりません**。費用の大部分は **EC2 とパブリック IPv4 アドレスの時間課金** です。
- **EFS の自動バックアップ** をオンのまま作ると、**AWS Backup** に復旧ポイントが作られ、ファイルシステムを消しても **残って課金が続く** ことがあります。この教材では **オフ** にして作ります（05 章）。
- **無料利用枠** の対象になることがあります（**執筆時点**：2025 年 7 月 15 日以降に作ったアカウントは「無料プラン」とクレジット、それより前のアカウントは作ってから 12 か月の無料利用枠）。仕組みは変わることがあるので、[AWS 無料利用枠](https://aws.amazon.com/free/) の公式ページで確認してください。
- 料金は変わることがあるため、正確な金額は [Amazon EC2 の料金](https://aws.amazon.com/ec2/pricing/on-demand/)、[Amazon VPC の料金（パブリック IPv4 アドレス）](https://aws.amazon.com/vpc/pricing/)、[Amazon EBS の料金](https://aws.amazon.com/ebs/pricing/)、[Amazon EFS の料金](https://aws.amazon.com/efs/pricing/)、[Amazon S3 の料金](https://aws.amazon.com/s3/pricing/) で確認してください。
- [02 事前準備](docs/02-setup.md) で **AWS Budgets の予算アラート** を必ず設定しましょう。

## 講師向けメモ

- **1 人 1 つの学習用アカウントで**：コンソールで作るものの名前（`kamome-ec2-sg`・`kamome-drafts-efs` など）と、CDK のリソース名（`efs-shared-storage-*`）は固定です。**1 つのアカウント・1 つのリージョンに 1 人 1 セット** で実習させてください。S3 のバケット名だけは世界で 1 つなので、`kamome-drafts-<アカウント ID>` にさせています。
- **デフォルト VPC が必要です**：コンソール編はデフォルト VPC の **ap-northeast-1a と ap-northeast-1c** のサブネットを使います（VPC を一から作る手順は入門編「[VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md)」）。削除されているアカウントでは、**VPC** → **アクション** → **デフォルト VPC を作成** で作り直せます。CDK 版は自分で 2 つの AZ の VPC を作るので、デフォルト VPC は不要です。
- **EFS のマウントには DNS が必要**：`mount -t efs` は `fs-xxxx.efs.ap-northeast-1.amazonaws.com` の名前を引きます。デフォルト VPC と CDK の VPC は **DNS ホスト名・DNS 解決が有効** です。学生が自作の VPC を使うと失敗することがあります（09 章のトラブルシューティング）。
- **EFS は作ってからマウントできるまで数分**：マウントターゲットが **使用可能**（Available）になる前にマウントすると失敗します。05 章で状態を確かめさせています。
- **EFS の自動バックアップは必ずオフに**：コンソールの「カスタマイズ」では **自動バックアップ** が既定でオンのことがあります（執筆時点）。オンのまま作ると AWS Backup の復旧ポイントが残り、08 章で手作業の削除が必要になります。08 章に確認の手順を入れています。
- **EBS の付け外しはサーバーの中から**：04 章では、ボリュームを外す前に必ず `umount` させています。`/etc/fstab` に EBS を書かせるときは `nofail` を付けさせています（外したまま再起動しても起動が止まらないように）。
- **IMDSv2 必須・キーペアなし**：接続は Session Manager だけです。インスタンスにロールを付けてから「接続」できるまで数分かかることがあります。
- **CDK 版**：07 章は Node.js（22 以上）と AWS CLI の認証情報が必要です。EFS は `RemovalPolicy.DESTROY`、S3 は `autoDeleteObjects: true` なので `cdk destroy` で消えます。`autoDeleteObjects` は CDK が作る補助の Lambda（Node.js）で中身を消します。そのロググループは `cdk destroy` のあとに残ることがあるので、08 章で削除させます。`cdk synth` は AWS の認証情報なしで動きます（`fromLookup` なし・AZ は `cdk.json` で指定・AMI は SSM パラメータをデプロイ時に解決）。
- **新しいサービス**：**Amazon S3 Files**（S3 のバケットをファイルシステムとしてマウントする機能。2026 年 4 月に発表）と **Mountpoint for Amazon S3** は、06 章で **紹介だけ** しています。S3 Files の東京リージョンでの提供状況や料金は、授業の前に公式ページで確認してください。SAA の試験は新機能の反映に時間がかかるので、試験対策としては「**S3 はオブジェクトストレージで、ふつうはマウントせず API で使う**」を基本として教えてください。
- **実機で未確認の部分**：この教材の CDK は、AWS の認証情報なしで `cdk synth` まで確認していますが、**AWS へのデプロイはしていません**。コンソールの画面の名前・ボタンの位置も変わっていることがあります。授業の前に、講師のアカウントで一度、02〜08 章を通して試してください。特に次の点を実機で確かめてください。
  - EFS の作成画面（「カスタマイズ」）の項目名と既定値（自動バックアップ・ライフサイクル・スループットモードの表記）
  - AL2023 の最新の AMI で `dnf install -y amazon-efs-utils` が入り、`mount -t efs -o tls` が成功するか
  - 04 章の EBS のデバイス名（コンソールで `/dev/sdf` を指定 → サーバーの中では `/dev/nvme1n1`）
  - CDK 版の user data で、EBS の追加ボリュームのフォーマットと、EFS の自動マウントが成功するか（`/var/log/cloud-init-output.log`）
- 2026 年 12 月時点で、この教材で使うサービス（EC2・EBS・EFS・S3・VPC・IAM・Systems Manager）に提供終了の予定は見つかりませんでした。**Amazon Linux 2 は 2026 年 6 月 30 日にサポートが終了** しているので、古い資料を見て AL2 を選ばないよう注意させてください。EBS の gp3 は **2025 年 9 月に上限が引き上げられ**（最大 64 TiB・80,000 IOPS・2,000 MiB/s）、古い資料の「16,000 IOPS・1,000 MiB/s」とは違います（基準の 3,000 IOPS・125 MiB/s は同じ）。

## 姉妹教材

**入門編**（SAA レベル）

| 教材 | 主なテーマ |
|---|---|
| [はじめての EC2 で Web サイトを公開しよう](../ec2-web-hosting/README.md) | EC2・セキュリティグループ・user data・AMI |
| [VPC とネットワークの基本を作って学ぼう](../vpc-network-basics/README.md) | サブネット・ルートテーブル・NAT・エンドポイント |
| [ALB と Auto Scaling で落ちない Web サイトにしよう](../alb-autoscaling/README.md) | マルチ AZ・負荷分散・自動復旧・自動拡張 |
| [EC2 と RDS で 2 層構成の Web アプリを作ろう](../rds-two-tier/README.md) | プライベートサブネットの DB・Secrets Manager・バックアップ |
| [S3 と CloudFront で静的サイトを世界に配信しよう](../s3-cloudfront-site/README.md) | S3・CloudFront・OAC・キャッシュ |
| [IAM で安全な権限設計を学ぼう](../iam-basics/README.md) | IAM ユーザー・グループ・ロール・ポリシー・最小権限 |
| [CloudWatch で監視とアラートを始めよう](../cloudwatch-monitoring/README.md) | メトリクス・ログ・アラーム・ダッシュボード・通知 |
| [Lambda と API Gateway ではじめるサーバーレス API](../serverless-api-basics/README.md) | Lambda・API Gateway・DynamoDB でサーバーなしの API |
| [SQS と SNS でシステムを疎結合にしよう](../sqs-sns-decoupling/README.md) | キュー・トピック・ファンアウト・デッドレターキュー |
| [DynamoDB のテーブル設計を学ぼう](../dynamodb-basics/README.md) | パーティションキー・GSI・Query と Scan・TTL・ストリーム |
| [ECS と Fargate ではじめるコンテナ](../ecs-fargate-basics/README.md) | ECR・タスク定義・サービス・ALB・自動復旧 |
| [KMS と Secrets Manager で暗号化とシークレット管理を学ぼう](../kms-secrets-basics/README.md) | キーポリシー・エンベロープ暗号化・ローテーション |
| [S3 を使いこなそう](../s3-storage-management/README.md) | ストレージクラス・ライフサイクル・バージョニング・レプリケーション・署名付き URL |
| [Route 53 と ACM で独自ドメインと HTTPS を使おう](../route53-acm-https/README.md) | DNS・証明書・ルーティングポリシー・ヘルスチェック |
| [EventBridge と Step Functions で業務を自動化しよう](../eventbridge-stepfunctions-basics/README.md) | スケジュール・分岐・リトライ・承認待ち |
| [AWS のコストを見える化して減らそう](../cost-optimization-basics/README.md) | Budgets・Cost Explorer・購入オプション・無駄探し |
| [VPC 同士をつなごう](../vpc-connectivity/README.md) | ピアリング・Transit Gateway・PrivateLink |
| [CDK 入門：AWS の構成をコードで育てよう](../cdk-basics/README.md) | Construct・cdk diff・テスト・環境分け・ロールバック |
| EBS・EFS・S3 を比べて共有ストレージを作ろう（この教材） | ブロック・ファイル・オブジェクトの違い、EFS で 2 台の共有 |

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
