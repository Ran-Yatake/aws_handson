# 04 グループとポリシーで最小権限にしよう

[← 03 ルートユーザーとサインイン](03-root-and-users.md) ｜ [目次](../README.md) ｜ [次へ：05 評価ロジック →](05-evaluation-logic.md)

## この章のゴール

- **AWS 管理ポリシー**・**カスタマー管理ポリシー**・**インラインポリシー** の違いを説明できる
- 職種ごとの **IAM グループ** を作り、3 人を入れた
- ポリシーの JSON（`Effect`・`Action`・`Resource`・`Condition`）を読み書きできる
- S3 の **自分の職種のフォルダだけ** を読み書きできるポリシーを作り、実際に確かめた
- **リージョン制限**（`aws:RequestedRegion`）と、（任意）**タグによる制御**（ABAC）を体験した

---

## 1. ポリシーの種類

ユーザー・グループ・ロールに付けるポリシー（**ID ベースのポリシー**）には、3 つの種類があります。

| 種類 | だれが作る | 特徴 | 例 |
|---|---|---|---|
| **AWS 管理ポリシー** | AWS | すぐ使える。AWS が中身を更新する。**自分では変えられない** | `ReadOnlyAccess`、`AmazonS3ReadOnlyAccess`、職務機能の `Billing` |
| **カスタマー管理ポリシー** | 自分 | 自分の会社に合わせて書ける。**複数のユーザー・グループ・ロールで使い回せる**。版（バージョン）が 5 つまで残る | この章の `tsubame-designers-s3` |
| **インラインポリシー** | 自分 | 1 つのユーザー・グループ・ロールに **直接埋め込む**。使い回せない。消すと一緒に消える | 「このロールだけの特別な権限」 |

> [!TIP]
> ふだんは **管理ポリシー**（AWS 管理・カスタマー管理）を使います。AWS 管理ポリシーは便利ですが、**広すぎる** ことが多いので、慣れてきたらカスタマー管理ポリシーで絞り込みます。

## 2. グループを作り、AWS 管理ポリシーを付ける

**ユーザー 1 人ずつにポリシーを付けない** のが基本です。職種（部署）ごとの **グループ** に付けておけば、人が増えても「グループに入れるだけ」で済みます。

1. IAM の左のメニュー → **ユーザーグループ**（User groups）→ **グループを作成**（Create group）を押します。
2. 次の 3 つのグループを作ります。**ユーザーをグループに追加** の欄で、そのグループに入れる人にチェックし、**許可ポリシーを添付** の欄で、ポリシーを検索してチェックします。

   | グループ名 | 入れるユーザー | 付ける AWS 管理ポリシー | 理由 |
   |---|---|---|---|
   | `tsubame-designers` | `tsubame-hana` | （なし） | デザイナーは S3 のフォルダだけでよい（5 で付ける） |
   | `tsubame-developers` | `tsubame-ken` | **ReadOnlyAccess** | 開発者は AWS の設定を **見る** ことが多い |
   | `tsubame-accounting` | `tsubame-mio` | **Billing**（種類が「AWS 管理 - 職務機能」のもの） | 経理は請求の画面を見る |

3. **グループを作成** を押します。

> [!NOTE]
> **職務機能**（Job function）の AWS 管理ポリシーは、「経理」「データベース管理者」「ネットワーク管理者」など、**仕事の役割** に合わせて AWS が用意したものです。`Billing` の正式な ARN は `arn:aws:iam::aws:policy/job-function/Billing` です。

> [!WARNING]
> **ReadOnlyAccess** は、「ほぼすべてのサービスを **見る** だけ」の権限ですが、**S3 のファイルの中身を読む**（`s3:GetObject`）ことも含まれます。つまり、けんは **経理の請求書のファイルも読めてしまいます**。5 で確かめ、05 章で直します。

**確認用（CLI）**：

```bash
aws iam list-groups-for-user --user-name tsubame-ken --query 'Groups[].GroupName'
aws iam list-attached-group-policies --group-name tsubame-developers
```

## 3. ポリシーの JSON を読む

カスタマー管理ポリシーは **JSON** で書きます。`policies/tsubame-designers-s3.json` を開いてみましょう。

