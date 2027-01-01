# 06. 更新・プローブ・オートスケール

[← 前章：公開と権限（ALB・Pod Identity・EBS）](05-expose-identity.md) ｜ [目次](../README.md) ｜ [次へ：わざと壊して直そう →](07-troubleshoot.md)

---

## この章のゴール

- お店を閉めずに v2 へ更新し、すぐに巻き戻せる
- 3 つのプローブのちがいを、わざと失敗させて説明できる
- requests と limits を決める考え方がわかる
- HPA で、混んだときに Pod が増えるようすを見る

---

> [!WARNING]
> クラスター・ノード・NAT・ALB の時間課金が続いています（1 時間 およそ 46 円、1 日 およそ 1,100 円）。この章の負荷の実験で、ノードが 2 台に増えると、1 時間 およそ 63 円になります。

この章では、05 章で作った変数 `SITE`（ALB の URL）を使います。変数はターミナルごとに別なので、**ターミナル A と B の両方** に入っているか、`echo $SITE` で確かめてください。何も出ないときは、05 章の 1-3 をもう一度行います。

## 1. ローリング更新

### 1-1. しくみ

![ローリング更新](../images/rolling-update.svg)

新しい版の Pod を 1 つ作り、準備ができたら古い Pod を 1 つ止める、をくり返します。入れ替えの速さは、`20-deployment.yaml` の③で決めています。

- `maxSurge: 1`：決めた数より 1 つまで多く作ってよい
- `maxUnavailable: 0`：動いている数を、決めた数より減らさない

ECS のサービスの「最大ヘルス率・最小ヘルス率」と同じ考え方です。

### 1-2. v2 へ更新する

**ターミナル A** で見張りを始めます。

```bash
python tools/watch.py $SITE
```

`manifests/20-deployment.yaml` の `image:` の最後を `:v1` から `:v2` に書きかえ、**ターミナル B** で適用します。

```bash
kubectl apply -f manifests/20-deployment.yaml
kubectl rollout status deployment/mamezo-web
```

A の画面で、`v1` の中に `v2` が混ざり、やがて `v2` だけになります。1〜2 分かかります。ブラウザを再読み込みすると、「スタンプカード」の案内が増えています。

`v1` と `v2` が **同時に動く時間がある** ことに注目してください。データベースの形を変えるような更新では、「古い版が動いていても困らない」順番で進める必要があります。

### 1-3. 止まるときの作法

`NG` が出なかった（または、ほとんど出なかった）のは、偶然ではありません。Pod を止めるとき、2 つのことが **同時に** 始まります。

1. Service や ALB の名簿から、その Pod を外す（全体に伝わるまで、数秒〜十数秒）
2. Pod に「終わって」の合図（SIGTERM）を送る

2 が先に済むと、まだ名簿に載っている「もういない Pod」へ、お客さんが案内されてしまいます。そこで⑪の `preStop` で **15 秒待ってから** 合図を送っています。アプリは合図を受けたら、受付中の仕事を終えて止まります（`server.py` の⑤）。

> [!NOTE]
> さらに確実にするには、「ALB のヘルスチェックに通るまで、Pod を準備完了と数えない」**Pod readiness gate** というしくみがあります。ALB の側の準備と、Kubernetes の側の準備のずれをなくします。本番で使うときは、公式ドキュメントで Auto Mode での設定のしかたを確かめてください。

### 1-4. 巻き戻す

「スタンプカードは来週からだった！」ということにします。A の見張りは続けたまま、B で実行します。

```bash
kubectl rollout history deployment/mamezo-web
kubectl rollout undo deployment/mamezo-web
kubectl rollout status deployment/mamezo-web
kubectl get replicasets -l app=mamezo-web
```

`v1` に戻りました。`replicasets` を見ると、v1 用と v2 用などが残っていて、数（`DESIRED`）だけが変わっています。前の版の ReplicaSet を取っておき、**数を戻すだけ** なので速いのです（既定で 10 個前まで残ります）。

