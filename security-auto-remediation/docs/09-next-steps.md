# 09 発展課題とトラブルシューティング

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)

## この章のゴール

- この教材のしくみを、現場の運用に近づけるための発展の方向を知る
- うまく動かないときに、どこを見ればよいかがわかる

---

## 1. 発展課題

> [!NOTE]
> 発展課題で紹介するサービスや機能は、名前・画面・料金が変わりやすいものです（執筆時点の情報）。試す前に、AWS の公式ドキュメントで最新の情報を確認してください。追加の費用がかかるものもあるので、試したら必ず後片付けをしましょう。

### 課題 1：Security Hub の自動化ルールで「誤検知」を抑える

Security Hub CSPM の **自動化ルール**（Automation rules）は、条件に合う検出結果の **深刻度を変えたり、抑制（SUPPRESSED）したり** できます。たとえば、「教材のダミー EC2 の `Recon:EC2/PortProbeUnprotectedPort` は抑制する」ルールを作ってみましょう。新しい Security Hub への移行のときに、自動化ルールがどう扱われるかも調べてみましょう。

### 課題 2：GuardDuty の抑制ルール（誤検知と付き合う）

GuardDuty の **抑制ルール**（Suppression rules）は、条件に合う新しい検出結果を **自動でアーカイブ** します。「脆弱性診断の業者が、決まった IP アドレスからスキャンする」ような **わかっている誤検知** を消すのに使います。抑制しすぎると本物も見逃すので、**条件をできるだけ狭く**、**だれが・なぜ作ったか** を記録しておくことが大切です。GuardDuty の **信頼できる IP リスト** との違いも調べてみましょう。

### 課題 3：Organizations の委任管理者

本番では、GuardDuty・Security Hub・Config を **AWS Organizations** でまとめて管理します。

- **委任管理者**（delegated administrator）にした **セキュリティ用のアカウント** が、すべてのアカウントの検出結果を集める
- 新しいアカウントにも **自動で有効** になり、メンバーのアカウントからは **無効にできない**
- Config は **アグリゲーター** で、全アカウント・全リージョンの評価の結果を集める

この教材の preflight.py が「組織の配下なら注意」と表示したのは、この一括管理とぶつからないようにするためです。組織の画面の構成図を描いてみましょう。

### 課題 4：Slack に通知する（Amazon Q Developer in chat applications）

**Amazon Q Developer in chat applications**（旧称 AWS Chatbot）を使うと、SNS のトピックの通知を **Slack や Microsoft Teams** に送れます。チャンネルの設定で SNS のトピック `security-auto-remediation-alerts` を指定するだけで、メールと同じ通知がチャットに届きます。

- チャットからの承認：チャットのボタンから Lambda を呼ぶ・カスタムアクションを使うなど、**認証済みのツールから承認** する形を調べてみましょう（07 章の WARNING の改善）。
- チャットの通知は、メールより気づきやすい反面、**流れて見落とす** こともあります。深刻度で通知先のチャンネルを分ける設計を考えましょう。

### 課題 5：Amazon Detective で調べる

**Amazon Detective** は、GuardDuty の検出結果から、関係する **IP アドレス・ユーザー・リソースのつながり** を図で見せてくれる調査用のサービスです。07 章の手順書の「検知と分析」に、Detective での調べ方を書き足してみましょう（有効にすると費用がかかります。30 日間の無料トライアルがある場合があります）。GuardDuty の **AI による調査の支援** の機能（執筆時点でプレビュー）も調べてみましょう。

### 課題 6：IAM Access Analyzer

**IAM Access Analyzer** は、S3 バケット・IAM ロール・KMS のキーなどが **外部（ほかのアカウントやインターネット）から使える状態になっていないか** を調べます。**未使用のアクセス**（使っていない権限・鍵）を見つける機能もあります。break.py で作った「使われていないアクセスキー」を、Access Analyzer で見つけられるか調べてみましょう（未使用のアクセスの分析は有料です）。

### 課題 7：Config の修復アクション（SSM Automation）

