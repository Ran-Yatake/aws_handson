# 07. わざと壊して直そう

[← 前章：更新・プローブ・オートスケール](06-update-scale.md) ｜ [目次](../README.md) ｜ [次へ：後片付け（必ず実施） →](08-cleanup.md)

---

## この章のゴール

- 困ったときに、**どの順番で何を見るか** が身につく
- よくある 7 つの故障を、症状から原因まで自分でたどれる
- コンテナのログの見方と、残し方がわかる

---

> [!WARNING]
> クラスター・ノード・NAT・ALB の時間課金が続いています（1 時間 およそ 46 円、1 日 およそ 1,100 円）。**残り時間を確かめましょう。** 後片付けには 40〜50 分かかります。時間が足りないときは、実験 1・2・6 だけ行って 08 章へ進んでください。

## 1. 見る順番

Kubernetes の困りごとは、**「どこまで進んで、どこで止まったか」** を見れば、原因がしぼれます。Pod が動くまでには、決まった順番があるからです。

1. 置き場所（ノード）が決まる
2. イメージを取る
3. 設定（ConfigMap・Secret）を読んで、コンテナを作る
4. プログラムが起動し、動き続ける
5. readiness プローブに通る
6. Service の名簿に載り、お客さんが来る

![困ったときに見る順番](../images/debug-flow.svg)

道具は 3 つだけです。**この順番で** 使います。

```bash
kubectl get pods                       # ① STATUS・READY・RESTARTS を見る
kubectl describe pod （名前）            # ② いちばん下の Events と、State・Last State を見る
kubectl logs （名前） --previous        # ③ アプリの言い分を聞く（--previous は、落ちる前のコンテナ）
```

名前空間の中のできごとを、時刻の順にまとめて見ることもできます。

```bash
kubectl get events --sort-by=.lastTimestamp
```

> [!NOTE]
> Events は、およそ 1 時間で消えます。昨日の夜の故障は、もう見えません。あとから調べたいものは、別の所に残しておく必要があります（5 節）。

---

## 2. 実験の進め方

`manifests/broken/` に、壊れたマニフェストが 7 つあります。お店（`mamezo-web`）とは別の名前（`lab1`〜`lab7`）なので、お店には影響しません。

1 つずつ、次のように進めます。

1. `kubectl apply -f` で動かす
2. **ファイルを見ないで**、上の 3 つの道具だけで原因を考える
3. 「解答と解説」を開いて答え合わせをする
4. ファイルを直して `apply` し、動くことを確かめる
5. `kubectl delete -f` で片付ける

仕事で調べるときは、だれかが書いた長いマニフェストを、いきなり読んでも見つかりません。症状から入る練習をしましょう。

---

## 3. Pod が動かない故障

### 実験 1

```bash
kubectl apply -f manifests/broken/01-image.yaml
kubectl get pods -l app=lab1
```

`STATUS` が `ErrImagePull` と `ImagePullBackOff` を行き来します。`describe` の Events を読んでください。

```bash
kubectl describe pod -l app=lab1
```

<details><summary>解答と解説</summary>

Events に、次のような行があります。

```text
Failed to pull image "123456789012.dkr.ecr.ap-northeast-1.amazonaws.com/eks-basics-wed:v1": … not found
```

リポジトリの名前が `eks-basics-wed` になっています。正しくは `eks-basics-web` です。

- `ErrImagePull`：取ろうとして失敗した
- `ImagePullBackOff`：何度も失敗したので、**間をあけて** 試し直している（最大 5 分まで、だんだん長くなる）

原因は、たいてい次のどれかです。エラーの言葉で見分けます。

| エラーの言葉 | 原因 |
|---|---|
| `not found`・`repository does not exist` | 名前・タグ・アカウント ID・リージョンのまちがい |
| `403 Forbidden`・`no basic auth credentials` | ノードのロールに、ECR から取る権限がない |
| `i/o timeout` | ノードから外へ出られない（NAT ゲートウェイや経路） |
| `no match for platform` | CPU の種類（amd64・arm64）がちがう |