ここで、手元の `20-deployment.yaml` を見てください。`:v2` のままです。**ファイルと、クラスターの中身が、ずれました。** だれかが次に `apply` すると、知らないうちに v2 になります。

> [!IMPORTANT]
> `rollout undo` は、火事を消すための道具です。消えたら、**必ずファイルも直します**。「ファイルが正しい姿」という約束を守り続けるしくみが **GitOps** です。Git の中身とクラスターのずれを、Argo CD などの道具が見張ります。

### 1-5. 壊れた版を出したら

ファイルの `image:` を、存在しない `:v9` にして適用してみます。

```bash
kubectl apply -f manifests/20-deployment.yaml
kubectl get pods
```

`ErrImagePull` や `ImagePullBackOff` の Pod が 1 つ増えます。でも、**v1 の Pod は 2 つとも動いたまま** です。A の見張りにも `NG` は出ません。`maxUnavailable: 0` なので、新しい版の準備ができるまで、古い版を止めないからです。

```bash
kubectl rollout status deployment/mamezo-web --timeout=30s
```

30 秒待って「時間切れ」のエラーになります。CI/CD では、このコマンドの結果で「失敗した」と判断できます。

> [!NOTE]
> ECS には、失敗を見つけて **自動で** 巻き戻す「デプロイサーキットブレーカー」がありました。Kubernetes の Deployment は、止まるだけで、自動では巻き戻しません。自動にしたいときは、CI/CD の側で `rollout status` を見て `undo` するか、Argo Rollouts などの道具を足します。

ファイルを **`:v2`** に直して適用し、正しい姿に戻します。

```bash
kubectl apply -f manifests/20-deployment.yaml
kubectl rollout status deployment/mamezo-web
```

これで、ファイルもクラスターも v2 でそろいました。A の見張りは Ctrl + C で止めてかまいません。

### 1-6. 更新のしかたは、ほかにもある

ローリング更新は、いちばん手軽な方法です。ほかの方法と、得意・不得意を比べておきます。

| 方法 | どう入れ替えるか | よい所 | 困る所 |
|---|---|---|---|
| **ローリング更新** | 少しずつ取りかえる | 余分なサーバーがほとんどいらない | 新旧が混ざる時間がある |
| **Recreate** | 全部止めてから、新しいものを動かす | 新旧が混ざらない | その間、お店が閉まる |
| **ブルー/グリーン** | 新しい一式を横に用意し、入口を一度に切り替える | 切り替えも、戻すのも一瞬 | しばらく 2 倍のサーバーがいる |
| **カナリア** | まず 5% のお客さんだけ、新しい版へ | 不具合の影響を小さくできる | しくみと、見張る数字の用意がいる |

Deployment だけでできるのは、上の 2 つです。05 章の EBS を使う `mamezo-notes` は、`Recreate` にしてありました。1 台にしか付けられないディスクを、新旧の Pod が取り合わないようにするためです。下の 2 つは、ALB の重み付けや、Argo Rollouts などの道具と組み合わせて作ります。

---

## 2. プローブ：3 種類の健康診断

`20-deployment.yaml` の⑩に、3 つのプローブがあります。見る目的も、失敗したときに起こることもちがいます。

| プローブ | 聞いていること | 失敗すると | この教材の設定 |
|---|---|---|---|
| `startupProbe` | 起動は終わった？ | 終わるまで、ほかの 2 つを待たせる。時間切れなら起動し直す | 2 秒ごと・30 回まで（60 秒） |
| `readinessProbe` | お客さんを受けられる？ | **名簿から外す**。コンテナはそのまま | 5 秒ごと・2 回続けて失敗 |
| `livenessProbe` | 生きている？ | **コンテナを起動し直す** | 10 秒ごと・3 回続けて失敗 |

ECS の ALB のヘルスチェックは、失敗するとタスクごと取りかえました。Kubernetes では「休ませる」と「取りかえる」を分けられます。

