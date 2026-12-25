# 07 答え合わせ：同じ構成をコードで作る（CDK）

[← 06 更新と Auto Scaling](06-update-scaling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- `infra/` の CDK のコード ①〜⑩ を読み、コンソールで作ったものとの **対応** がわかる
- **自分の PC に Docker がなくても**、`cdk deploy` の中でイメージがビルドされるしくみを説明できる
- CDK でデプロイし、同じ動きをすることを確かめた

---

> [!WARNING]
> CDK 版をデプロイすると、**ALB・タスク 2 個・パブリック IPv4 アドレスがもう 1 組** できます。コンソール編のものと両方を置いている間は、**時間課金も 2 倍**（1 時間に約 22 円）です。費用をおさえたい人は、先に [08 章の 2](08-cleanup.md) でコンソール編を片付けてから進めてください。

## 1. CDK とは

**AWS CDK（Cloud Development Kit）** は、AWS の構成を **プログラム（この教材では TypeScript）** で書く道具です。`cdk synth` で **CloudFormation のテンプレート**（構成の設計書）に変換し、`cdk deploy` で CloudFormation がその通りに作ります。このように構成をコードで管理することを **Infrastructure as Code（IaC）** と呼びます。

![コンソール編と CDK 版のちがい](../images/console-vs-cdk.svg)

CDK 版は、名前の先頭が `ecs-fargate-basics-`、VPC の CIDR が `10.1.0.0/16` なので、コンソール編と並べて置けます。

## 2. 準備

この章は **自分の PC** で行います。**Docker は要りません**。

| ツール | バージョンの目安 | 確認コマンド |
|---|---|---|
| Node.js | 22 以上（LTS 推奨） | `node --version` |
| AWS CLI | v2（作業用のユーザーで認証済み） | `aws sts get-caller-identity` |

AWS CLI の入れ方と認証は、入門編「[はじめての EC2](../../ec2-web-hosting/docs/02-setup.md)」の 02 章と同じです。

```bash
cd ecs-fargate-basics/infra
npm install
npx cdk bootstrap
```

`cdk bootstrap` は、CDK が使う S3 バケットやロールを、アカウントとリージョンに 1 回だけ作る作業です。済んでいる人がもう一度実行しても問題ありません。

## 3. コードを読む

| ファイル | 役割 |
|---|---|
| `infra/cdk.json` | 設定値（季節・タスクの最小と最大・CPU の目標） |
| `infra/bin/app.ts` | 設定を読み、スタック `EcsFargateBasicsStack` を作る |
| `infra/lib/ecs-fargate-basics-stack.ts` | 本体。①〜⑩ の番号のコメントがある |
| `infra/lib/image-build.ts` | ④ イメージのビルド（④-1〜④-4） |
| `lambda/image_build/app.py` | CodeBuild を始めて、終わるのを待つ Lambda |
| `app/` | 03 章でビルドしたのと **同じ** Dockerfile とアプリ |

### 対応表

| 番号 | CDK のコード | コンソール編 | 章 |
|---|---|---|---|
| ① | `Tags.of(this).add(...)` | （タグを手で付ける作業） | ― |
| ② | `ec2.Vpc`・`ec2.SecurityGroup` | `mamezo-vpc`・`mamezo-alb-sg`・`mamezo-task-sg` | 04・05 |
| ③ | `ecr.Repository` | `mamezo-web`（ECR） | 03 |
| ④ | `ImageBuild`（CodeBuild） | CloudShell の `docker build`・`push` | 03・06 |
| ⑤ | `ssm.StringParameter`・`iam.Role` × 2 | `/mamezo/today`・`mamezo-task-execution-role`・`mamezo-task-role` | 04 |
| ⑥ | `ecs.Cluster`・`logs.LogGroup`・`ecs.FargateTaskDefinition` | `mamezo-cluster`・`/ecs/mamezo-web`・`mamezo-web` | 04 |
| ⑦ | `elbv2.ApplicationLoadBalancer`・`ApplicationTargetGroup` | `mamezo-alb`・`mamezo-web-tg` | 05 |
| ⑧ | `ecs.FargateService` | `mamezo-web-service` | 05 |
| ⑨ | `service.autoScaleTaskCount(...)` | `mamezo-cpu-50` | 06 |
| ⑩ | `CfnOutput` | DNS 名などを画面で調べる作業 | ― |

### ①② 共通の設定とネットワーク

```ts
const vpc = new ec2.Vpc(this, 'Vpc', {
  natGateways: 0,
  subnetConfiguration: [{ name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }],
  ...
});
albSg.addEgressRule(taskSg, ec2.Port.tcp(containerPort), 'To the tasks');
taskSg.addIngressRule(albSg, ec2.Port.tcp(containerPort), 'Only from the ALB');
```

`natGateways: 0` が **NAT ゲートウェイを作らない** 指定です。書き忘れると、CDK は既定で AZ ごとに NAT ゲートウェイを作るので、費用に注意が必要です。ALB の SG は、出ていく先も「タスクの 8000 番だけ」にしぼっています。

### ③④ ECR と、イメージのビルド

CDK には、イメージを PC の Docker でビルドするしくみ（`ContainerImage.fromAsset`）があります。でも、それでは全員の PC に Docker が必要です。そこで、**AWS CodeBuild**（ビルド用の環境を、使った分だけ借りるサービス）にまかせます。

| 番号 | すること |
|---|---|
| ④-1 | `app/` フォルダを zip にして S3 に送る |
| ④-2 | CodeBuild が `docker build` → `docker push`（03 章のコマンドと同じ） |
| ④-3 | ビルドを始める Lambda と、終わったか 15 秒ごとに確かめる Lambda |
| ④-4 | **カスタムリソース**：`cdk deploy` の途中で ④-3 を動かし、終わるまで待つ |

```ts
this.imageTag = `${source.assetHash.slice(0, 12)}-${props.season}`;
```

タグは **`app/` の中身から計算** します。コードを変えるとタグが変わり、次の `cdk deploy` で新しいイメージが作られ、ローリング更新も始まります。人がタグを決めないので、`v9` のような打ちまちがいが起きません。

### ⑤ おすすめと、2 つのロール

```ts
todayParam.grantRead(taskRole);
```

**タスクロール** に、このパラメータを読む権限だけを付けます。**実行ロール** のほうには何も書いていませんが、⑥ の `fromEcrRepository` と `awsLogs` を見た CDK が、**このリポジトリから取る権限と、このロググループに書く権限** を自動で付けます。コンソール編の `AmazonECSTaskExecutionRolePolicy`（すべてのリポジトリが対象）より狭い権限です。

### ⑥ クラスター・ロググループ・タスク定義

```ts
const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
  cpu: 256,            // 0.25 vCPU
  memoryLimitMiB: 512, // 0.5 GB
  executionRole,
  taskRole,
  ...
});
```

04 章の画面で入れた値と同じです。`cpu` は **1024 で 1 vCPU** という単位です。

### ⑦⑧ ALB とサービス

```ts
targetType: elbv2.TargetType.IP,
...
assignPublicIp: true,
minHealthyPercent: 100,
maxHealthyPercent: 200,
circuitBreaker: { enable: true, rollback: true },
```

05・06 章の設定が、そのまま並んでいます。`service.node.addDependency(image.done)` は、**イメージができてからサービスを作る** ための指定です。

### ⑨⑩ Auto Scaling と出力

```ts
const scaling = service.autoScaleTaskCount({ minCapacity: props.minTasks, maxCapacity: props.maxTasks });
scaling.scaleOnCpuUtilization('CpuTracking', { targetUtilizationPercent: props.cpuTargetPercent, ... });
```

06 章で画面に入れた 2・4・50% は、`cdk.json` の `minTasks`・`maxTasks`・`cpuTargetPercent` で変えられます。

## 4. synth で確かめてから、デプロイする

```bash
npx cdk synth
```

テンプレートの中から、`TargetType: ip`・`DeploymentCircuitBreaker`・`AssignPublicIp: ENABLED` を探してみましょう。`AWS::EC2::NatGateway` が **ない** ことも確かめます。`cdk synth` は AWS の認証情報なしでも動きます。

```bash
npx cdk deploy
```

IAM の変更の確認が出たら、内容を見て `y` を入力します。**8〜12 分ほど** が目安です（イメージのビルド・ALB・サービスの起動の合計）。

```text
Outputs:
EcsFargateBasicsStack.ImageUri = 123456789012.dkr.ecr.ap-northeast-1.amazonaws.com/ecs-fargate-basics-web:0a1b2c3d4e5f-spring
EcsFargateBasicsStack.SiteUrl = http://ecs-fargate-basics-alb-1234567890.ap-northeast-1.elb.amazonaws.com
EcsFargateBasicsStack.StatusCommand = python3 status.py --cdk
EcsFargateBasicsStack.WatchCommand = python3 watch.py http://ecs-fargate-basics-alb-...
```

待っている間に、コンソールの **CodeBuild** → `ecs-fargate-basics-image-build` を開くと、03 章と同じ `docker build` のログが流れています。

## 5. 動作を確かめる

1. ブラウザで **SiteUrl** を開きます。春のお品書きと、「できたての よもぎだんご（CDK 版のおすすめ）」が表示されます。
2. CloudShell で `WatchCommand`・`StatusCommand` を実行します。
3. `watch.py` を動かしたまま、PC で **夏のお品書き** に更新します。

   ```bash
   npx cdk deploy -c season=summer
   ```

   新しいイメージのビルド → 新しいリビジョン → ローリング更新まで、コマンド 1 つで進みます。

06 章では、ビルド・push・リビジョンの作成・サービスの更新を、1 つずつ手で行いました。これを「コードを Git に送ったら、テストも含めて自動で」にしたものが **CI/CD** です。応用編「[コンテナで動く Web アプリと CI/CD](../../container-cicd/README.md)」で扱います。

> [!IMPORTANT]
> 確かめ終わったら、忘れずに [08 後片付け](08-cleanup.md) に進み、`npx cdk destroy` を実行してください。

---

## ✅ チェックリスト

- [ ] ①〜⑩ と、コンソールで作ったものの対応を言える
- [ ] PC に Docker がなくてもデプロイできる理由を説明できる
- [ ] テンプレートに NAT ゲートウェイがないことを確かめた
- [ ] SiteUrl でページが開き、`-c season=summer` で夏のお品書きになった

## 💡 考えてみよう

- コンソール編で作ったサービスを、うっかり画面から変更したら、あとで何に困るでしょうか。CDK ならどうでしょうか。
- イメージのタグを、いつも `latest` にした CDK のコードでは、アプリのコードを直して `cdk deploy` しても更新されないことがあります。なぜでしょうか。

<details>
<summary>解答例</summary>

- 「いつ・だれが・何を」変えたかがわからず、同じ環境をもう一度作れなくなります。CDK なら、コードが正しい姿の記録になり、変更は Git の履歴に残ります。画面から直接変えると、コードと実物がずれる（**ドリフト**）ので、CDK で作ったものは CDK で変えます。
- タグが同じだと **タスク定義の文字列が変わらない** ので、CloudFormation は「変更なし」と判断し、新しいデプロイを始めません。中身から計算したタグなら、コードが変わるとタグも変わり、必ず更新されます。

</details>

## 📝 SAA 試験のポイント

- **IaC（CloudFormation・CDK）** を使うと、同じ構成を何度でも、ほかのリージョンにも作れる。DR にも役立つ。
- **CodeBuild** は、サーバーを持たずにビルドを動かし、ビルドした時間だけ課金される。
- CloudFormation で作ったものを手で変えると **ドリフト** が起きる。**ドリフト検出** で見つけられる。
- **カスタムリソース** で、CloudFormation が直接できない作業を Lambda にまかせられる。

[← 06 更新と Auto Scaling](06-update-scaling.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