直し方：ファイルの `wed` を `web` にして、もう一度 `apply` します。

</details>

```bash
kubectl delete -f manifests/broken/01-image.yaml
```

### 実験 2

```bash
kubectl apply -f manifests/broken/02-memory.yaml
kubectl get pods -l app=lab2 -w
```

`Running` になったり、`OOMKilled` や `CrashLoopBackOff` になったりします。Ctrl + C で止めて、くわしく見ます。

```bash
kubectl describe pod -l app=lab2
kubectl logs -l app=lab2 --previous
```

`previous terminated container … not found` と出たら、まだ 1 回目です。1 分ほど待って、もう一度実行してください。

<details><summary>解答と解説</summary>

`describe` の中ほどに、次のように出ます。

```text
Last State:     Terminated
  Reason:       OOMKilled
  Exit Code:    137
```

**OOM** は Out Of Memory、メモリ不足です。アプリは起動時に 300 MB を使おうとしています（`WARMUP_MB: "300"`）。でも、limits は `128Mi` です。超えた瞬間に、Linux に止められました。

ログの最後は `{"event": "warmup", "mb": 300}` で、エラーの言葉がありません。**止められたプログラムは、遺言を残せない** からです。「ログが途中でぷつんと切れている」「終了コードが 137」なら、メモリ不足を疑います。137 は 128＋9 で、「9 番の合図（強制終了）で止まった」という意味です。

直し方は 2 つあります。

- 本当に必要な量なら、`limits` の `memory` を `512Mi` に、`requests` の `memory` を `384Mi` に上げる
- 使いすぎなら、アプリを直す（ここでは `WARMUP_MB` を `"20"` にする）

「とりあえず limits を上げる」前に、なぜ増えたのかを考えるのが大切です。

</details>

```bash
kubectl delete -f manifests/broken/02-memory.yaml
```

### 実験 3

```bash
kubectl apply -f manifests/broken/03-config.yaml
kubectl get pods -l app=lab3
kubectl describe pod -l app=lab3
```

<details><summary>解答と解説</summary>

`STATUS` は `CreateContainerConfigError`、Events は次のとおりです。

```text
Error: configmap "mamezo-confg" not found
```

ConfigMap の名前の書きまちがいです（`confg` → `config`）。イメージは取れていて、コンテナを **作る直前** で止まっています。だから `kubectl logs` を見ても、ログはまだありません。

同じ症状は、Secret を作り忘れたときや、**別の名前空間** に作ったときにも出ます。ConfigMap も Secret も、同じ名前空間のものしか使えません。

</details>

```bash
kubectl delete -f manifests/broken/03-config.yaml
```

### 実験 4

```bash
kubectl apply -f manifests/broken/04-crash.yaml
kubectl get pods -l app=lab4 -w
```

`Error` や `CrashLoopBackOff` になり、`RESTARTS` が増えていきます。`describe` では `Exit Code: 1` とだけ出ます。

```bash
kubectl logs -l app=lab4 --previous
```

<details><summary>解答と解説</summary>

```text
{"event": "config_error", "error": "SEASON=autumn は使えません（spring / summer）"}
```

アプリが、設定のまちがいに気づいて、自分で終わっていました。ConfigMap では `summer` などになっているのに、Deployment の `env` で `SEASON: autumn` と書いてあります。**同じ名前なら、`envFrom` より `env` が優先** されます。

- `CrashLoopBackOff` は、病名ではなく **症状** です。「起動してはすぐ終わるので、間をあけて試し直している」という意味です。原因は、たいていログにあります
- `--previous` を付けないと、起動し直した直後の、まだ何も書いていないログを見てしまうことがあります