![ポリシーの JSON の部品](../images/policy-anatomy.svg)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ListOnlyDesignAndSharedFolders",
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::tsubame-files-<ACCOUNT_ID>",
      "Condition": {
        "StringLike": { "s3:prefix": ["", "design/*", "shared/*"] }
      }
    },
    {
      "Sid": "ReadWriteDesignFolder",
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
      "Resource": "arn:aws:s3:::tsubame-files-<ACCOUNT_ID>/design/*"
    }
  ]
}
```

| 部品 | 意味 |
|---|---|
| `Version` | ポリシーの文法の版。いつも **`2012-10-17`**（日付ですが、変えません） |
| `Statement` | ルール（ステートメント）の **リスト**。いくつでも書ける |
| `Sid` | ステートメントの名前（任意。わかりやすい英数字で） |
| `Effect` | **`Allow`**（許可）か **`Deny`**（拒否） |
| `Action` | 操作。`サービス:API の名前`（例：`s3:GetObject`）。`*` でまとめて書ける（例：`s3:Get*`） |
| `Resource` | 対象のリソースの **ARN** |
| `Condition` | （任意）**条件**。「〜のときだけ」を書く。`条件の演算子: { 条件キー: 値 }` の形 |

このファイルには、次の 4 つのステートメントがあります。

1. **`SeeBucketListInConsole`**：コンソールでバケットの一覧を表示するための `s3:ListAllMyBuckets` など
2. **`ListOnlyDesignAndSharedFolders`**：バケットの中の **一覧**（`s3:ListBucket`）は、プレフィックスが空（いちばん上）・`design/`・`shared/` のときだけ
3. **`ReadWriteDesignFolder`**：`design/` の中のファイルの **読み・書き・削除**
4. **`ReadSharedFolder`**：`shared/` の中のファイルの **読み** だけ

> [!IMPORTANT]
> **`s3:ListBucket` の `Resource` は「バケット」**（`arn:aws:s3:::バケット名`）、**`s3:GetObject` などの `Resource` は「オブジェクト」**（`arn:aws:s3:::バケット名/キー`）です。ここをまちがえると、「許可したはずなのに拒否される」原因になります。S3 のポリシーでいちばん多いまちがいです。

## 4. カスタマー管理ポリシーを作る

02 章の 8 の方法で、`<ACCOUNT_ID>` を自分のアカウント ID に置き換えた JSON を用意してから、進めます。

1. IAM の左のメニュー → **ポリシー**（Policies）→ **ポリシーの作成**（Create policy）を押します。
2. **ポリシーエディタ** の **JSON** を選び、最初から入っている中身を **すべて消して**、`tsubame-designers-s3.json`（置き換え済み）の中身を貼り付けます。
3. 画面の下に **エラー**（赤）や **警告**（黄色）が出ていないかを見ます。`<ACCOUNT_ID>` が残っているとエラーになります。
4. **次へ** を押し、**ポリシー名** に `tsubame-designers-s3` を入れ、**ポリシーの作成** を押します。

同じように、あと 2 つ作ります。

| ポリシー名 | ファイル |
|---|---|
| `tsubame-developers-s3` | `policies/tsubame-developers-s3.json`（`dev/` の読み書き・`shared/` の読み） |
| `tsubame-accounting-s3` | `policies/tsubame-accounting-s3.json`（`accounting/` の読み書き・`shared/` の読み） |

作ったポリシーを、グループに付けます。

1. **ユーザーグループ** → `tsubame-designers` → **許可**（Permissions）のタブ → **許可を追加** → **ポリシーをアタッチ** を押します。
2. 検索欄に `tsubame-` と入れ、`tsubame-designers-s3` にチェックして **ポリシーをアタッチ** を押します。
3. 同じように、`tsubame-developers` に `tsubame-developers-s3`、`tsubame-accounting` に `tsubame-accounting-s3` を付けます。

> [!TIP]
> ポリシーの画面の **ポリシーの使用状況**（Entities attached）のタブで、そのポリシーが **どこに付いているか** を確かめられます。**付いていないポリシーは、何の効果もありません**。

## 5. 3 人で確かめる

プライベートウィンドウで、1 人ずつサインインして確かめます（確かめたら、ウィンドウを閉じて次の人へ）。

**はな（`tsubame-hana`）**

1. S3 を開き、バケット `tsubame-files-<アカウント ID>` を開きます。4 つのフォルダが見えます。
2. `design/` を開き、`logo-concept.txt` を選んで **開く** を押します。中身が表示されれば OK（**読める**）。
3. `design/` で **アップロード** を押し、自分の PC の適当なテキストファイル（例：`hello.txt`）をアップロードします。成功すれば OK（**書ける**）。
4. `shared/` を開き、`notice.txt` を **開く** と読めます。でも、`shared/` に **アップロード** すると **失敗** します（読みだけ）。
5. `dev/` や `accounting/` を開くと、**一覧が表示されず、エラー** になります。

**みお（`tsubame-mio`）**：`accounting/` が読み書きでき、`design/`・`dev/` は見られないことを確かめます。**請求とコスト管理**（Billing and Cost Management）のホームが見られることも確かめましょう（`Billing` の職務機能ポリシー）。

**けん（`tsubame-ken`）**：`dev/` が読み書きできることを確かめます。次に、`accounting/` を開いて、`invoices.csv` を **開いて** みてください。

![フォルダごとの権限](../images/folder-access.svg)

> [!CAUTION]
> けんは、**経理の請求書（`accounting/invoices.csv`）を読めてしまいます**。`tsubame-developers-s3` は `accounting/` を許可していませんが、同じグループに付けた **ReadOnlyAccess** が、すべての S3 の読み取りを許可しているからです。**ポリシーは「足し算」**（どれか 1 つで許可されていれば許可）で効きます。05 章で、**明示的な Deny** を使って直します。

**確認用（スクリプト）**：管理者の権限で `tools/access_matrix.py` を動かすと、ポリシーシミュレーターの API で、3 人 × 4 フォルダの権限を表にできます（実際にはファイルを操作しません）。

```bash
python access_matrix.py
```

```text
ユーザー                操作             design/      dev/         accounting/  shared/
---------------------------------------------------------------------------------------
tsubame-hana        s3:GetObject   OK           --           --           OK
tsubame-hana        s3:PutObject   OK           --           --           --
tsubame-ken         s3:GetObject   OK           OK           OK           OK
tsubame-ken         s3:PutObject   --           OK           --           --
tsubame-mio         s3:GetObject   --           --           OK           OK
tsubame-mio         s3:PutObject   --           --           OK           --
```

けんの `s3:GetObject` が、**全部 OK** になっています（ReadOnlyAccess のため）。

## 6. リージョンを制限する（`aws:RequestedRegion`）

つばめデザインは、**東京リージョンだけ** を使うことにしました。ほかのリージョンでリソースを作られると、**消し忘れ** や **気づかない費用** の原因になります。開発者のグループに、「東京以外は拒否」のポリシーを付けます。

`policies/tsubame-region-guard.json` を開きます。

```json
{
  "Sid": "DenyOutsideTokyoExceptGlobalServices",
  "Effect": "Deny",
  "NotAction": ["iam:*", "sts:*", "organizations:*", "budgets:*", "cloudfront:*", "route53:*", "..."],
  "Resource": "*",
  "Condition": {
    "StringNotEquals": { "aws:RequestedRegion": ["ap-northeast-1", "us-east-1"] }
  }
}
```

- **`aws:RequestedRegion`** は、「どのリージョンの API を呼んでいるか」を表す **グローバルな条件キー** です。
- **`StringNotEquals`** で「東京（とバージニア北部）**以外** なら」、**`Deny`** で拒否します。
- **`NotAction`** は「ここに書いた **以外** の操作」です。IAM・CloudFront・Route 53 などの **グローバルなサービス** は、リージョンが `us-east-1` として扱われることが多いので、拒否の対象から外しています。`us-east-1` を許可のリストに入れているのも同じ理由です。

> [!NOTE]
> このポリシーは **何も許可しません**（`Deny` だけ）。「許可は ReadOnlyAccess など別のポリシーで、**上限は Deny で**」という組み合わせ方は、よく使う形です。

1. 4 と同じ手順で、`tsubame-region-guard.json` から **カスタマー管理ポリシー** `tsubame-region-guard` を作ります。
2. グループ `tsubame-developers` に付けます。
3. けんでサインインし、右上のリージョンを **東京** にして **EC2** を開きます。**インスタンス** の一覧が（空でも）エラーなく表示されれば OK です。
4. リージョンを **アジアパシフィック (大阪) ap-northeast-3** に切り替えます。EC2 のダッシュボードや一覧で、**「…を実行する権限がありません」** のエラーが出ることを確かめます。
5. リージョンを東京に戻します。

> [!WARNING]
> `NotAction` のリストは、**この教材で困らない程度に絞った学習用のもの** です。本番で同じことをするときは、AWS のドキュメントの「リクエストされたリージョンに基づいて AWS へのアクセスを拒否する」の例を確認し、使っているグローバルなサービスを漏れなく入れてください。会社全体で制限するなら、Organizations の **SCP** で行うのが一般的です（05 章）。

## 7. （任意）タグで権限を決める（ABAC）

ここまでは、職種ごとに **ほぼ同じポリシーを 3 つ** 作りました。職種が 10 個に増えたら、10 個のポリシーが必要です。**ABAC**（Attribute-Based Access Control：属性ベースのアクセス制御）なら、**1 つのポリシー** で済みます。

`policies/tsubame-s3-team-abac.json` を開きます。

```json
"Resource": "arn:aws:s3:::tsubame-files-<ACCOUNT_ID>/${aws:PrincipalTag/team}/*"
```

`${aws:PrincipalTag/team}` は **ポリシー変数** で、**操作した人に付いているタグ `team` の値** に置き換わります。03 章で、はなには `team=design` を付けたので、はなのときは `design/*` になります。

1. 4 と同じ手順で、カスタマー管理ポリシー `tsubame-s3-team-abac` を作り、グループ `tsubame-designers` に **追加で** 付けます。
2. 管理者のタブで、**ユーザー** → `tsubame-hana` → **タグ** のタブで、`team` の値を `design` から **`dev`** に変えます。
3. はなでサインインし、`dev/` が **読み書きできる** ようになったことを確かめます（`design/` も `tsubame-designers-s3` で引き続き使えます）。
4. **元に戻します**：はなのタグ `team` を **`design`** に戻し、`tsubame-designers` から `tsubame-s3-team-abac` を **デタッチ**（Detach）します。

> [!WARNING]
> ABAC では、**タグを変えられる人は権限を変えられる人** です。本番では、ユーザーが自分のタグを変えられないように（`iam:TagUser` を許可しない）し、タグの付け方を決まりとして管理します。

---

## ✅ チェックリスト

- [ ] 3 つのグループを作り、3 人をそれぞれのグループに入れた
- [ ] `tsubame-designers-s3`・`tsubame-developers-s3`・`tsubame-accounting-s3` を作って、グループに付けた
- [ ] はな・みおが **自分のフォルダだけ** を読み書きでき、`shared/` は **読むだけ** なことを確かめた
- [ ] けんが `accounting/` を **読めてしまう** ことを確かめた（05 章で直す）
- [ ] `tsubame-region-guard` を付け、けんが大阪リージョンで拒否されることを確かめた
- [ ] （任意）ABAC を試し、**元に戻した**

## 💡 考えてみよう

- 「デザイナーのグループ」に `AmazonS3FullAccess`（AWS 管理ポリシー）を付ければ、はなはすぐに仕事ができます。なぜそれではいけないのでしょうか。
- リージョンを制限するのに、「東京だけ **許可**」の `Allow` ではなく、「東京以外を **拒否**」の `Deny` を使ったのはなぜでしょうか。

<details>
<summary>解答例</summary>

- `AmazonS3FullAccess` は、**アカウントのすべてのバケットの、すべての操作**（バケットの削除・公開の設定の変更も）を許可します。はなが `accounting/` を読めるだけでなく、まちがえてバケットごと消すこともできてしまいます。**最小権限の原則** に反します。
- `Allow` で書くと、**ほかのポリシー（ReadOnlyAccess など）が大阪の操作を許可していれば、結局は許可されて** しまいます（許可は足し算）。**`Deny` は、ほかのどんな `Allow` よりも強い** ので、「上限」として確実に効きます（05 章で詳しく実験します）。

</details>

## 📝 SAA 試験のポイント

- 権限は **グループ** に付け、ユーザーはグループに入れる。**AWS 管理ポリシー** は手軽だが広いことが多い。**カスタマー管理ポリシー** は使い回せる。**インラインポリシー** は 1 対 1。
- S3 のポリシーでは、**`s3:ListBucket` はバケットの ARN**、**`s3:GetObject`・`s3:PutObject` はオブジェクトの ARN（`/*`）** に付ける。
- **`Condition`** で条件を付けられる。よく出る条件キー：`aws:RequestedRegion`（リージョン）、`aws:SourceIp`（接続元の IP）、`aws:MultiFactorAuthPresent`（MFA）、`aws:SecureTransport`（HTTPS）、`aws:PrincipalTag`（タグ）。
- **ABAC**：タグとポリシー変数（`${aws:PrincipalTag/...}`）で、少ないポリシーで多くの人・リソースを管理できる。
- 「〜以外は使わせない」は **`Deny` ＋ 条件** で書く。組織全体なら **SCP**。

[← 03 ルートユーザーとサインイン](03-root-and-users.md) ｜ [目次](../README.md) ｜ [次へ：05 評価ロジック →](05-evaluation-logic.md)
