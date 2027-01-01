# 04. Pod・Deployment・Service を動かそう

[← 前章：クラスターを作って入ろう](03-cluster.md) ｜ [目次](../README.md) ｜ [次へ：公開と権限（ALB・Pod Identity・EBS） →](05-expose-identity.md)

---

## この章のゴール

- Namespace・ConfigMap・Secret・Deployment・Service を、自分の手で作れる
- Pod を消しても戻ってくる「自動復旧」を見て、しくみを説明できる
- Secret の base64 が **暗号化ではない** ことを、自分で確かめられる

---

> [!WARNING]
> この章で最初の Pod を作ると、**ノード（EC2）の課金が始まります**（1 台で 1 時間 およそ 16 円）。クラスターなどと合わせて、1 時間 およそ 41 円です。

## 1. 準備：マニフェストを自分用にする

マニフェストには、イメージの住所が書いてあります。見本のアカウント ID（`123456789012`）を、自分のものに書きかえます。`eks-basics` フォルダで、仮想環境に入ったまま実行します。

```bash
python tools/set_image.py
```

```text
  書きかえ: 05-single-pod.yaml
  書きかえ: 20-deployment.yaml
  …
10 個のファイルを書きかえました。
```

> [!NOTE]
> この教材を Git で管理している人は、コミットの前に `python tools/set_image.py --undo` で見本に戻しましょう。アカウント ID は秘密の鍵ではありませんが、わざわざ公開するものでもありません。

### 仕切り（Namespace）を作る

```bash
kubectl apply -f manifests/00-namespace.yaml
kubectl config set-context --current --namespace=mamezo
```

**Namespace**（名前空間）は、クラスターの中の仕切りです。名前の重なりを防いだり、「このチームはこの仕切りの中だけ」と権限を分けたり、まとめて消したりできます。

2 行目は、`kubectl` の「いつもの仕切り」を `mamezo` にする設定です。これで、毎回 `-n mamezo` と書かなくてすみます。**この先のコマンドは、この設定をした前提で書いてあります。**

> [!NOTE]
> Namespace は整理のための仕切りで、**壁ではありません**。何も設定しなければ、ちがう仕切りの Pod どうしも通信できます。通信を分けるには NetworkPolicy が、しっかり分けるには別のクラスターや別のアカウントがいります。

---

## 2. Pod を 1 つだけ動かす

まず、Kubernetes のいちばん小さい単位、**Pod** をじかに作ります。

```bash
kubectl apply -f manifests/05-single-pod.yaml
kubectl get pods -w
```

```text
NAME     READY   STATUS              RESTARTS   AGE
hitori   0/1     Pending             0          2s
hitori   0/1     Pending             0          35s
hitori   0/1     ContainerCreating   0          48s
hitori   1/1     Running             0          62s
```

最初の 1 分ほど、`Pending`（置き場所待ち）が続きます。ノードが 0 台なので、Auto Mode が、いま EC2 を用意しているからです。`Running` になったら、Ctrl + C で見るのをやめます。

何が起きたかは、**Events**（できごとの記録）に残っています。

```bash
kubectl describe pod hitori
```

いちばん下の `Events:` に、次のような流れが読めるはずです（言葉は少しちがうことがあります）。

| できごと | 意味 |
|---|---|
| `FailedScheduling` … no nodes available | 置けるノードがない |
| `Nominated` … Pod should schedule on … | Auto Mode が「このノードを作ろう」と決めた |
| `Scheduled` | 置くノードが決まった |
| `Pulling`・`Pulled` | ECR からイメージを取った |
| `Created`・`Started` | コンテナが動き始めた |

`FailedScheduling` と出ても、あとに `Scheduled` があれば問題ありません。ノードも見てみます。

```bash
kubectl get nodes -L node.kubernetes.io/instance-type,topology.kubernetes.io/zone
```

`c6a.large` のような EC2 の種類と、置かれた AZ が見えます。

> [!NOTE]
> EC2 コンソールの「インスタンス」を開いても、このノードは **見えないことがあります**。AWS のサービスが管理する EC2（マネージドインスタンス）は、既定で一覧に出ないからです。**見えなくても、料金はかかっています。** EKS コンソールの「コンピューティング」タブか、上のコマンドで見てください。08 章の確認の道具は、見えないものも含めて調べるように作ってあります。

