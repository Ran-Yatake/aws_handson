# 05 user data で自動化し、住所を固定して見守ろう

[← 04 Apache で公開](04-apache-manual.md) ｜ [目次](../README.md) ｜ [次へ：06 止める・消す・複製する →](06-stop-snapshot-ami.md)

## この章のゴール

- **user data** を付けて 2 台目のインスタンス `komugido-web-2` を起動し、**何も手で打たずに** こむぎ堂のページが公開された
- **cloud-init** のログで、user data の実行結果を確かめた
- 再起動しても **user data は 2 回目は動かない** ことを確かめた
- **Elastic IP** を割り当てて `komugido-web-2` に付け、その **課金のしくみ** を説明できる
- **CloudWatch** で CPU の使用率のグラフを見て、アラームを作った

---

## 1. user data とは

![user data は初回の起動で 1 回だけ動く](../images/user-data.svg)

**user data**（ユーザーデータ）は、インスタンスを起動するときに渡す **スクリプト** です。インスタンスの中の **cloud-init** というしくみが、**初回の起動のときに 1 回だけ**、**root（管理者）の権限で** 実行します。

04 章で手で打ったこと（Apache を入れる・起動する・ページを書く）をスクリプトにしておけば、何台作っても、だれが作っても **同じサーバー** ができます。

この教材のスクリプトは、[`web/user-data.sh`](../web/user-data.sh) です。開いて、中身を見てみましょう。

```bash
#!/bin/bash
set -euxo pipefail

# 1) Apache をインストールして、起動 + 自動起動を有効にする
dnf install -y httpd
systemctl enable --now httpd

# 2) インスタンスメタデータ（IMDSv2）から、インスタンス ID と AZ を読む
TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" ...)
INSTANCE_ID=$(curl -sS -H "X-aws-ec2-metadata-token: ${TOKEN}" .../instance-id)

# 3) お店紹介のページを書き出す
cat > /var/www/html/index.html <<'EOF'
（こむぎ堂のページの HTML）
EOF

# 4) ページの中の目印（__INSTANCE_ID__ など）を、実際の値に置き換える
sed -i -e "s/__INSTANCE_ID__/${INSTANCE_ID}/" ... /var/www/html/index.html
```

| 行 | 意味 |
|---|---|
| `#!/bin/bash` | 1 行目は必ずこれ。「bash で実行するスクリプト」の目印（cloud-init はこれを見て実行する） |
| `set -euxo pipefail` | エラーが起きたら止める・実行したコマンドをログに出す（`-x`）。失敗に気づきやすくするため |
| `sudo` がない | user data は **root で実行** されるので、`sudo` は不要 |
| `systemctl enable --now` | 04 章の `start` と `enable` を一度に |
| IMDSv2 でメタデータを読む | 03 章で体験したトークン方式。ページの下に「返したサーバー」を書くため |

## 2. user data 付きで 2 台目を起動する（komugido-web-2）

1 台目と同じ設定を、もう一度入力するのは大変です。**「同様のものを起動」** を使います。

1. EC2 の **インスタンス** で `komugido-web-1` を選び、**アクション** → **イメージとテンプレート** → **同様のものを起動**（Launch more like this）を押します。
2. 起動の画面が、1 台目と同じ設定で開きます。次のところを **確かめて・変えます**。

   | 画面の項目 | 設定 |
   |---|---|
   | 名前 | `komugido-web-2` に **変える**（タグの `Project=ec2-web-hosting` は残っていることを確認） |
   | AMI | Amazon Linux 2023 AMI（x86） |
   | インスタンスタイプ | t3.micro |
   | キーペア | **キーペアなしで続行**（「キーペアを選択」となっていたら、選び直す） |
   | ネットワーク設定 | サブネットは **ap-northeast-1a**、パブリック IP の自動割り当て **有効化**、SG は `komugido-web-sg` |
   | 高度な詳細 → IAM インスタンスプロフィール | `komugido-ec2-ssm-role` |
   | 高度な詳細 → メタデータのバージョン | **V2 のみ (トークンは必須)** |
   | **高度な詳細 → ユーザーデータ** | [`web/user-data.sh`](../web/user-data.sh) の **中身をすべて** コピーして貼り付ける |

