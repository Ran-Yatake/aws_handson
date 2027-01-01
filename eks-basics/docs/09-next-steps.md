# 09. 発展課題とトラブルシューティング

[← 前章：後片付け（必ず実施）](08-cleanup.md) ｜ [目次](../README.md)

---

## この章のゴール

- 困ったときに、症状から対処を探せる
- この教材と本番のちがいを、自分の言葉で説明できる
- ECS と EKS を、経験をもとにくらべられる

> [!WARNING]
> 発展課題でクラスターをもう一度作ると、時間課金もまた始まります（1 時間 およそ 46 円、1 日 およそ 1,100 円）。終わったら、そのつど [08 章](08-cleanup.md) を最初から行ってください。

---

## 1. トラブルシューティング

### クラスターに入れない

| 症状 | 考えられる原因 | 対処 |
|---|---|---|
| `You must be logged in to the server`・`Unauthorized` | アクセスエントリがない。別の人でサインインしている | `aws sts get-caller-identity` で自分を確かめ、03 章の 5 節をやり直す |
| 昨日は入れたのに、今日は `Unauthorized` | サインインの期限切れ。ターミナルを開き直して `AWS_PROFILE` が消えた | `aws sso login`（または `aws login`）。`AWS_PROFILE` を設定し直す |
| `Forbidden: … cannot list resource` | 名簿には載っているが、権限がない | `aws eks list-associated-access-policies --cluster-name eks-basics --principal-arn …` で確かめる |
| `create-access-entry` が `ResourceInUseException` | もう同じ人のエントリがある | そのまま `associate-access-policy` へ進む |
| `create-access-entry` が `InvalidParameterException` | ARN の形がちがう（`assumed-role` など） | `python tools/my_arn.py` の結果を使う |
| `Unable to connect to the server`・`no such host` | 消したクラスターを見ている。ネットワークの制限 | `kubectl config current-context` を見る。会社や学校のネットワークなら、別の回線で試す |
| `executable aws not found` | `kubectl` から AWS CLI が見えない | AWS CLI を入れて、ターミナルを開き直す |

### Pod・ノードが動かない

| 症状 | 考えられる原因 | 対処 |
|---|---|---|
| Pod が 5 分以上 `Pending` | ノードを用意できない | `kubectl describe pod` と `kubectl get nodeclaims` を見る。EC2 の vCPU のクォータや、アカウントで使える EC2 の種類を確かめる |
| `ImagePullBackOff` で、イメージの住所が `123456789012` | 書きかえを忘れた | `python tools/set_image.py` を実行して、`apply` し直す |
| `ImagePullBackOff` で `v1: not found` | イメージを送っていない。別のリージョンに送った | 02 章の 7 節。`aws ecr list-images` で確かめる |
| `CreateContainerConfigError` | `mamezo-secret` を作っていない | 04 章の 3-2 |
| `container has runAsNonRoot and image has non-numeric user` | Dockerfile の `USER` が名前になっている | 教材のとおり、番号（`10001`）で書く |
| `default` 名前空間に作ってしまった | 「いつもの仕切り」の設定を忘れた | 04 章の 1 節の `set-context` を実行する |

### ALB・Pod Identity・HPA

| 症状 | 考えられる原因 | 対処 |
|---|---|---|
| Ingress の `ADDRESS` がずっと空 | 係が ALB を作れない | `kubectl describe ingress mamezo-web` の Events を読む。サブネットのタグや権限の言葉が出る |
| `ADDRESS` は出たのに、ブラウザで開けない | DNS が広まっていない。`https://` で開いている | 3 分待つ。`http://` で開く |
| `503 Service Temporarily Unavailable` | 準備のできた Pod が 0 個 | `kubectl get endpointslices` を見る（07 章の実験 6・7） |
| おすすめが `NoCredentialsError` のまま | 関連付けのあとに Pod を入れ替えていない | `kubectl rollout restart deployment/mamezo-web` |
| おすすめが `ClientError`（`AccessDenied`） | 名前空間か ServiceAccount の名前がちがう | `aws eks list-pod-identity-associations --cluster-name eks-basics` で確かめる |
| HPA が `<unknown>` のまま | Metrics Server がない。requests がない | `kubectl top pods` が動くか確かめる（06 章の 3 節） |
| 負荷をかけても増えない | 別の URL に送っている。負荷が小さい | `load.py` の「成功」の数を見る。`--workers 12` にする |

### デプロイ・削除・道具

