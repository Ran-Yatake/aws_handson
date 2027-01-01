# 05. 公開と権限（ALB・Pod Identity・EBS）

[← 前章：Pod・Deployment・Service を動かそう](04-workloads.md) ｜ [目次](../README.md) ｜ [次へ：更新・プローブ・オートスケール →](06-update-scale.md)

---

## この章のゴール

- Ingress を書いて、ALB でお店を公開できる
- EKS Pod Identity で、必要な分だけの AWS の権限を Pod に渡せる
- Pod が消えても残るディスク（EBS）を使い、**消し忘れの落とし穴** を知る

---

> [!WARNING]
> この章で、Kubernetes が **本物の ALB** と **本物の EBS ボリューム** を作ります。ALB は、パブリック IPv4 アドレスと合わせて 1 時間 およそ 5 円、1 日 およそ 120 円です。全体では 1 時間 およそ 46 円、1 日 およそ 1,100 円になります。
> この 2 つは **CDK のスタックに入りません**。クラスターより先に、Kubernetes の側で消す必要があります（08 章）。

## 1. Ingress で公開する

### 1-1. 3 つの部品

Kubernetes で HTTP の入口を表すのが **Ingress**（イングレス。「入口」の意味）です。Ingress はお願いを書いた紙にすぎません。それを読んで、本物のロードバランサーを作る **係** が別にいります。EKS Auto Mode には、ALB を作る係が最初から入っています。

![Ingress を 1 つ書くと、ALB ができる](../images/ingress-alb.svg)

`manifests/40-ingress.yaml` には、3 つの部品が入っています（`---` は、1 つのファイルに複数を書くときの区切りです）。

| 番号 | 種類 | 役目 | たとえると |
|---|---|---|---|
| ① | `IngressClassParams` | ALB の設定。インターネット向けか、社内向けかなど | 工事の仕様書 |
| ② | `IngressClass` | 「どの係に、どの仕様書で頼むか」 | 工事会社の名刺 |
| ③ | `Ingress` | 「`/` に来た人は、`mamezo-web` の窓口へ」 | 注文書 |

①は EKS Auto Mode だけの種類（`eks.amazonaws.com/v1`）です。インターネットの記事には、`elbv2.k8s.aws/v1beta1` や `ingress.k8s.aws/alb` と書かれたものがたくさんあります。それは、自分で入れる AWS Load Balancer Controller のための書き方です。Auto Mode の係は反応しません。**よく似ていて間違えやすい** ので、気をつけてください。

③の `annotations`（注釈）では、ALB のヘルスチェックの行き先を `/readyz` にしています。ALB と Kubernetes が、同じ基準で「準備ができたか」を見るようにするためです。

### 1-2. 作る

```bash
kubectl apply -f manifests/40-ingress.yaml
kubectl get ingress mamezo-web -w
```

1 分ほどで、`ADDRESS` に `k8s-mamezo-mamezowe-….ap-northeast-1.elb.amazonaws.com` のような名前が出ます。出たら Ctrl + C で止めます。

`ADDRESS` が出てから、本当に使えるようになるまで、さらに **2〜3 分** かかります。ALB の準備と、DNS の名前が広まるのを待つためです。待つ間に、何が起きたかを見ましょう。

```bash
kubectl describe ingress mamezo-web
```

`Events` に `SuccessfullyReconciled` が出ていれば、係の仕事は終わっています。EC2 コンソールの **ロードバランサー** も開いてみてください。自分では作っていない ALB が 1 つあります。**ターゲットグループ** を見ると、行き先は EC2 ではなく **Pod の IP アドレス**（`10.20.…:8000`）です。ALB は Pod にじかに送ります。

### 1-3. 開く

名前を変数に入れておきます。`（ALB の名前）` には、`ADDRESS` の値を写してください。

**Windows（PowerShell）**

```powershell
$SITE = "http://（ALB の名前）"
```

**Mac / Linux**

```bash
SITE=http://（ALB の名前）
```

変数は、**入れたターミナルの中だけ** で使えます。この章と 06 章では、ターミナル A と B の両方で使うので、両方で実行しておいてください。

ブラウザで、この URL を開きます。お店のページが、インターネットから見えました。何回か再読み込みすると、いちばん下の Pod の名前が変わります。

> [!IMPORTANT]
> - いまの入口は **HTTP（暗号化なし）** です。独自ドメインがなくても試せるようにするためです。`/staff` の合言葉を、この URL では **送らないでください**。本番では、ACM の証明書を `IngressClassParams` の `certificateARNs` に書いて、HTTPS にします。
> - だれでも見られます。自分だけにしたいときは、①の `spec` に `inboundCIDRs: ["（自分の IP アドレス）/32"]` を足して、もう一度 `apply` します。