この教材は、EventBridge → Lambda で自動修復しました。AWS Config には、ルールに **修復アクション**（Systems Manager Automation のランブック）を付ける機能もあります。たとえば `AWS-DisableIncomingSSHOnPort22` や `AWS-ConfigureS3BucketPublicAccessBlock` のような、AWS が用意したランブックがあります。Lambda との違い（コードを書かなくてよい・細かい安全装置は入れにくい など）を比べてみましょう。

### 課題 8：Security Hub（新しいほう）と OCSF

新しい **Security Hub** は、検出結果を **OCSF**（Open Cybersecurity Schema Framework）という共通の形式で扱い、複数の検出結果を関連づけて「**今すぐ対処すべきリスク**」を示します。Security Hub CSPM の **ASFF** 形式と、OCSF の形式の違いを、公式ドキュメントの例で比べてみましょう。

### 課題 9：自動修復のループを防ぐ

05 章の「考えてみよう」の **修復のループ** を防ぐしくみを、remediate の Lambda に足してみましょう。たとえば、監査ログ（DynamoDB）を見て「同じリソースを 1 時間に 3 回以上直していたら、直さずに `[LOOP?]` の通知だけにする」ようにします。

### 課題 10：CloudTrail の証跡と CloudTrail Lake

この教材は、CloudTrail の **イベント履歴**（90 日・管理イベントだけ）を使いました。本番では、**証跡**（トレイル）で全リージョンのイベントを S3 に **長期保存** し、ログファイルの **改ざん検知**（整合性の検証）を有効にします。保存したイベントを SQL で調べる **CloudTrail Lake** も調べてみましょう（費用がかかります）。

## 2. トラブルシューティング

### 2.1 デプロイ・削除

| 症状 | 原因と対処 |
|---|---|
| `cdk deploy` が GuardDuty の `Detector` で失敗（すでにある） | GuardDuty がすでに有効です。`python preflight.py` を実行し、`enableGuardDuty` を `false` にしてデプロイし直します。 |
| `cdk deploy` が Config の `Recorder` で失敗（`MaxNumberOfConfigurationRecordersExceeded` など） | Config のレコーダーがすでにあります。`enableConfigRecorder` を `false` にします。 |
| `cdk deploy` が Security Hub の `Hub` で失敗（`already subscribed` など） | Security Hub CSPM がすでに有効です。`enableSecurityHub` を `false` にします。 |
| Config のルールの作成で失敗（`NoAvailableConfigurationRecorder`） | `enableConfigRecorder=false` なのに、レコーダーがありません。preflight の結果を確かめ、`true` にします。 |
| GuardDuty の `features` でエラー | アカウントやリージョンで、その保護プランの名前が使えない可能性があります。エラーの内容を講師に伝えてください（`features` の行を減らして試せます）。 |
| `SecurityAutoRemediationGlobalStack` で `SSM parameter /cdk-bootstrap/... not found` | us-east-1 のブートストラップがまだです。`npx cdk bootstrap` をもう一度実行します。 |
| `cdk destroy` が IAM ユーザーで `DELETE_FAILED` | アクセスキーかポリシーが残っています。`python cleanup.py --yes` のあと、もう一度 `npx cdk destroy --all`。 |
| `cdk destroy` が隔離用 SG で `DELETE_FAILED`（使用中） | 隔離したインスタンスがまだ消えていない可能性があります。数分待ってから、もう一度 `npx cdk destroy --all`。 |
| 間違えて `enable〜` を `false` にして、教材が作った GuardDuty などを消してしまった | `true` に戻して、もう一度デプロイします（検出結果は消えています）。 |

### 2.2 検知・通知

| 症状 | 原因と対処 |
|---|---|
| メールが 1 通も届かない | SNS の購読を確定していない（03 章 5）。迷惑メールのフォルダも確認します。`notifyEmail` をコマンドの `-c` で渡した場合、次のデプロイで渡し忘れると購読が消えます。 |
| `break.py ssh` のあと、10 分たってもルールが「違反」にならない | Config のレコーダーが止まっている・SG を記録していない可能性があります。`preflight.py` で確かめます。コンソールのルールの画面で **再評価** を押すと、早まることがあります。 |
| 違反のままなのに、自動修復が動かない | Config のイベントは「結果が **変わった** とき」だけ届きます。05 章 4 のように、いったん `cleanup.py --yes` で戻し、「準拠」になってから壊し直します。 |
| 自動修復のメールが `[DRY_RUN]` のまま | `cdk.json` の `dryRun` が `true` です。`false` にしてデプロイし、`status.py` の `DRY_RUN: false` を確かめます。 |
| 自動修復が `[FAILED]` で `AccessDenied` / `UnauthorizedOperation` | IAM の安全装置が止めました。対象に教材のタグがあるか、練習用のバケットかを確かめます。 |
| アクセスキーの作成の通知が届かない | `forwardGlobalEvents=false` になっている、または us-east-1 の転送ルールがない可能性があります。us-east-1 の EventBridge のルールを確かめます。 |
| GuardDuty のサンプルのメールが届かない | サンプルの深刻度が低い（通知しない）か、届くまでに数分かかっています。`audit.py` に `記録のみ` があるか見ます。 |

