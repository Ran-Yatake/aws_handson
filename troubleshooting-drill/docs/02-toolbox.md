# 02 事前準備と道具箱

[← 01 切り分けの進め方](01-how-to.md) ｜ [目次](../README.md) ｜ [次へ：03 初級の問い合わせ票 →](03-beginner.md)

## この章のゴール

- CDK と判定ツールを動かす準備ができた
- 知りたいことから、使う道具を選べる
- 有料の道具がどれかを知っている

---

## 1. 準備

次のものは、入門編で用意したものをそのまま使います。まだの人は、[IAM の教材の 02 章](../../iam-basics/docs/02-setup.md) を先に済ませてください。

- [ ] 自分専用の学習用アカウントと、MFA を付けた **作業用のユーザー**（ルートユーザーは使わない）
- [ ] **予算アラート**（月 5 USD ほど）
- [ ] AWS CLI v2（`aws sts get-caller-identity` が動く）
- [ ] Node.js 22 以上、Python 3.11 以上
- [ ] コンソールのリージョンは **東京（ap-northeast-1）**

> [!NOTE]
> コンソールのボタンや画面の名前は、変わることがあります。この教材の名前は執筆時点のものです。見つからないときは、近い名前を探してください。

### CDK

```bash
cd troubleshooting-drill/infra
npm ci
npx cdk bootstrap
```

`bootstrap` は、このアカウントのこのリージョンで初めて CDK を使うときだけ必要です。中のファイルは **まだ読みません**。

シナリオは、`-c scenario=番号` で選びます。

| したいこと | コマンド（`infra/` で実行） |
|---|---|
| 作る | `npx cdk deploy -c scenario=3 --require-approval never` |
| 消す | `npx cdk destroy -c scenario=3` |

番号を書き忘れると、いちばん安い 3 番が対象になります。スタックは番号ごとに別です（`NagisaDrill03` など）。

> [!WARNING]
> `--require-approval never` は、作られる権限の一覧を表示せずに進める指定です。一覧が答えの手がかりになるため、**この演習に限って** 付けています。ふだんの仕事では付けず、内容を読んで承認してください。

### 判定ツール

```bash
cd ../tools
python -m venv .venv
```

有効化して、boto3 を入れます。

| OS | 有効化 |
|---|---|
| Windows（PowerShell） | `.\.venv\Scripts\Activate.ps1` |
| Mac・Linux | `source .venv/bin/activate` |

```bash
pip install -r requirements.txt
python check.py --help
```

| ツール | 何をするか |
|---|---|
| `check.py 番号` | 症状が直ったかを判定する。**原因は言わない**。設定は変えない |
| `serve_page.py` | 7 番の申し込みページを、自分の PC だけで開く |
| `leftovers.py` | 消し忘れを調べる（読むだけ） |