### 1-4. お店を開けたまま、Pod を消す

04 章では、Pod が戻ってくる所を見ました。こんどは、**お客さんから見てどうなるか** を見ます。

**ターミナル A**

```bash
python tools/watch.py $SITE
```

1 秒ごとに、どの Pod が答えたかが出ます。動かしたまま、**ターミナル B** で Pod を 1 つ消します。

```bash
kubectl get pods
kubectl delete pod （Pod の名前を 1 つ）
```

A の画面で、消した Pod の名前がだんだん出なくなり、新しい Pod の名前が混ざり始めます。`NG` は出ないか、出ても 1〜2 回のはずです。**2 つ動かしておいたから** 止まらずにすみました。`replicas: 1` だったら、新しい Pod ができるまで、お店は閉まっていました。

Ctrl + C で終わらせると、集計が出ます。

### 1-5. 2 つの側から、同じものを見る

ALB が動かないときは、**Kubernetes の側** と **AWS の側** の両方を見られると、原因が早く見つかります。元気なときの姿を、いま見ておきましょう。

| 見たいこと | Kubernetes の側 | AWS の側（EC2 コンソール） |
|---|---|---|
| 入口はあるか | `kubectl get ingress` の `ADDRESS` | ロードバランサーの状態が「アクティブ」 |
| どこへ送るか | `kubectl get endpointslices` の IP アドレス | ターゲットグループの「ターゲット」の IP アドレス |
| 行き先は元気か | `kubectl get pods` の `READY` | ターゲットの「ヘルスステータス」が `Healthy` |
| 何が起きたか | `kubectl describe ingress` の Events | ターゲットの「ヘルスステータスの詳細」 |

同じ Pod の IP アドレスが、両方に並んでいるはずです。もし **Kubernetes の側だけ** 元気なら、ALB から Pod への道（セキュリティグループなど）を疑います。両方とも元気でないなら、アプリかプローブを疑います。

> [!NOTE]
> この教材の ALB は、AWS コンソールの画面からも設定を変えられます。でも、**変えないでください**。係が「あるべき姿とちがう」と気づいて、元に戻してしまうことがあるからです。Kubernetes が作ったものは、マニフェストの側で直します。

### 1-6. お店が増えたら：ALB は分け合える

Ingress を 1 つ作るたびに ALB が 1 つできると、サービスが 10 個で、毎月 10 個分の ALB の料金がかかります。分け合う方法が 2 つあります。

1. **1 つの Ingress に、行き先を並べる**

   ```yaml
   rules:
     - http:
         paths:
           - path: /order
             pathType: Prefix
             backend: { service: { name: mamezo-order, port: { name: http } } }
           - path: /
             pathType: Prefix
             backend: { service: { name: mamezo-web, port: { name: http } } }
   ```

2. **いくつもの Ingress を、1 つの ALB にまとめる**：`IngressClassParams` の `group.name` に、グループの名前を書きます。チームごとに Ingress を分けたまま、ALB は 1 つにできます

料金は下がりますが、ALB が止まったり、設定をまちがえたりしたときに、**全部のお店が影響を受けます**。大切なサービスは分けておく、という考え方も必要です。

### 1-7. 本番なら：HTTPS にする

この教材では行いませんが、流れを知っておきましょう。独自ドメインが必要です。

1. ACM（AWS Certificate Manager）で、ドメインの証明書を作る。東京リージョンの ALB で使うので、証明書も **東京リージョン** に作る
2. `IngressClassParams` の `spec` に、証明書の ARN を書く

   ```yaml
   spec:
     scheme: internet-facing
     certificateARNs:
       - arn:aws:acm:ap-northeast-1:123456789012:certificate/（証明書の ID）
   ```

3. Ingress の `annotations` で、受け付けるポートと、HTTP で来た人を HTTPS へ案内する設定を足す

   ```yaml
   alb.ingress.kubernetes.io/listen-ports: '[{"HTTP": 80}, {"HTTPS": 443}]'
   alb.ingress.kubernetes.io/ssl-redirect: "443"
   ```

4. Route 53 で、ドメインの名前を ALB に向ける

**アプリも Service も、1 文字も変わりません。** 暗号化の仕事を ALB が引き受け、Pod へは今までどおり 8000 番で送るからです。入口の仕事をアプリから分けておくと、こういう変更が楽になります。証明書の更新も、ACM が自動で行います。

> [!TIP]
> 消して作り直すたびに、ALB の名前（`….elb.amazonaws.com`）は変わります。お客さんに教えるのは、いつも自分のドメインの名前にしておき、裏の ALB は取りかえられるようにします。Service が Pod の前で果たしている役目と、同じ考え方です。