このアプリのように、**まちがった設定なら起動せずに、理由をログに書いて終わる** 作りは、親切な作りです。まちがいのまま動き続けるより、ずっと早く気づけます。

</details>

```bash
kubectl delete -f manifests/broken/04-crash.yaml
```

### 実験 5

```bash
kubectl apply -f manifests/broken/05-pending.yaml
kubectl get pods -l app=lab5
kubectl describe pod -l app=lab5
```

1 分たっても `Pending` のままです。04 章の最初の Pod は、1 分ほどで動きました。何がちがうのでしょうか。

<details><summary>解答と解説</summary>

Events に、`FailedScheduling` が出ます。「node(s) didn't match Pod's node affinity/selector」のような言葉と、Auto Mode の係からの「合うノードプールがない」という意味の言葉が並びます。

マニフェストに、次の条件があります。

```yaml
nodeSelector:
  mamezo.example.com/shelf: cold
```

「`shelf: cold` という印のあるノードにだけ置いて」というお願いです。そんな印のノードはなく、ノードプールも作れません。**新しいノードを作っても解決しない** と、Auto Mode が判断しています。

`Pending` のときは、Events の言葉で分けて考えます。

| ようす | 考えること |
|---|---|
| 1〜2 分で `Nominated`・`Scheduled` が出る | 正常。ノードを用意していただけ |
| `didn't match … selector`・`untolerated taint` | 置き場所の条件が合わない |
| `Insufficient cpu`・`Insufficient memory` | 予約が大きすぎる。または、ノードが増やせない |
| PVC の言葉が出る | ディスクが用意できない。別の AZ にある |

ノードを増やせない理由には、AWS アカウントの **vCPU の上限（クォータ）** もあります。新しいアカウントでは上限が小さいことがあるので、Service Quotas で確かめます。

</details>

```bash
kubectl delete -f manifests/broken/05-pending.yaml
```

---

## 4. 動いているのに、届かない故障

ここからが本番です。`Running` なのに、使えません。

### 実験 6

```bash
kubectl apply -f manifests/broken/06-service.yaml
kubectl get pods -l app=lab6
```

Pod は `1/1 Running` になります。お店の Pod から、`lab6` を名前で呼んでみます。

```bash
kubectl exec deployment/mamezo-web -- python -c "import urllib.request; print(urllib.request.urlopen('http://lab6/whoami', timeout=5).read().decode())"
```

長いエラーが出て、最後は `Connection refused` か `timed out` です。Pod は元気です。どこで切れているのでしょうか。**窓口の名簿** を見ます。

```bash
kubectl get endpointslices -l kubernetes.io/service-name=lab6
kubectl get service lab6 -o wide
kubectl get pods --show-labels
```

<details><summary>解答と解説</summary>

`endpointslices` の `ENDPOINTS` が `<unset>`（空）です。**名簿にだれもいない** ので、窓口に来た人の行き先がありません。

Service の `SELECTOR` は `app=lab-6`、Pod のラベルは `app=lab6` です。1 文字ちがいます。Kubernetes は、合う Pod がなくても **エラーを出しません**。「いまは 0 個」も、正しい状態だからです。Events にも何も出ません。

「Pod は全部元気なのに届かない」ときは、**`kubectl get endpointslices` がいちばんの近道** です。

- 空 → ラベルと selector のちがい。または、全部の Pod が readiness に通っていない
- 入っている → ポート番号（`targetPort`）、アプリが `127.0.0.1` だけで待ち受けていないか、NetworkPolicy を見る

直し方：Service の `app: lab-6` を `app: lab6` にして `apply` します。直したら、もう一度呼んでみてください。JSON が返ります。

</details>

```bash
kubectl delete -f manifests/broken/06-service.yaml
```

### 実験 7

```bash
kubectl apply -f manifests/broken/07-ready.yaml
kubectl get pods -l app=lab7
kubectl describe pod -l app=lab7
```

<details><summary>解答と解説</summary>