| 症状 | 考えられる原因 | 対処 |
|---|---|---|
| `cdk deploy` が「already exists」で失敗 | 前の回のロール（`eks-basics-…`）やロググループが残っている | `python tools/leftovers.py` で見つけて消す |
| `cdk deploy` が版（1.37）のことで失敗 | その版が、もう作れない | 01 章のカレンダーを見て、`V1_37` を標準サポート中のものに変える |
| Ingress の削除が終わらない | `IngressClassParams` を先に消した。サインイン切れ | `kubectl describe ingress` の Events を見る。消した 2 つを `apply` で戻してから、もう一度消す |
| Namespace が `Terminating` のまま | 中に、消し終わらないもの（Ingress・PVC）がある | `kubectl get ingress,pvc --namespace mamezo` で見つける |
| `aws` のコマンドのあと、`:` や `(END)`、`-- More --` と出て進まない | 長い結果を、1 画面ずつ見せている | `q` を押すと終わる。命令そのものは済んでいる |
| `kubectl diff` が `"diff": executable file not found` | Windows に `diff` コマンドがない | 04 章の「マニフェストを書くときの助っ人」の注意を見る |
| `watch.py`・`load.py` が `the following arguments are required: url` | そのターミナルに、変数 `SITE` がない | 05 章の 1-3 を、そのターミナルでも行う |
| 道具が `MissingDependencyException` で止まる | 仮想環境に入っていない。`[crt]` がない | 仮想環境に入り、`pip install -r tools/requirements.txt` |
| `leftovers.py` に `ParamValidationError` | `boto3` が古い | `pip install -U -r tools/requirements.txt` |

### よくある質問

**Q. 昼休みの間だけ、クラスターを止めておけますか。**
止めるボタンはありません。EKS のクラスターは「ある」か「ない」かのどちらかで、Pod を 0 個にしても、クラスターと NAT ゲートウェイの料金は続きます。1 時間ならそのまま、ひと晩なら消す、と考えてください。

**Q. ノードが、いつのまにか別のものに変わっていました。**
Auto Mode のふつうの働きです。すいているノードをまとめたり、古いノードを新しくしたりします。Pod が 2 つあれば、ほとんど気づきません。気になるときは、2 節の PDB を足します。

**Q. 同じマニフェストを、何回 `apply` しても大丈夫ですか。**
大丈夫です。「こうなっていてほしい」という姿を渡しているだけなので、もうその姿なら何も起きず、`unchanged` と出ます。途中でわからなくなったら、番号の順に `apply` し直すのが、いちばん早い立て直し方です。ただし、ALB と EBS を作る `40-ingress.yaml` と `50-notes-ebs.yaml` は、片付けを始めたあとに `apply` しないでください。

**Q. CloudFormation の画面に、作った覚えのある ALB がありません。**
正しい姿です。ALB を作ったのは、Kubernetes の中の係だからです。EC2 コンソールの「ロードバランサー」で見つかります。

### kubectl を PC に入れられないとき

CloudShell には、はじめから `kubectl` が入っています。

1. EKS コンソールでクラスター `eks-basics` を開き、右上の「**接続（Connect）**」を押すと、設定済みの CloudShell が開く
2. `app` だけでなく `manifests` と `tools` もまとめて（`tar -czf mamezo.tar.gz app manifests tools`）アップロードする
3. 04 章以降を、CloudShell で行う

気をつけることが 3 つあります。

- **アクセスエントリが先** です。03 章の 5 節の `aws eks …` は、`kubectl` がなくてもできます
- `port-forward` を自分のブラウザで見ることはできません。同じ CloudShell の別のタブで `curl localhost:8000/whoami` を使うか、05 章の ALB まで待ちます
- 20〜30 分ほど操作しないと切れます。クラスターには影響しません

---

## 2. この教材と、本番のちがい

学習のために、簡単にした所があります。

| 項目 | この教材 | 本番での考え方 |
|---|---|---|
| NAT ゲートウェイ | 1 つ | AZ ごとに 1 つ。ECR などは VPC エンドポイントにして、NAT の料金も減らす |
| Pod の置き場所 | 2 つが同じノードに乗ることがある | `topologySpreadConstraints` で、ノードと AZ に分ける |
| ノードの片付けへの備え | なし | **PodDisruptionBudget**（PDB）で「最低 1 つは残して」と頼む |
| API サーバーの入口 | インターネットからも届く（IAM で守る） | 会社の IP アドレスだけにしぼる。または、プライベートだけにする |
| 入口 | HTTP | ACM の証明書で HTTPS。WAF を付ける |
| クラスターの管理者 | 自分 | ごく少人数。ふだんは名前空間にしぼった権限。変更は CI/CD から |
| ノードプール | 組み込み。上限なし | 自分で作り、種類と `limits` を決める。スポットや Graviton も使って安くする |
| イメージ | 手で作って送る | CI/CD で作る。脆弱性を調べ、署名も確かめる |
| マニフェスト | 手で `apply` | GitOps（Argo CD など）。Helm や Kustomize で環境ごとの差を管理 |
| Secret | `kubectl create secret` | Secrets Manager に置き、アプリが読む。または、同期するしくみを使う |
| 監視 | `kubectl` と、選択課題のログ | メトリクス・ログ・アラーム・監査ログ |
| 削除保護 | なし | 有効にする |

