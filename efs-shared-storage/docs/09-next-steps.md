# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- かもめ新報の共有ストレージを、本番に近づけるための発展の方向を知る
- うまく動かないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!NOTE]
> 発展課題で紹介するサービスや機能は、名前・画面・料金が変わることがあります（執筆時点の情報）。試す前に AWS の公式ドキュメントで確認し、**試したら必ず後片付け** をしましょう。

### 課題 1：IAM でマウントを許可する（ファイルシステムポリシー）

この教材では、EFS を **ネットワーク（SG）だけ** で守りました。EFS の **ファイルシステムポリシー** を使うと、さらに **IAM** で「だれがマウントできるか・書き込めるか」を決められます。

- `elasticfilesystem:ClientMount`（マウント）・`ClientWrite`（書き込み）・`ClientRootAccess`（root としての操作）を、`kamome-ec2-role` だけに許可する
- 条件 `aws:SecureTransport` で、**TLS なしのマウントを拒否** する
- マウントのときに `-o tls,iam` を付ける

CDK なら、`allowAnonymousAccess: false` にして `fileSystem.grantReadWrite(role)` を使います。読み取りだけのサーバー（校閲班）には `grantRead` を使う、と分けてみましょう。

### 課題 2：EFS をバックアップする・別のリージョンに複製する

- **AWS Backup** で、`Project=efs-shared-storage` のタグが付いた EFS を **毎日バックアップし、7 日分残す** プランを作ってみましょう（応用編「[バックアップと災害復旧（DR）訓練](../../backup-dr-drill/README.md)」）。
- **EFS レプリケーション** で、大阪リージョンに **読み取り専用の複製** を作れます。災害のときに切り替える流れを調べてみましょう。

### 課題 3：One Zone と比べる

**EFS One Zone**（1 つの AZ だけにデータを置くタイプ）で同じ構成を作り、料金と「AZ が止まったときにどうなるか」を比べてみましょう。開発用の環境や、ほかの場所に元のデータがある場合は One Zone も選択肢になります。

### 課題 4：Auto Scaling のサーバーで同じ EFS を共有する

07 章の user data を **起動テンプレート** に入れ、**Auto Scaling グループ** で 2〜4 台に増減させてみましょう。どのサーバーが起動しても、同じ EFS が自動でマウントされます（入門編「[ALB と Auto Scaling で落ちない Web サイトにしよう](../../alb-autoscaling/README.md)」）。Web サーバーのアップロード画像の置き場所を、EBS から EFS に変えると何がうれしいかを考えてみましょう。

### 課題 5：コンテナや Lambda から EFS を使う

**ECS（Fargate）** のタスクや **Lambda** の関数も、EFS を（多くの場合 **アクセスポイント経由で**）マウントできます。06 章の `kamome-desk-ap` を、Lambda からマウントしてファイルを読む関数を作ってみましょう（Lambda は VPC の中に置く必要があります）。

### 課題 6：EBS の性能を測る

`fio` というツールで、gp3 の **IOPS とスループット** を測ってみましょう。IOPS を 3,000 → 6,000 に変更（Elastic Volumes）して、数字が変わるかを確かめます（変更した分は追加の料金がかかり、次の変更まで 6 時間ほど待つ必要があります）。t3.micro 自体の EBS の帯域にも上限があることに注意しましょう。

### 課題 7：FSx を調べる

**Amazon FSx for Windows File Server** で、Windows の EC2 から `\\…\share` として使える共有フォルダを作る手順を調べてみましょう（Active Directory が必要です）。**FSx for Lustre** が S3 のバケットとつながって、機械学習の学習データを高速に読める理由も調べてみましょう。

### 課題 8：S3 をファイルとして使う新しい方法を試す

**Mountpoint for Amazon S3**（`mount-s3`）を EC2 に入れて、06 章のバケットをマウントし、`cat` で読めること・**既存のファイルへの追記ができない** ことを確かめてみましょう。**Amazon S3 Files** が東京リージョンで使える場合は、EFS と比べてみましょう（料金・制限を公式ページで確認してから）。

### 課題 9：S3 のライフサイクルとバージョニング

06 章のバケットで **バージョニング** を有効にし、`memo.txt` を何回か上書きして、**以前のバージョン** に戻してみましょう。さらに、`drafts/` の下のオブジェクトを **30 日後に S3 Standard-IA、180 日後に S3 Glacier Flexible Retrieval** に移すライフサイクルルールを作り、EFS のライフサイクル管理と比べてみましょう（入門編「[S3 と CloudFront で静的サイトを世界に配信しよう](../../s3-cloudfront-site/README.md)」）。

### 課題 10：EFS をモニタリングする

**CloudWatch** で、EFS の `ClientConnections`（つないでいるサーバーの数）・`StorageBytes`（クラスごとの使用量）・`PercentIOLimit` などのメトリクスを見て、アラームを作ってみましょう（入門編「[CloudWatch で監視とアラートを始めよう](../../cloudwatch-monitoring/README.md)」）。

## 2. トラブルシューティング

### Session Manager でつながらない

| 確かめること | 見る場所 |
|---|---|
| インスタンスに **IAM ロール** が付いているか（`AmazonSSMManagedInstanceCore`） | EC2 → インスタンス → **セキュリティ** タブ |
| **パブリック IP** が付いているか（NAT ゲートウェイがないため、パブリック IP がないと外に出られない） | EC2 → インスタンス → **詳細** タブ |
| `kamome-ec2-sg` の **アウトバウンド** が「すべて・`0.0.0.0/0`」のままか | EC2 → セキュリティグループ |
| 起動から **5 分以上** たっているか | ― |