### Pod を消してみる

```bash
kubectl delete pod hitori
kubectl get pods
```

```text
No resources found in mamezo namespace.
```

消えたきり、戻ってきません。「Pod を 1 つ作って」というお願いは済んでいて、「**いつも** 1 つ動いていてほしい」とは、だれも言っていないからです。**本番で Pod をじかに作ることは、ほとんどありません。** 次の Deployment を使います。

---

## 3. 設定と秘密を用意する

Deployment は、ConfigMap と Secret から設定を受け取ります。先にそちらを作ります。

![設定と秘密を、イメージの外に出す](../images/config-secret.svg)

### 3-1. ConfigMap

```yaml
data:
  SEASON: spring # spring か summer
  GREETING: いらっしゃいませ
  AWS_REGION: ap-northeast-1
  TODAY_PARAM: /eks-basics/today # 「本日のおすすめ」が入っている Parameter Store の名前
```

**ConfigMap** は、秘密ではない設定を入れる部品です。イメージの外に置くので、季節を変えるだけならイメージを作り直さずにすみます。同じイメージを、検証用と本番用で使い分けることもできます。

```bash
kubectl apply -f manifests/10-configmap.yaml
kubectl apply -f manifests/15-serviceaccount.yaml
```

2 つ目の **ServiceAccount** は、Pod の身分証です。いまは名前だけの部品ですが、05 章で IAM ロールと結びつけます。

### 3-2. Secret

店員用のページの合言葉は、**Secret** に入れます。Secret はファイルにせず、コマンドで作ります。ファイルにすると、うっかり Git に入れて公開してしまうからです。

```bash
kubectl create secret generic mamezo-secret --from-literal=STAFF_KEY=daifuku-10
```

`daifuku-10` は練習用です。好きな言葉に変えてかまいませんが、**ふだん使っているパスワードは使わないでください**。

### 3-3. base64 は暗号化ではない

作った Secret を見てみます。

```bash
kubectl get secret mamezo-secret -o yaml
```

```yaml
data:
  STAFF_KEY: ZGFpZnVrdS0xMA==
```

`daifuku-10` は見えません。守られているように見えます。では、次を実行してください。

```bash
python -c "import base64; print(base64.b64decode('ZGFpZnVrdS0xMA==').decode())"
```

```text
daifuku-10
```

**鍵もパスワードもなしに、元に戻りました。** これは base64 という「文字の書き方の変換」で、暗号化ではありません。どんなデータでも文字で書けるようにするためのものです。

では、Secret は何の役に立つのでしょうか。

| 守り方 | EKS ではどうなっているか |
|---|---|
| 保存するときの暗号化 | 1.28 以上の EKS では、Kubernetes のデータ全部が既定で暗号化されて保存される |
| **読める人をしぼる** | 自分で決める。`AmazonEKSViewPolicy` では Secret が見えない（03 章） |
| ConfigMap と分けて扱う | 種類がちがうので、権限を別々に決められる |

つまり、Secret を守るのは **「だれが読めるか」をしぼること** です。上のコマンドの結果を、画面共有やチャットで見せたら、合言葉を見せたのと同じです。

> [!TIP]
> 本物のパスワードは、AWS Secrets Manager に置き、Pod Identity の権限でアプリが直接読む方法もよく使われます。だれが読んだかの記録や、自動の変更（ローテーション）ができます。Secrets Manager の使い方は、[KMS と Secrets Manager の教材](../../kms-secrets-basics/README.md) で学べます。

---

## 4. Deployment で動かす

`manifests/20-deployment.yaml` を開き、番号に合わせて読みます。

| 番号 | 書いてあること | 意味 |
|---|---|---|
| ① | `replicas: 2` | Pod を 2 つ動かす |
| ② | `selector.matchLabels` | `app: mamezo-web` というラベルの Pod を、自分のものとして数える |
| ③ | `maxSurge`・`maxUnavailable` | 更新のときの入れ替え方（06 章） |
| ④ | `template` | Pod のひな形。ECS のタスク定義に当たる |
| ⑤ | `serviceAccountName` | 使う身分証 |
| ⑥ | `securityContext` | root では動かさない |
| ⑦ | `envFrom` | ConfigMap と Secret の中身を、全部、環境変数にする |
| ⑧ | `fieldRef` | Pod の名前とノードの名前を、環境変数に入れてもらう（Downward API） |
| ⑨ | `resources` | 予約する CPU・メモリと、上限（06 章） |
| ⑩ | `…Probe` | 健康診断（06 章） |
| ⑪ | `preStop` | 止まる前に 15 秒待つ（06 章） |