### PDB がなぜいるのか

Auto Mode は、古いノードを新しいものに入れ替えたり、すいているノードをまとめて台数を減らしたりします。お金と安全のための、よい働きです。でも、そのとき **上の Pod は別のノードに移されます**。2 つの Pod が同じノードに乗っていて、いっしょに移されたら、お店は一瞬閉まります。

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: mamezo-web
  namespace: mamezo
spec:
  minAvailable: 1
  selector:
    matchLabels:
      app: mamezo-web
```

これは「計画した移動のときは、最低 1 つを残して」という約束です。1 つ移し終わってから、次を移してくれます。ノードが突然壊れたときには効かないので、Pod を分けて置くことと、両方が必要です。

### 版を上げ続ける仕事

EKS でいちばん忘れられやすい仕事が、**Kubernetes の版上げ** です。1 つの版の標準サポートは 14 か月です。

1. EKS コンソールの **アップグレードインサイト** で、次の版でなくなる API を使っていないか調べる
2. 検証用のクラスターで先に上げて、試す
3. 本番のコントロールプレーンを **1 つずつ** 上げる（1.37 → 1.38。飛ばせない）
4. ノードは、Auto Mode なら自動で新しい版に入れ替わる。PDB と、複数の Pod が、ここで効く

「なくなる API」の例を 1 つ挙げます。HPA には、昔 `autoscaling/v2beta2` という書き方がありました。いまは `autoscaling/v2` です。古い記事のマニフェストをそのまま使うと、`no matches for kind` というエラーになります。この教材のマニフェストは、1.37 で使える API の版で書いてあります。

---

## 3. ECS と EKS をもう一度くらべる

両方を触った今なら、01 章の表が、ちがって見えるはずです。

| 見る所 | ECS（Fargate） | EKS（Auto Mode） |
|---|---|---|
| 始めるまで | ロール 2 つ・タスク定義・サービス・ALB | クラスター・アクセスエントリ・マニフェスト数枚 |
| クラスターの料金 | 無料 | 1 時間 0.10 USD（月 およそ 11,000 円） |
| 動かす場所の料金 | タスクの vCPU・メモリの分だけ | EC2 の台数分＋管理料。**詰めこめるほど割安** |
| ロードバランサー | 自分で作って結びつける | Ingress を書くと作られる（**消し忘れに注意**） |
| アプリの権限 | タスクロール | Pod Identity |
| 壊れた版を出したとき | サーキットブレーカーで自動で巻き戻せる | 止まるだけ。巻き戻しは自分か、別の道具 |
| 健康診断 | 1 つの合格・不合格が中心 | 3 種類を使い分ける |
| 道具の世界 | AWS の中 | とても広い。選ぶ力もいる |
| ほかの場所への引っ越し | 書き直しがいる | マニフェストの多くは使い回せる。ただし、ALB・EBS・権限の部分は、場所ごとに変わる |
| 続ける仕事 | 少ない | 版上げ・アドオン・権限の管理 |

### 料金の分かれ目

「まめぞう」のように Pod 2 つだけなら、EKS は割高です。クラスターの固定費が、そのまま乗るからです。サービスが増えると、変わってきます。

- 固定費（月 およそ 11,000 円）は、サービスが 1 つでも 50 でも同じ。**1 つあたりは小さくなる**
- ノードに空きなく詰めこめると、Fargate より安くなることが多い
- ただし、**人の時間** も費用です。版上げや調査に月 2 日かかるなら、それも足して比べます

### 選ぶときの質問

1. Kubernetes を使う **はっきりした理由**（経験のある人・使いたい道具・動かす場所）があるか
2. 版上げを、毎年続けられる人がいるか
3. サービスの数は、固定費に見合うか

3 つとも「はい」なら EKS、1 つでも自信がなければ ECS から始めるのがおすすめです。コンテナのイメージは、どちらでも同じものが使えます。この教材のように、あとから引っ越せます。

---

## 4. 発展課題

難しさの目安を、★ で付けました。クラスターがいるものは、作る日にまとめて行いましょう。

### ★ 課題 1：PDB と、置き場所の分散

2 節の PDB を `manifests/` に作り、`apply` します。さらに、`20-deployment.yaml` の Pod のひな形の `spec` に次を足して、Pod が別の AZ に分かれることを `kubectl get pods -o wide` で確かめます。

```yaml
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: DoNotSchedule
    labelSelector:
      matchLabels:
        app: mamezo-web