`STATUS` は `Running`、でも `READY` は `0/1` のままです。Events には次のように出ます。

```text
Readiness probe failed: HTTP probe failed with statuscode: 404
```

プローブの行き先が `/ready` です。アプリにあるのは `/readyz` です。アプリは元気なのに、**聞く場所をまちがえている** ので、ずっと「準備中」と見られています。アプリのログにも `"path": "/ready", "status": 404` が並んでいます。

プローブの失敗は、番号で見当がつきます。

| 結果 | 考えること |
|---|---|
| `statuscode: 404` | パスのまちがい |
| `statuscode: 500`・`503` | アプリが「だめ」と答えている。ログを見る |
| `connection refused` | まだ起動していない。ポート番号のまちがい |
| `context deadline exceeded` | 答えが遅い（既定では 1 秒しか待たない） |

もし、これが新しい版の Deployment だったら、ローリング更新はここで止まり、古い版が動き続けます（06 章の 1-5）。readiness プローブが、お客さんを守っています。

</details>

```bash
kubectl delete -f manifests/broken/07-ready.yaml
```

### 片付けの確認

実験の Pod が残っていないか見ます。`mamezo-web` と `mamezo-notes` だけになっていれば大丈夫です。

```bash
kubectl get deployments,services
```

残っているものがあれば、`kubectl delete -f manifests/broken/` で、まとめて消せます（「NotFound」のエラーが並ぶのは、もう消えているものです）。

### 総まとめ：症状から原因へ

7 つの実験を、「どこで止まったか」の順に並べると、次のようになります。1 節の 6 つの段階と、ぴったり重なります。

| 止まった段階 | 症状 | 実験 | 決め手になった所 |
|---|---|---|---|
| ① 置き場所 | `Pending` | 5 | Events の `FailedScheduling` |
| ② イメージ | `ImagePullBackOff` | 1 | Events の `Failed to pull image` |
| ③ 設定 | `CreateContainerConfigError` | 3 | Events の `not found` |
| ④ 起動 | `CrashLoopBackOff` | 4 | `logs --previous` |
| ④ 起動 | `OOMKilled` | 2 | `Last State` の理由と、137 |
| ⑤ 準備 | `Running` だが `0/1` | 7 | Events の `Readiness probe failed` |
| ⑥ 窓口 | 全部元気なのに届かない | 6 | `endpointslices` が空 |

### 困ったときの早見表

