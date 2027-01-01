# 04 組織と OU を作ろう

[← 03 ポリシーの重なり](03-policy-lab.md) ｜ [目次](../README.md) ｜ [次へ：05 サインインを 1 つに →](05-identity-center.md)

## この章のゴール

- ルート・OU・アカウントの関係を、図にして説明できる
- 「同じルールを使うもの」で OU を分けられる
- 【A】組織・OU・メンバーアカウントを作り、管理アカウントから入れる
- 【B】すずかけ文具の新しい要望に合わせて、OU の形を設計し直せる

---

> [!WARNING]
> 【A】の作業をすると、**無料プランは有料プランに変わり**、メンバーアカウントは **閉じてから約 90 日残ります**。02 章の 1〜3 節を読んでいない人は、先に戻って読んでください。

## 1. 【共通】組織の形

![すずかけ文具の OU の設計](../images/ou-design.svg)

組織は、木の形をしています。

- いちばん上に **ルート（Root）** が 1 つだけあります。ここに付けたポリシーは、管理アカウント以外の全部に効きます。
- ルートの下に **OU** を作ります。OU の中に OU を入れられます（5 段まで）。
- 1 つのアカウントは、**1 つの場所にだけ** 入ります。2 つの OU に同時には入れません。

> [!CAUTION]
> 組織の「ルート（Root）」と、アカウントの「ルートユーザー」は、名前が似ているだけで **別のもの** です。前者は木の根もと、後者はアカウントを作ったときのメールアドレスで入る、いちばん強いユーザーです。

### OU を分けるときの考え方

会社の部署の図を、そのまま OU にしたくなります。けれども、AWS の資料では **部署ではなく、必要なルールや役割で分ける** ことがすすめられています。理由は 2 つです。

1. **ポリシーを付ける単位だから**。「営業部」と「総務部」に付けたいルールが同じなら、分けても手間が増えるだけです。
2. **部署はよく変わるから**。組織変更のたびにアカウントを動かすと、効いているルールも変わってしまいます。

すずかけ文具では、次の質問で OU を決めました。

| 質問 | 答え | OU |
|---|---|---|
| ふつうの開発者を、入れてはいけないアカウントは？ | ログ | Security |
| お客様に影響が出るシステムは？ | ネットショップの本番 | Workloads / Prod |
| まちがえても、お客様に影響が出ないものは？ | 開発 | Workloads / NonProd |
| 新しいルールを、最初に付けて試す場所は？ | 試し用のアカウント | PolicyStaging |

本番と開発の両方に付けたいルール（リージョンの制限など）は、親の **Workloads** に 1 回だけ付けます。違うルール（EC2 の大きさ）は、子の **NonProd** だけに付けます。

> [!TIP]
> OU の段は、増やすほど「どこで何が効いているか」が分かりにくくなります。5 段まで作れますが、2〜3 段で足りることがほとんどです。

### よく使われる OU

AWS の資料には、ほかにも次のような OU が紹介されています。**全部を作る必要はありません**。困ってから足しましょう。

| OU | 使いみち |
|---|---|
| Infrastructure | 共有のネットワークや DNS |
| Sandbox | 社員が自由に試す場所。会社のネットワークやデータとはつながない |
| Suspended | 閉じる予定のアカウント。ほとんど何もできない SCP を付けておく |
| Exceptions | どうしても、いつものルールに合わせられないアカウント |
| Transitional | 会社の合併などで、よそから引っ越してきた途中のアカウント |

## 2. 【A】組織を作る

> [!IMPORTANT]
> ここから先は、**管理アカウントにするアカウント** で、ルートユーザーではなく管理者権限の作業用ユーザーを使います。画面の右上のアカウント ID を、もう一度確かめてください。

1. コンソールの検索で **AWS Organizations** を開きます。
2. **組織を作成する** を押します。
3. 組織の ID（`o-` で始まる）が表示されたら、02 章の表に控えます。
4. 管理アカウントのメールアドレスに **確認のメール** が届いたら、24 時間以内にリンクを押します（よそのアカウントを組織に招待するときに必要です）。

コンソールで作ると、最初から **すべての機能** が有効になります。もう 1 つの「一括請求だけ」の形では、SCP が使えません。

ターミナルでも確かめましょう。

```bash
aws organizations describe-organization --query "Organization.[Id,FeatureSet,MasterAccountId]" --output table
aws organizations list-roots --query "Roots[0].[Id,Name]" --output text
```