### 2-1. readiness を失敗させる

アプリには、実験用のスイッチが付いています。`/tmp/not-ready` というファイルがあると、`/readyz` が「準備中」を返します。

Pod の名前を 1 つ選んで、スイッチを入れます。

```bash
kubectl get pods -l app=mamezo-web
kubectl exec （Pod の名前） -- touch /tmp/not-ready
kubectl get pods -l app=mamezo-web -w
```

10 秒ほどで、その Pod が `READY 0/1` になります。`STATUS` は `Running` のまま、`RESTARTS` も増えません。別のターミナルで名簿を見ます。

```bash
kubectl describe service mamezo-web
```

`Endpoints:` の IP アドレスが 1 つに減っています。**動いているけれど、お客さんは案内されない** 状態です。起動直後の準備中や、一時的に混みすぎたときに役立ちます。スイッチを切ると、元に戻ります。

```bash
kubectl exec （同じ Pod の名前） -- rm /tmp/not-ready
```

### 2-2. liveness を失敗させる

こんどは `/tmp/broken` です。「動いているように見えるが、固まっている」状態のまねをします。

```bash
kubectl exec （Pod の名前） -- touch /tmp/broken
kubectl get pods -l app=mamezo-web -w
```

30〜60 秒ほどで、`RESTARTS` が `1` になります。起動し直すと、コンテナの中のファイルは最初の状態に戻るので、スイッチも消え、自然に治りました。理由は Events に残っています。

```bash
kubectl describe pod （Pod の名前）
```

`Liveness probe failed: HTTP probe failed with statuscode: 500` と、`Killing` が見つかるはずです。

> [!CAUTION]
> **liveness プローブで、データベースや外の API を調べてはいけません。** データベースが 1 分止まっただけで、全部の Pod が「死んでいる」と判断され、いっせいに起動し直されます。起動し直しても、データベースは直りません。被害を広げるだけです。liveness は「自分が固まっていないか」だけを見ます。迷ったら、liveness は付けずに readiness だけにするほうが安全です。

---

## 3. requests と limits

![requests と limits、そして HPA](../images/requests-limits.svg)

`20-deployment.yaml` の⑨です。

```yaml
resources:
  requests:
    cpu: 100m      # 1 コアの 10 分の 1
    memory: 128Mi
  limits:
    memory: 256Mi
```

`100m` の `m` は「ミリ」、1000 分の 1 のことです。`1000m` で 1 コアです。

- **requests（予約）**：スケジューラー（置き場所を決める係）は、ノードの空きから **予約の分** を引いて計算します。実際に使っているかは関係ありません。Auto Mode は、予約の合計を見てノードの大きさと台数を決めます。つまり、**requests が料金を決めます**
- **limits（上限）**：メモリは、超えた瞬間に止められます（`OOMKilled`）。CPU は、超えても止められず、遅くされるだけです

この教材では、CPU の上限を **わざと付けていません**。付けると、ノードに空きがあっても遅くされるからです。CPU は「足りなければ分け合う」ことができますが、メモリは分け合えないので、**メモリの上限は必ず付けます**。チームの決まりとして CPU の上限を付ける会社もあります。

> [!CAUTION]
> **requests を大きく書きすぎない** ことは、この教材のお財布のためにも大切です。Auto Mode は、予約に合う大きさの EC2 を用意します。`cpu: 100` と書くと（`100m` のつもりで `m` を忘れると！）、100 コアのとても高い EC2 が起動するかもしれません。

### 実際の使用量を見る：Metrics Server

ちょうどよい値を決めるには、実際に使っている量を見ます。それには **Metrics Server** という部品がいります。HPA も、この部品の数字を使います。EKS には、ふつう最初から入っていません。まず確かめます。

```bash
kubectl get deployment metrics-server -n kube-system
```

`NotFound` なら、EKS の **アドオン**（AWS が配っている追加部品）として入れます。もう入っていたら、この 2 行は飛ばします。

