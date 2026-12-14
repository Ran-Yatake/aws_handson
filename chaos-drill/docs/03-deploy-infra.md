# 03 インフラを構築しよう (CDK)

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 平常時を観察 →](04-observe.md)

## この章のゴール

- CDK のコード ①〜⑮ が、それぞれ何を作っているかを説明できる
- 1 つのタスクに入っている **3 つのコンテナ**（アプリ・CloudWatch エージェント・SSM エージェント）の役割を説明できる
- `npx cdk deploy` でお店を作り、ブラウザで開ける
- 改善前の設定（**タスク 1 つずつ・オートスケーリングなし**）で作ったことを確かめた

---

## 1. ファイルの構成

| ファイル | 中身 |
|---|---|
| `infra/cdk.json` | 設定値（AZ・タスクの数・オートスケーリング・通知先のメール） |
| `infra/bin/app.ts` | 設定を読み、スタック `ChaosDrillStack` を組み立てる |
| `infra/lib/chaos-drill-stack.ts` | VPC・ALB・ECS・アラーム・ダッシュボード・ランブックなど（①〜⑮） |
| `infra/lib/image-build.ts` | CodeBuild でアプリのイメージを作る（④） |
| `infra/lib/experiments.ts` | AWS FIS の実験テンプレート 4 つ（⑬） |
| `app/` | アプリ（Python 3.12・FastAPI）。3 つのサービスで同じイメージを使い、環境変数 `SERVICE_ROLE` で役割が変わる |
| `lambda/image_build/app.py` | CodeBuild のビルドを始めて、終わるまで待つ（④ のカスタムリソース） |

## 2. 設定を確かめる

`infra/cdk.json` の `context` を開きます。

```json
"context": {
  "region": "ap-northeast-1",
  "availabilityZones": ["ap-northeast-1a", "ap-northeast-1c"],
  "tasksPerService": 1,
  "autoScaling": false,
  "maxTasks": 4,
  "notifyEmail": "",
  "containerInsights": false
}
```

| キー | 意味 | 最初の値 |
|---|---|---|
| `availabilityZones` | 使う 2 つの AZ | 東京の 1a と 1c |
| `tasksPerService` | 1 つのサービスあたりのタスクの数 | **1**（改善前。07 章で 2 にする） |
| `autoScaling` | storefront のオートスケーリング | **false**（改善前。07 章で true にする） |
| `maxTasks` | オートスケーリングの最大のタスクの数 | 4 |
| `notifyEmail` | アラームの通知先（空なら通知しない） | 空 |
| `containerInsights` | ECS の Container Insights（詳しいメトリクス・有料） | false |

> [!IMPORTANT]
> 最初は **わざと弱い構成**（タスク 1 つずつ・オートスケーリングなし・アプリのタイムアウトは 30 秒・リトライなし）で作ります。05 章で、この弱さを実験で確かめ、07 章で直します。

## 3. コードを読む（①〜⑮）

`infra/lib/chaos-drill-stack.ts` を開き、丸数字のコメントを順に読みながら進めましょう。

![全体構成図](../images/architecture.svg)

### ① VPC

2 つの AZ に、**edge**（ALB 用）と **app**（タスク用）の 2 種類のパブリックサブネットを作ります。**NAT ゲートウェイは作りません**（`natGateways: 0`）。

サブネットを 2 種類に分けたのは、07 章の **AZ 障害の実験** で、「タスクのサブネット」だけを切り離し、**ALB は動かしたまま** にするためです。

> [!WARNING]
> **学習用の簡略化**：タスクをパブリックサブネットに置き、パブリック IP を付けて、ECR・DynamoDB・CloudWatch などに直接出ています（セキュリティグループで、外から入れるのは ALB からだけに絞っています）。本番では、タスクは **プライベートサブネット** に置き、**VPC エンドポイント**（ECR・CloudWatch Logs・SSM など）か **NAT ゲートウェイ** を通して外に出ます。

### ② セキュリティグループ

- `chaos-drill-alb`：インターネットから 80 番ポート（HTTP）を受け付ける
- `chaos-drill-services`：ALB から、またはサービスどうしで、8000 番ポートを受け付ける

> [!WARNING]
> **学習用の簡略化**：お店は **HTTP**（暗号化なし）で公開します。本番では、独自ドメインと ACM の証明書で **HTTPS** にします。

