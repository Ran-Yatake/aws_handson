# 03 2 つの AZ にサーバーを用意しよう

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 EBS を付けてみよう →](04-ebs.md)

## この章のゴール

- デフォルト VPC の **ap-northeast-1a** と **ap-northeast-1c** のサブネットを確かめた
- Session Manager ＋ S3 の読み書き用の **IAM ロール**（`kamome-ec2-role`）を作った
- **インバウンドのルールが 1 つもない** セキュリティグループ（`kamome-ec2-sg`）を作った
- **別々の AZ** に、サーバー `kamome-ec2-a`（1a）と `kamome-ec2-c`（1c）を起動した
- **Session Manager** で 2 台につなぎ、それぞれのディスクの様子を `lsblk`・`df` で確かめた

---

> [!WARNING]
> この章から **課金が始まります**。インスタンスを起動すると、**動かしている時間** と **パブリック IPv4 アドレス** に費用がかかります（README の「費用について」）。今日の実習が終わったら、[08 後片付け](08-cleanup.md) を必ず実施してください。

> [!NOTE]
> この章の操作（IAM ロール・セキュリティグループ・インスタンスの起動・Session Manager）は、入門編「[はじめての EC2 で Web サイトを公開しよう](../../ec2-web-hosting/docs/03-launch-ec2.md)」の 03 章と同じ流れです。くわしい説明はそちらを見てください。ここでは、**この教材で違うところ** を中心に、短く書きます。

## 1. デフォルト VPC の 2 つのサブネットを確かめる

1. コンソールの検索欄で `VPC` を開き（右上のリージョンが **東京** であること）、左のメニューの **サブネット** を押します。
2. **デフォルト VPC**（`172.31.0.0/16`）の、**アベイラビリティーゾーン** が `ap-northeast-1a` と `ap-northeast-1c` のサブネットを見つけ、それぞれの **サブネット ID** をメモします。

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].[AvailabilityZone,SubnetId,CidrBlock]' --output table
```

> [!NOTE]
> デフォルト VPC が見つからない場合は、**お使いの VPC** → **アクション** → **デフォルト VPC を作成** で作り直せます（講師に確認してから）。

## 2. IAM ロールを作る（Session Manager ＋ S3）

この教材のサーバーは、Session Manager でつなぐための権限に加えて、06 章で **S3 にファイルを置く** 権限も使います。サーバーにアクセスキーを置かず、**IAM ロール** で渡します。

1. コンソールの検索欄で `IAM` を開き、**ロール** → **ロールを作成**（Create role）を押します。
2. **信頼されたエンティティタイプ**：**AWS のサービス**、**ユースケース**：**EC2** を選んで **次へ** を押します。
3. **許可ポリシー**：`AmazonSSMManagedInstanceCore` にチェックを付けて **次へ** を押します。
4. **ロール名**：`kamome-ec2-role` と入力し、**ロールを作成** を押します。
5. 作った `kamome-ec2-role` を開き、**許可を追加**（Add permissions）→ **インラインポリシーを作成**（Create inline policy）を押します。
6. **JSON** を選び、中身を次のように置き換えます。

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Sid": "ListDraftsBucket",
         "Effect": "Allow",
         "Action": "s3:ListBucket",
         "Resource": "arn:aws:s3:::kamome-drafts-*"
       },
       {
         "Sid": "ReadWriteDrafts",
         "Effect": "Allow",
         "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
         "Resource": "arn:aws:s3:::kamome-drafts-*/*"
       }
     ]
   }
   ```

7. **次へ** を押し、ポリシー名に `kamome-drafts-s3` と入力して **ポリシーの作成** を押します。

> [!NOTE]
> `s3:ListBucket`（一覧を見る）は **バケット** に対する操作なので `arn:aws:s3:::バケット名`、`GetObject`・`PutObject` は **オブジェクト** に対する操作なので `arn:aws:s3:::バケット名/*` を指定します。この 2 つを混ぜると「権限があるはずなのに AccessDenied」になる、よくある間違いです。
>
> EFS には、この教材では **IAM の権限を使わずに**（ネットワークと SG で守って）マウントします。IAM でマウントを許可する方法は 09 章の発展課題で扱います。

