# 03 EC2 を起動して Session Manager でつなごう

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Apache で公開 →](04-apache-manual.md)

## この章のゴール

- **デフォルト VPC** とサブネットを、コンソールで確かめた
- Session Manager 用の **IAM ロール**（`komugido-ec2-ssm-role`）を作った
- **HTTP（80 番）だけ** を許可する **セキュリティグループ**（`komugido-web-sg`）を作った
- **キーペアなし・IMDSv2 必須** で、1 台目のインスタンス `komugido-web-1` を起動した
- **Session Manager** でサーバーにつなぎ、OS とメタデータを確かめた

---

> [!WARNING]
> この章から **課金が始まります**。インスタンスを起動すると、**動かしている時間** と **パブリック IPv4 アドレス** に費用がかかります（README の「費用について」）。今日の実習が終わったら、[08 後片付け](08-cleanup.md) を必ず実施してください。

## 1. デフォルト VPC を確かめる

1. コンソールの検索欄で `VPC` と入力し、**VPC** を開きます（右上のリージョンが **東京** であること）。
2. 左のメニューの **お使いの VPC**（Your VPCs）を押します。
3. **デフォルト VPC** の列が **はい**（Yes）の VPC があることを確かめます。IPv4 CIDR は `172.31.0.0/16` のはずです。
4. 左のメニューの **サブネット** を押します。デフォルト VPC に、AZ ごと（`ap-northeast-1a`・`1c`・`1d`）のサブネットがあり、**パブリック IPv4 アドレスを自動割り当て** が **はい** になっていることを確かめます。

