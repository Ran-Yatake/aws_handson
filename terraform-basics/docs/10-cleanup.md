# 10 後片付け（必ず実施）

[← 09 CDK と見比べよう](09-cdk.md) ｜ [目次](../README.md) ｜ [次へ：11 発展課題 →](11-next-steps.md)

## この章のゴール

- 作った環境を、正しい順番で全部消した
- 本番用の **守り** を、自分の手で外してから消した
- **state のバケットを、いちばん最後に** 消した
- `tools/leftovers.py` で、消し残りがないことを確かめた

---

> [!WARNING]
> この教材には **時間課金のものはありません** が、表・バケット・ログは、置いてある量に応じて、わずかに課金されます。また、**認証のない API が公開されたまま** になります。実習が終わったら、その日のうちに片付けてください。

![後片付けの順番](../images/cleanup.svg)

> [!CAUTION]
> **state のバケットを先に消してはいけません**。中の記録がなくなると、Terraform は「何を作ったか」がわからなくなり、`destroy` で消せなくなります。順番を守ってください。

まず、何が残っているかを見ます（`work/` で、02 章の仮想環境を有効にして実行します）。

```bash
python ../tools/leftovers.py
```

このスクリプトは **読むだけ** で、何も消しません。途中の章でやめた人は、ここに出たものだけを消せば大丈夫です。

## 1. CDK 版を消す（09 章でデプロイした人だけ）

```bash
cd ../infra
npx cdk destroy
cd ../work
```

`Are you sure you want to delete: HinataCdk (y/n)?` に `y` と答えます。

## 2. 練習用を消す

`work/` で行います。

```bash
terraform destroy
```

```text
Plan: 0 to add, 0 to change, 17 to destroy.
…
Do you really want to destroy all resources?
  Terraform will destroy all your managed infrastructure, as shown above.
  There is no undo. Only 'yes' will be accepted to confirm.

  Enter a value: yes
```

`destroy` も、先に予定を見せてくれます。**`hinata-practice` のものだけ** が並んでいることを確かめてから、`yes` と答えます。作ったときと **反対の順番** で消えていきます。

> [!NOTE]
> 03〜05 章で終わりにした人も、ここは同じです。state が手元（`work/terraform.tfstate`）にあるので、`terraform destroy` だけで消えます。この後は、3・5 節を飛ばしてください（05 章の途中でやめた人は、4 節を必ず行います）。

## 3. 本番用の守りを外して、消す

本番用の表には、削除保護が付いています。07 章で説明したとおり、そのまま `destroy` すると、**API などが消えた後で、表のところで止まります**。先に守りを外します。

```bash
cd ../terraform/envs/prod
terraform apply "-var=protect_data=false"
```

```text
  # module.notice_board.aws_dynamodb_table.notices will be updated in-place
      ~ deletion_protection_enabled = true -> false
  …
  # module.notice_board.aws_s3_bucket.flyers will be updated in-place
      ~ force_destroy               = false -> true

Plan: 0 to add, 2 to change, 0 to destroy.
```

**`2 to change`**（表とバケット）を確かめて、`yes` と答えます。次に消します。**同じ `-var` を付けます**。

```bash
terraform destroy "-var=protect_data=false"
```

> [!NOTE]
> 「2 回に分けるのは面倒だ」と感じたら、その感覚が正解です。**わざわざ手間をかけないと消せない** ことが、守りの役割です。

`envs/dev` も作った人は、そちらも消します。

```bash
cd ../dev
terraform destroy
```

教材のいちばん上のフォルダに戻っておきます（`envs/prod` からも `envs/dev` からも同じです）。

```bash
cd ../../..
```

## 4. 練習問題の残りを消す

05 章・06 章で片付けていれば、何も残っていません。まだの人だけ、教材のいちばん上のフォルダから行います。

```bash
cd labs/refactor
terraform destroy
aws ssm delete-parameter --name /hinata-lab/opening-hours --region ap-northeast-1
cd ../..
```

`opening-hours` は、05 章で Terraform から手放したので、`destroy` では消えません。`ParameterNotFound` と出たら、もう消えています。Git Bash の人は、`aws ssm` の行を PowerShell で実行してください。

`labs/secret` と `samples/hcl-basics` は、AWS に何も作っていません。

## 5. state のバケットを、最後に消す

**2・3 節が終わったことを、もう一度確かめます**。コンソールの **S3** で `hinata-tfstate-…` を開き、`practice/terraform.tfstate` などを見てもよいのですが、いちばん確かなのは次の方法です（教材のいちばん上のフォルダで）。

```bash
python tools/leftovers.py
```