```bash
aws eks create-addon --cluster-name eks-basics --addon-name metrics-server
aws eks wait addon-active --cluster-name eks-basics --addon-name metrics-server
```

2 行目は、準備ができるまで何も出さずに待ちます。終わったら、1 分ほど待って実行します。

```bash
kubectl top pods
kubectl top nodes
```

`mamezo-web` は、メモリを数十 Mi、CPU は数 m しか使っていないはずです。`error: Metrics API not available` と出たら、もう 1 分待ちます。

> [!TIP]
> 値を決めるこつ：しばらく動かして `kubectl top` などで使用量を見ます。メモリの requests は「ふだんの最大より少し上」、limits は「これを超えたらおかしい」と言える値にします。Auto Mode には、使用量を見ておすすめの値を出す機能も、プレビューとして出ています（執筆時点）。

### メモリが足りなくなったら、だれから止められるか

ノードのメモリが本当に足りなくなると、Kubernetes は、ノード全体を守るために Pod を選んで止めます。止められやすさは、requests と limits の書き方で決まります。

| 書き方 | 呼び名（QoS クラス） | 止められやすさ |
|---|---|---|
| requests も limits も書かない | `BestEffort` | いちばん先に止められる |
| requests だけ、または limits のほうが大きい | `Burstable` | 予約より多く使っているものから |
| CPU もメモリも requests ＝ limits | `Guaranteed` | いちばん最後 |

お店の Pod は `Burstable` です。確かめてみましょう。

```bash
kubectl get pods -o custom-columns=NAME:.metadata.name,QOS:.status.qosClass
```

`requests` を書かない Pod は、ふだんは動いていても、**混んだときに最初に消えます**。「ときどき、理由もなく消える」という不具合の原因が、これだったということがよくあります。大切なアプリほど、予約をきちんと書きます。

### Auto Mode は、ノードを減らすのも仕事

Pod が減ってノードがすいてくると、Auto Mode は Pod を寄せ集めて、ノードを減らします。これを **統合（consolidation）** と呼びます。1.37 の組み込みのノードプールは、「安くなる分」と「Pod を動かす迷惑」をくらべて、見合うときだけ行う決まり（`Balanced`）です。

そのため、何もしていないのに Pod が別のノードに移り、`AGE` が若返っていることがあります。故障ではありません。Events に理由が残ります。これが困るアプリのために、09 章の PodDisruptionBudget があります。

---

## 4. HPA：混んだら増やす

**HorizontalPodAutoscaler**（HPA）は、使用量を見て、Deployment の `replicas` を書きかえる係です。ECS の Service Auto Scaling に当たります。

```yaml
minReplicas: 2
maxReplicas: 6 # 上限を必ず決める（お金の上限にもなる）
metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 50 # requests（100m）の 50% ＝ 1 Pod あたり 50m を目標にする
```

計算のしかたは、とても素直です。

> 必要な数 ＝ いまの数 × いまの使用率 ÷ 目標の使用率（小数は切り上げ）

たとえば、Pod が 2 つで平均の使用率が 150% なら、2 × 150 ÷ 50 ＝ **6 つ** です。使用率は **requests に対する割合** なので、100% を超えることもあります。

### 4-1. 動かす

```bash
kubectl apply -f manifests/60-hpa.yaml
kubectl get hpa mamezo-web
```

`TARGETS` が `cpu: 2%/50%` のようになれば、準備完了です。最初は `<unknown>` と出ます。30 秒〜1 分待ってください。

### 4-2. 負荷をかける

**ターミナル A**（見張り）

```bash
kubectl get hpa mamezo-web -w
```

**ターミナル B**（お客さん役。5 分で自動で止まります）

```bash
python tools/load.py $SITE
```

`load.py` は、わざと CPU を使う `/burn` に続けてアクセスします。**自分の ALB か localhost 以外には送れない** ようにしてあります。