| 知りたいこと | コマンド |
|---|---|
| 名前空間の中を、ざっと全部見る | `kubectl get all` |
| どのノードにいるか、IP アドレスは何か | `kubectl get pods -o wide` |
| 起きたことを、時刻の順に | `kubectl get events --sort-by=.lastTimestamp` |
| 注意が必要なできごとだけ | `kubectl get events --field-selector type=Warning` |
| いま動いている設定を、全部見る | `kubectl get deployment mamezo-web -o yaml` |
| ファイルとのちがい | `kubectl diff -f manifests/20-deployment.yaml`（Windows は [04 章の注意](04-workloads.md#マニフェストを書くときの助っ人)を参照） |
| 更新の進みぐあい | `kubectl rollout status deployment/mamezo-web` |
| 何回落ちたか、使用量はどれくらいか | `kubectl get pods`、`kubectl top pods` |
| ノードを用意する途中で、止まっていないか | `kubectl get nodeclaims`、`kubectl describe nodeclaims` |
| 自分にその権限があるか | `kubectl auth can-i （動詞） （種類）` |

`kubectl get all` は、名前に反して **全部ではありません**。ConfigMap・Secret・Ingress・PVC は出ません。「`get all` が空だから、片付いた」と思わないでください。08 章で、それぞれを名前で消すのは、このためです。

### イメージに道具が入っていないとき

`kubectl exec` で中に入って調べたくても、本番のイメージには `curl` もシェルも入っていないことがあります（入れないほうが安全です）。そんなときは、**道具の入ったコンテナを、あとから横に付けます**。

```bash
kubectl debug （mamezo-web の Pod の名前） -it --image=public.ecr.aws/docker/library/busybox:stable --target=web -- sh
```

うまくいくと、`#` や `$` の入力待ちになります。`wget -qO- http://localhost:8000/whoami` を試して、`exit` で出ます。元のコンテナは、何も変わりません。付けたコンテナ（エフェメラルコンテナ）は取り外せないので、気になるときは、調べ終わった Pod を消して新しくします。

> [!NOTE]
> この Pod は、`securityContext` で「10001 番のユーザーで動かす」と決めてあるので、付けたコンテナも root ではありません。できる操作は限られますが、HTTP で呼んで確かめるには十分です。うまくいかなくても、この先の手順には影響しません。

### 直したあとに書くメモ

故障を直したら、5 分だけ使って、次の 5 つを書き残しましょう。次に同じことが起きたとき、自分と仲間を助けます。

1. **何が起きたか**：いつから、だれに、どんな影響があったか
2. **どう気づいたか**：お客さんの連絡か、見張りの道具か
3. **原因**：直接の原因と、「なぜそれが見のがされたか」
4. **どう直したか**：打ったコマンドと、変えたファイル
5. **次に防ぐには**：検査を足す、プローブを付ける、など

たとえば実験 1 なら、5 は「CI で、イメージが本当にあるかを確かめてからデプロイする」です。人の注意ではなく、**しくみで防ぐ** 案を書くのがこつです。「気をつける」だけでは、また起こります。

---

## 5. ログの見方と、残し方

### 5-1. kubectl logs を使いこなす

```bash
kubectl logs deployment/mamezo-web --tail=20
kubectl logs -l app=mamezo-web --prefix --tail=5
kubectl logs -l app=mamezo-web --prefix --since=10m
kubectl logs -f deployment/mamezo-web
```

- `deployment/…` は、Pod を **1 つだけ** 選んで見せます。全部見たいときは `-l`（ラベル）を使います
- `--prefix` は、どの Pod の行かを、頭に付けます
- `-f` は、新しい行を待ち続けます（Ctrl + C で終わり）

アプリは、ファイルではなく **標準出力** にログを書いています。コンテナの世界の約束ごとです。こうしておけば、世話係が集めてくれます。

### 5-2. Pod が消えると、ログも消える

```bash
kubectl delete pod （mamezo-web の Pod を 1 つ）
kubectl logs （いま消した Pod の名前）
```

`NotFound` です。**いちばんログを見たい「落ちて取りかえられた Pod」のログは、もう見られません。** ノードが片付けられても同じです。ECS では `awslogs` が CloudWatch Logs に送ってくれました。EKS では、送る係を自分で足します。

### 5-3. 選択課題：CloudWatch Logs に送る

時間がある人だけ行ってください（およそ 15 分）。飛ばしても、08 章に影響はありません。

**Amazon CloudWatch Observability** というアドオンを使います。

> [!WARNING]
> このアドオンは、何も指定せずに入れると、**ログのほかに、細かいメトリクスやアプリの追跡（Container Insights・Application Signals など）も全部有効** になり、その分の料金もかかります。この教材では、`manifests/addons/cloudwatch-logs-only.json` で **コンテナのログだけ** にします。ログの取り込みは、東京で 1 GB あたり 0.76 USD（執筆時点）で、この教材の量なら数円の見込みです。

送るための権限は、03 章の CDK（⑧）で作ったロール `eks-basics-log-role` です。

**Windows（PowerShell）**

```powershell
$LOGROLE = aws iam get-role --role-name eks-basics-log-role --query Role.Arn --output text
```

**Mac / Linux**

```bash
LOGROLE=$(aws iam get-role --role-name eks-basics-log-role --query Role.Arn --output text)
```

どちらのターミナルでも、次は同じです。

```bash
aws eks create-addon --cluster-name eks-basics --addon-name amazon-cloudwatch-observability --configuration-values file://manifests/addons/cloudwatch-logs-only.json --pod-identity-associations "serviceAccount=cloudwatch-agent,roleArn=$LOGROLE"
aws eks wait addon-active --cluster-name eks-basics --addon-name amazon-cloudwatch-observability
kubectl get pods -n amazon-cloudwatch
```

`fluent-bit` という名前の Pod が、ノードごとに 1 つ動きます。「全部のノードに 1 つずつ」動かす種類を **DaemonSet** と呼びます。

ブラウザでお店を何回か開いてから、2〜3 分待ちます。CloudWatch コンソールの **Logs Insights** で、ロググループ `/aws/containerinsights/eks-basics/application` を選び、次を実行します。

```text
fields @timestamp, kubernetes.pod_name, log
| filter kubernetes.namespace_name = "mamezo"
| sort @timestamp desc
| limit 20
```

Pod の名前といっしょに、アプリの JSON が見えます。ここで Pod を消して、もう一度検索してください。こんどは、消えた Pod のログも残っています。

> [!NOTE]
> もう 1 つ、**コントロールプレーンのログ**（だれが API を呼んだかの監査ログなど）もあります。クラスターの設定で有効にすると、CloudWatch Logs の `/aws/eks/eks-basics/cluster` に出ます。量が多くなりやすいので、この教材では使いません。本番では、少なくとも監査ログ（audit）を検討します。

---

## ✅ チェックリスト

- [ ] `get` → `describe` → `logs` の順番が身についた
- [ ] `ImagePullBackOff`・`OOMKilled`・`CrashLoopBackOff` のちがいを言える
- [ ] 「動いているのに届かない」ときに、最初に見るものを言える
- [ ] Pod が消えるとログも消えることを確かめた
- [ ] 実験用の `lab1`〜`lab7` が残っていない

## 💡 考えてみよう

1. 夜中に Pod が 1 回落ちて、朝には元気でした。`RESTARTS` は `1` です。朝から、どうやって原因を調べますか。
2. `kubectl get pods` で、ある Pod が `Running`・`1/1`・`RESTARTS 48` でした。「いまは動いているから大丈夫」と言ってよいですか。
3. 同じマニフェストなのに、検証用のクラスターでは動き、本番用では `ImagePullBackOff` になります。どこがちがうと思いますか。2 つ挙げてください。

<details><summary>解答例</summary>

1. `kubectl describe pod` の `Last State` に、前に止まった理由（`OOMKilled` など）・終了コード・時刻が残っています。`kubectl logs --previous` で、落ちる前のログも見られます。Pod ごと取りかえられていたら、CloudWatch Logs などに残していないと調べられません。
2. 言えません。48 回落ちては、起動し直されています。次の瞬間にも落ちるかもしれません。起動中のお客さんにはエラーが出ているはずです。`Last State` と `--previous` のログを見ます。
3. 例：イメージが検証用のアカウントの ECR にあり、本番用のノードのロールからは取れない（リポジトリポリシーがいる）。本番用のノードが外へ出られず、ECR に届かない。本番用だけ `arm64` のノードで、CPU の種類が合わない。

</details>

## 📝 SAA 試験のポイント

- コンテナのログは標準出力に出し、**CloudWatch Logs** などに集める。EKS では Fluent Bit や CloudWatch Observability アドオン
- プライベートサブネットのノードが ECR からイメージを取るには、**NAT ゲートウェイ** か **VPC エンドポイント**（ECR の 2 種類と S3）がいる
- クラスターの操作の記録は、コントロールプレーンの監査ログ。EKS の API（クラスターの作成など）の記録は CloudTrail

---

[← 前章：更新・プローブ・オートスケール](06-update-scale.md) ｜ [目次](../README.md) ｜ [次へ：後片付け（必ず実施） →](08-cleanup.md)
