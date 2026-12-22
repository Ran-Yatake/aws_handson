# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)

## この章のゴール

- こむぎ堂のサイトを、本番に近づけるための発展の方向を知る
- うまく動かないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!NOTE]
> 発展課題で紹介するサービスや機能は、名前・画面・料金が変わることがあります（執筆時点の情報）。試す前に AWS の公式ドキュメントで確認し、**試したら必ず後片付け** をしましょう。ドメインの登録や証明書など、費用や手続きが必要なものもあります。

### 課題 1：HTTPS にする

いまのサイトは **HTTP**（暗号化なし）です。ブラウザにも「保護されていない通信」と表示されます。HTTPS にするには、次のような方法があります。

- **ALB（Application Load Balancer）＋ ACM（AWS Certificate Manager）の証明書**：ALB で HTTPS を受け、EC2 には HTTP で渡す。EC2 の SG は「ALB の SG からの 80 番だけ」許可する
- **CloudFront ＋ ACM**：CloudFront で HTTPS を受け、オリジン（EC2 や ALB）に渡す

どちらも **独自のドメイン名** が必要です。SG のソースに **別の SG** を指定する書き方も調べてみましょう（入門編「[ALB と Auto Scaling で落ちない Web サイトにしよう](../../alb-autoscaling/README.md)」）。

### 課題 2：独自のドメイン名を付ける（Route 53）

**Amazon Route 53** で、`www.<自分のドメイン>` を Elastic IP に向ける **A レコード** を作ってみましょう。ALB や CloudFront に向けるときは **エイリアスレコード** を使います。A レコードとエイリアスレコード、CNAME の違いを調べてみましょう（ドメインの登録には費用がかかります）。

### 課題 3：アラームでメールを受け取る（SNS）

05 章のアラーム `komugido-cpu-high` に、**Amazon SNS** のトピックとメールの購読を付けて、アラーム状態になったらメールが届くようにしてみましょう。CloudWatch アラームの **アクション** で、**インスタンスの停止・再起動・復旧** ができることも調べてみましょう（例：システムステータスチェックの失敗で **自動復旧**）。

### 課題 4：CloudWatch エージェントでメモリとログを送る

**CloudWatch エージェント** を入れると、**メモリ・ディスクの使用率** や、Apache の **アクセスログ**（`/var/log/httpd/access_log`）を CloudWatch に送れます。IAM ロールに `CloudWatchAgentServerPolicy` を足し、Systems Manager の **Run Command**（`AWS-ConfigureAWSPackage`）でエージェントを入れてみましょう。

### 課題 5：起動のたびに「自分の情報」を書く

06 章で、AMI から複製したサーバーは **元のサーバーの ID** を表示しました。起動のたびにページの下を書き直す **systemd のサービス**（`/etc/systemd/system/komugido-footer.service`）を作り、AMI に入れてみましょう。AMI から起動するときに **新しい user data** を渡す方法とも比べてみましょう。

### 課題 6：Graviton（t4g）で動かす

インスタンスタイプを **t4g.micro**（Arm）にして、同じ user data で起動してみましょう。AMI は **arm64** 用を選ぶ必要があります。CDK では、`latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 })` と `instanceType` を変えます。料金と性能を比べてみましょう。

### 課題 7：Session Manager をもっと便利・安全に

- **Default Host Management Configuration**（DHMC）：インスタンスに IAM ロールを付けなくても、アカウントの設定で Systems Manager の管理下に入れる機能を調べてみましょう。
- **セッションのログ**：Session Manager の **設定** で、操作の記録を CloudWatch Logs や S3 に残せます。
- **EC2 Instance Connect**：一時的な SSH の鍵を使ってつなぐ方法です。**EC2 Instance Connect Endpoint** を使うと、パブリック IP のないインスタンスにもつなげます。Session Manager との違いを比べてみましょう。

### 課題 8：決まった時刻に止める・動かす

**Amazon EventBridge Scheduler** で、毎日 22 時に `StopInstances`、7 時に `StartInstances` を呼ぶスケジュールを作ってみましょう（こむぎ堂の営業時間だけ動かすイメージ）。止めている間の費用の変化も考えましょう（06 章）。

### 課題 9：スナップショットを自動で取る

**Amazon Data Lifecycle Manager**（DLM）や **AWS Backup** で、`Project=ec2-web-hosting` のタグが付いた EBS のスナップショットを **毎日取り、7 日分だけ残す** ルールを作ってみましょう（応用編「[バックアップと災害復旧（DR）訓練](../../backup-dr-drill/README.md)」）。

### 課題 10：もっと簡単に、もっと安く

1 ページだけのお店紹介なら、サーバーを使わない方法もあります。

- **S3 ＋ CloudFront**：静的なファイルを配信する（入門編「[S3 と CloudFront で静的サイトを世界に配信しよう](../../s3-cloudfront-site/README.md)」）
- **Amazon Lightsail**：サーバー・固定 IP・データ転送がセットになった、月額の分かりやすいサービス

EC2 と比べて、**できること・運用の手間・費用** の違いを表にしてみましょう。

## 2. トラブルシューティング