②と④のラベルは、**必ず同じ** にします。ちがっていると「自分のものと数えられない Pod を作る Deployment」になってしまうので、Kubernetes が受け付けません。

⑧の下に `AWS_EC2_METADATA_DISABLED: "true"` があります。AWS の道具は、ほかに認証情報がないと、EC2 のロール（ノードのロール）を探しに行きます。Auto Mode のノードは、Pod からは届かない設定になっているので、探しても時間のむだです。最初から探さないようにしておきます。

では、動かします。

```bash
kubectl apply -f manifests/20-deployment.yaml
kubectl rollout status deployment/mamezo-web
kubectl get deployments,replicasets,pods -o wide
```

```text
deployment "mamezo-web" successfully rolled out
```

`kubectl get` では、3 種類のものが見えます。作ったのは Deployment 1 つなのに、ほかもできています。

![Deployment・ReplicaSet・Pod・Service のつながり](../images/workload.svg)

- **Deployment** は、「いまの版」のための **ReplicaSet** を作ります
- **ReplicaSet** は、Pod を決まった数に保ちます
- **Pod** の名前は `mamezo-web-（ReplicaSet の印）-（ばらばらな文字）` です

更新すると、Deployment は新しい版用に、もう 1 つ ReplicaSet を作ります。06 章の「巻き戻し」が速いのは、この形のおかげです。

ログも見ておきましょう。

```bash
kubectl logs deployment/mamezo-web
```

`{"event": "started", "pod": "mamezo-web-…"}` のような JSON が見えるはずです。

### 安全のための設定を、もう少しくわしく

⑥と、コンテナの側の `securityContext` は、飛ばされがちですが大切です。アプリに弱点があって乗っ取られたとき、**被害をコンテナの中で止める** ための設定だからです。

| 設定 | 意味 | ないとどうなるか |
|---|---|---|
| `runAsNonRoot: true` | root のイメージなら、起動を断る | 乗っ取られたとき、コンテナの中で何でもできる |
| `runAsUser: 10001` | この番号のユーザーで動かす | イメージの設定まかせになる |
| `allowPrivilegeEscalation: false` | あとから強い権限を得ることを禁じる | 弱点を使って、権限を上げられるおそれ |
| `capabilities.drop: ["ALL"]` | Linux の特別な力を全部外す | 使わない力が残る |
| `seccompProfile: RuntimeDefault` | 危ないシステムコールを止める | 止められない |

Kubernetes には、名前空間にラベルを付けて「この決まりを守らない Pod は受け付けない」とする **Pod Security Admission** というしくみもあります。この教材の `20-deployment.yaml` は、いちばんきびしい `restricted` に合わせて書いてあります。この章の 2 節の `hitori` や、07 章の `lab1`〜`lab7` は、短くするために省いています。

### マニフェストを書くときの助っ人

YAML は、字下げ（インデント）で意味が決まります。1 文字ずれただけで、別の意味になったり、エラーになったりします。まちがいを **適用する前に** 見つける方法を、3 つ覚えましょう。

```bash
kubectl explain deployment.spec.strategy
kubectl apply -f manifests/20-deployment.yaml --dry-run=server
kubectl diff -f manifests/20-deployment.yaml
```

- `explain` は、その場所に何が書けるかの説明書です。ブラウザで調べるより早いことがよくあります。クラスターの版に合った答えが返るのも、よい点です
- `--dry-run=server` は、API サーバーに検査だけしてもらいます。実際には変えません
- `diff` は、いまのクラスターと、ファイルとのちがいを見せます。`git diff` と同じ形です。何も出なければ、ちがいはありません