### ③ データと設定

- DynamoDB のテーブル `chaos-drill-orders`（注文）と `chaos-drill-stock`（在庫と、在庫の確保の記録）。オンデマンド（使った分だけ）。
- Parameter Store の 2 つの設定。アプリが **10 秒ごとに読み直す** ので、デプロイしなくても、`tools/switch.py` で書き換えれば 10〜20 秒で効きます。

| パラメータ | 中身 | 使う章 |
|---|---|---|
| `/chaos-drill/faults` | **わざと壊すスイッチ**（遅くする・エラーにする・バグを入れる・DB の接続プールを小さくする） | 06 |
| `/chaos-drill/resilience` | **改善モード**（`before`：タイムアウト 30 秒・リトライなし ／ `after`：タイムアウト 1 秒・リトライ 2 回・サーキットブレーカー・フォールバック） | 07 |

> [!NOTE]
> 本番で、アプリの設定をデプロイなしで切り替えるには、**AWS AppConfig**（段階的に配る・問題があれば自動で戻す・形式を検査する）がよく使われます。この教材では、しくみをわかりやすくするため Parameter Store を使います（09 章の課題）。

### ④ アプリのイメージ（`lib/image-build.ts`）

`app/` フォルダを zip にして S3 に置き、**CodeBuild** が `docker build` → ECR に `docker push` します。CDK の **カスタムリソース**（Lambda）が、ビルドが終わるまで待ってから、次の ECS のサービスを作ります。イメージのタグは、`app/` の中身から計算した値（ハッシュ）なので、**`app/` を書き換えて `cdk deploy` すると、新しいイメージが作られ、タスクが入れ替わります**。

### ⑤ ALB とターゲットグループ

ALB の後ろにいるのは **storefront だけ** です。orders と inventory は、外から直接呼べません。

ターゲットグループのヘルスチェックは、10 秒ごとに `/health` を呼び、**2 回続けて失敗すると、そのタスクに振り分けるのをやめます**（20 秒）。また、ECS は、ALB から見て不調なタスクを **止めて、新しいタスクに入れ替えます**（自動復旧）。

### ⑥ ECS クラスターと Cloud Map

クラスター `chaos-drill-cluster` と、プライベートな DNS の名前空間 `drill.local` を作ります。ECS のサービスを Cloud Map に登録すると、`orders.drill.local` のような名前で、**いま動いているタスクの IP アドレス** を引けるようになります（DNS の TTL は 10 秒）。

### ⑦ IAM

| ロール | 使う人 | できること |
|---|---|---|
| `chaos-drill-task` | タスクの中の 3 つのコンテナ | DynamoDB の読み書き・Parameter Store を読む・トレースを送る（`CloudWatchAgentServerPolicy`）・SSM に自分を登録する |
| `chaos-drill-ssm-managed-instance` | SSM に登録されたタスク | SSM のコマンドを受け取る（`AmazonSSMManagedInstanceCore`）・自分の登録を消す |

### ⑧ タスク定義（3 つのコンテナ）

![1 つのタスクの中身（サイドカー）](../images/task-containers.svg)

| コンテナ | 役割 | 必須（essential） |
|---|---|---|
| **app** | アプリ。`opentelemetry-instrument` で起動し、**ADOT**（AWS Distro for OpenTelemetry）がリクエスト・HTTP の呼び出し・DynamoDB の呼び出しを **自動で計測** する | はい |
| **ecs-cwagent** | CloudWatch エージェント。アプリから受け取った **トレースとメトリクス** を、X-Ray と Application Signals に送る | いいえ |
| **amazon-ssm-agent** | タスクを **SSM のマネージドインスタンス** として登録し、FIS からの指示（CPU 負荷・ネットワークの遅延）を実行する | いいえ |

ほかに、FIS のために次の 2 つを設定しています。

- `pidMode: task`：タスクの中のコンテナが、プロセスの空間を共有する（SSM エージェントが、アプリのネットワークに障害を入れられる）
- `enableFaultInjection: true`：ECS の **障害注入の API** を有効にする（Fargate でネットワークの障害を入れるのに必要）

アプリのコンテナには **ヘルスチェック**（10 秒ごとに `localhost:8000/health`・3 回失敗で不調）を付けています。不調が続くと、ECS がタスクを入れ替えます。