## 3. セキュリティグループを作る（インバウンドなし）

1. コンソールの検索欄で `EC2` を開き、**ネットワーク & セキュリティ** → **セキュリティグループ** → **セキュリティグループを作成** を押します。
2. 次のように入力します。

   | 項目 | 入力する値 |
   |---|---|
   | セキュリティグループ名 | `kamome-ec2-sg` |
   | 説明 | `Editorial servers no inbound`（英数字だけ） |
   | VPC | デフォルト VPC |
   | インバウンドルール | **何も追加しない**（空のまま） |
   | アウトバウンドルール | 既定の「すべてのトラフィック・`0.0.0.0/0`」のまま |
   | タグ | キー `Project`・値 `efs-shared-storage` |

3. **セキュリティグループを作成** を押し、作られた **セキュリティグループ ID**（`sg-` で始まる）をメモします。05 章で使います。

> [!IMPORTANT]
> インバウンドが空でも、Session Manager はつながります。サーバーの中の **SSM Agent が、外向き（443 番）に** Systems Manager へつなぎに行くからです。**SSH（22 番）は開けません**。
>
> この SG は、05 章で **「この SG が付いたサーバーからの NFS（2049 番）だけを通す」** という EFS 側のルールの **目印** としても使います。

## 4. サーバーを 2 台起動する

1 台ずつ、AZ を変えて起動します。**EC2** → **インスタンス** → **インスタンスを起動** を押し、次のように設定します。

| 画面の項目 | 1 台目 | 2 台目 |
|---|---|---|
| **名前とタグ** | `kamome-ec2-a`（タグ `Project`＝`efs-shared-storage` も追加） | `kamome-ec2-c`（同じタグ） |
| **AMI** | **Amazon Linux 2023 AMI**（**64 ビット (x86)**） | 同じ |
| **インスタンスタイプ** | **t3.micro** | 同じ |
| **キーペア** | **キーペアなしで続行 (推奨されません)** | 同じ |
| **ネットワーク設定** → **編集** → サブネット | **ap-northeast-1a** のサブネット | **ap-northeast-1c** のサブネット |
| パブリック IP の自動割り当て | **有効化** | 同じ |
| ファイアウォール（セキュリティグループ） | **既存のセキュリティグループを選択する** → `kamome-ec2-sg` | 同じ |
| **ストレージを設定** | **8 GiB・gp3**（既定のまま）。**詳細** → **暗号化済み** を選ぶ | 同じ |
| **高度な詳細** → **IAM インスタンスプロフィール** | `kamome-ec2-role` | 同じ |
| **高度な詳細** → **メタデータのバージョン** | **V2 のみ (トークンは必須)** | 同じ |
| **高度な詳細** → **ユーザーデータ** | 空のまま | 空のまま |

> [!IMPORTANT]
> **サブネット（＝ AZ）の選び間違いに注意** してください。この教材では「**a のサーバーと c のサーバー**」が別の AZ にあることが大事です。間違えたら、そのインスタンスを終了して起動し直しましょう。