- `FeatureSet` が `ALL` になっていること
- `MasterAccountId` が、自分の管理アカウントの ID になっていること
- 2 つ目のコマンドで出た `r-` で始まる文字列が、**ルートの ID** です。表に控えます

### 最初から付いている SCP を見る

2026 年 7 月 10 日より後にコンソールで作った組織では、SCP が最初から有効で、メンバーを守る SCP がルートに付いています。左のメニューの **ポリシー** → **サービスコントロールポリシー** を開くと、次の 2 つが見えるはずです。

| ポリシー | 内容 |
|---|---|
| `FullAWSAccess` | すべてを許可（上限を広げておくためのもの。**外さないでください**） |
| 組織から抜ける・アカウントを閉じるのを止めるポリシー | メンバーの側から `organizations:LeaveOrganization` と `account:CloseAccount` を実行できなくする |

2 つ目の中身は、03 章で使った `policies/scp/default-org-protection.json` と同じ考え方です。メンバーアカウントを乗っ取った人が、組織から抜けてルールをすり抜けることを防ぎます。

「サービスコントロールポリシー」が **無効** と表示されるときは、**サービスコントロールポリシーを有効にする** を押してください。次のコマンドでも有効にできます（`r-exam` は自分のルートの ID に変えます）。

```bash
aws organizations enable-policy-type --root-id r-exam --policy-type SERVICE_CONTROL_POLICY
```

> [!CAUTION]
> 一度有効にした SCP の **種類ごと** 無効にすると、全部の OU・アカウントから SCP が外れ、付け先の情報は元に戻せません。困ったときは、種類を無効にするのではなく、**1 つのポリシーを外して** ください（06 章）。

## 3. 【A】OU を作る

OU は無料です。5 つとも作っておきましょう。

まず 1 つ、コンソールで作ります。

1. **AWS アカウント** のページを開きます。
2. 木の図で、**Root** の横のチェックを入れます。
3. **アクション** → **組織単位** の **新規作成** を選びます。
4. 名前に `PolicyStaging` と入れて、**組織単位の作成** を押します。

残りは、ターミナルで作ってみます。`r-exam` は、自分のルートの ID に変えてください。

```bash
aws organizations create-organizational-unit --parent-id r-exam --name Security
aws organizations create-organizational-unit --parent-id r-exam --name Workloads
```

`Workloads` の結果に出た `"Id": "ou-…"` を、次のコマンドの `--parent-id` に使います。

```bash
aws organizations create-organizational-unit --parent-id ou-exam-workload1 --name NonProd
aws organizations create-organizational-unit --parent-id ou-exam-workload1 --name Prod
```

コンソールの木の図が、次の形になれば成功です。

```text
Root
├─ PolicyStaging
├─ Security
├─ Workloads
│   ├─ NonProd
│   └─ Prod
└─ （管理アカウント）
```

5 つの OU の ID を、02 章の表に控えます。あとからまとめて見るときは、次のコマンドを使います。

```bash
aws organizations list-organizational-units-for-parent --parent-id r-exam --query "OrganizationalUnits[].[Name,Id]" --output table
aws organizations list-organizational-units-for-parent --parent-id ou-exam-workload1 --query "OrganizationalUnits[].[Name,Id]" --output table
```

このコマンドは、**すぐ下の段だけ** を表示します。1 つ目で `PolicyStaging`・`Security`・`Workloads` の 3 つ、2 つ目で `NonProd`・`Prod` の 2 つが出ます。

## 4. 【A】メンバーアカウントを作る

> [!WARNING]
> ここが **戻しにくい操作** です。作ったアカウントは、閉じてから約 90 日残ります。**1 つだけ** 作ります。ログ用と本番用のアカウントは、この教材では作りません（図で学びます）。

1. **AWS アカウント** のページで、**AWS アカウントを追加** を押します。
2. **AWS アカウントを作成** を選び、次のように入れます。

   | 項目 | 値 |
   |---|---|
   | AWS アカウント名 | `suzukake-dev` |
   | アカウント所有者の E メールアドレス | 02 章で用意した、開発アカウント用のアドレス |
   | IAM ロール名 | `OrganizationAccountAccessRole`（最初から入っている値のまま） |

3. **AWS アカウントを作成** を押します。

数分で、`suzukake-dev` が **Root の直下** に表示されます。アカウント ID（12 桁）を控えてください。

