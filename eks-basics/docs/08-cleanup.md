# 08. 後片付け（必ず実施）

[← 前章：わざと壊して直そう](07-troubleshoot.md) ｜ [目次](../README.md) ｜ [次へ：発展課題とトラブルシューティング →](09-next-steps.md)

---

## この章のゴール

- 正しい順番で全部消し、**時間課金を止める**
- Kubernetes が作った ALB と EBS が残っていないことを、自分で確かめる
- 「なぜこの順番なのか」を説明できる

---

> [!WARNING]
> **この章を最後まで終えるまで、課金は止まりません。** 全部残っていると、1 時間 およそ 46 円、1 日 およそ 1,100 円、1 か月で およそ 33,000 円です（東京・執筆時点・1 USD＝150 円）。かかる時間は 40〜50 分です。うち 15〜20 分は、削除が終わるのを待つ時間です。

> [!CAUTION]
> **先に `cdk destroy` を実行しないでください。** 順番をまちがえると、ALB や EBS だけが残ることがあります。

## なぜ順番が大切なのか

![後片付けの順番](../images/cleanup.svg)

この教材では、AWS のものを作った人が **2 人** います。

| 作った人 | 作ったもの | 消せる人 |
|---|---|---|
| CDK（CloudFormation） | VPC・NAT・クラスター・ロール・ロググループ・ECR | `cdk destroy` |
| **Kubernetes の係** | **ALB・ターゲットグループ・セキュリティグループ・EBS・ノード** | **クラスターの中の係** |

CDK は、Kubernetes の係が作ったもののことを知りません。先にクラスターを消すと、**消す係がいなくなります**。

- ALB が残ると、時間課金が続く。さらに、ALB が VPC の中に残るので、**VPC を消せず、`cdk destroy` が失敗する** ことがある
- EBS が残ると、容量の分の課金が、静かに続く

Auto Mode には「クラスターを消すとロードバランサーも消える」という説明もありますが、EKS の公式の削除手順では、**先に Kubernetes の側で消す** ことになっています。この教材でも、そうします。EBS のほうは、Auto Mode でも自動では消えません。

---

## 1. 途中でやめるとき

どの章でやめても、この章の手順を **上から順に** 行えば大丈夫です。作っていないものの行は `NotFound` と出るので、そのまま次へ進みます。

| やめた所 | 行うこと |
|---|---|
| 02 章まで | 6 節（ECR）と 7 節だけ |
| 03 章の途中・03 章が終わった所 | 5 節から |
| 04 章の途中から 07 章 | 2 節から全部 |

**続きを別の日にするとき** は、5 節まで行い、6 節（ECR のイメージ）は残しておきます。次の日は 03 章から始めます。イメージは作り直さなくてよく、30〜40 分で元の所まで戻れます。

- アクセスエントリ（03 章の 5 節）・Secret（04 章の 3-2）・Pod Identity の関連付け（05 章の 2-3）は、クラスターといっしょに消えるので、もう一度作ります
- 06 章を途中まで行った人は、`manifests/20-deployment.yaml` の `image:` を `:v1` に戻しておきます。`:v2` のままだと、06 章の「v1 から v2 へ」の更新が起きません
- ほかのマニフェストはそのまま使えます。この「ファイルさえあれば同じものを作り直せる」ことが、コードで管理する大きな利点です

---

## 2. 準備：行き先を確かめる

`load.py`・`watch.py`・`port-forward` が動いていたら、Ctrl + C で止めます。次に、`kubectl` の行き先を確かめます。

```bash
kubectl config current-context
```

**`eks-basics` と出ることを、必ず確かめてください。** ちがう名前なら、`kubectl config use-context eks-basics` で切り替えます。ほかのクラスターのものを消さないためです。

`kubectl` が `Unauthorized` になるときは、サインインが切れています。`aws sso login`（または `aws login`）をやり直します。

---

## 3. Kubernetes が作った AWS のものを消す

### 3-1. Ingress → ALB

```bash
kubectl delete ingress mamezo-web --namespace mamezo
```