---

## 2. Pod Identity で、AWS の権限を渡す

お店のページの「本日のおすすめ」は、まだ読めていません。Parameter Store を読む権限が、Pod にないからです。

### 2-1. やってはいけない 2 つの方法

- **アクセスキーを Secret に入れる**：もれたら、気づくまで使われ続けます。入れ替えも手作業です
- **ノードのロールに権限を足す**：そのノードで動く、関係のない Pod まで使えるおそれがあります

ECS では、タスクロールを使いました。EKS で同じことをするのが **EKS Pod Identity** です。

![EKS Pod Identity](../images/pod-identity.svg)

「この名前空間の、この ServiceAccount の Pod には、このロールを貸す」という **関連付け** を、EKS に登録します。Pod には、自動で切れる一時的な認証情報が届きます。

### 2-2. ロールを確かめる

ロールは、03 章の CDK（⑦）で作ってあります。中身を見ましょう。

```bash
aws iam get-role --role-name eks-basics-pod-role --query Role.AssumeRolePolicyDocument
```

見る所は 2 つです。

- `Principal` が `pods.eks.amazonaws.com`：貸す相手は EKS Pod Identity
- `Condition`：クラスター・名前空間・ServiceAccount の 3 つが合うときだけ。まちがって別の Pod に結びつけても、借りられません

### 2-3. 関連付けを作る

ロールの ARN を変数に入れます。

**Windows（PowerShell）**

```powershell
$ROLE = aws iam get-role --role-name eks-basics-pod-role --query Role.Arn --output text
```

**Mac / Linux**

```bash
ROLE=$(aws iam get-role --role-name eks-basics-pod-role --query Role.Arn --output text)
```

どちらのターミナルでも、次は同じです。

```bash
aws eks create-pod-identity-association --cluster-name eks-basics --namespace mamezo --service-account mamezo-web --role-arn $ROLE
```

10 秒ほど待ってから、Pod を入れ替えます。認証情報の受け取り口は、**Pod が生まれるとき** に付けられるからです。

```bash
kubectl rollout restart deployment/mamezo-web
kubectl rollout status deployment/mamezo-web
```

ブラウザを再読み込みしてください。「**まめぞう大福（焼き印つき）**」と出れば成功です。

### 2-4. 何が変わったのか

新しい Pod を、くわしく見ます。

```bash
kubectl describe pod -l app=mamezo-web
```

`Environment:` に、マニフェストには書いていない `AWS_CONTAINER_CREDENTIALS_FULL_URI` と `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` が増えています。AWS の道具（`boto3`）は、これを見て、ノードの上の係（Pod Identity エージェント）に一時的な認証情報をもらいに行きます。**アプリのコードは 1 行も変えていません。**

Pod から見た「自分」を確かめます。

```bash
kubectl exec deployment/mamezo-web -- python -c "import boto3; print(boto3.client('sts').get_caller_identity()['Arn'])"
```

`assumed-role/eks-basics-pod-role/…` と出ます。ノードのロールでも、あなたでもありません。

### 2-5. 最小権限を確かめる

できないことも、確かめておきます。Parameter Store の **一覧** を見ようとしてみます。

```bash
kubectl exec deployment/mamezo-web -- python -c "import boto3; print(boto3.client('ssm').describe_parameters())"
```

長いエラーの最後に `AccessDeniedException` と出れば、正しい姿です。許したのは「決めた 1 つを読む」ことだけだからです。アプリが乗っ取られても、広がる被害をここで止められます。

> [!NOTE]
> **IRSA との関係**：少し前からある「IAM Roles for Service Accounts（IRSA）」も、同じ目的のしくみです。クラスターごとに OIDC の設定と、ロールの信頼ポリシーの書きかえがいります。Pod Identity は、関連付けを登録するだけで、同じロールをいくつものクラスターで使い回せます。Fargate の Pod のように Pod Identity が使えない所では、今も IRSA を使います。古い記事の多くは IRSA で書かれています。

---

## 3. Pod が消えても残るディスク

### 3-1. 申込書と、作る係

コンテナの中に書いたファイルは、コンテナが新しくなると消えます。残したいデータがあるときは、外にディスクを用意します。

`manifests/50-notes-ebs.yaml` の部品は、3 つです。

| 番号 | 種類 | 役目 |
|---|---|---|
| ① | `StorageClass` | どんなディスクを作るか（gp3・暗号化あり） |
| ② | `PersistentVolumeClaim`（PVC） | 「1 GiB ください」という申込書 |
| ③ | `Deployment` | 起動するたびに、ディスクのメモ帳へ 1 行書く |

①の大切な設定は、2 つです。