> [!NOTE]
> **Windows の PowerShell では**、`kubectl diff` が `exec: "diff": executable file not found` で止まることがあります。`kubectl` は、ちがいを調べる `diff` という別のコマンドを呼び出しますが、Windows には入っていないからです。Git for Windows を入れてある PC なら、次の 1 行で、このターミナルの間だけ使えるようになります（入れた場所がちがう人は、読みかえてください）。
>
> `$env:Path += ";C:\Program Files\Git\usr\bin"`
>
> Git がない PC では、`diff` は飛ばし、`--dry-run=server` だけを使ってください。この先の手順には影響しません。

とくに **`diff` を見てから `apply` する** 習慣は、本番の事故を大きく減らします。「1 行だけ変えたつもりが、ほかの人の変更まで戻してしまった」に、先に気づけるからです。

よくある書きまちがいも、先に見ておきます。

| まちがい | 起こること |
|---|---|
| タブ文字で字下げした | `found character that cannot start any token` で読めない。**空白 2 つずつ** にする |
| `value: true` と書いた（環境変数） | 型がちがうと断られる。環境変数は文字なので `"true"` と囲む |
| `image:` を `template` の外に書いた | `unknown field` と言われる。字下げの深さを見直す |
| `:` のあとの空白を忘れた | 名前と値に分かれず、エラーになる |

---

## 5. 自動復旧を見る

### 5-1. Pod を消す

ターミナルを **2 つ** 開きます。2 つ目でも、仮想環境に入り、`AWS_PROFILE` を使う人は設定してください。

**ターミナル A**（見張り役）

```bash
kubectl get pods -w
```

**ターミナル B**

```bash
kubectl get pods
kubectl delete pod （一覧から、Pod の名前を 1 つ写す）
```

A の画面を見てください。

```text
NAME                          READY   STATUS              RESTARTS   AGE
mamezo-web-6c9f7d8b5c-4kq2x   1/1     Running             0          3m
mamezo-web-6c9f7d8b5c-t8wzn   1/1     Running             0          3m
mamezo-web-6c9f7d8b5c-4kq2x   1/1     Terminating         0          3m
mamezo-web-6c9f7d8b5c-h2m9p   0/1     Pending             0          0s
mamezo-web-6c9f7d8b5c-h2m9p   0/1     ContainerCreating   0          0s
mamezo-web-6c9f7d8b5c-h2m9p   1/1     Running             0          4s
```

消した **その瞬間に、別の名前の Pod** が作られました。2 節の `hitori` とのちがいは、「いつも 2 つ」という姿を Deployment が覚えていることです。「直した」のではなく、**新しいものに取りかえた** ことにも注目してください。Pod は、名前を付けてかわいがるものではなく、いつでも取りかえられるものとして扱います。

消した Pod は、しばらく `Terminating`（終わりかけ）のままです。⑪の「15 秒待ってから止まる」が効いています。

### 5-2. 中のプログラムだけを止める

次は、Pod を消さずに、中のプログラムだけを止めます。

```bash
kubectl exec deployment/mamezo-web -- sh -c "kill 1"
kubectl get pods
```

少し待つと、片方の `RESTARTS` が `1` になります。**Pod の名前は変わっていません。**

| 起きたこと | だれが直すか | どう直すか |
|---|---|---|
| コンテナが止まった | ノードの係（kubelet） | 同じ Pod の中で、コンテナを起動し直す（`RESTARTS` が増える） |
| Pod が消えた | ReplicaSet | 新しい Pod を作る（名前が変わる） |
| ノードが壊れた | ReplicaSet と Auto Mode | 別のノードに Pod を作る。足りなければノードも作る |

3 段がまえで守られています。`RESTARTS` の数が増え続けていたら、「落ちては直されている」印です。07 章でくわしく調べます。

### 5-3. 調べるために、1 つだけ取り分ける

様子のおかしい Pod を見つけたとき、すぐに消すと、調べる材料も消えてしまいます。かといって、そのままではお客さんが困ります。ここで、**ラベルでつながっている** ことが役に立ちます。

Pod を 1 つ選んで、ラベルを書きかえます。

```bash
kubectl get pods --show-labels
kubectl label pod （Pod の名前） app=kakuri --overwrite
kubectl get pods --show-labels
```

Pod が **3 つ** になりました。

- ラベルを変えた Pod は、ReplicaSet から「自分のものではない」と見なされ、そのまま残る
- ReplicaSet は「1 つ足りない」と気づいて、新しい Pod を作る
- このあと作る Service も、`app: mamezo-web` の Pod だけを見るので、取り分けた Pod にはお客さんが来ない

