# 06 ルールを安全に広げよう

[← 05 サインインを 1 つに](05-identity-center.md) ｜ [目次](../README.md) ｜ [次へ：07 ログを 1 か所に →](07-central-logs.md)

## この章のゴール

- SCP を、自分や仲間を締め出さない順番で広げられる
- 付ける前に「止まるはずのこと」と「止まらないはずのこと」を書き出せる
- 困ったときの戻し方を、付ける前に用意できる
- 【A】SCP・RCP・宣言型ポリシーを CDK で作り、試し用の OU で確かめてから広げられる
- 【B】変更の計画書を書ける

---

## 1. 【共通】いきなりルートに付けない

SCP は、付けた瞬間に、その下の全部のアカウントに効きます。ルートに 1 つ付けまちがえると、**全部の本番が同時に止まる** こともあります。

だから、次の順番を守ります。

![試し用の OU から、少しずつ広げる](../images/safe-rollout.svg)

| 段階 | すること | 次に進む条件 |
|---|---|---|
| 1. 手元で試す | `policy_lab.py` と `lint` | 止まる・止まらないの両方が、予想どおり |
| 2. 作るだけ | ポリシーを作る。まだ、どこにも付けない | 差分を 2 人で見た |
| 3. 試し用の OU | `PolicyStaging` に付けて、本物のアカウントで確かめる | 表の全部の行を確かめた |
| 4. 影響の小さい OU | `NonProd` に付けて、何日か使う | 予想していない拒否が、ログにない |
| 5. 本番の OU | `Workloads`・`Security` へ | 戻す担当と手順が決まっている |

ルートに付けるのは、「どのアカウントでも、絶対にしてはいけないこと」だけです。すずかけ文具では、最初から付いている「組織から抜けるのを止める」SCP だけをルートに付けています。

### 自分を締め出さないための決まり

1. **`FullAWSAccess` を外さない**。止めたいことだけを Deny で足す
2. **管理アカウントの入口を確かめておく**。管理アカウントには SCP が効かないので、**外す作業は必ずここからできる**。入れなくなると、直せる人がいなくなる
3. **例外のロールを決めておく**。`guard-region` は `OrganizationAccountAccessRole` を例外にしてある
4. **1 回に 1 つずつ** 付ける。2 つ同時に付けると、どちらのせいか分からない
5. 金曜の夕方に付けない

## 2. 【共通】付ける前に、表を書く

すずかけ文具の `guard-*` を付ける前に、次の表を作りました。**付ける前と後の両方** を確かめるのがこつです。前から失敗していた操作を見て「SCP が効いた」と思いこむのを防げます。

| # | 確かめること | 付ける前 | 付けた後 | どの SCP |
|---|---|---|---|---|
| 1 | ログを止める | 「証跡がない」エラー | **拒否** | guard-baseline |
| 2 | ヨーロッパの VPC を見る | 見える | **拒否** | guard-region |
| 3 | `m7i.4xlarge` を起動する | できる | **拒否** | guard-cost |
| 4 | `t3.micro` を起動する | できる | **できる** | （止まらないことの確認） |
| 5 | 東京の S3 を見る | 見える | **見える** | （止まらないことの確認） |

お金をかけず、何も壊さずに確かめる工夫をしています。

- 1 は、**存在しない名前** の証跡を指定します。権限があれば「見つからない」、なければ「拒否」になるので、本物を止めずに調べられます。
- 3 と 4 は、`--dry-run`（権限だけを確かめて、起動はしない）を使います。

## 3. 【A】付ける前の様子を記録する

`aoi` でサインインしておきます（05 章）。

```bash
aws sso login --profile suzukake-dev-developer
```

1〜5 を、順番に実行します。

```bash
aws cloudtrail stop-logging --name no-such-trail --profile suzukake-dev-developer
aws ec2 describe-vpcs --region eu-west-1 --query "Vpcs[].VpcId" --profile suzukake-dev-developer
aws ec2 run-instances --dry-run --instance-type m7i.4xlarge --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --profile suzukake-dev-developer
aws ec2 run-instances --dry-run --instance-type t3.micro --image-id resolve:ssm:/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --profile suzukake-dev-developer
aws s3 ls --profile suzukake-dev-developer
```