> [!NOTE]
> デフォルト VPC が見つからない場合は、**お使いの VPC** → **アクション** → **デフォルト VPC を作成** で作り直せます（講師に確認してから）。

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[].[VpcId,CidrBlock]' --output table
aws ec2 describe-subnets --filters Name=default-for-az,Values=true --query 'Subnets[].[AvailabilityZone,SubnetId,CidrBlock,MapPublicIpOnLaunch]' --output table
```

## 2. IAM ロールを作る（Session Manager 用）

![Session Manager でつなぐ](../images/session-manager.svg)

サーバーが **AWS Systems Manager** とやり取りするには、権限が必要です。サーバーに **アクセスキーを置くのではなく**、**IAM ロール**（サーバーに渡す身分証）を作って付けます。

1. コンソールの検索欄で `IAM` を開き、左のメニューの **ロール** → **ロールを作成**（Create role）を押します。
2. **信頼されたエンティティタイプ**：**AWS のサービス**（AWS service）を選びます。
3. **ユースケース**：サービスに **EC2** を選び、その下の選択肢も **EC2** を選んで、**次へ** を押します。
4. **許可ポリシー**：検索欄に `AmazonSSMManagedInstanceCore` と入力し、チェックを付けて **次へ** を押します。
5. **ロール名**：`komugido-ec2-ssm-role` と入力します。説明は `Session Manager for komugido web servers` など（英数字）。
6. 下の **信頼ポリシー**（Trust policy）に `"Service": "ec2.amazonaws.com"` があることを見て、**ロールを作成** を押します。

> [!NOTE]
> **信頼ポリシー** は「だれがこのロールを使える（引き受けられる）か」、**許可ポリシー** は「このロールで何ができるか」です。このロールは「**EC2 が** 引き受けて、**Systems Manager とやり取りできる**」という意味になります。コンソールで EC2 用のロールを作ると、同じ名前の **インスタンスプロファイル**（ロールをインスタンスに渡すための入れ物）も自動で作られます。

## 3. セキュリティグループを作る（80 番だけ）

1. コンソールの検索欄で `EC2` を開き、左のメニューの **ネットワーク & セキュリティ** → **セキュリティグループ** を押します。
2. **セキュリティグループを作成**（Create security group）を押します。
3. 次のように入力します。

   | 項目 | 入力する値 |
   |---|---|
   | セキュリティグループ名 | `komugido-web-sg` |
   | 説明 | `Allow HTTP only`（**英数字だけ**。日本語は使えません） |
   | VPC | デフォルト VPC（`172.31.0.0/16` のもの） |

4. **インバウンドルール** の **ルールを追加** を押し、次のように入力します。

   | タイプ | プロトコル | ポート範囲 | ソース | 説明 |
   |---|---|---|---|---|
   | HTTP | TCP | 80 | **Anywhere-IPv4**（`0.0.0.0/0`） | `HTTP from anywhere` |

5. **アウトバウンドルール** は、既定の「すべてのトラフィック・`0.0.0.0/0`」のままにします。
6. **タグ** に、キー `Project`・値 `ec2-web-hosting` を追加し、**セキュリティグループを作成** を押します。

> [!CAUTION]
> **SSH（22 番）のルールは作りません**。22 番を `0.0.0.0/0` に開けると、世界中から 1 日に何千回もログインを試されます。この教材では、22 番を開けずにつなげる **Session Manager** を使います。

> [!NOTE]
> 80 番を `0.0.0.0/0` に開けるのは、**だれでも見られる Web サイト** だからです。HTTP は暗号化されないので、本番では **HTTPS（443 番）** にします（09 章の発展課題）。

## 4. インスタンスを起動する（komugido-web-1）

1. EC2 の左のメニューの **インスタンス** → **インスタンスを起動**（Launch instances）を押します。
2. 上から順に、次のように設定します。

   | 画面の項目 | 設定 |
   |---|---|
   | **名前とタグ**（Name and tags） | 名前：`komugido-web-1`。**さらにタグを追加** で、キー `Project`・値 `ec2-web-hosting` も追加（リソースタイプは「インスタンス」と「ボリューム」） |
   | **アプリケーションおよび OS イメージ (Amazon マシンイメージ)** | **クイックスタート** → **Amazon Linux** → **Amazon Linux 2023 AMI**（**64 ビット (x86)**） |
   | **インスタンスタイプ** | **t3.micro** |
   | **キーペア (ログイン)** | **キーペアなしで続行 (推奨されません)**（Proceed without a key pair）。Session Manager でつなぐので鍵は不要です |
   | **ネットワーク設定** → **編集** | VPC：デフォルト VPC、サブネット：**ap-northeast-1a** のもの、**パブリック IP の自動割り当て：有効化** |
   | ファイアウォール (セキュリティグループ) | **既存のセキュリティグループを選択する** → `komugido-web-sg`（`launch-wizard-…` は選ばない） |
   | **ストレージを設定** | **8 GiB・gp3**（既定のまま）。**詳細** を開くと **暗号化済み** を選べます（選ぶのがおすすめ） |
   | **高度な詳細** → **IAM インスタンスプロフィール** | `komugido-ec2-ssm-role` |
   | **高度な詳細** → **メタデータのバージョン** | **V2 のみ (トークンは必須)**（V2 only (token required)） |
   | **高度な詳細** → **ユーザーデータ** | **空のまま**（04 章で手で入れ、05 章で自動化します） |

3. 右側の **概要** でインスタンスの数が **1** であることを確かめ、**インスタンスを起動** を押します。
4. 「成功」と表示されたら、インスタンスの ID（`i-` で始まる）を押して、一覧に戻ります。

> [!IMPORTANT]
> **ネットワーク設定** で「新しいセキュリティグループを作成」のままにすると、`launch-wizard-1` という名前で **SSH（22 番）を 0.0.0.0/0 に開けた** セキュリティグループが作られることがあります。必ず **既存のセキュリティグループ** で `komugido-web-sg` を選んでください。

> [!TIP]
> AMI の一覧に「無料利用枠の対象」と表示されることがあります。表示の有無や条件はアカウントの作成日やプランで変わるので、02 章の NOTE と公式ページを確認してください。

### インスタンスの状態を見る

一覧で `komugido-web-1` を選び、次の項目を確かめます。

| 項目 | 期待される値 |
|---|---|
| インスタンスの状態 | **実行中**（Running） |
| ステータスチェック | **3/3 のチェックに合格しました**（起動から 1〜2 分かかります） |
| アベイラビリティーゾーン | `ap-northeast-1a` |
| パブリック IPv4 アドレス | `203.0.113.10` のような数字（人によって違います） |
| IAM ロール | `komugido-ec2-ssm-role` |

> [!NOTE]
> **ステータスチェック** は 3 種類あります。**システムステータスチェック**（AWS 側のハードウェアやネットワーク）、**インスタンスステータスチェック**（OS の起動などインスタンスの中）、**アタッチされた EBS のステータスチェック** です。システム側の失敗は、停止 → 開始で別のハードウェアに移ると直ることがあります。

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws ec2 describe-instances --filters Name=tag:Name,Values=komugido-web-1 --query 'Reservations[].Instances[].[InstanceId,State.Name,InstanceType,Placement.AvailabilityZone,PublicIpAddress,MetadataOptions.HttpTokens]' --output table
```

`MetadataOptions.HttpTokens` が `required` なら、IMDSv2 が必須になっています。

## 5. Session Manager でつなぐ

1. インスタンスの一覧で `komugido-web-1` を選び、上の **接続**（Connect）を押します。
2. **Session Manager** のタブを選び、**接続** を押します。
3. ブラウザの新しいタブに、黒い画面（ターミナル）が開きます。

> [!TIP]
> 「SSM Agent がオンラインになっていません」などと表示されて **接続** が押せない場合は、**3〜5 分待ってから** ページを再読み込みしてください。それでもだめなら、09 章のトラブルシューティング（IAM ロールが付いているか・アウトバウンドのルール・パブリック IP）を見てください。

つながったら、次のコマンドを順に入力してみましょう（`$` は入力しません）。

```bash
$ bash
$ whoami
ssm-user
$ cat /etc/os-release | head -3
NAME="Amazon Linux"
VERSION="2023"
ID="amzn"
$ nproc
2
$ free -h | head -2
$ df -h /
```