### 2.3 承認フロー

| 症状 | 原因と対処 |
|---|---|
| `mock-ec2` を送っても承認のメールが来ない | Step Functions の実行を見ます。`NotOwned` なら、ダミー EC2 が無い（`createDummyInstance=false`）か、タグが付いていません。実行が無ければ、深刻度が 7 未満です。 |
| 承認ページが「見つかりません」 | リンクの一部が欠けているか、期限（`approvalTimeoutMinutes` + 60 分）を過ぎて記録が消えています。 |
| 承認ページが「期限切れです」 | Step Functions の待ち時間を過ぎています。もう一度 `mock-ec2` を送ります。 |
| リンクを開いただけで承認された | この教材では起きないはずです（GET では何も実行しない）。起きた場合は、`approval_page.py` を変えていないか確かめてください。 |
| 承認ページが `Forbidden` | 組織の SCP などで、認証なしの Lambda 関数 URL が禁止されている可能性があります。講師に相談してください。 |
| 隔離が `FAILED` | Step Functions の実行の `IsolateFailed` の入力（`$.error`）を見ます。`UnauthorizedOperation` なら、インスタンスか SG のタグを確かめます。 |

### 2.4 スクリプト

| 症状 | 原因と対処 |
|---|---|
| `スタック SecurityAutoRemediationStack が見つかりません` | デプロイ前か、リージョンが違います。`AWS_PROFILE`・リージョンを確かめます。 |
| `NoCredentialsError` / `ExpiredToken` | 認証情報が切れています。`aws sso login` や `aws login` をやり直します。 |
| `break.py` が「教材のタグがありません。安全のため中止します。」 | 安全装置です。スタックの出力の ID が、別のリソースを指していないか確かめます。 |

---

## ✅ チェックリスト

- [ ] 発展課題から 1 つ以上を選び、設計（または実装）した
- [ ] トラブルが起きたとき、どの表を見ればよいかわかる

## 💡 考えてみよう

- この教材のしくみを、ハコニワ書房の **本番のアカウント** に入れるとしたら、何を変える必要があるでしょうか。3 つ挙げてください。
- 「自動修復を増やす」ことと「人の承認を増やす」ことは、どちらもセキュリティを高めます。どうやってバランスを決めればよいでしょうか。

<details>
<summary>解答例</summary>

- (1) **Organizations と委任管理者** で、すべてのアカウント・すべてのリージョンの GuardDuty・Config・Security Hub をまとめて有効にし、検出結果をセキュリティ用のアカウントに集める。(2) **承認ページに認証** を付け、承認者を当番の表で決め、チャット（Amazon Q Developer in chat applications）とエスカレーションで確実に届くようにする。(3) **自動修復の対象を、タグ（例：`AutoRemediate=true`）と例外の一覧で管理** し、DRY_RUN で一定期間ためしてから有効にする。ほかに、CloudTrail の証跡での長期保存、監査ログの保存期間の決まり、手順書の定期的な訓練（ゲームデイ）などがあります。
- **監査ログ（データ）で決めます**。ある種類の検出が「いつも同じ直し方で、誤検知がほとんどない」と記録で確かめられたら、自動化に上げます。逆に、自動修復で業務に影響が出たら、承認に戻します。判断の基準（誤検知の割合・業務への影響・直すまでにかかった時間）を決めて、**定期的に見直す** ことが大切です。

</details>

[← 08 後片付け](08-cleanup.md) ｜ [目次](../README.md)