1 分ほど、止まったように見えます。係が **ALB を消し終わるまで待っている** ので、途中で Ctrl + C を押さないでください。終わったら、残りの 2 つを消します。

```bash
kubectl delete ingressclass mamezo-alb
kubectl delete ingressclassparams mamezo-alb
```

**必ず Ingress から** 消します。先に `IngressClassParams`（仕様書）を消すと、係が ALB を消すときに困って、Ingress が消えなくなることがあります。`kubectl delete -f manifests/40-ingress.yaml` を使わないのは、ファイルの上から順（仕様書が先）に消そうとするからです。

### 3-2. PVC → EBS

ディスクを使っている Pod を先に止めてから、申込書（PVC）を消します。

```bash
kubectl delete deployment mamezo-notes --namespace mamezo
kubectl delete pvc mamezo-notes --namespace mamezo
kubectl get pv
```

`kubectl get pv` が `No resources found` になれば、EBS も消えています。まだ残っていたら、1 分待ってもう一度見ます。**`No resources found` を見るまで、先へ進まないでください。** 消えたら、StorageClass も消します。

```bash
kubectl delete storageclass mamezo-gp3
```

> [!NOTE]
> PVC が `Terminating` のまま消えないときは、まだ使っている Pod があります。`kubectl get pods --namespace mamezo` で `mamezo-notes` の Pod が消えるのを待ちます。

### 3-3. 本当に消えたかを、AWS の側で見る

ここが、この章でいちばん大切な確認です。

```bash
python tools/leftovers.py
```

たくさん `★` が出ますが、まだクラスターがあるので正常です。**いまは、次の 3 つだけ** を見ます。

- 「ロードバランサー（Ingress が作った ALB）」が **残りなし**
- 「ターゲットグループ」が **残りなし**
- 「EBS ボリューム」に **`mamezo-notes` の行がない**（「ノードのディスク」の行は、あってかまいません。ノードといっしょに消えます）

`？ 調べられませんでした` と出た項目は、「残りなし」では **ありません**。権限やサインインを確かめて、もう一度実行してください。

---

## 4. 残りの Kubernetes のものを消す

```bash
kubectl delete namespace mamezo
```

仕切りごと、中の Deployment・Service・ConfigMap・Secret・HPA が全部消えます。1 分ほどかかります。Namespace を最初に消さなかったのは、ALB と EBS が消えたことを、1 つずつ目で確かめるためです。

次に、アドオンを消します。07 章の 5-3 を行った人は、ログのアドオンから消します。

```bash
aws eks delete-addon --cluster-name eks-basics --addon-name amazon-cloudwatch-observability
aws eks wait addon-deleted --cluster-name eks-basics --addon-name amazon-cloudwatch-observability
```

行っていない人は `ResourceNotFoundException` と出ます。次へ進んでください。先に消すのは、**ログを送る係が動いたまま** だと、CDK がロググループを消したあとに、また作ってしまうことがあるからです。

```bash
aws eks delete-addon --cluster-name eks-basics --addon-name metrics-server
aws eks wait addon-deleted --cluster-name eks-basics --addon-name metrics-server
```

Pod がなくなったので、数分でノードも片付けられます。待たずに次へ進んでかまいません。

---

## 5. クラスターと VPC を消す（時間課金が止まる）

```bash
cd infra
npx cdk destroy EksBasicsClusterStack
```

`y` と答えます。**10〜20 分** かかります。クラスター・NAT ゲートウェイ・VPC・ロール・ロググループ・Parameter Store が消えます。

終わるまで、**PC を閉じないでください**。閉じても AWS の側では進みますが、失敗に気づけません。

### 失敗したとき

`DELETE_FAILED` と出たら、CloudFormation コンソールでスタック `EksBasicsClusterStack` の「イベント」を見ます。いちばん多いのは、**VPC やサブネットが消せない** というものです。中に、Kubernetes が作ったものが残っています。