A の画面で、使用率が数百 % に上がり、`REPLICAS` が 2 から 6 に増えます。30 秒〜1 分ほどかかります。B の「直近に答えた Pod」も増えていきます。

```bash
kubectl get pods -o wide
kubectl get nodes
```

6 つになっても、予約の合計は 600m なので、たいていは 1 台のノードに収まります。ノードが 2 台になっても、まちがいではありません。

| 増やすもの | だれが | 何を見て |
|---|---|---|
| Pod の数 | HPA | CPU などの使用量 |
| ノードの数 | EKS Auto Mode | 置けない Pod（Pending）があるか |

この 2 段のつながりが、EKS の拡張の基本の形です。

### 4-3. 減るほうはゆっくり

B が終わると（または Ctrl + C）、使用率はすぐに下がります。でも、`REPLICAS` はすぐには減りません。`stabilizationWindowSeconds: 120`（2 分ようすを見る）にしてあるからです。既定は 5 分です。**増やすのは速く、減らすのはゆっくり**。すぐに減らすと、波のように混む時間帯で、増減をくり返してしまいます。

`REPLICAS` が 2 に戻るのを見届けたら、次の章へ進みます。待つ間に、下の「考えてみよう」を読んでもよいでしょう。

> [!NOTE]
> **HPA と `replicas` のけんか**：`20-deployment.yaml` には `replicas: 2` と書いてあります。HPA が 6 に増やしているときに、このファイルを `apply` すると、いったん 2 に戻され、HPA がまた増やします。本番で HPA を使うときは、Deployment から `replicas` の行を **消して** おきます。

> [!TIP]
> Pod の CPU・メモリを変えると、以前は必ず Pod の作り直しがいりました。いまの Kubernetes では、動いたまま変えられます（In-place Pod Resize。1.35 から正式な機能）。数ではなく **大きさ** を合わせるときに役立ちます。

---

## ✅ チェックリスト

- [ ] 見張りを動かしたまま、v1 → v2 に更新できた
- [ ] `rollout undo` のあと、ファイルとのずれに気づいて直した
- [ ] readiness の失敗では Pod が残り、liveness の失敗では起動し直された
- [ ] `kubectl top pods` で使用量が見えた
- [ ] 負荷をかけて、Pod が 2 つから増えた

## 💡 考えてみよう

1. readiness プローブを付けずに、起動に 30 秒かかるアプリを更新すると、お客さんから見て何が起こりますか。
2. requests を書かずに HPA（CPU 50%）を付けると、`TARGETS` は `<unknown>` のままです。なぜですか。
3. メモリの使い方が少しずつ増え続ける不具合（メモリリーク）のあるアプリで、limits を 2 倍にしました。これは解決になりますか。

<details><summary>解答例</summary>

1. Kubernetes は「コンテナが起動した＝準備完了」と考え、まだ答えられない Pod へお客さんを案内します。古い Pod も次々に止めるので、しばらくエラーが続きます。readiness プローブは、止めない更新の要です。
2. 使用率は「requests の何 %」で計算するので、割り算の分母がないと計算できないからです。
3. 止まるまでの時間がのびるだけで、いつかまた `OOMKilled` になります。`RESTARTS` と使用量の増え方を見て、アプリのほうを直します。limits があるおかげで、ほかの Pod まで巻きこまれるのは防げています。

</details>

## 📝 SAA 試験のポイント

- Pod の数は **HPA**、ノードの数は **Cluster Autoscaler・Karpenter・Auto Mode**。問題文が「どちらを増やしたいか」を読み分ける
- 止めない更新には、**複数の Pod** と **ヘルスチェック** の両方がいる
- 「外の部品の故障で、健康なサーバーまで取りかえられる」のは、ヘルスチェックの設計の誤り

---

[← 前章：公開と権限（ALB・Pod Identity・EBS）](05-expose-identity.md) ｜ [目次](../README.md) ｜ [次へ：わざと壊して直そう →](07-troubleshoot.md)