| # | 付ける前の結果 |
|---|---|
| 1 | `TrailNotFoundException` のような「見つからない」エラー |
| 2 | VPC の ID が表示される |
| 3・4 | `DryRunOperation` … `Request would have succeeded, but DryRun flag is set.`（**エラーに見えますが、「権限はある」という意味です**） |
| 5 | 何も表示されない（バケットがないだけ。エラーではない） |

> [!NOTE]
> 3・4 で `UnauthorizedOperation` **以外** のエラー（上限の数や、アカウントの確認中など）が出ることがあります。できたばかりのアカウントでは、起こりえます。権限で拒否されたわけではないので、出たエラーの名前をそのまま記録し、付けた後の結果と比べてください。

> [!NOTE]
> Windows の Git Bash では、`resolve:ssm:/aws/...` の `/aws` が、勝手にフォルダーの名前に変えられることがあります。PowerShell を使うか、先に `export MSYS_NO_PATHCONV=1` を実行してください。

## 4. 【A】SCP を作って、試し用の OU に付ける

### CDK のコードを見る

`infra/lib/policy-stack.ts` を開いてください。

- **④** `policies/` の JSON を読み込みます。**03 章で試したのと同じファイル** です。手元で試したものと、本物に付けるものが、ずれません。
- **⑤** SCP を 3 つ作ります。`targetIds` が付け先です。空なら「作るだけ」です。
- **③** 付け先に OU 以外（ルートやアカウントの番号）を書くと、デプロイの前にエラーで止まります。勢いでルートに付ける事故を防ぐためです。
- **⑧** 1 つずつ順番に作ります。

### CDK の土台を用意する

管理アカウントの認証情報（`aws login`）で行います。最初の 1 回だけです。

```bash
aws sts get-caller-identity
cd infra
npx cdk bootstrap aws://111122223333/us-east-1 aws://111122223333/ap-northeast-1
```

`111122223333` は、自分の **管理アカウント** の ID に変えます。2 つのリージョンに用意するのは、組織のポリシーを us-east-1（Organizations の窓口があるリージョン）に、ログのバケットを東京に置くためです。

> [!NOTE]
> 会社では、管理アカウントで CDK を動かす回数を減らします。Organizations には、ポリシーの管理だけをメンバーアカウントに任せる仕組み（リソースベースの委任ポリシー）があります。この教材では、アカウントを増やさないために管理アカウントで行います。

### 段階 2：作るだけ

`infra/cdk.json` の `orgId` を、自分の組織の ID に変えます。ほかはそのままにします。

```json
"orgId": "o-自分の組織の ID",
"baselineTargets": "",
"regionTargets": "",
"costTargets": "",
```

```bash
npx cdk diff SuzukakePolicyStack
npx cdk deploy SuzukakePolicyStack
```

Organizations のコンソールの **ポリシー** → **サービスコントロールポリシー** に、`suzukake-guard-baseline`・`suzukake-guard-region`・`suzukake-guard-cost` ができました。**ターゲット** のタブは空です。まだ、だれにも効いていません。

> [!TIP]
> 付け先は、コマンドの `-c` ではなく、必ず **`cdk.json` に書きます**。`-c` で渡すと、次にデプロイするときに書き忘れて、付け先が空に戻ってしまうからです。

### 段階 3：試し用の OU に付ける

`cdk.json` の 3 つに、`PolicyStaging` の ID を書きます。

> [!NOTE]
> 1 節の決まりは「1 回に 1 つずつ」でした。ここでは、中が空の練習用アカウントなので、時間を短くするために 3 つを一度に付けます。仕事で使っているアカウントなら、1 つ書いてデプロイし、確かめてから次の 1 つを書きます。


```json
"baselineTargets": "ou-exam-staging1",
"regionTargets": "ou-exam-staging1",
"costTargets": "ou-exam-staging1",
```

```bash
npx cdk diff SuzukakePolicyStack
npx cdk deploy SuzukakePolicyStack
```

`diff` に、付け先（`TargetIds`）の変更だけが出ていることを確かめてから進めます。

### 付けた後を確かめる