> [!NOTE]
> できたばかりのアカウントは、まだ中の準備が終わっていないことがあります。次の節でエラーになるときは、1 時間ほど待ってからやり直してください。

### ロール `OrganizationAccountAccessRole` とは

組織でアカウントを作ると、その中に **管理者の権限を持つロール** が 1 つ、自動で作られます。このロールの信頼ポリシーには「管理アカウントの人なら、切り替えてよい」と書かれています。

とても便利ですが、**管理アカウントに入れる人は、全部のメンバーアカウントの管理者になれる** という意味でもあります。管理アカウントを守ることが、いちばん大事な理由です。

> [!TIP]
> よそで作ったアカウントを組織に「招待」したときは、このロールは自動では作られません。必要なら、自分で作ります。

## 5. 【A】試し用の OU に移す

`suzukake-dev` は、いまルートの直下にいます。ルールを試すために、`PolicyStaging` に移します。

1. **AWS アカウント** のページで、`suzukake-dev` の横のチェックを入れます。
2. **アクション** → **AWS アカウント** の **移動** を選びます。
3. `PolicyStaging` を選んで、**AWS アカウントの移動** を押します。

コマンドでは、次のようになります（あとの章で使います）。

```bash
aws organizations move-account --account-id 444455556666 --source-parent-id r-exam --destination-parent-id ou-exam-staging1
```

> [!IMPORTANT]
> アカウントを移すと、**効くポリシーがその場で変わります**。前の OU のルールは外れ、新しい OU のルールが付きます。本番のアカウントを移すときは、「外れるルール」と「新しく付くルール」の両方を、先に書き出してください。

## 6. 【A】メンバーアカウントに入ってみる

管理アカウントから、ロールを切り替えて `suzukake-dev` に入ります。

1. コンソールの右上のユーザー名 → **ロールの切り替え** を選びます。
2. 次のように入れて、**ロールの切り替え** を押します。

   | 項目 | 値 |
   |---|---|
   | アカウント ID | `suzukake-dev` の 12 桁の ID |
   | IAM ロール名 | `OrganizationAccountAccessRole` |
   | 表示名 | `dev-admin` |
   | 表示色 | 目立つ色（赤など） |

3. 右上の表示が `dev-admin` に変わったら、切り替え成功です。
4. S3 や EC2 の画面を開いて、**何もない** ことを確かめます。新しいアカウントだからです。
5. 右上のメニューの **戻る** を押して、元の管理アカウントに戻ります。

> [!NOTE]
> - ルートユーザーでは、ロールの切り替えができません。
> - 作業用ユーザーが `AdministratorAccess` でないときは、`sts:AssumeRole` の許可も必要です。
> - 複数のセッションを同時に使う設定（マルチセッション）を有効にしている人は、**セッションを追加** を押すと、その中に **ロールの切り替え** があります。
> - メニューの日本語の名前は、変わることがあります。

これで、アカウントが 2 つある組織ができました。ただし、毎回このロールで入るのは、よいやり方ではありません。だれでも管理者になってしまうからです。次の章で、**人ごとに、役割に合った権限で入る** 仕組みを作ります。

## 7. 【共通】アカウントは、コードで作らないの？

このあと、SCP やログの設定は CDK（コード）で作ります。それなら、アカウントもコードで作りたくなります。

CloudFormation には `AWS::Organizations::Account` があり、アカウントをコードで作れます。この教材で使わないのは、次の理由からです。

- **スタックを消しても、アカウントは消えない**（既定では、スタックから外れて残るだけ）。「作ったものはコードで消せる」という感覚で使うと、まちがえます。
- 同時に何個も作れないので、順番の工夫がいる。
- 年に数回の作業なら、手で確かめながら作るほうが安全。

アカウントを何十個も作る会社では、**AWS Control Tower** の Account Factory などを使って、申請から設定までを自動にします（08 章）。

## 8. 【B】OU の設計をやり直してみよう

すずかけ文具に、新しい要望が 3 つ来ました。

> 1. 新入社員が、AWS を自由に試せるアカウントがほしい（`playground`）。ただし、大きいサーバーは作れないように。
> 2. 会計ソフトを動かすアカウントがほしい（`accounting`）。社内だけで使う、本番のシステム。
> 3. 来月で使わなくなるアカウント（`old-campaign`）がある。閉じるまでの間、だれも新しいものを作らないようにしたい。

### やってみよう