起動したら、一覧で 2 台が **実行中**・**ステータスチェック 3/3 合格** になり、**アベイラビリティーゾーン** の列が `ap-northeast-1a` と `ap-northeast-1c` になっていることを確かめます。

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws ec2 describe-instances --filters Name=tag:Project,Values=efs-shared-storage Name=instance-state-name,Values=running --query 'Reservations[].Instances[].[Tags[?Key==`Name`]|[0].Value,InstanceId,Placement.AvailabilityZone,MetadataOptions.HttpTokens]' --output table
```

## 5. Session Manager で 2 台につなぐ

1. `kamome-ec2-a` を選び、**接続** → **Session Manager** タブ → **接続** を押します。
2. ブラウザの別のタブで、`kamome-ec2-c` にも同じように接続します。**2 つのタブを左右に並べる** と、この後の章が楽になります。

> [!TIP]
> **接続** が押せない場合は、**3〜5 分待ってから** ページを再読み込みしてください。それでもだめなら、09 章のトラブルシューティングを見てください。

それぞれのサーバーの中で、次のコマンドを入力します（`$` は入力しません）。

```bash
$ bash
$ cd ~
$ TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
$ curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/availability-zone; echo
ap-northeast-1a
$ lsblk
NAME          MAJ:MIN RM SIZE RO TYPE MOUNTPOINTS
nvme0n1       259:0    0   8G  0 disk
├─nvme0n1p1   259:1    0   8G  0 part /
├─nvme0n1p127 259:2    0   1M  0 part
└─nvme0n1p128 259:3    0  10M  0 part /boot/efi
$ df -hT /
Filesystem     Type  Size  Used Avail Use% Mounted on
/dev/nvme0n1p1 xfs   8.0G  1.6G  6.4G  20% /
```

- 1 つ目のコマンドで、**どちらの AZ のサーバーにつないでいるか** を確かめます（`kamome-ec2-c` では `ap-northeast-1c`）。この後、**画面の取り違え** に気をつけてください。
- `lsblk`（ブロックデバイスの一覧）で、**ディスクが 1 つ（`nvme0n1`・8 GiB）** だけあることがわかります。これが起動のときに作られた **ルートボリューム**（EBS）です。
- `df -hT /` で、ルートが **XFS** というファイルシステムでフォーマットされ、`/` に **マウント** されていることがわかります。

> [!NOTE]
> t3 などの **Nitro** という仕組みのインスタンスでは、EBS が `nvme0n1`・`nvme1n1` … という名前で見えます（NVMe という高速なディスクのつなぎ方）。コンソールで指定する `/dev/xvda`・`/dev/sdf` などの名前とは違うので注意しましょう（04 章）。

---

## ✅ チェックリスト

- [ ] デフォルト VPC の 1a・1c のサブネット ID をメモした
- [ ] `kamome-ec2-role` に **AmazonSSMManagedInstanceCore** と **インラインポリシー `kamome-drafts-s3`** がある
- [ ] `kamome-ec2-sg` の **インバウンドルールが空** で、SG の ID をメモした
- [ ] `kamome-ec2-a` が **1a**、`kamome-ec2-c` が **1c** で、どちらも実行中・IMDSv2 必須
- [ ] Session Manager で 2 台につなぎ、`lsblk` でディスクが 1 つだけであることを確かめた

## 💡 考えてみよう

- インバウンドのルールが 1 つもない SG なのに、Session Manager でつながるのはなぜでしょうか。
- インラインポリシーの `Resource` を `"*"` にすると、何が変わるでしょうか。

<details>
<summary>解答例</summary>

- セキュリティグループは **ステートフル** です。サーバーの中の SSM Agent が **自分から外向き（443 番）に** Systems Manager へつなぎ、その通信の **戻り** は自動で許可されます。Session Manager の操作は、このつながりの中を通って届くので、**インバウンドのポートを開ける必要がありません**。
- **アカウントのすべてのバケット** を読み書き・削除できるようになってしまいます。サーバーが乗っ取られたときの被害が大きくなるので、`kamome-drafts-*` のように **必要なバケットだけ** に絞ります（**最小権限の原則**）。

</details>

## 📝 SAA 試験のポイント

- **高可用性の基本は、複数の AZ にリソースを分けること**。ただし、**ストレージが 1 つの AZ にしかない** と、そこが弱点になる（04 章・05 章で確かめる）。
- EC2 から AWS のサービスを使うときは **IAM ロール（インスタンスプロファイル）**。アクセスキーをサーバーに置かない。
- S3 の権限は、**バケットへの操作（ListBucket）** と **オブジェクトへの操作（GetObject・PutObject）** で `Resource` の書き方が違う。
- **Session Manager** は、インバウンドのポートもキーペアも不要。前提は **SSM Agent ＋ IAM ロール ＋ Systems Manager への経路**（プライベートサブネットなら NAT ゲートウェイか VPC エンドポイント）。
- **IMDSv2 必須（HttpTokens=required）** で、SSRF でメタデータの認証情報を盗まれにくくする。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 EBS を付けてみよう →](04-ebs.md)