1. EC2 コンソールの **ロードバランサー** を開く。`k8s-mamezo-…` という名前のものが残っていたら、選んで削除する
2. **ターゲットグループ** も同じように見て、`k8s-mamezo-…` を削除する
3. **セキュリティグループ** を見る。VPC が `eks-basics-vpc` で、`k8s-` や `eks-cluster-sg-eks-basics-` で始まるものが残っていたら削除する。「使用中」と言われたら、5 分待ってから試す
4. もう一度 `npx cdk destroy EksBasicsClusterStack` を実行する

消すときは、**VPC とタグ（`eks:eks-cluster-name` が `eks-basics`）** を見て、この教材のものだと確かめてください。

---

## 6. イメージの置き場を消す

続きを別の日にする人は、ここを飛ばし、`cd ..` で `eks-basics` フォルダに戻って 7 節へ進みます（イメージの保管は、月に数円の見込みです）。この節から始める人は、先に `cd infra` を実行してください。

```bash
npx cdk destroy EksBasicsImageStack
cd ..
```

中のイメージごと消えます。

---

## 7. 最後の確認

### 7-1. 道具で確かめる

```bash
python tools/leftovers.py
```

次のようになれば、全部消えています。

```text
残っているもの：0 件
調べられなかったもの：0 件
→ すべて片付いています。おつかれさまでした！
```

`★` が残っていたら、次の表で消します。

| 残っているもの | 消し方 |
|---|---|
| EKS クラスター | EKS コンソール → クラスター → 削除。「削除保護」が有効なら、先に無効にする |
| ノード（EC2） | ふつうはクラスターといっしょに消える。クラスターが残っていないか見る |
| ロードバランサー・ターゲットグループ | EC2 コンソールで削除する |
| **EBS ボリューム** | 道具に出た ID で `aws ec2 delete-volume --volume-id （ID）`。**中のデータは戻せない** ので、`mamezo-notes` のものだと確かめてから |
| NAT ゲートウェイ・Elastic IP・VPC | `cdk destroy` が途中で止まっている。5 節の「失敗したとき」へ |
| セキュリティグループ | EC2 コンソールで削除する（料金はかからない） |
| ロググループ | CloudWatch コンソールで削除する |
| ECR リポジトリ | 6 節を行う |

> [!IMPORTANT]
> EC2 コンソールの「ボリューム」や「インスタンス」に **何も出ないのを見て、安心しないでください**。EKS Auto Mode が作ったものは、既定では一覧に出ません（04 章）。`leftovers.py` は、見えないものも含めるように AWS に頼んでいます（`IncludeManagedResources`）。コンソールで見たいときは、EC2 ダッシュボードの「アカウントの属性」→「設定」→「マネージドリソースの表示（Managed resource visibility）」で、表示するように変えられます。

### 7-2. 手元を片付ける

`kubectl` の設定から、消したクラスターの行き先を取り除きます。

```bash
kubectl config unset current-context
kubectl config delete-context eks-basics
```

CloudShell のファイルも消します。CloudShell を開いて、次を実行します。

```bash
rm -r ~/mamezo ~/mamezo.tar.gz
```

Git で管理している人は、マニフェストのアカウント ID を見本に戻しておきます。

```bash
python tools/set_image.py --undo
```

最後に、サインアウトします。`aws configure sso` を使った人は `aws sso logout`、`aws login` を使った人は `aws logout` です。

### 7-3. 残るもの・残してよいもの

| もの | どうするか |
|---|---|
| 予算 `eks-basics-budget` | 残してよい。役に立つ |
| CDK の準備（`CDKToolkit` スタック） | ほかの教材でも使うので残す。S3 に小さなファイルが残り、月に数円以下 |
| サービスにリンクされたロール（`AWSServiceRoleForAmazonEKS` など） | AWS が自動で作ったもの。無料なので、そのままでよい |
| 手元の PC の `kubectl` | 残してよい |

### 7-4. 翌日、請求を見る