お店は 2 つの Pod で続けながら、取り分けた Pod をゆっくり調べられます。これを「隔離（かくり）」と呼びます。攻撃を受けたかもしれないコンテナを調べるときにも使う、実際の方法です。

調べ終わったら、消します。だれのものでもないので、もう戻ってきません。

```bash
kubectl delete pod -l app=kakuri
```

---

## 6. Service で窓口を作る

Pod の IP アドレスを見てください。

```bash
kubectl get pods -o wide
```

さっき取りかえた Pod は、IP アドレスも変わっています。これでは、呼ぶ側が困ります。そこで、**変わらない窓口** の **Service** を作ります。

```bash
kubectl apply -f manifests/30-service.yaml
kubectl get service mamezo-web
kubectl get endpointslices -l kubernetes.io/service-name=mamezo-web
```

`endpointslices` に、いまの Pod 2 つの IP アドレスが並びます。Service は `selector: app: mamezo-web` のラベルを持つ **準備のできた Pod** を探し、この名簿をいつも新しくしています。ECS の「ターゲットグループに、タスクが自動で登録される」のと同じ役目です。

### クラスターの中から、名前で呼ぶ

Pod の中から、窓口の名前 `mamezo-web` で呼んでみます。何回か実行してください。

```bash
kubectl exec deployment/mamezo-web -- python -c "import urllib.request; print(urllib.request.urlopen('http://mamezo-web/whoami').read().decode())"
```

`pod` の名前が、実行するたびに変わることがあります。窓口が振り分けているからです。`mamezo-web` という名前は、クラスターの中の DNS が教えてくれます。ほかの名前空間から呼ぶときは `mamezo-web.mamezo` と、仕切りの名前を足します。

Service には種類（`type`）があります。

| 種類 | どこから使えるか |
|---|---|
| `ClusterIP`（既定・この教材） | クラスターの中だけ |
| `NodePort` | ノードの IP アドレスのポートから |
| `LoadBalancer` | 外から。AWS では NLB（Network Load Balancer）ができる（**時間課金**） |

Web サイトを公開するときは、Service は `ClusterIP` のままにして、前に Ingress（ALB）を置きます。05 章で行います。

---

## 7. ブラウザで見る

まだインターネットには公開していません。公開の前に、自分の PC からだけ見る方法があります。

**ターミナル A**（見張りは Ctrl + C で終わらせてから）

```bash
kubectl port-forward service/mamezo-web 8000:80
```

PC の 8000 番を、クラスターの中の窓口につなぐ「専用トンネル」です。動かしたまま、ブラウザで **<http://localhost:8000>** を開きます。

- 「春のお品書き」と「いらっしゃいませ」が出る → ConfigMap の値です
- いちばん下に、版・Pod・ノードの名前が出る → Downward API の値です
- **本日のおすすめ** は「読めませんでした：NoCredentialsError」と出る → **これで正しい姿です。** Pod に AWS の権限をまだ渡していません。05 章で直します

合言葉のページも試します。**ターミナル B** で実行し、`合言葉:` と聞かれたら、3-2 で決めた言葉を入れます（文字は画面に出ません）。

```bash
python tools/staff.py http://localhost:8000
```

`HTTP 200：あすの仕込み：…` と出れば、Secret が届いています。わざとちがう言葉を入れると、`HTTP 403` になります。

> [!NOTE]
> `port-forward` は、つないだときに **1 つの Pod を選んで**、そこへつなぎ続けます。窓口の振り分けは使いません。つないだ Pod が消えると、トンネルも切れます。開発中の確認のための道具で、お客さんに公開する方法ではありません。

---

## 8. 設定を変える：変えたのに、変わらない？

お店を夏にします。`manifests/10-configmap.yaml` の `SEASON: spring` を `SEASON: summer` に書きかえ、`GREETING` も好きな言葉にして、適用します。

```bash
kubectl apply -f manifests/10-configmap.yaml
```

`configured` と出ました。ブラウザを再読み込みしてください。**春のままです。**

ConfigMap は変わりました。でも、環境変数は **コンテナが起動するときに 1 回だけ** 入ります。動いている Pod には届きません。Pod を入れ替えます。

```bash
kubectl rollout restart deployment/mamezo-web
kubectl rollout status deployment/mamezo-web
```