3 節の 5 つのコマンドを、もう一度実行します。

| # | 付けた後の結果 |
|---|---|
| 1 | `AccessDeniedException` … `with an explicit deny in a service control policy` |
| 2・3 | `UnauthorizedOperation` … `with an explicit deny in a service control policy` |
| 4 | `DryRunOperation`（前と同じ。**通る**） |
| 5 | 前と同じ |

1〜3 が止まり、4・5 が変わらなければ成功です。4 まで止まったときは、03 章の「落とし穴 2」を思い出してください。

> [!NOTE]
> 付けた直後は、まだ前の結果が出ることがあります。数分待って、もう一度試してください。

## 5. 【A】RCP を試す

RCP は、最初は無効です。有効にします。

```bash
aws organizations enable-policy-type --root-id r-exam --policy-type RESOURCE_CONTROL_POLICY
```

有効にすると、`RCPFullAWSAccess` が全部の段に自動で付きます。これは外せません。

まず、付ける前の様子を見ます。開発アカウントに、試し用のバケットを 1 つ作ります（`444455556666` は開発アカウントの ID に変えます）。

```bash
aws s3 mb s3://suzukake-dev-rcp-444455556666 --profile suzukake-dev-developer
aws s3api list-objects-v2 --bucket suzukake-dev-rcp-444455556666 --endpoint-url http://s3.ap-northeast-1.amazonaws.com --profile suzukake-dev-developer
```

2 つ目は、わざと `http://`（暗号化しない通信）にしています。まだ止めていないので、エラーになりません。

`cdk.json` を変えて、デプロイします。

```json
"createRcp": true,
"rcpTargets": "ou-exam-staging1",
```

```bash
npx cdk deploy SuzukakePolicyStack
```

もう一度、`http://` と、ふつうの通信（HTTPS）の両方で試します。

```bash
aws s3api list-objects-v2 --bucket suzukake-dev-rcp-444455556666 --endpoint-url http://s3.ap-northeast-1.amazonaws.com --profile suzukake-dev-developer
aws s3api list-objects-v2 --bucket suzukake-dev-rcp-444455556666 --profile suzukake-dev-developer
```

1 つ目だけが `AccessDenied` になれば成功です。**バケットポリシーを 1 文字も書いていないのに**、アカウントの全部のバケットが守られました。

終わったら、試し用のバケットを消します。

```bash
aws s3 rb s3://suzukake-dev-rcp-444455556666 --profile suzukake-dev-developer
```

## 6. 【共通】宣言型ポリシー：設定そのものを決める

SCP と RCP は「**操作** を止める」ものでした。**宣言型ポリシー** は、考え方が違います。「**設定** を、この状態にしておく」と宣言します。

| | SCP・RCP | 宣言型ポリシー |
|---|---|---|
| 決めること | どの API を呼べるか | サービスの設定が、どうなっているか |
| 新しい API が増えたら | 書き足しが必要なことがある | そのままで守られる |
| サービスにリンクされたロール | 効かない | **効く** |
| 管理アカウント | 効かない | 効く（ルートか、管理アカウントに付けたとき） |
| 止まったときのメッセージ | AWS の決まった文 | **自分で書いた案内** を出せる（EC2 のポリシー） |
| 使えるもの | ほとんどのサービス | EC2・S3・バックアップ・タグなど、決まったもの |

この教材の `policies/declarative/ec2-baseline.json` は、次の設定を決めています。

| 設定 | 値 | 意味 |
|---|---|---|
| IMDS の既定の設定 | `http_tokens` を `required` | 新しい EC2 は、最初から **IMDSv2** だけになる。サーバーの中の認証情報を盗まれにくくする |
| スナップショットの公開 | `block_all_sharing` | ディスクの控えを、だれでも見られる状態にできなくする |
| AMI の公開 | `block_new_sharing` | サーバーのひな形を、新しく公開できなくする |

> [!NOTE]
> `http_tokens` が決めるのは、**新しく作るときの既定の値** です。起動するときに、わざわざ別の値を指定すれば変えられます。IMDSv1 での起動まで止めたいときは、`http_tokens_enforced` という設定を使います。古いプログラムが動かなくなることがあるので、先に調べてから付けます。