> [!NOTE]
> SSM エージェントのコンテナは、起動のときに `dnf` でパッケージを入れてから SSM に登録するので、**タスクが起動してから 1〜2 分** たたないと、FIS の CPU 負荷・ネットワークの障害を受け付けません（05 章）。スクリプトは AWS FIS のユーザーガイドに載っているものと同じです。

ログは、サービスごとのロググループ `/ecs/chaos-drill/<サービス名>`（アプリ）と、`/ecs/chaos-drill/sidecars`（サイドカー 2 つ）に出ます。どちらも **保存期間 1 週間** です。

### ⑨ ECS サービス（3 つ）

`chaos-drill-storefront`・`chaos-drill-orders`・`chaos-drill-inventory` を作ります。

- `desiredCount`（タスクの数）は `cdk.json` の `tasksPerService`
- タスクは app サブネット（2 つの AZ）に置かれる。ECS は、できるだけ AZ にばらけるように置く
- **デプロイのサーキットブレーカー**：新しい版のタスクが起動しない場合、自動で前の版に戻す
- Cloud Map に登録（`orders.drill.local` など）
- `autoScaling` が true なら、storefront の **CPU 使用率が 50% を超えないように、タスクを増やす**（最大 `maxTasks`）

### ⑩ 通知とアラーム

| アラーム | 条件 | 意味 |
|---|---|---|
| `chaos-drill-error-rate` | エラー率（ALB の 5xx ÷ リクエスト数）が **5% を超える** 状態が 2 分 | お客さんの注文や表示が失敗している |
| `chaos-drill-latency-p95` | 応答時間の **p95 が 1 秒を超える** 状態が 2 分 | お客さんが待たされている |
| `chaos-drill-no-healthy-storefront` | ALB から見て元気な storefront が **0** | お店が開いていない |
| `chaos-drill-fis-guard` | エラー率が **80% 以上** の状態が 3 分 | **FIS の停止条件**（安全装置） |

アラームは「サーバーの CPU」ではなく、**お客さんから見て困っているか**（エラー率・応答時間）を見張ります。CPU が高くても、お客さんが困っていなければ、夜中に人を起こす必要はありません。

### ⑪ ダッシュボード

ダッシュボード `chaos-drill` に、アラームの状態・リクエスト数・エラー率・応答時間（p50・p95・p99）・元気なタスクの数・CPU・メモリを並べます。04 章で平常時を見ておき、05 章以降で障害時と見比べます。

### ⑫ Application Signals を有効にする

`CfnDiscovery` で、このアカウント・リージョンの **Application Signals を有効にします**（サービスにリンクされたロールが作られます）。コンソールで「サービスの検出を開始」を押すのと同じです。

### ⑬ AWS FIS の実験テンプレート（`lib/experiments.ts`）

| 名前 | 何をするか | 対象 |
|---|---|---|
| ⑬-a `cpu` | CPU を 100% 近くまで使う（5 分） | storefront のすべてのタスク |
| ⑬-b `latency` | DynamoDB への通信を **800 ミリ秒** 遅くする（5 分） | inventory のすべてのタスク |
| ⑬-c `stop-task` | タスクを 1 つ止める | orders のタスクのうち 1 つ |
| ⑬-d `az` | 1 つ目の AZ（1a）の **タスクのサブネット** の通信をすべて止める（5 分） | app サブネット（1a） |

すべてのテンプレートに、**停止条件**（`chaos-drill-fis-guard`）と、**実験のログ**（`/aws/fis/chaos-drill`）を付けています。くわしくは 05 章で学びます。

### ⑭ ランブック（SSM Automation）

`chaos-drill-RestartService` は、指定したサービスのタスクを **すべて新しいタスクに入れ替えて、終わるまで待つ** 手順書（ランブック）です。障害のときに、手でコマンドを打つ代わりに、決まった手順を安全に実行できます（07 章）。

### ⑮ 出力

お店の URL（`ShopUrl`）・実験テンプレートの ID・ロググループの名前などを出力します。`tools/` のスクリプトは、ここから値を読みます。

## 4. デプロイする

`infra` フォルダで、まず変更の内容を確かめます。

```bash
npx cdk diff
```