- `volumeBindingMode: WaitForFirstConsumer`：使う Pod が決まるまで、作るのを待つ。EBS は **1 つの AZ の中だけ** で使えるので、Pod と同じ AZ に作る必要があるからです
- `reclaimPolicy: Delete`：PVC を消したら、EBS も消す。大事なデータなら `Retain`（残す）にします

### 3-2. 動かす

```bash
kubectl apply -f manifests/50-notes-ebs.yaml
kubectl get pods,pvc -w
```

Pod が `Running`、PVC が `Bound` になったら、Ctrl + C で止めます。EBS の用意に 30 秒ほどかかります。

```bash
kubectl logs deployment/mamezo-notes
```

```text
Fri Jan  1 05:10:22 UTC 2027 mamezo-notes-7d9c8f6b5-abcde が起動しました
```

Pod を消して、新しい Pod のログを見ます。

```bash
kubectl delete pod -l app=mamezo-notes
kubectl rollout status deployment/mamezo-notes
kubectl logs deployment/mamezo-notes
```

**2 行に増えました。** 1 行目は、もういない前の Pod が書いたものです。Pod は取りかえられても、ディスクは引きつがれました。

### 3-3. 本物の EBS を見る

```bash
kubectl get pv
```

`PersistentVolume`（PV）は、申込書に対して **実際に用意されたディスク** です。その裏に、本物の EBS ボリュームがあります。

> [!CAUTION]
> ここが、この教材でいちばん大切な落とし穴です。
> この EBS を作ったのは **Kubernetes** で、CDK ではありません。PVC を消さずに `cdk destroy` でクラスターを消すと、**EBS を消す係もいっしょにいなくなり、ボリュームだけが残って課金され続けます**。EKS Auto Mode の公式の説明でも、ノードは消えるが、PVC で作った EBS は自動では消えない、とされています。
> 1 GiB なら月に十数円ですが、500 GiB のデータベースで同じことをすると、月に数千円が、だれにも気づかれずにかかります。

> [!NOTE]
> EBS は、1 度に 1 台のノードにしか付けられません。この Deployment を `replicas: 3` にしても、うまくいきません。複数の Pod で同じファイルを使うなら、EFS や S3 を選びます。データベースを動かすなら、StatefulSet という種類を使う方法もありますが、AWS では **RDS や DynamoDB にまかせる** ほうが、ふつうは楽で安全です。

---

## ✅ チェックリスト

- [ ] ALB の URL で、お店のページが見えた
- [ ] `watch.py` を動かしたまま Pod を消しても、お店が開いていた
- [ ] 「本日のおすすめ」が読めるようになった
- [ ] 許していない操作が `AccessDeniedException` になった
- [ ] Pod を消しても、メモ帳の 1 行目が残っていた
- [ ] ALB と EBS を作ったのは CDK ではない、と説明できる

## 💡 考えてみよう

1. Ingress を消さずに `cdk destroy` を実行すると、VPC の削除で失敗することがあります。なぜでしょうか。
2. 注文を処理する新しいアプリ `mamezo-order` を、同じクラスターに足します。SQS を読む権限がいります。Pod Identity では、何をいくつ作りますか。
3. ヘルスチェックの行き先を `/` にすると、どんな困ったことが起こりそうですか。`/` が Parameter Store を読むことを思い出してください。

<details><summary>解答例</summary>

1. Kubernetes が作った ALB（とそのネットワークインターフェイスやセキュリティグループ）が VPC の中に残っていると、VPC を消せないからです。CDK は ALB のことを知らないので、消してくれません。
2. ServiceAccount を 1 つ（`mamezo-order`）、SQS を読むだけの IAM ロールを 1 つ、関連付けを 1 つ作ります。`mamezo-web` のロールに SQS の権限を足すと、Web のほうも注文を読めてしまいます。
3. Parameter Store の調子が悪くなると、`/` が遅くなります。全部の Pod が「不健康」と判断されて、お店全体が止まるおそれがあります。ヘルスチェックは、自分だけで答えられる軽いものにします。

</details>

## 📝 SAA 試験のポイント

- 「EKS の Pod に、最小権限で AWS へのアクセスを」→ **EKS Pod Identity**、または IRSA。ノードのロールに足すのは不正解になりやすい
- EBS は 1 つの AZ の中だけ。複数の AZ の Pod で共有するなら **EFS**
- HTTP のパスで振り分けるなら ALB（Ingress）、TCP/UDP や固定 IP なら NLB（Service の `LoadBalancer`）

---

[← 前章：Pod・Deployment・Service を動かそう](04-workloads.md) ｜ [目次](../README.md) ｜ [次へ：更新・プローブ・オートスケール →](06-update-scale.md)