3. **インスタンスを起動** を押します。

> [!IMPORTANT]
> ユーザーデータの欄には、**ファイルの中身（`#!/bin/bash` から最後の行まで）** を貼り付けます。1 行目が `#!/bin/bash` になっていないと、スクリプトとして実行されません。「ユーザーデータは既に base64 でエンコードされています」のチェックは **付けません**。

> [!NOTE]
> 「同様のものを起動」で、項目が引き継がれないことがあります（画面の変更による）。とくに **キーペア・IAM インスタンスプロフィール・メタデータのバージョン** は、毎回確かめましょう。

## 3. ページを確かめる

1. `komugido-web-2` が **実行中**・**3/3 のチェックに合格** になるまで待ちます（user data の実行も含めて 2〜3 分）。
2. `komugido-web-2` の **パブリック IPv4 アドレス** を、`http://` を付けてブラウザで開きます。

今度は **何も手で打っていないのに**、色の付いたこむぎ堂のページ（お知らせ・人気のパン・営業時間）が表示されます。ページのいちばん下を見てください。

```text
このページを返したサーバー：i-0abc…（ap-northeast-1a）／ ページを作った日時：2026-12-20 10:42
```

`check_site.py` でも確かめます。

```bash
python check_site.py http://<web-2 のパブリック IP>/
```

```text
[10:45:03] OK   200      28 ms  Server=Apache/2.4.xx (Amazon Linux)  title=町のパン屋 こむぎ堂  返したサーバー=i-0abc… (ap-northeast-1a)
```

### cloud-init のログを見る

user data がうまく動かなかったときに見る場所を、覚えておきましょう。`komugido-web-2` に Session Manager でつなぎます。

```bash
bash
sudo tail -n 20 /var/log/cloud-init-output.log
```

最後のほうに、スクリプトの最後の `echo` の行が出ていれば、最後まで実行できています。

```text
komugido: user data finished on i-0abc… (ap-northeast-1a)
Cloud-init v. 22.x finished at ... Up 45.67 seconds
```

`set -x` を付けているので、途中の行には、実行したコマンドが `+ dnf install -y httpd` のように出ています。エラーがあれば、その直前の行を見ると原因がわかります。

> [!TIP]
> サーバーの中から、渡された user data そのものを見ることもできます（IMDSv2）。
> ```bash
> TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
> curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/user-data | head -5
> ```
> user data は、**インスタンスの中から（権限なしで）読める** 場所にあります。**パスワードや秘密の鍵を user data に書いてはいけません**。

## 4. 実験：再起動しても user data は動かない

1. ページの下の **「ページを作った日時」** をメモします。
2. EC2 の **インスタンス** で `komugido-web-2` を選び、**インスタンスの状態** → **インスタンスを再起動**（Reboot instance）を押します。
3. 1〜2 分待って、ページを再読み込みします。

ページは表示されますが、**「ページを作った日時」は変わりません**。user data は **初回の起動のときだけ** 実行されるからです。Apache が再起動後も動いているのは、user data で `systemctl enable` をしたからです。

> [!NOTE]
> **再起動**（Reboot）は、OS を再起動するだけで、同じホストのまま・パブリック IP もそのままです。06 章で扱う **停止 → 開始** とは違います。

## 5. Elastic IP で住所を固定する

![パブリック IP と Elastic IP](../images/elastic-ip.svg)

いまのパブリック IP は、AWS が自動で付けたものです。**インスタンスを停止して開始すると、別の IP に変わります**（06 章で確かめます）。お店のチラシに IP アドレス（や、それを指すドメイン名）を印刷したあとで変わると困るので、**Elastic IP**（固定のパブリック IPv4 アドレス）を付けます。