続けてデプロイします。

```bash
npx cdk deploy
```

IAM の変更の確認が表示されたら、`y` を入力します。

| 段階 | 目安の時間 |
|---|---|
| VPC・DynamoDB・ALB など | 3〜5 分 |
| ④ イメージのビルド（CodeBuild） | 3〜6 分 |
| ECS のサービス 3 つ（タスクが起動し、ヘルスチェックに通るまで） | 5〜10 分 |
| 合計 | **15〜25 分** |

> [!TIP]
> 待っている間に、04 章の「1. 何を観察するか」を読んでおきましょう。

> [!NOTE]
> **アラームのメールを設定した場合**：デプロイの途中で、AWS Notifications から「Subscription Confirmation」というメールが届きます。メールの **Confirm subscription** のリンクを開くと、通知が届くようになります。

成功すると、次のような出力が表示されます（ID などは人によって違います）。

```text
 ✅  ChaosDrillStack

Outputs:
ChaosDrillStack.ShopUrl = http://chaos-drill-alb-1234567890.ap-northeast-1.elb.amazonaws.com
ChaosDrillStack.ClusterName = chaos-drill-cluster
ChaosDrillStack.DashboardName = chaos-drill
ChaosDrillStack.ExperimentCpu = EXTxxxxxxxxxxxxx
ChaosDrillStack.GuardAlarmName = chaos-drill-fis-guard
...
```

## 5. お店を開いてみる

`ShopUrl` をブラウザで開きます。

- 上の帯に、**応答時間・応答したタスクの ID・AZ・改善モード** が表示されます
- 商品の数量を選んで「注文する」を押すと、下の「最近の注文」に表示されます

次に、`tools` フォルダ（venv を有効にしたターミナル）で、全体の様子を見ます。

```bash
python status.py
```

```text
■ サービスとタスク
  storefront  希望 1・実行中 1・起動中 0
    - 3f2a9c1d  ap-northeast-1c  RUNNING   ヘルス: HEALTHY   6 分前に起動
  orders      希望 1・実行中 1・起動中 0
    - 8b7e4a02  ap-northeast-1a  RUNNING   ヘルス: HEALTHY   7 分前に起動
  inventory   希望 1・実行中 1・起動中 0
    - c41d9e7f  ap-northeast-1a  RUNNING   ヘルス: HEALTHY   8 分前に起動
■ アラーム
  chaos-drill-error-rate             OK
  ...
■ スイッチ  改善モード: before  ／  壊すスイッチ: なし
■ FIS の実験: なし
```

> [!IMPORTANT]
> 各サービスの **タスクがどの AZ にいるか** をメモしておきましょう。タスクが 1 つしかないサービスは、その AZ が使えなくなると、**サービスごと止まります**（07 章）。

---

## ✅ チェックリスト

- [ ] ①〜⑮ が、それぞれ何を作っているかを説明できる
- [ ] 1 つのタスクの 3 つのコンテナの役割を説明できる
- [ ] `npx cdk deploy` が成功し、出力が表示された
- [ ] `ShopUrl` でお店が開き、注文ができた
- [ ] `python status.py` で、3 つのサービスのタスクが `RUNNING`・`HEALTHY` になっている

## 💡 考えてみよう

- ⑩ のアラームを、「タスクの CPU 使用率が 80% を超えたら」にしなかったのはなぜでしょうか。
- ⑧ で、CloudWatch エージェントと SSM エージェントのコンテナを `essential: false`（必須ではない）にしたのはなぜでしょうか。

<details>
<summary>解答例</summary>

- CPU が高いことは、**お客さんが困っていることを意味しない** からです。CPU が 90% でも、応答が速く、エラーもなければ問題ありません。逆に、CPU が低くても、呼び出し先が止まっていればお客さんは注文できません。夜中に人を起こすアラームは、**症状**（エラー率・応答時間・お店が開いているか）にかけ、CPU やメモリは **原因を調べるときに見る** のが基本です。
- サイドカーが止まったときに、**アプリ（お店）まで止めない** ためです。`essential: true` のコンテナが止まると、ECS はタスク全体を止めます。トレースを送れない・障害の実験ができない、というのは困りますが、お客さんの注文を止めるほどではありません。

</details>

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 平常時を観察 →](04-observe.md)