**次の日に** Billing and Cost Management の「Cost Explorer」か「請求書」を開きます。請求のデータは遅れて届くので、当日に見ても正しくありません。`Elastic Kubernetes Service`・`EC2`・`VPC`・`Elastic Load Balancing` の金額が、**昨日の分だけで止まっている** ことを確かめて、本当の終わりです。

### 7-5. 気づかずに残ると、いくらになるか

「小さいから、まあいいか」と思ったときのための表です（東京・執筆時点・1 USD＝150 円。30 日で計算）。

| 残ったもの | 1 か月の目安 | 気づきにくい理由 |
|---|---|---|
| EKS クラスター（標準サポート） | およそ 10,800 円 | Pod が 0 個なので「使っていない」と思ってしまう |
| EKS クラスター（延長サポートに入った） | およそ 64,800 円 | 版を上げないまま、時間がたった |
| ノード 1 台（c6a.large と管理料） | およそ 11,700 円 | EC2 コンソールの一覧に、既定では出ない |
| NAT ゲートウェイ（IPv4 アドレス込み） | およそ 7,200 円 | 何も通っていなくても、時間でかかる |
| ALB（IPv4 アドレス 2 個込み） | およそ 3,700 円 | 自分で作った覚えがない |
| EBS 1 GiB | 十数円 | 小さいので目に留まらない。大きいディスクだと、そのまま大きな金額になる |

共通しているのは、**「作った本人が、作ったことを覚えていない」** ことです。作ったものにタグを付ける、予算アラートを置く、月に 1 回だけ請求の内訳を見る。この 3 つの習慣で、ほとんどは見つけられます。

会社で、いくつものチームが 1 つのクラスターを使うときは、もう 1 つ問題があります。請求書には「EC2 いくら」としか出ないので、**どのチームがいくら使ったか** がわかりません。EKS には、Pod や名前空間ごとに費用を割り当てる機能（分割コスト配分データ）があります。Namespace をチームごとに分けておくと、ここでも役に立ちます。

---

## ✅ チェックリスト

- [ ] Ingress を消し、ALB が消えたことを確かめた
- [ ] PVC を消し、`kubectl get pv` が空になった
- [ ] `EksBasicsClusterStack` の削除が成功した
- [ ] `EksBasicsImageStack` も削除した（または、続きのために残した）
- [ ] `leftovers.py` が「残っているもの 0 件・調べられなかったもの 0 件」になった
- [ ] 明日、請求を見る予定を入れた

## 💡 考えてみよう

1. 急いでいて、Ingress も PVC も消さずに `cdk destroy` をしてしまいました。まず、何を確かめますか。
2. 会社のクラスターで、だれも使っていない EBS ボリュームが 30 個見つかりました。すぐに全部消してよいですか。
3. `reclaimPolicy: Retain` の StorageClass だったら、この章の手順はどう変わりますか。

<details><summary>解答例</summary>

1. `python tools/leftovers.py` を実行して、ロードバランサー・ターゲットグループ・EBS・スタックの状態を見ます。残っていれば、7-1 の表と「失敗したとき」の手順で、手で消します。クラスターがなくなっても、タグ（`eks:eks-cluster-name`）が残っているので見分けられます。
2. いけません。だれかがわざと残したデータかもしれません。タグ（どの PVC のものか）を見て持ち主に確かめ、必要ならスナップショットを取ってから消します。消したボリュームは戻せません。
3. PVC を消しても、EBS は残ります。PV も `Released` という状態で残ります。PV を `kubectl delete pv` で消し、さらに EBS を AWS の側で手で消す必要があります。大事なデータを守る設定は、片付けの手間と引きかえです。

</details>

## 📝 SAA 試験のポイント

- CloudFormation や CDK が消せるのは、**そのスタックが作ったものだけ**
- 使っていない EBS ボリュームや Elastic IP は、よくある「むだな費用」。Trusted Advisor や Compute Optimizer などで見つけられる
- タグを付けておくと、持ち主と費用を追いかけられる

---

[← 前章：わざと壊して直そう](07-troubleshoot.md) ｜ [目次](../README.md) ｜ [次へ：発展課題とトラブルシューティング →](09-next-steps.md)