1. EC2 の左のメニューの **ネットワーク & セキュリティ** → **Elastic IP** を押します。
2. **Elastic IP アドレスを割り当てる**（Allocate Elastic IP address）を押します。
3. **ネットワークボーダーグループ** は `ap-northeast-1`、**Amazon の IPv4 アドレスプール** のまま。**タグ** に `Name`＝`komugido-eip`、`Project`＝`ec2-web-hosting` を追加して、**割り当て** を押します。
4. 割り当てられた IP を選び、**アクション** → **Elastic IP アドレスの関連付け**（Associate Elastic IP address）を押します。
5. **リソースタイプ**：インスタンス、**インスタンス**：`komugido-web-2` を選んで、**関連付ける** を押します。
6. `komugido-web-2` の **パブリック IPv4 アドレス** が、Elastic IP の値に **変わった** ことを確かめ、その IP でページを開きます。

> [!WARNING]
> **Elastic IP の課金に注意（執筆時点）**：2024 年 2 月から、**パブリック IPv4 アドレスは 1 個ごとに時間課金**（東京で 1 時間あたり約 0.005 USD）です。これは、自動で付くパブリック IP にも、Elastic IP にもかかります。とくに Elastic IP は、
> - **どのインスタンスにも付けていない間**
> - **止めたインスタンスに付けたままの間**
>
> **も課金され続けます**。使い終わったら、**関連付けを解除してから「解放」** してください（08 章）。解放した IP は、二度と同じものは戻ってきません。

CLI で確かめる場合（PowerShell・bash 共通）：

```bash
aws ec2 describe-addresses --query 'Addresses[].[PublicIp,AllocationId,InstanceId]' --output table
```

## 6. CloudWatch で CPU を見る

![CloudWatch で CPU 使用率を見る](../images/cloudwatch-cpu.svg)

**Amazon CloudWatch** は、AWS のリソースの **メトリクス**（数値の記録）を集めて、グラフやアラームにするサービスです。EC2 の CPU の使用率は、**何も設定しなくても 5 分ごと** に届いています（**基本モニタリング**、無料）。

### グラフを見る

1. EC2 の **インスタンス** で `komugido-web-2` を選び、下の **モニタリング**（Monitoring）タブを開きます。
2. **CPU 使用率 (%)**（CPU utilization）のグラフがあります。いまはほとんど 0〜数 % のはずです。

### 負荷をかけてみる

`komugido-web-2` に Session Manager でつなぎ、**10 分たつと自動で止まる** 負荷を 2 つ（CPU 2 つ分）かけます。

```bash
for i in 1 2; do timeout 600 yes > /dev/null & done
top -b -n 1 | head -12
```

`top` の表に `yes` が 2 つ、それぞれ CPU を **100% 近く** 使っているのが見えます。

> [!CAUTION]
> `timeout 600` を付けずに `yes` を実行しないでください。止め忘れると、CPU を使い続けます。途中で止めたいときは `sudo pkill yes` を実行します。

10 分ほどたったら、**モニタリング** タブのグラフを更新します（右上の更新ボタン）。CPU 使用率が **大きく上がった山** が見えるはずです（5 分ごとの平均なので、反映まで 5〜10 分かかります）。

### アラームを作る（任意）

1. コンソールの検索欄で `CloudWatch` を開き、左のメニューの **アラーム** → **すべてのアラーム** → **アラームの作成**（Create alarm）を押します。
2. **メトリクスの選択** → **EC2** → **インスタンス別メトリクス** → `komugido-web-2` のインスタンス ID の **CPUUtilization** にチェックを付け、**メトリクスの選択** を押します。
3. 次のように設定して、**次へ** を押します。

   | 項目 | 設定 |
   |---|---|
   | 統計 | 平均 |
   | 期間 | 5 分 |
   | 条件 | **静的**・**以上**（Greater/Equal）・しきい値 **70** |

4. **通知** の画面では、**削除**（Remove）を押して通知を付けずに進みます（通知は 09 章の発展課題）。
5. アラーム名に `komugido-cpu-high` と入れて、**アラームの作成** を押します。

