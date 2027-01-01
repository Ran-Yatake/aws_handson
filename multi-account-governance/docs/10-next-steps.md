# 10 まとめと発展課題

[← 09 後片付け](09-cleanup.md) ｜ [目次](../README.md) ｜ [確認テスト →](quiz.md)

## この章のゴール

- 学んだことを、自分の言葉でまとめられる
- 1 つのアカウントでも、すぐに使える考え方を選べる
- 次に学ぶことを決められる

---

## 1. すずかけ文具は、どう変わったか

| 前 | 後 | 使ったもの |
|---|---|---|
| 開発者が、まちがえて本番のテーブルを消せた | ふだんの権限では、本番に手が届かない | アカウントの分割、許可セット |
| ログを止められた | メンバーのだれにも、止められない | 組織の証跡、SCP |
| 古いアクセスキーが残っていた | 長期のキーを、そもそも作れない | Identity Center、SCP |
| 費用の内訳が分からなかった | 環境ごと・仕事ごとに分かる | 一括請求、コスト配分タグ |
| 入口が壊れたら、おしまいだった | 練習済みの、別の入口がある | ブレークグラス |

## 2. 「止める道具」の選び方

迷ったときは、上から順に考えます。

| したいこと | 使うもの |
|---|---|
| この人に、これを **させたい** | ID ベースのポリシー（許可セット） |
| この資源を、よそのアカウントに **使わせたい** | リソースベースのポリシー ＋ 相手側の ID ベースのポリシー |
| 1 つのロールの、最大の権限を決めたい | 境界 |
| アカウントの **人** に、絶対させたくない | SCP |
| アカウントの **資源** を、外の人から守りたい | RCP |
| サービスの **設定** を、ずっとこの状態にしたい | 宣言型ポリシー |
| 起きたことに **気づきたい** | 組織の証跡、EventBridge、GuardDuty |

## 3. アカウントが 1 つでも、使える考え方

組織を作らなくても、今日からできることがあります。

- **長期のアクセスキーを作らない**。ターミナルからは `aws login` を使う
- **ルートユーザーに MFA**。ふだんは使わない
- **「止まること」と「止まらないこと」を、組で確かめる**
- 変える前に、**戻し方を先に書く**
- 事故は、人ではなく **仕組み** を直す

## 4. 発展課題

> [!WARNING]
> 【A】の課題には、料金がかかるものや、組織全体に影響するものがあります。始める前に料金ページを確かめ、終わったら消してください。

### 課題 1【B】：環境ごとに違う RCP を考える

03 章の最後の「取引先の会社に、本番のバケットを読ませる」を、道具で作ってみましょう。`externalAccounts` の `outsider` を取引先に見立て、受け渡し専用の OU を足した `my-organization.json` を作ります。取引先だけが読めて、ほかの本番のバケットは読めないことを確かめてください。

### 課題 2【B】：道具に、機能を足す

`tools/trail_report.py` の `WATCH` に、あなたが注意したい操作を 3 つ足してください。なぜそれを選んだかも書きます。テストを 1 つ足して、`python -m unittest discover -s tests` で確かめましょう。

### 課題 3【A】：緊急用の入口が使われたら、知らせる

EventBridge のルールで、`breakglass-1` の `ConsoleLogin` を見つけて、SNS でメールを送ります。サインインの記録がどのリージョンに出るかは、使った URL によって変わります。まず、集めたログで確かめてからルールを作りましょう。[SQS と SNS の入門](../../sqs-sns-decoupling/README.md) と [イベント駆動の入門](../../eventbridge-stepfunctions-basics/README.md) が参考になります。

### 課題 4【A】：タグポリシーを試す

`policies/tag/cost-tags.json` を試し用の OU に付けて、決めていない値のタグを付けると、どう表示されるかを調べます。「止まる」のか「報告されるだけ」なのかを、公式ドキュメントで予想してから試してください。

### 課題 5：説明できるようになる

次の質問に、図を 1 枚かいて、1 分で答えてみましょう。

- 「SCP に Allow と書いたのに、使えません。なぜですか」
- 「管理アカウントで、なぜ開発をしてはいけないのですか」
- 「まちがえた SCP で、全員が締め出されました。どうしますか」

## 5. もっと学ぶ

| 学びたいこと | 教材 |
|---|---|
| IAM の基本を、もう一度 | [IAM 入門](../../iam-basics/README.md) |
| 鍵と秘密の管理 | [暗号化と秘密の入門](../../kms-secrets-basics/README.md) |
| 見つけて、自動で直す | [セキュリティの自動修復](../../security-auto-remediation/README.md) |
| 請求を読み、減らす | [コスト最適化入門](../../cost-optimization-basics/README.md) |
| 消えたデータを戻す | [バックアップと災害対策](../../backup-dr-drill/README.md) |

### 公式ドキュメント

- [複数のアカウントで AWS 環境を整理する（ホワイトペーパー）](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/organizing-your-aws-environment.html)
- [AWS Organizations ユーザーガイド](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_introduction.html)
- [IAM のポリシーの評価の流れ](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)
- [IAM Identity Center ユーザーガイド](https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html)
- [緊急アクセスのプロセスを作る（Well-Architected SEC03-BP03）](https://docs.aws.amazon.com/wellarchitected/latest/security-pillar/sec_permissions_emergency_process.html)

---

## ✅ チェックリスト

- [ ] 「止める道具」の表を見ないで、4 つ以上言える
- [ ] 発展課題を 1 つ以上やった
- [ ] [確認テスト](quiz.md) に挑戦した

[← 09 後片付け](09-cleanup.md) ｜ [目次](../README.md) ｜ [確認テスト →](quiz.md)