`★` が **`hinata-tfstate-…` の 1 つだけ** になっていれば、進めます。CDK 版をデプロイした人は、`/aws/lambda/HinataCdk-…` のロググループも出ることがありますが、state とは関係がないので、進んでかまいません（6 節で消します）。

```bash
cd terraform/bootstrap
terraform apply "-var=allow_destroy=true"
terraform destroy "-var=allow_destroy=true"
```

1 つ目のコマンドで、「中身があっても消してよい」という設定（`force_destroy`）に変えます。バージョニングで残っている古い版も、まとめて消えます。2 つ目で、バケットを消します。

> [!WARNING]
> ここまで進むと、state の記録は **戻せません**。ほかの環境が残っていないことを、必ず確かめてから行ってください。

## 6. 消し残りを確かめる

```bash
cd ../..
python tools/leftovers.py
```

`この教材のリソースは見つかりませんでした。おつかれさまでした。` と出れば、完了です。

| 表示 | 意味 | すること |
|---|---|---|
| `★` の行 | 残っている | 上の手順に戻る。または下の表を見る |
| `？ 調べられませんでした` | 権限がない、またはつながらない | サインインし直す。または、コンソールで自分で見る |
| `なし` | 残っていない | 何もしない |

### state をなくしてしまい、destroy で消せないとき

コンソールで、次の順番で消します。名前は全部 `hinata-` で始まります。

1. **API Gateway** → API を選んで削除
2. **Lambda** → 関数を削除
3. **DynamoDB** → 表（削除保護があれば、**追加の設定** でオフにしてから）を削除
4. **S3** → バケットを **空にする** → **削除**
5. **CloudWatch** → **ロググループ** → `/aws/lambda/hinata-…` を削除
6. **IAM** → **ロール** → `hinata-…-api-role` を削除

> [!NOTE]
> CDK 版をデプロイした人は、裏方の Lambda のロググループ（`/aws/lambda/HinataCdk-…`）が残ることがあります。Lambda が自分で作ったもので、スタックの管理の外だからです。5 と同じ方法で消します。

### 残してよいもの

| もの | 理由 | 料金 |
|---|---|---|
| `CDKToolkit` スタックとそのバケット | ほかの教材の CDK でも使う | 置いてあるファイルの分だけ。ほぼ 0 円 |
| 予算アラート | 次の教材でも使う | 残してよい |
| 手元の `.terraform/`・`.tfstate` | AWS には関係ない | なし。大きいので、**全部消し終わった後なら** フォルダごと消してよい |

> [!NOTE]
> 本番用の表は、ポイントインタイムリカバリを **切ってから** 消しました。有効なまま消すと、DynamoDB が **システムバックアップ** を 1 つ自動で作り、35 日後に自動で消します（追加料金なし）。`leftovers.py` の最後に「参考」として出ることがあっても、そのままで大丈夫です。

最後に、サインアウトします。`aws configure sso` の人は `aws sso logout`、`aws login` の人は `aws logout` です。

---

## ✅ チェックリスト

- [ ] CDK 版（作った人だけ）と、練習用を消した
- [ ] 本番用の守りを外し（`2 to change`）、消した
- [ ] `/hinata-lab/opening-hours` が残っていない
- [ ] state のバケットを、**最後に** 消した
- [ ] `leftovers.py` の最後に「見つかりませんでした」と出た

## 💡 考えてみよう

- `terraform destroy` は便利ですが、本番の環境で、だれでも実行できるのは危険です。どんな守り方があるでしょうか。
- 05 章で手放した `opening-hours` は、自分で覚えて消しました。50 個あったら、どうやって見つけますか。

<details>
<summary>解答例</summary>

- 本番を触れる権限を、**CI/CD のロールだけ** に渡す。AWS 側の削除保護を付ける。本番の state を、ふだんのユーザーから読めないようにする。アカウントを分けて、SCP（組織のルール）で削除を禁じる、などを重ねます。
- **タグ** と **名前の付け方** です。この教材では、名前を全部 `hinata` で始めたので、`leftovers.py` で探せました。Terraform の外に出すものにも、持ち主のタグを付けておきます。

</details>

## 📝 SAA 試験のポイント

- **DynamoDB の削除保護** は、外すまで表を消せない。
- ポイントインタイムリカバリが有効な表を消すと、**システムバックアップが 35 日残る**（追加料金なし）。
- **バージョニングが有効なバケット** は、古い版と削除マーカーも消さないと、空にならない。古い版にも **保存の料金** がかかる（ライフサイクルで自動で消せる）。
- CloudFormation で、スタックごとの削除を防ぐのは **終了保護**。

[← 09 CDK と見比べよう](09-cdk.md) ｜ [目次](../README.md) ｜ [次へ：11 発展課題 →](11-next-steps.md)
