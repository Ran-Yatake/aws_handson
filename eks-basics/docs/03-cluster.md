# 03. クラスターを作って入ろう

[← 前章：事前準備とイメージ作り](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：Pod・Deployment・Service を動かそう →](04-workloads.md)

---

## この章のゴール

- CDK で、ネットワークと EKS Auto Mode のクラスターを作れる
- 「AWS の管理者」と「クラスターに入れる人」が別だとわかる
- アクセスエントリで自分を登録し、`kubectl` でクラスターに話しかけられる

---

> [!WARNING]
> **この章のデプロイから、時間課金が始まります。** この章が終わった時点（クラスター＋NAT ゲートウェイ）で、1 時間 およそ 25 円、1 日放置で およそ 600 円です。次の章からはノードと ALB も加わり、1 時間 およそ 46 円、1 日 およそ 1,100 円になります（東京・執筆時点・1 USD＝150 円）。
> **今日、08 章（後片付け）まで終える時間があるか** を確かめてから進んでください。なければ、別の日にしましょう。

## 1. コードを読む

`infra/lib/cluster-stack.ts` を開きます。デプロイには 10〜15 分かかるので、先にデプロイを始めて、待つ間に読んでもかまいません（[2 節](#2-デプロイする)）。

### ① ネットワーク

```ts
const vpc = new ec2.Vpc(this, 'Vpc', {
  vpcName: 'eks-basics-vpc',
  ipAddresses: ec2.IpAddresses.cidr('10.20.0.0/16'),
  availabilityZones: props.availabilityZones,
  natGateways: 1, // 学習用に 1 つだけ（本番は AZ ごとに 1 つ）。★ 時間課金
  subnetConfiguration: [
    { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 }, // ALB と NAT
    { name: 'private', subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS, cidrMask: 20 }, // ノードと Pod
  ],
});
```

ECS の入門では、NAT ゲートウェイの料金を避けるため、タスクをパブリックサブネットに置きました。今回は **本番に近い形** にします。ノードと Pod をプライベートサブネットに置き、インターネットから直接届かないようにします。外へ出るとき（イメージを取る、AWS の API を呼ぶ）だけ、NAT ゲートウェイを通ります。

プライベート側を `/20`（およそ 4,000 個のアドレス）と広くしているのにも、理由があります。EKS では、**Pod 1 つずつに VPC の IP アドレスが付く** からです。Pod が増えると、アドレスもたくさんいります。「IP アドレスが足りない」は、EKS の本番でよくある困りごとです。

もう 1 つ、コードに書いていなくても CDK が足してくれるものがあります。サブネットの **タグ** です。

| サブネット | 付くタグ | 意味 |
|---|---|---|
| パブリック | `kubernetes.io/role/elb=1` | インターネット向けのロードバランサーは、ここに作る |
| プライベート | `kubernetes.io/role/internal-elb=1` | 社内向けのロードバランサーは、ここに作る |

05 章で ALB を作る係は、このタグを見て置き場所を決めます。

### ② ノードのロール

```ts
managedPolicies: [
  iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonEKSWorkerNodeMinimalPolicy'),
  iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonEC2ContainerRegistryPullOnly'),
],
```

ノード（EC2）が使う権限です。できるのは「クラスターに参加する」「ECR からイメージを取る」の 2 つだけです。ECS の **タスク実行ロール** に近い役目です。アプリ用の権限は、ここには **入れません**。ノードのロールに入れると、そのノードの上の全部の Pod が使えるおそれがあるからです。アプリの権限は ⑦ で別に作ります。

### ③ クラスター

```ts
const cluster = new eks.Cluster(this, 'Cluster', {
  clusterName: CLUSTER_NAME,
  version: eks.KubernetesVersion.V1_37,
  // …
  defaultCapacityType: eks.DefaultCapacityType.AUTOMODE,
  compute: { nodePools: ['general-purpose'], nodeRole },
```

- `aws-cdk-lib/aws-eks-v2` は、EKS を作るための新しいモジュールです（安定版）。古い `aws-eks` を作り直したもので、アクセスエントリだけを使い、裏で Lambda を作りません
- `AUTOMODE` で、ノード・ALB・EBS・Pod Identity の世話をまとめてまかせます
- **ノードプール** は「どんなノードを用意してよいか」の決まりです。組み込みの `general-purpose` は、C・M・R 系の、`amd64` の、オンデマンドの EC2 を使います。もう 1 つの `system` は、クラスターの管理用の部品を分けたいときのものなので、今回は使いません

> [!NOTE]
> `general-purpose` プールには、**台数の上限がありません**。Pod をたくさん作れば、ノードもどんどん増えます。この教材では、HPA の上限（6 個）と、小さな `requests` でおさえています。本番では、自分のノードプールを作って `limits` を付けます。

### ④ だれも自動では管理者にしない

```ts
bootstrapClusterCreatorAdminPermissions: false,
```

クラスターを作った人を、自動で管理者にする設定があります。CDK で作ると、「作った人」はあなたではなく **CloudFormation のロール** になります。そこに管理者の権限を付けても意味がないので、切っておき、あとで自分を登録します。

### ⑤ 延長サポートに入らない

```ts
const cfnCluster = cluster.node.defaultChild as CfnCluster;
cfnCluster.addPropertyOverride('UpgradePolicy.SupportType', 'STANDARD');
```

01 章で話した「料金 6 倍」への備えです。CDK の `Cluster` には、執筆時点でこの設定の項目がないので、中の CloudFormation の設定を直接書きかえています。この方法は **エスケープハッチ**（非常口）と呼ばれ、CDK にまだない設定を使いたいときに役立ちます。

### ⑥〜⑧ アプリが使うもの

- **⑥** Parameter Store の `/eks-basics/today`（本日のおすすめ）
- **⑦** アプリ用のロール `eks-basics-pod-role`。読めるのは ⑥ の 1 つだけです。使える相手も、信頼ポリシーの `Condition` で「`eks-basics` クラスターの、`mamezo` 名前空間の、`mamezo-web` という身分証」にしぼっています。ロールは作りますが、**Pod との結びつけは、まだしません**。05 章で自分の手で行います
- **⑧** 07 章の選択課題（ログを CloudWatch へ送る）のためのロールとロググループ。ロググループを先に作るのは、**保存期間を 1 週間にする** ためと、スタックといっしょに消えるようにするためです。自動で作られるロググループは、保存期間が「無期限」になり、消し忘れやすいのです

---

## 2. デプロイする

`infra` フォルダで実行します。

```bash
cd infra
npx cdk deploy EksBasicsClusterStack
```

作られる IAM ロールの一覧が出て「Do you wish to deploy these changes?」と聞かれます。中身を見て、`y` と答えます。

**10〜15 分** かかります。待つ間に、1 節のコードを読みましょう。最後に、次のような出力が出れば成功です。

```text
Outputs:
EksBasicsClusterStack.ClusterName = eks-basics
EksBasicsClusterStack.KubeconfigCommand = aws eks update-kubeconfig --region ap-northeast-1 --name eks-basics
EksBasicsClusterStack.PodRoleArn = arn:aws:iam::123456789012:role/eks-basics-pod-role
```

> [!TIP]
> ここで、スマートフォンなどに **「17 時：EKS を消す」** とアラームをかけておきましょう。いちばん効く消し忘れ対策です。

---

## 3. kubectl の行き先を設定する

`kubectl` は、**kubeconfig**（クーベコンフィグ）というファイルを見て、どのクラスターに話しかけるかを決めます。AWS CLI が書き足してくれます。

```bash
cd ..
aws eks update-kubeconfig --region ap-northeast-1 --name eks-basics --alias eks-basics
kubectl config current-context
```

`eks-basics` と出れば、行き先が決まりました。ホームフォルダの `.kube/config` に、クラスターの住所と「サインインのしかた」が書かれます。**パスワードや鍵は書かれません。** `kubectl` を使うたびに、`aws eks get-token` が裏で動き、短い時間だけ使える印（トークン）をもらいます。

> [!IMPORTANT]
> 仕事などで、ほかのクラスターも使っている人は、**実行する前に必ず** `kubectl config current-context` で行き先を確かめてください。別のクラスターのものを消す事故は、ここを見ないことから起こります。

---

## 4. 入れない！ を体験する

では、ノードの一覧を見てみます。

```bash
kubectl get nodes
```

```text
error: You must be logged in to the server (the server has asked for the client to provide credentials)
```

`Unauthorized` のような言葉が出ることもあります。あなたは AWS アカウントの管理者で、クラスターを作ったのもあなたです。それなのに、入れません。

![kubectl がクラスターに入れるまで](../images/access-entry.svg)

EKS のドアは **2 つ** あります。

1. **IAM のドア**：「あなたはだれ？」を確かめる。ここは通りました
2. **クラスターのドア**：「その人は、**このクラスターの名簿** に載っている？ 何をしてよい？」を確かめる。まだ載っていません

この名簿に 1 人分を書いたものが **アクセスエントリ** です。IAM の `AdministratorAccess` は、1 つ目のドアの話です。2 つ目のドアは開けてくれません。

ただし、管理者には「名簿に書き足す」権限（IAM の `eks:CreateAccessEntry`）があります。だから、自分で自分を登録できます。言いかえると、**この IAM の権限を持つ人は、クラスターの管理者になれます**。本番では、この権限を持つ人もしぼります。

---

## 5. 自分を名簿に載せる

### 5-1. 自分の ARN を調べる

名簿には、**IAM ロールか IAM ユーザーの ARN** を書きます。ここに落とし穴があります。`aws sts get-caller-identity` が返す ARN は、ロールで入っている人の場合、`assumed-role/…` という「ロールを借りている最中の姿」です。これは名簿に使えません。元のロールの ARN がいります。

教材の道具が、正しい形に直してくれます（読むだけです）。

```bash
python tools/my_arn.py
```

```text
arn:aws:iam::123456789012:role/aws-reserved/sso.amazonaws.com/ap-northeast-1/AWSReservedSSO_AdministratorAccess_xxxxxxxx
```

Identity Center のロールは、このように途中に長い「パス」が入ります。IAM ユーザーの人は `arn:aws:iam::123456789012:user/…` です。

結果を変数に入れます。

**Windows（PowerShell）**

```powershell
$ARN = python tools/my_arn.py
echo $ARN
```

**Mac / Linux**

```bash
ARN=$(python tools/my_arn.py)
echo $ARN
```

### 5-2. アクセスエントリを作る

ここからは、どちらのターミナルでも同じです。

```bash
aws eks create-access-entry --cluster-name eks-basics --principal-arn $ARN
aws eks associate-access-policy --cluster-name eks-basics --principal-arn $ARN --policy-arn arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy --access-scope type=cluster
```

- 1 行目で、**名簿に名前を書きます**。これだけでは、まだ何もできません
- 2 行目で、**何をしてよいか** を決めます。`AmazonEKSClusterAdminPolicy` は全部できる権限、`type=cluster` は「クラスター全体で」という範囲です

`AmazonEKSClusterAdminPolicy` は、名前に Policy と付いていますが、**IAM ポリシーではありません**。EKS 専用の「アクセスポリシー」で、ARN の形もちがいます。

> [!NOTE]
> 学習用なので、いちばん強い権限を使いました。本番では、人の役割に合わせて弱いものを選びます。
>
> | アクセスポリシー | できること | 範囲の例 |
> |---|---|---|
> | `AmazonEKSClusterAdminPolicy` | 全部 | クラスター全体。ごく少ない人だけ |
> | `AmazonEKSAdminPolicy` | ほとんど全部。権限の割り当ても | 担当の名前空間だけ |
> | `AmazonEKSEditPolicy` | アプリの変更。Secret も読める | 担当の名前空間だけ |
> | `AmazonEKSViewPolicy` | 見るだけ。**Secret は見えない** | 担当の名前空間だけ |
>
> 名前空間にしぼるときは `--access-scope type=namespace,namespaces=mamezo` のように書きます。これで足りない細かい決まりは、Kubernetes の **RBAC**（ロールベースのアクセス制御）で作ります。

コンソールで行うこともできます。EKS コンソール → クラスター `eks-basics` → **アクセス（Access）** タブ →「アクセスエントリを作成」です。いま作ったものも、ここに載っています。

### 5-3. もう一度

反映に数秒から数十秒かかることがあります。

```bash
kubectl get nodes
```

```text
No resources found
```

エラーが消えました。**ドアを通れています。** でも、ノードは 0 台です。

---

## 6. からっぽのクラスターを見て回る

ノードがないのは、故障ではありません。Auto Mode は、Pod が来るまでノードを用意しません。お金も節約できます。

```bash
kubectl version
kubectl get namespaces
kubectl get nodepools
kubectl get pods --all-namespaces
```

- `kubectl version`：`Server Version` が `v1.37.…` なら、クラスターと話せています
- `namespaces`：`default`・`kube-system` など、最初からある仕切りです。`kube-system` は Kubernetes 自身のものなので、さわりません
- `nodepools`：`general-purpose` が見えます
- `pods`：自分で管理するふつうの EKS なら、DNS やネットワークの部品の Pod がたくさん見えます。Auto Mode では、その多くがノードの中の機能か、AWS 側で動いています。そのため、Pod がとても少ないか、0 個です

コンソールでも見てみましょう。**EKS → クラスター → eks-basics** を開きます。

- **概要**：Kubernetes のバージョン、アップグレードポリシーが「標準」なこと
- **コンピューティング**：ノードプールと、（これから増える）ノード
- **リソース**：Kubernetes の中のものを、画面で見られます。これも、アクセスエントリがあるから見えます

### kubectl の基本の形

これから何度も使うので、形だけ覚えましょう。

| 形 | 例 | 意味 |
|---|---|---|
| `get 種類` | `kubectl get pods` | 一覧を見る |
| `describe 種類 名前` | `kubectl describe pod xxx` | くわしく見る。最後に Events（できごと）が出る |
| `logs Pod名` | `kubectl logs xxx` | コンテナのログを見る |
| `apply -f ファイル` | `kubectl apply -f manifests/…` | マニフェストの姿に合わせる |
| `delete -f ファイル` | `kubectl delete -f manifests/…` | そのファイルのものを消す |
| `exec Pod名 -- コマンド` | `kubectl exec xxx -- date` | コンテナの中でコマンドを動かす |

よく使うオプションは、`-n 名前空間`・`-o wide`（列を増やす）・`-o yaml`（全部見る）・`-w`（変化を見続ける。終わるときは Ctrl + C）です。

### 自分に何ができるかを聞く

権限で迷ったら、クラスターに直接聞けます。

```bash
kubectl auth whoami
kubectl auth can-i delete nodes
kubectl auth can-i create deployments --namespace default
```

1 つ目は「クラスターから見た、あなたの名前」です。アクセスエントリの ARN と、ロールを借りているときの名前が見えます。2 つ目と 3 つ目は、いまは `yes` と返ります。`AmazonEKSViewPolicy` だけの人なら、どちらも `no` です。

「Forbidden と出るが、何が足りないのかわからない」というときに、エラーを見ながら当てずっぽうで権限を足すのは危険です。`can-i` で **できること・できないことを確かめてから**、足りない分だけを足します。

---

## 7. 待ち時間に：apply すると、裏で何が起きるか

次の章で `kubectl apply` を何度も使います。その 1 行の裏で、係がどう働くかを知っておくと、止まったときに「どの係の所で止まったか」を考えられます。

1. **kubectl** が、YAML を読んで API サーバーに送る
2. **API サーバー** が、だれか（アクセスエントリ）、してよいか（権限）、書き方は正しいか（検査）を確かめ、**etcd**（エトセディー）という記録簿に書く。ここで `created` と返ってくる
3. **Deployment の係** が、新しい Deployment に気づき、ReplicaSet を作る
4. **ReplicaSet の係** が、「0 個しかない。2 個必要」と気づき、Pod を 2 つ作る。まだ、どこで動くかは決まっていない（`Pending`）
5. **スケジューラー** が、Pod の予約（requests）と条件を見て、置くノードを決める。置ける所がなければ、**Auto Mode の係** がノードを用意する
6. そのノードの **kubelet**（クーブレット）が、イメージを取り、コンテナを起動し、プローブで健康を見続ける
7. **Service の係** が、準備のできた Pod を名簿に載せる

大事なことが 2 つあります。

- **`created` は「受け付けました」であって、「動きました」ではない。** 2 の時点で返ってくるからです。動いたかどうかは、`kubectl rollout status` や `kubectl get pods` で、別に確かめます
- **係どうしは、直接話しません。** みんなが API サーバーの記録を見て、自分の仕事だけをします。だから、どれか 1 つが一時的に止まっても、戻ってきたときに続きから始められます

07 章で `describe` の Events を読むとき、左から 3 番目あたりの `From` という列に注目してください。`default-scheduler`・`kubelet`・`eks-auto-mode/compute` のように、**どの係が書いたか** がわかります。

---

## ✅ チェックリスト

- [ ] `EksBasicsClusterStack` のデプロイが終わった
- [ ] 最初に `kubectl get nodes` が断られ、アクセスエントリを作ったら通った
- [ ] `kubectl version` の Server Version が 1.37
- [ ] ノードが 0 台でも故障ではない理由を言える
- [ ] 今日の後片付けの時刻に、アラームをかけた

## 💡 考えてみよう

1. 新しくチームに入った人に、`mamezo` 名前空間の中を「見るだけ」できるようにしたいです。IAM の権限と、アクセスエントリの設定を、それぞれどうしますか。
2. 「管理者にも Secret を見せたくない」と言われました。`AmazonEKSViewPolicy` を選ぶと、なぜ役に立ちますか。
3. NAT ゲートウェイを 1 つにしました。本番で AZ ごとに 1 つ置くのは、なぜですか。

<details><summary>解答例</summary>

1. IAM では、`kubectl` の行き先を設定するための `eks:DescribeCluster` を許します。アクセスエントリは、その人のロールの ARN で作り、`AmazonEKSViewPolicy` を `type=namespace,namespaces=mamezo` の範囲で結びつけます。
2. `AmazonEKSViewPolicy` で見られるものには、Secret が入っていないからです。似た名前の `AmazonEKSAdminViewPolicy` は、Secret も見える強い権限なので、まちがえないようにします。
3. NAT ゲートウェイは 1 つの AZ の中にあります。その AZ が止まると、ほかの AZ のノードも外へ出られなくなります。AZ ごとに置けば、影響をその AZ だけにできます。AZ をまたぐデータ転送の料金も減ります。

</details>

## 📝 SAA 試験のポイント

- EKS に入るには「IAM で本人確認 → クラスター側で権限の確認」の 2 段。今の標準は **アクセスエントリ**。古い方法は `aws-auth` という ConfigMap
- EKS の Pod は VPC の IP アドレスを使う。サブネットの大きさを決めるときに考える
- プライベートサブネットから外へ出るには NAT ゲートウェイ。高可用性のためには AZ ごとに置く

---

[← 前章：事前準備とイメージ作り](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：Pod・Deployment・Service を動かそう →](04-workloads.md)