```

ノードが 2 台になるので、**1 時間 およそ 16 円増えます**。

### ★ 課題 2：見るだけの人を作る

検証用の IAM ロールを作り、`AmazonEKSViewPolicy` を `mamezo` 名前空間だけに結びつけます。自分の権限のまま、**その人になったつもり** で確かめる方法もあります。

```bash
kubectl auth can-i delete pods
kubectl auth can-i --list
```

`can-i` は「私は〜できますか」と聞くコマンドです。ロールを切り替えて同じことを聞き、答えがどう変わるか、Secret が見えないことを確かめましょう。

### ★★ 課題 3：Kustomize で、検証用と本番用を分ける

`kubectl` に入っている Kustomize で、`base/` に共通のマニフェスト、`overlays/dev`・`overlays/prod` に差だけを置きます。`kubectl kustomize overlays/prod` で、できあがりを **クラスターなしで** 確かめられます。`configMapGenerator` を使うと、04 章の 8 節の「設定を変えたのに、変わらない」も解決します。

### ★★ 課題 4：NetworkPolicy で通信を分ける

「`mamezo-web` の Pod には、8000 番だけ通す」という NetworkPolicy を書きます。Auto Mode での有効にする方法は、公式ドキュメントで確かめてください。07 章の実験 6 のように「届かない」を調べる力が、そのまま役に立ちます。

### ★★ 課題 5：ノードプールを作る

自分の `NodePool` を作り、使ってよい CPU の種類（`arm64` も）と、`limits`（合計の CPU の上限）を決めます。スポットインスタンスも使えます。`arm64` を使うなら、イメージを両方の CPU 向けに作る必要があります。

### ★★★ 課題 6：Gateway API に書きかえる

**Gateway API** は、Ingress の次の世代として広まっている書き方です。「入口を用意する人」と「行き先を決める人」の役割を分けられ、重みをつけた振り分けもできます。EKS Auto Mode も 2026 年 10 月に対応しました。使う前に、クラスターの設定（`gatewayApi.crds.managed`）で有効にする必要があります。やり方は [公式の手順](https://docs.aws.amazon.com/eks/latest/userguide/auto-configure-gateway-api.html) にあります。Gateway が作るロードバランサーも時間課金で、`cdk destroy` より先に、Kubernetes の側で `Gateway` を消します。05 章の Ingress を、`Gateway` と `HTTPRoute` に書きかえてみましょう。

> [!NOTE]
> 昔からある部品「Ingress NGINX」は、2026 年 3 月に開発が終わりました。古い記事で `ingress-nginx` を見かけたら、新しく使い始めないでください。**Ingress という書き方** がなくなったわけではありません。この教材の ALB の Ingress は、これからも使えます。

### ★★★ 課題 7：CI/CD につなぐ

GitHub Actions から、アクセスキーなしで ECR に送り、クラスターを更新します。キーを使わない方法は [GitHub Actions の教材](../../github-actions-cicd/README.md) で学べます。そのロールに、アクセスエントリで `mamezo` 名前空間だけの `AmazonEKSEditPolicy` を渡します。最後に `kubectl rollout status --timeout` で、成功したかを判断させましょう。

---

## 5. 机の上の訓練：3 つの事件

クラスターがなくてもできる訓練です。**解答を開く前に**、「次に、どのコマンドで何を見るか」を紙に書いてみてください。答えが合うことより、調べる順番を自分で決めることが大切です。

### 事件 1：更新したら、半分のお客さんにエラーが出た

金曜の夕方、新しい版を出しました。`kubectl get pods` では、新しい Pod も古い Pod も `Running` で `1/1` です。でも、お客さんの 2 回に 1 回くらいがエラーになります。この Deployment には、readiness プローブがありません。

<details><summary>考え方の例</summary>

1. まず **お客さんを助けます**。`kubectl rollout undo` で、前の版に戻します。原因を調べるのは、そのあとです
2. 「新しい Pod に当たったときだけエラー」だと考えられます。`kubectl logs -l app=… --prefix` で、どの Pod のエラーかを確かめます
3. readiness プローブがないので、Kubernetes は「コンテナが起動した」だけで `1/1` と数えていました。**この `1/1` は、健康の証拠になりません**
4. 防ぐしくみ：readiness プローブを付ける。CI/CD で `rollout status` のあとに、本物の URL を何回か呼ぶ検査を足す

</details>

### 事件 2：毎朝 9 時に、数分だけサイトが重い

HPA は付いています。CPU の目標は 50%、`minReplicas: 2`、`maxReplicas: 20` です。9 時になると Pod は増え始めますが、しばらく `Pending` の Pod が並びます。9 時 5 分ごろには落ち着きます。

<details><summary>考え方の例</summary>

1. `Pending` の理由を Events で見ます。「ノードが足りない → Auto Mode がノードを作る → イメージを取る → 起動する → プローブに通る」という順で、合わせて数分かかっています
2. HPA は **混んでから** 増やすしくみです。急な波には、どうしてもおくれます
3. 対策の候補：始業の前に、時刻を決めて `minReplicas` を上げておく。起動を速くする（イメージを小さくする）。優先度の低い「場所取り」の Pod を置いて、空きのあるノードを用意しておく。目標を 50% より下げて、早めに増やす
4. どれも **お金と引きかえ** です。毎朝の数分が、どれくらい困ることなのかを先に決めます

</details>

### 事件 3：片付けたはずなのに、請求が止まらない

検証用のクラスターを `cdk destroy` で消しました。スタックの削除は「成功」でした。でも翌週の請求に、EBS の料金が毎日出ています。EC2 コンソールの「ボリューム」を見ても、何も出ません。

<details><summary>考え方の例</summary>

1. 「一覧に出ない」と「存在しない」はちがいます。EKS Auto Mode が作ったものは、既定では一覧に出ないことがあります。リージョンが合っているかも確かめます
2. `aws ec2 describe-volumes --include-managed-resources --filters "Name=tag-key,Values=eks:eks-cluster-name"` のように、**管理されたものを含める** 指定を付けて調べます
3. タグの `kubernetes.io/created-for/pvc/name` などから、どの PVC のものかがわかります。持ち主に確かめ、いらなければ消します
4. 防ぐしくみ：クラスターを消す手順書の最初に「PVC と Ingress を消す」を入れる。消したあとに確認の道具を動かすまでを、1 つの作業にする

</details>

---

## 6. 次に学ぶ教材

- [ECS と Fargate ではじめるコンテナ](../../ecs-fargate-basics/README.md)：まだの人は、くらべながら学べます
- [KMS と Secrets Manager](../../kms-secrets-basics/README.md)：本物の秘密の置き場所
- [GitHub Actions の CI/CD](../../github-actions-cicd/README.md)：手で `apply` する日々からの卒業
- [カオスエンジニアリングの訓練](../../chaos-drill/README.md)：わざと壊す練習を、もっと本格的に

公式の資料では、[Amazon EKS ユーザーガイド](https://docs.aws.amazon.com/ja_jp/eks/latest/userguide/what-is-eks.html) と [Kubernetes のドキュメント（日本語）](https://kubernetes.io/ja/docs/home/) が出発点になります。日本語版は更新が遅れることがあるので、版や料金は英語版で確かめてください。

---

## ✅ チェックリスト

- [ ] クラスターを、片付けた（発展課題のあとも）
- [ ] 「この教材と、本番のちがい」から 3 つを、理由といっしょに言える
- [ ] 自分の仕事や作品で、ECS と EKS のどちらを選ぶか、理由を言える

## 💡 考えてみよう

1. 会社に、サービスが 3 つあります。「流行っているから EKS にしよう」という意見が出ました。何を質問しますか。
2. PDB で `minAvailable: 2`、`replicas: 2` にしました。ノードの入れ替えのとき、何が起こりますか。

<details><summary>解答例</summary>

1. 例：「Kubernetes でなければできないことは何ですか」「毎年の版上げは、だれが、どれくらいの時間で行いますか」「クラスターの固定費と、覚える時間に見合いますか」。答えがはっきりしないなら、ECS で始めて、必要になったら引っ越す案を出します。
2. 「2 つとも残して」という約束なので、Pod を 1 つも移せません。ノードの入れ替えが進まなくなります。Auto Mode では、ノードの寿命の期限が来ると、最後は止められます。`replicas` を 3 にするか、`minAvailable: 1` にします。

</details>

[← 前章：後片付け（必ず実施）](08-cleanup.md) ｜ [目次](../README.md)