`check.py` は、確かめるために、自分の環境へ少しだけリクエストを送ります（関数の実行や、ページの取得）。必要な権限は [README](../README.md#checkpy-に必要な権限) にあります。

## 2. 道具の早見表

![道具の早見図](../images/toolbox.svg)

| 知りたいこと | 道具 | 料金 | 復習 |
|---|---|---|---|
| どこまで届くか、状態コードは何か | `curl`（PowerShell では `curl.exe`） | なし | この章の 3 |
| ブラウザーの中で何が起きているか | 開発者ツール（F12） | なし | この章の 4 |
| プログラムの中で何が起きたか | **CloudWatch Logs** | 取り込みと保存の量に応じて。無料枠あり | [Logs Insights](../../cloudwatch-monitoring/docs/05-logs-insights.md) |
| いつから、どのくらい起きているか | **CloudWatch メトリクス** | AWS のサービスの標準のものは無料。カスタムメトリクスは有料 | [アラーム](../../cloudwatch-monitoring/docs/06-alarms.md) |
| だれが、いつ、何を変えたか | **CloudTrail のイベント履歴** | 無料（過去 90 日の管理イベント） | [ロールと監査](../../iam-basics/docs/06-roles-and-audit.md) |
| この権限で足りるか | **IAM ポリシーシミュレーター** | 無料 | [評価の論理](../../iam-basics/docs/05-evaluation-logic.md) |
| ネットワークの経路があるか | **VPC Reachability Analyzer** | **有料。1 回の分析ごとに 0.10 USD** | [VPC の 06 章](../../vpc-network-basics/docs/06-sg-nacl-flowlogs.md) |
| 通信が来たか、断られたか | **VPC フローログ** | **有料。ログの量に応じて** | [VPC の 06 章](../../vpc-network-basics/docs/06-sg-nacl-flowlogs.md) |
| サーバーの中はどうか | **Session Manager** | EC2 への接続は追加料金なし | [VPC の 04 章](../../vpc-network-basics/docs/04-ec2-session-manager.md) |

> [!WARNING]
> **Reachability Analyzer** は、押すたびに料金がかかります。まず無料の画面で調べ、仮説を確かめる最後の一手として 1〜2 回だけ使いましょう。この演習は、**有料の道具を使わなくても全部解けます**。自分で作った **VPC フローログ** とそのロググループは、`cdk destroy` では消えません。自分で消してください。

> [!NOTE]
> 料金は執筆時点の東京リージョンのものです。[Amazon VPC の料金](https://aws.amazon.com/vpc/pricing/) と [CloudWatch の料金](https://aws.amazon.com/cloudwatch/pricing/) で確かめてください。

## 3. curl の使い方

```bash
curl -sS -m 10 -o /dev/null -w "%{http_code} %{time_total}s\n" https://example.com/
```

| 指定 | 意味 |
|---|---|
| `-m 10` | 10 秒であきらめる |
| `-o /dev/null` | 本文を表示しない（PowerShell では `-o NUL`） |
| `-w "..."` | 状態コードと、かかった秒数を表示する |
| `-v` | 接続とヘッダーのやりとりを、全部表示する |
| `-i` | 応答のヘッダーと本文を表示する |

状態コードが `000` なら、HTTP の返事が 1 つも来ていません。`-sS` で出るエラーの文（`timed out`、`refused`、`Could not resolve host`）を読みます。

## 4. ブラウザーの開発者ツール

F12（Mac は `Command`＋`Option`＋`I`）で開きます。

- **ネットワーク**：1 つずつの通信の状態コード・ヘッダー・時間。先に開いてから、ページを読み直します
- **コンソール**：ブラウザーが止めた通信の理由が、赤い文で出ます
- 前に取ったファイルが使われることがあるので、**キャッシュを無効化** にチェックを入れて調べます

## 5. Lambda のログの読み方

**Lambda** → 関数 → **モニタリング** → **CloudWatch ログを表示** で、いちばん新しいログストリームを開きます。

| 行 | 読み方 |
|---|---|
| `START` ／ `END` | 1 回の実行の始まりと終わり |
| その間の行 | プログラムが書いた記録。この演習では JSON 形式で、`level` が `ERROR` か `WARN` の行に注目 |
| `REPORT` | `Duration`（かかった時間）、`Memory Size`（決めてある量）、`Max Memory Used`（使った量） |

**ログが 1 行もない** のも、大切な証拠です。「その関数は呼ばれていない」、つまり手前で止まっていると分かります。

**CloudWatch** → **ログのインサイト**（Logs Insights）でロググループを選ぶと、まとめて探せます。

```text
fields @timestamp, level, message, error
| filter level in ["ERROR", "WARN"]
| sort @timestamp desc
| limit 20
```

## 6. アクセス拒否のエラーの読み方

```text
User: arn:aws:sts::123456789012:assumed-role/shop-role/shop-app is not authorized to perform:
sns:Publish on resource: arn:aws:sns:ap-northeast-1:123456789012:news
because no identity-based policy allows the sns:Publish action
```

| 部分 | 意味 |
|---|---|
| `User: ...` | **だれが**。Lambda なら実行ロール |
| `perform: ...` | **何を** |
| `on resource: ...` | **どれに対して** |
| `because no ... policy allows` | 許可がどこにもない（暗黙の拒否）。どの種類のポリシーかも書いてある |
| `with an explicit deny in ...` | どこかに、はっきりした拒否がある（明示的な拒否） |

1 つの文に出る理由は **1 種類だけ** です。複数の種類のポリシーで断られていても、最初は 1 つしか見えません。直したら、もう一度エラーを読みます。サービスによっては、この形のくわしい文が出ないこともあります。

## 7. IAM ポリシーシミュレーター

1. **IAM** の左のメニューで **ポリシーシミュレーター**（Policy simulator）を開きます。
2. 調べたいロールを選びます。付いているポリシーが、横に並びます。
3. 操作（アクション）を足し、対象の **リソースの ARN** を入れて、実行します。
4. 許可か拒否かと、その理由を読みます。ポリシーを外したつもりで、もう一度試すこともできます。

本物の環境は変わらず、リクエストも送られません。ただし、VPC エンドポイントのポリシーなど、再現できないものもあります。**最後は、必ず本物で確かめます**。

---

## ✅ チェックリスト

- [ ] `npm ci` と `python check.py --help` が動いた
- [ ] 有料の道具を 2 つ言える
- [ ] アクセス拒否の文を、「だれが・何を・どれに対して・なぜ」に分けられる
- [ ] 予算アラートが設定されている

## 💡 考えてみよう

- Lambda の画面でエラーが出たのに、CloudWatch Logs に新しい記録がありません。考えられる理由を 2 つ挙げてください。
- 状態コード 200 が返っているのに、お客さんは「動きません」と言っています。どんなことが考えられますか。

<details>
<summary>解答例</summary>

- 関数が呼ばれる前に止まった（呼び出す権限がない、入口で断られた）。または、実行ロールにログを書く権限がない。見ているリージョンやロググループが違うこともあります。
- 中身が違う（エラーの文を 200 で返している、古いキャッシュが出ている）、別の通信が失敗している（画面は出るが、データの取得が失敗）、お客さんの見ているアドレスが違う、などです。状態コードだけでなく、**中身** も確かめます。

</details>

## 📝 SAA 試験のポイント

- **VPC フローログ** は通信の記録（ACCEPT と REJECT）で、中身は見えない。**Reachability Analyzer** は、通信を送らずに設定から経路を調べる。
- **CloudTrail のイベント履歴** は 90 日分の管理イベント。S3 のオブジェクトの読み書きなどのデータイベントは、証跡などで別に設定する。
- **明示的な拒否は、必ず許可に勝つ**。許可がなければ、暗黙の拒否になる。

[← 01 切り分けの進め方](01-how-to.md) ｜ [目次](../README.md) ｜ [次へ：03 初級の問い合わせ票 →](03-beginner.md)