### 【A】付けてみる

EC2 の宣言型ポリシーを使えるようにして、付け先を書きます。

```bash
aws organizations enable-policy-type --root-id r-exam --policy-type DECLARATIVE_POLICY_EC2
```

```json
"createEc2Policy": true,
"ec2PolicyTargets": "ou-exam-staging1",
```

```bash
npx cdk deploy SuzukakePolicyStack
aws ec2 get-instance-metadata-defaults --profile suzukake-dev-developer
```

`"HttpTokens": "required"` と `"ManagedBy": "declarative-policy"` が表示されます。次に、変えようとしてみます。

```bash
aws ec2 modify-instance-metadata-defaults --http-tokens optional --profile suzukake-dev-developer
```

エラーになり、`Managed by the Suzukake Stationery organization policy. …` という、JSON に書いた案内が表示されます。拒否された人が「だれに聞けばよいか」を、その場で分かるのが便利なところです。

> [!TIP]
> 会社で広げる前には、コンソールの **アカウントステータスレポート** で、いまの設定がアカウントごとにどうなっているかを調べます。宣言型ポリシーは、外すと **付ける前の設定に戻ります**。

## 7. 【A】本来の OU へ広げる

試し用の OU で確かめ終わりました。`cdk.json` を、設計どおりの形にします。

```json
"baselineTargets": "ou-exam-security1,ou-exam-workload1",
"regionTargets": "ou-exam-workload1",
"costTargets": "ou-exam-nonprod1",
"rcpTargets": "ou-exam-security1,ou-exam-workload1",
"ec2PolicyTargets": "ou-exam-workload1",
```

```bash
npx cdk diff SuzukakePolicyStack
npx cdk deploy SuzukakePolicyStack
```

`Workloads` の下にはまだアカウントがないので、新しい付け先では、だれにも影響しません。**先にルールを付けてから、アカウントを移します**。逆にすると、ルールのない `NonProd` に入る時間ができてしまいます。

> [!NOTE]
> デプロイが終わると、`PolicyStaging` からはルールが外れます。つまり、移すまでの数分だけ、`suzukake-dev` にはルールが効いていません。中が空の試し用のアカウントなので、ここでは問題ありません。
> 本番のアカウントを移すときは、**移す前と後の両方の OU に付けた状態** で移し、終わってから前の OU の分を外します。

```bash
aws organizations move-account --account-id 444455556666 --source-parent-id ou-exam-staging1 --destination-parent-id ou-exam-nonprod1
```

最後に、3 節の 5 つのコマンドを、もう一度実行します。結果が 4 節と同じなら、完成です。今度は、`guard-baseline` と `guard-region` が **親の Workloads** から、`guard-cost` が **NonProd** から効いています。

## 8. 【共通】戻し方

付ける前に、戻し方を決めておきます。**すべて、管理アカウントから行います**。

| 困ったこと | 戻し方 |
|---|---|
| 1 つのポリシーを外したい（急がない） | `cdk.json` の付け先を消して、`npx cdk deploy SuzukakePolicyStack` |
| **いますぐ外したい** | コンソールの **ポリシー** → 対象のポリシー → **ターゲット** タブ → OU を選んで **デタッチ**。または下のコマンド |
| 1 つのアカウントだけ助けたい | 例外を許す OU に、そのアカウントを移す（理由と期限を記録する） |

```bash
aws organizations detach-policy --policy-id p-examplecost --target-id ou-exam-nonprod1
```

> [!CAUTION]
> 急いで画面から外したときは、あとで必ず `cdk.json` も直してください。コードと実際の設定がずれたままだと、次のデプロイで、思わぬ結果になります。
> 「SCP の種類ごと無効にする」は、戻し方では **ありません**。全部の付け先の情報が消えて、元に戻せなくなります。

## 9. 【B】変更の計画書を書こう

次の SCP を、本番も含む `Workloads` に付けることになりました。

> 「お客様の注文を守るため、DynamoDB のテーブルと RDS のデータベースを、だれにも消せないようにする」

次の順番で、計画書を作ってください。