1. `lab/organization.json` を写して、`lab/my-organization.json` を作ります。
2. `accounts` に 3 つのアカウントを足します。ID は、本物の番号ではなく `"PLAYGROUND-ID"` のような文字で書きます。

   ```json
   "playground": { "id": "PLAYGROUND-ID", "note": "新入社員の練習用" },
   ```

3. `children` に、必要な OU を足し、アカウントを入れます。付ける SCP の名前は、`policies/scp/` のファイル名（`.json` を除いたもの）です。
4. `tools` フォルダーで、形を表示して確かめます。

   ```bash
   python policy_lab.py tree --org ../lab/my-organization.json
   ```

5. `lab/my-playground.json` を作り、「playground の人が大きい EC2 を起動する」が拒否されることを確かめます。

   ```json
   {
     "principal": { "type": "role", "account": "playground", "name": "Newcomer", "identity": ["developer"] },
     "action": "ec2:RunInstances",
     "resource": "arn:aws:ec2:ap-northeast-1:PLAYGROUND-ID:instance/*",
     "resourceAccount": "playground",
     "region": "ap-northeast-1",
     "context": { "ec2:InstanceType": "m7i.4xlarge" }
   }
   ```

   ```bash
   python policy_lab.py check ../lab/my-playground.json --org ../lab/my-organization.json
   ```

<details>
<summary>解答例</summary>

正解は 1 つではありません。例を示します。

| アカウント | 置く場所 | 理由 |
|---|---|---|
| `playground` | 新しい OU **Sandbox**（ルートの直下）。`FullAWSAccess`・`guard-baseline`・`guard-region`・`guard-cost` | NonProd にも似たルールがありますが、NonProd は「製品の開発」の場所です。練習用は、会社のデータとつながらない別の OU にして、あとから「1 か月ごとに中身を消す」などのルールを足せるようにします |
| `accounting` | **Workloads / Prod** | 社内用でも、止まると仕事が困るので本番です。新しい OU はいりません |
| `old-campaign` | 新しい OU **Suspended** | 「見る・消す」だけを残して、作る操作を止める SCP を付けます |

`Sandbox` の書き方の例です。

```json
{
  "name": "Sandbox",
  "scp": ["FullAWSAccess", "guard-baseline", "guard-region", "guard-cost"],
  "accounts": ["playground"]
}
```

`playground` を NonProd に入れる答えも、「OU を増やしたくないから」という理由があれば正しい選び方です。大切なのは、**どのルールを付けたいかから決めたか** です。

</details>

---

## ✅ チェックリスト

- [ ] 「組織のルート」と「ルートユーザー」の違いを説明できる
- [ ] すずかけ文具で、Workloads を NonProd と Prod の親にした理由を説明できる
- [ ] アカウントを別の OU に移すと、何が起きるかを言える
- [ ] 【A】組織・5 つの OU・`suzukake-dev` ができ、`suzukake-dev` が `PolicyStaging` に入っている
- [ ] 【A】ID を全部、02 章の表に控えた
- [ ] 【A】`OrganizationAccountAccessRole` に切り替えて、戻れた
- [ ] 【B】`my-organization.json` を作り、`tree` と `check` で確かめた

## 💡 考えてみよう

- 管理アカウントに入れる人が 10 人いる会社があります。何が心配でしょうか。
- 「開発部」と「営業部」で OU を分けた会社が、半年後に困ったそうです。どんなことが起きたと思いますか。

<details>
<summary>解答例</summary>

- 管理アカウントの管理者は、`OrganizationAccountAccessRole` を使って **全部のメンバーアカウントの管理者** になれます。しかも、管理アカウントには SCP が効きません。10 人のうち 1 人の認証情報が盗まれるだけで、会社全体が危険になります。人数を減らし、できる仕事は委任管理者に任せます。
- 「営業部の本番」と「開発部の本番」に、同じ本番用のルールを 2 回付けることになります。片方だけ直し忘れると、ルールがずれていきます。また、部署の統合でアカウントを移すたびに、効いているルールが変わります。

</details>

## 📝 SAA 試験のポイント

- **一括請求だけ** の組織では SCP が使えない。**すべての機能** を有効にする必要がある。
- SCP は、**ルート・OU・アカウント** に付けられる。
- 組織で作ったアカウントには `OrganizationAccountAccessRole` が自動でできる。招待したアカウントには、できない。

[← 03 ポリシーの重なり](03-policy-lab.md) ｜ [目次](../README.md) ｜ [次へ：05 サインインを 1 つに →](05-identity-center.md)