### `mount -t efs` が失敗する

| 表示 | よくある原因と対処 |
|---|---|
| `Failed to resolve "fs-….efs.ap-northeast-1.amazonaws.com"` | ① マウントターゲットがまだ **作成中**。**使用可能** になるまで待つ ② **そのサーバーの AZ にマウントターゲットがない**（05 章の **ネットワーク** タブで追加） ③ 自分で作った VPC で **DNS ホスト名・DNS 解決** が無効（VPC の設定で有効にする） |
| `Connection timed out`・何分も止まる | ① `kamome-efs-sg` のインバウンドに **NFS 2049・ソース `kamome-ec2-sg`** がない ② サーバーに **`kamome-ec2-sg` が付いていない** ③ マウントターゲットに付いている SG が `default` のまま |
| `mount: unknown filesystem type 'efs'` | **amazon-efs-utils** が入っていない（`sudo dnf install -y amazon-efs-utils`） |
| `access denied by server` | **ファイルシステムポリシー** で IAM の認可を必須にしているのに `-o iam` を付けていない、またはロールに権限がない（課題 1） |

> [!TIP]
> amazon-efs-utils のログは `/var/log/amazon/efs/mount.log` にあります。マウントがうまくいかないときは、`sudo tail -n 50 /var/log/amazon/efs/mount.log` を見ましょう。

### EFS に書き込めない（`Permission denied`）

- 書き込みたいフォルダの **持ち主と権限** を `ls -ld` で確かめます（05 章では `sudo chmod 1777 /mnt/efs/drafts` にしました）。
- 2 台のサーバーで **UID が違う** と、もう一方のファイルを書き換えられないことがあります（`id`・`ls -ln` で確かめる）。**アクセスポイント** で UID を固定すると解決できます（06 章）。

### 再起動したらサーバーにつながらない・起動しない

`/etc/fstab` の書き間違いが原因のことがあります。

1. コンソールで **アクション** → **モニタリングとトラブルシューティング** → **システムログを取得** を開き、マウントのエラーが出ていないかを見ます。
2. 直せない場合は、学習用なら **インスタンスを作り直す** のが早いです（EFS のデータは残っています）。本番では、ルートボリュームを別のインスタンスに付けて fstab を直す方法などがあります。
3. 予防：**再起動の前に必ず `sudo mount -a` で試す**、EBS には **`nofail`** を付ける、EFS には **`_netdev`** を付ける。

### EBS のボリュームがサーバーの中に見えない

- **アタッチした AZ・インスタンス** が正しいか（コンソールのボリュームの **状態が「使用中」**、**アタッチされたリソース** の欄）。
- `lsblk` で `nvme1n1` などを探します。コンソールで指定した `/dev/sdf` という名前では見えません。
- スナップショットから作ったボリュームを **`mkfs` してしまった** 場合、中身は戻りません。スナップショットからもう一度作ります。

### `aws s3 cp` が `AccessDenied` になる

- バケット名が `kamome-drafts-` で始まっているか（03 章のインラインポリシーは `kamome-drafts-*` だけを許可）。
- インラインポリシーの `Resource` が、**ListBucket はバケット**、**GetObject・PutObject は `/*` 付き** になっているか。

---

## ✅ チェックリスト

- [ ] 発展課題から 1 つ以上を選び、調べたり試したりした（試したら後片付けもした）
- [ ] EFS のマウントの失敗を、「名前が引けない」と「タイムアウト」に分けて原因を考えられる
- [ ] `/etc/fstab` を書いたら、再起動の前に `mount -a` で試す理由を説明できる

## 💡 考えてみよう

- かもめ新報が、Windows の PC から下書きフォルダを直接開きたいと言い出しました。EFS のままでよいでしょうか。
- EFS の SG を正しく設定したのに、新しく作った別の VPC のサーバーからマウントできません。何が考えられるでしょうか。

<details>
<summary>解答例</summary>

- EFS は **NFS（Linux 向け）** のファイルシステムで、Windows には正式に対応していません。Windows から使うなら **SMB** に対応した **Amazon FSx for Windows File Server**（または、NFS と SMB の両方に対応する **FSx for NetApp ONTAP**）を検討します。会社の PC からつなぐなら、VPN や Direct Connect でのネットワークの接続も必要です。
- EFS のマウントターゲットは、**作った VPC の中** にしかありません。別の VPC から使うには、**VPC ピアリング** や **Transit Gateway** で VPC をつなぎ、マウントターゲットの **IP アドレス** を指定してマウントする（別の VPC からは `fs-xxxx.efs…` の名前が引けないため）必要があります。SG のソースも、別の VPC の SG は参照できない場合があるので、CIDR で指定します。

</details>

## 📝 SAA 試験のポイント

- EFS の **ファイルシステムポリシー** で、**IAM による認可**（ClientMount・ClientWrite・ClientRootAccess）と **転送中の暗号化の強制**（aws:SecureTransport）ができる。
- EFS のバックアップは **AWS Backup**、別のリージョンへの複製は **EFS レプリケーション**（RPO は数分程度、と公式ドキュメントで説明されている）。
- **Windows・SMB → FSx for Windows File Server**、**NFS と SMB の両方・NetApp の機能 → FSx for NetApp ONTAP**。
- EFS は **ECS・EKS・Lambda** からもマウントできる（Lambda は VPC 内に置き、アクセスポイントを使う）。コンテナの永続的な共有ストレージの定番。
- 「EFS にマウントできない」→ **SG の 2049**・**マウントターゲットの有無（AZ）**・**DNS**・**ファイルシステムポリシー** の順に疑う。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)