1. `policies/scp/my-guard-delete.json` を書いて、`lint` で調べる（止めるのは `dynamodb:DeleteTable` と `rds:DeleteDBInstance`）
2. 止まることのテストと、止まらないことのテストを、2 つずつ書く。`policy_lab.py check` で確かめる
3. **こまる人がいないか** を考える。だれが、いつ、テーブルを消すことがあるか
4. 広げる順番と、次に進む条件を書く
5. 戻し方と、戻す担当を書く

<details>
<summary>解答例</summary>

**SCP の例**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ProtectData",
      "Effect": "Deny",
      "Action": ["dynamodb:DeleteTable", "rds:DeleteDBInstance"],
      "Resource": "*",
      "Condition": {
        "ArnNotLike": { "aws:PrincipalArn": "arn:aws:iam::*:role/OrganizationAccountAccessRole" }
      }
    }
  ]
}
```

**確かめること**

| 確かめること | 予想 |
|---|---|
| Developer が、開発のテーブルを消す | 拒否 |
| AccountAdmin が、本番のテーブルを消す | 拒否 |
| Developer が、テーブルの項目を 1 件読む（`dynamodb:GetItem`） | 許可 |
| `OrganizationAccountAccessRole` が、テーブルを消す | 許可（例外） |

**こまる人**

- 開発者は、開発アカウントで、作っては消す作業を毎日しています。`Workloads` 全体に付けると仕事が止まります。→ 付け先を **Prod だけ** に変えます。
- CDK や CloudFormation のデプロイで、テーブルを作り直す変更があると、本番のデプロイが失敗します。→ 失敗したほうがよい変更なので、そのままにします。ただし、担当者に知らせておきます。

**順番**：手元 → PolicyStaging（開発用のテーブルを 1 つ作って試す）→ Prod。Prod に付ける日は、デプロイのない日の午前中。

**戻し方**：管理アカウントから、Prod に付けたこの SCP だけをデタッチする。担当は `mio`、いないときは 08 章の緊急用の手順。

「付け先を変える」という結論にたどり着けたら、この演習は成功です。計画書を書く目的は、**付ける前に困りごとを見つけること** だからです。

</details>

---

## ✅ チェックリスト

- [ ] 5 つの段階を、順番に言える
- [ ] 「止まらないことの確認」がなぜ必要かを説明できる
- [ ] 急いで SCP を外すとき、どのアカウントで何をするかを言える
- [ ] SCP・RCP・宣言型ポリシーを、1 行ずつで説明できる
- [ ] 【A】5 つのコマンドの、付ける前と後の結果を記録した
- [ ] 【A】`suzukake-dev` が `NonProd` に入り、SCP が親の OU から効いている
- [ ] 【B】計画書を書いて、付け先を考え直した

## 💡 考えてみよう

- 「SCP を付けたら、`t3.micro` まで起動できなくなった」と連絡が来ました。最初に何をして、次に何を調べますか。
- 宣言型ポリシーがあるのに、なぜ SCP も使い続けるのでしょうか。

<details>
<summary>解答例</summary>

- 仕事が止まっているなら、まず管理アカウントから **その SCP を外します**。原因を調べるのは、その後です。次に、エラーの文で、どのポリシーで・**どの資源** について拒否されたかを見ます。`subnet/…` や `volume/…` について拒否されていれば、`Resource` を `instance/*` に絞り忘れています（03 章の 17）。
- 宣言型ポリシーで決められるのは、EC2 や S3 などの、用意された設定だけです。「使うリージョンを絞る」「アクセスキーを作らせない」「ログを止めさせない」のような、いろいろなサービスの **操作** を止めるには、SCP が必要です。

</details>

## 📝 SAA 試験のポイント

- 組織のポリシーは、**テスト用の OU → 小さい範囲 → 全体** の順で広げる。
- 「全アカウントで、特定のリージョン以外を使えなくする」→ **SCP** ＋ `aws:RequestedRegion`。
- 「組織の外からの S3 へのアクセスを、まとめて止める」→ **RCP** ＋ `aws:PrincipalOrgID`。

[← 05 サインインを 1 つに](05-identity-center.md) ｜ [目次](../README.md) ｜ [次へ：07 ログを 1 か所に →](07-central-logs.md)