次に負荷をかけると、アラームの状態が **OK → アラーム状態**（In alarm）に変わります。負荷が止まると、**OK** に戻ります。

> [!NOTE]
> **t3 は「バースト可能」なインスタンス** です。ふだんは **ベースライン**（t3.micro は CPU 1 つあたり 10%）以下で動き、余った分を **CPU クレジット** として貯めて、忙しいときに 100% まで使います。コンソールで起動した t3 は、既定で **unlimited（無制限）** モードで、クレジットを使い切っても 100% で動けますが、**長く続けると追加の料金** がかかることがあります。いつも CPU を多く使うなら、t3 ではなく m 系（汎用）などを選びます。

> [!TIP]
> CloudWatch で、EC2 の **メモリやディスクの使用率** は（標準では）見られません。OS の中の情報なので、**CloudWatch エージェント** を入れて送る必要があります（09 章）。

---

## ✅ チェックリスト

- [ ] `komugido-web-2` を user data 付きで起動し、手で何も打たずにページが表示された
- [ ] `/var/log/cloud-init-output.log` で、スクリプトが最後まで動いたことを確かめた
- [ ] 再起動しても「ページを作った日時」が変わらないことを確かめた
- [ ] Elastic IP `komugido-eip` を `komugido-web-2` に関連付け、その IP でページが開けた
- [ ] CloudWatch で、負荷をかけたときの CPU の山を見た（アラームは任意）

## 💡 考えてみよう

- user data に `dnf update -y`（すべてのパッケージを最新にする）を足すと、どんなよいこと・困ることがあるでしょうか。
- こむぎ堂のサイトに、**ドメイン名**（例：`www.komugido.example`）を付けることになりました。Elastic IP を使う方法のほかに、IP を固定しなくてもよい方法はあるでしょうか。

<details>
<summary>解答例</summary>

- よいこと：起動した時点の **セキュリティの修正** が入った状態で始められます。困ること：起動のたびに **入る版が変わる** ので、「昨日作ったサーバーと今日作ったサーバーで動きが違う」ことがあり、起動にも時間がかかります。現場では、更新を済ませた状態で **AMI を作り（ゴールデンイメージ）**、その AMI から起動する方法もよく使います（06 章）。Amazon Linux 2023 は、リポジトリの版を固定して、更新のタイミングを自分で決められるしくみになっています。
- サーバーの前に **ロードバランサー（ALB）** を置き、Route 53 の **エイリアスレコード** でドメイン名を ALB に向ける方法があります。サーバーが入れ替わっても、ドメイン名は変わりません。静的なページなら、**S3 ＋ CloudFront** にドメイン名を付ける方法もあります。Elastic IP は、サーバー 1 台の構成や、相手に IP アドレスを登録してもらう必要がある場合（相手のファイアウォールの許可など）に使います。

</details>

## 📝 SAA 試験のポイント

- **user data は初回の起動のときだけ**、**root で** 実行される（既定）。ログは `/var/log/cloud-init-output.log`。user data は 16 KB まで。
- **user data やメタデータに秘密の情報を書かない**。パスワードや鍵は **Secrets Manager** や **SSM Parameter Store** に置き、IAM ロールで読む。
- **Elastic IP** は停止・開始しても変わらない固定の IP。**付けていない・止めたインスタンスに付けている** 間も課金。2024 年 2 月から、**すべてのパブリック IPv4 アドレス** が時間課金（執筆時点）。
- **CloudWatch の基本モニタリングは 5 分ごと**、**詳細モニタリング**（有料）は 1 分ごと。**メモリ・ディスクの使用率は CloudWatch エージェント** が必要。
- **バースト可能なインスタンス**（T 系）は CPU クレジットで動く。いつも CPU が高いなら、別のファミリーを選ぶ。CPU クレジットの残り（`CPUCreditBalance`）も CloudWatch で見られる。

[← 04 Apache で公開](04-apache-manual.md) ｜ [目次](../README.md) ｜ [次へ：06 止める・消す・複製する →](06-stop-snapshot-ami.md)