- `whoami` の `ssm-user` は、Session Manager が使う **ふつうのユーザー** です。管理者の操作は `sudo` を付けて行います。
- `nproc`（CPU の数）が **2**、`free -h`（メモリ）が **1 GiB 弱**、`df -h /`（ディスク）が **8 GiB 前後** なら、t3.micro と EBS 8 GiB の設定どおりです。

### IMDSv2 を体験する

サーバーの中からは、**インスタンスメタデータ**（自分のインスタンス ID・AZ など）を `169.254.169.254` という特別なアドレスで読めます。

まず、トークンなし（IMDSv1 の読み方）で読んでみます。

```bash
$ curl -s -o /dev/null -w "%{http_code}\n" http://169.254.169.254/latest/meta-data/instance-id
401
```

**401**（認証が必要）が返り、読めません。**IMDSv2 必須** にしたからです。次に、**トークンをもらってから** 読みます。

```bash
$ TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
$ curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/instance-id; echo
i-0123456789abcdef0
$ curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/availability-zone; echo
ap-northeast-1a
$ curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/security-credentials/; echo
komugido-ec2-ssm-role
```

最後のコマンドで、**IAM ロールの名前** が見えました。サーバーの中のプログラム（SSM Agent や AWS CLI）は、ここから **一時的な認証情報**（数時間で自動で入れ替わる鍵）を受け取って使います。だから、**サーバーにアクセスキーを置く必要がない** のです。

> [!NOTE]
> **IMDSv2** は、「まず PUT でトークンをもらい、そのトークンを付けて読む」方式です。Web アプリの不具合を悪用して、サーバーに `169.254.169.254` を読ませる攻撃（SSRF）で、認証情報を盗まれにくくなります。

終わったら、`exit` を 2 回入力するか、右上の **終了**（Terminate）を押してセッションを閉じます（インスタンスは止まりません）。

---

## ✅ チェックリスト

- [ ] デフォルト VPC と、AZ ごとのデフォルトサブネットを確かめた
- [ ] `komugido-ec2-ssm-role`（AmazonSSMManagedInstanceCore）を作った
- [ ] `komugido-web-sg` に、インバウンドは **HTTP 80 だけ** がある（22 番はない）
- [ ] `komugido-web-1` が **実行中・3/3 のチェックに合格**、IAM ロールが付いている
- [ ] Session Manager でつなぎ、`whoami` が `ssm-user` だった
- [ ] トークンなしのメタデータの読み取りが **401** になり、トークン付きなら読めた

## 💡 考えてみよう

- この時点で、ブラウザで `http://<パブリック IP>/` を開くと、どうなるでしょうか（試してみましょう）。理由も考えましょう。
- 「サーバーのプログラムから S3 にファイルを置きたい」とき、アクセスキーをサーバーの設定ファイルに書く方法と、IAM ロールを使う方法では、何が違うでしょうか。

<details>
<summary>解答例</summary>

- **つながらない（しばらく待ったあと、エラー）** はずです。セキュリティグループは 80 番を通していますが、サーバーの中で **80 番を待ち受けているソフト（Web サーバー）がまだない** からです。門は開いているのに、お店の中にだれもいない状態です。04 章で Apache を入れると表示されます。
- アクセスキーは **期限のない鍵** なので、サーバーのディスクや AMI・バックアップ・Git などから **漏れると、取り消すまでずっと使われます**。入れ替えも手作業です。IAM ロールなら、サーバーは **自動で入れ替わる一時的な認証情報** を使い、鍵をファイルに書く必要がありません。権限を変えたいときも、ロールのポリシーを変えるだけです。

</details>

## 📝 SAA 試験のポイント

- **EC2 から AWS のサービスを使うときは IAM ロール**（インスタンスプロファイル）。アクセスキーをインスタンスに保存するのは誤り、という選択肢がよく出る。
- **Session Manager** は、**インバウンドのポートを開けず**、**キーペアも踏み台サーバーも不要** でつなげる。IAM で権限を管理し、操作の記録（CloudTrail・ログ）も残せる。前提は **SSM Agent ＋ IAM ロール（AmazonSSMManagedInstanceCore）＋ Systems Manager への通信経路**（プライベートサブネットなら NAT ゲートウェイか **VPC エンドポイント**）。
- **IMDSv2** はトークン方式で SSRF に強い。新しいインスタンスは **IMDSv2 必須（HttpTokens=required）** にする。
- **ステータスチェック**：システムステータスチェックの失敗は AWS 側の問題（停止 → 開始で別ホストへ）、インスタンスステータスチェックの失敗は OS 側の問題（再起動・設定の見直し）。
- セキュリティグループは **許可ルールだけ** を書く（拒否ルールは書けない）。何も書かなければ、インバウンドは **すべて拒否**。

[← 02 事前準備](02-setup.md) ｜ [目次](../README.md) ｜ [次へ：04 Apache で公開 →](04-apache-manual.md)