Pod が 1 つずつ新しくなり、終わると `port-forward` は切れます（つないでいた Pod が消えたからです）。ターミナル A で `port-forward` をもう一度実行して、ブラウザを再読み込みすると、夏のお品書きになります。

> [!TIP]
> 本番では、ConfigMap の **名前に版を付け**（`mamezo-config-v2` など）、Deployment の側の名前も変える方法がよく使われます。「設定を変えたのに、Pod を入れ替え忘れた」がなくなり、巻き戻すと設定も戻るからです。`kubectl` に入っている **Kustomize** というしくみが、これを自動で行ってくれます。

確認が終わったら、`port-forward` は Ctrl + C で止めます。

---

## 9. Deployment のほかにもある、動かし方

この教材では Deployment を中心に使いますが、Kubernetes には、仕事の種類に合わせた係がほかにもいます。名前と使いどころだけ、知っておきましょう。

| 種類 | 何をする係か | 使いどころ | ECS でいうと |
|---|---|---|---|
| **Deployment** | 同じ Pod を決まった数だけ保つ。どれも見分けがつかない | Web サイト・API | サービス |
| **StatefulSet** | 名前とディスクを 1 つずつ決めて保つ。`db-0`・`db-1` のように順番に作る | 自分で動かすデータベース | ぴったりのものはない |
| **DaemonSet** | 全部のノードに 1 つずつ置く | ログ集め・監視（07 章で出てきます） | デーモンサービス |
| **Job** | 終わるまで動かす。失敗したら、やり直す | データの移し替え・集計 | `RunTask` |
| **CronJob** | 決まった時刻に Job を作る | 毎晩の集計・掃除 | EventBridge Scheduler＋`RunTask` |

選び方のこつは、**「終わる仕事か、終わらない仕事か」** を先に考えることです。終わる仕事を Deployment で動かすと、正しく終わったのに「止まった。起動し直さなければ」と思われて、いつまでもくり返します。`CrashLoopBackOff` なのにログが「完了しました」で終わっていたら、このまちがいを疑ってください。

---

## ✅ チェックリスト

- [ ] じかに作った Pod は消すと戻らず、Deployment の Pod は戻ってきた
- [ ] base64 の文字を、元の合言葉に戻せた
- [ ] Service の名前で、クラスターの中から呼べた
- [ ] ブラウザで、夏のお品書きが見えた
- [ ] 「本日のおすすめ」が読めない理由を説明できる

## 💡 考えてみよう

1. `replicas: 2` の Deployment があるとき、手で Pod を 1 つ増やしたくて、同じラベル（`app: mamezo-web`）の Pod をじかに作りました。何が起こると思いますか。
2. 同僚が「Secret を使っているから、マニフェストの YAML を Git に入れても安全です」と言いました。何と答えますか。
3. 動いている Pod の中に `kubectl exec` で入り、コードを直したら、不具合が直りました。なぜ、これで終わりにしてはいけないのでしょうか。

<details><summary>解答例</summary>

1. ReplicaSet は、ラベルで自分の Pod を数えます。じかに作った Pod も「自分のもの」と数えるので、「3 つある。1 つ多い」と判断して、1 つ消します。数を変えたいときは `replicas` を変えます。
2. 「YAML の中は base64 なので、だれでも元に戻せます。入れてはいけません」。Git の履歴にも残るので、入れてしまったら、消すだけでなく、その値を新しいものに変えます。
3. Pod が取りかえられると、直した内容は消えるからです。イメージは元のままなので、次の Pod はまた壊れた状態で生まれます。コードを直し、新しいタグのイメージを作り、Deployment を更新するのが正しい直し方です。

</details>

## 📝 SAA 試験のポイント

- 「コンテナが落ちたら自動で戻したい」→ ECS ならサービス、EKS なら Deployment
- パスワードの保管と **自動ローテーション** → Secrets Manager。Kubernetes の Secret だけでは、ローテーションはされない
- 設定をイメージに入れず、外（環境変数・Parameter Store など）から渡すのが、よい設計

---

[← 前章：クラスターを作って入ろう](03-cluster.md) ｜ [目次](../README.md) ｜ [次へ：公開と権限（ALB・Pod Identity・EBS） →](05-expose-identity.md)