| 症状 | よくある原因 | 確かめること・対処 |
|---|---|---|
| ブラウザでページが開かない（しばらく待ってエラー） | SG に 80 番がない／`https://` で開いている／インスタンスが止まっている | SG のインバウンド、URL が **`http://`** か、インスタンスの状態、パブリック IP が変わっていないか（停止 → 開始したあと） |
| ブラウザで「接続が拒否されました」とすぐに出る | Apache（nginx）が動いていない | Session Manager で `systemctl status httpd`。`sudo systemctl enable --now httpd` |
| Apache のテストページが出る（自分のページが出ない） | `index.html` がない・場所が違う | `ls -l /var/www/html/`。nginx なら `/usr/share/nginx/html/` |
| user data のページが出ない | 1 行目が `#!/bin/bash` でない／貼り付けの途中で切れた／dnf が失敗した | `sudo tail -n 50 /var/log/cloud-init-output.log`。直したら、**新しいインスタンス** で試す（user data は初回の起動だけ） |
| Session Manager の **接続** が押せない（Agent がオンラインでない） | IAM ロールが付いていない／付けた直後／外に出られない | インスタンスの **IAM ロール** を確認（**アクション** → **セキュリティ** → **IAM ロールを変更** で後から付けられる）。数分待つ。SG のアウトバウンド（443）、パブリック IP があるか、サブネットのルートに IGW があるか |
| Session Manager でつながったが、`sudo` で何か聞かれる | ― | `ssm-user` は通常パスワードなしで `sudo` できる。表示をよく読み、講師に確認 |
| メタデータを読もうとすると `401` | IMDSv2 必須なのに、トークンを付けていない | 03 章のとおり、`PUT /latest/api/token` でトークンをもらってから読む |
| 「キーペアを選択してください」と起動できない | キーペアの欄が空ではなく未選択 | **キーペアなしで続行** を選び直す |
| SG を削除できない | まだインスタンス（ENI）が使っている | 使っているインスタンスを終了してから。終了の直後は、少し待つ |
| スナップショットを削除できない | AMI が使っている | 先に AMI の登録を解除する（08 章） |
| `cdk deploy` で `SSM parameter /cdk-bootstrap/... not found` | ブートストラップしていない | `npx cdk bootstrap` |
| `cdk deploy` で、名前がすでにある（AlreadyExists） | 同じ名前の SG・IAM ロールが残っている | 前回の残り（同じアカウント・同じリージョン）を削除するか、講師に確認 |
| `cdk deploy` の WebsiteUrl が開けない | user data の実行中 | 1〜2 分待つ。cloud-init のログを見る |
| 作ったはずのインスタンスが見えない | リージョンが違う | 右上のリージョンが **東京** か。**EC2 グローバルビュー** で探す |
| 予算アラートが届いた | 消し忘れ | 08 章の手順と `leftovers.py`。**Elastic IP・スナップショット・AMI** を特に確認 |

---

## ✅ チェックリスト

- [ ] 発展課題から、次に挑戦したいものを 1 つ選んだ
- [ ] 「ページが開かない」ときに確かめる順番（URL → インスタンスの状態 → SG → Web サーバー → ページの場所）を言える
- [ ] user data がうまく動かないときに見るログの場所を言える

## 💡 考えてみよう

- こむぎ堂のサイトが人気になり、アクセスが 100 倍になりました。この教材の構成（EC2 1 台）では何が困り、どう変えればよいでしょうか。

<details>
<summary>解答例</summary>

- サーバー 1 台では **CPU が足りずに遅くなる・落ちる** うえ、その 1 台や 1 つの AZ が止まると **サイト全体が止まります**。対策の例：
  - 静的なページなら **S3 ＋ CloudFront** に移す（いちばん安く、アクセスの増加に強い）
  - EC2 のままなら、**AMI（または user data）＋ 起動テンプレート** で **Auto Scaling グループ** を作り、**複数の AZ** に置いて **ALB** で振り分ける
  - 画像などは **CloudFront** でキャッシュして、サーバーの負荷を下げる
  - 一時的に大きなインスタンスタイプに変える（**垂直スケーリング**：停止 → タイプ変更 → 開始）こともできるが、限界があり、止まる時間もある。台数を増やす **水平スケーリング** が基本

</details>

## 📝 SAA 試験のポイント

- **インスタンスタイプの変更**（垂直スケーリング）は、EBS-backed なら **停止 → 変更 → 開始**。台数を増やす **水平スケーリング** は Auto Scaling ＋ ALB。
- **HTTPS** の証明書は **ACM**（ALB・CloudFront に無料で付けられる。通常の ACM の証明書は EC2 に直接は入れられない。執筆時点では、有料の「エクスポートできる証明書」もある）。
- **Route 53 のエイリアスレコード** は、ALB・CloudFront・S3 の Web サイトなどの AWS のリソースを指す（ゾーンの頂点＝`example.com` にも使える。CNAME は不可）。
- **CloudWatch アラームのアクション** で、EC2 の **停止・終了・再起動・復旧** ができる。システムステータスチェックの失敗で **自動復旧**。
- 接続の方法：**Session Manager**（ポート不要）、**EC2 Instance Connect**（一時的な SSH 鍵）、**EC2 Instance Connect Endpoint**（プライベートなインスタンスへ）。踏み台サーバーは、なるべく使わない。

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md) ｜ [次へ：確認テスト →](quiz.md)
