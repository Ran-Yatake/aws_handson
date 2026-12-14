# 05 CI/CD パイプライン

[← 04 アプリをコンテナにする](04-containerize.md) ｜ [目次](../README.md) ｜ [次へ：06 ブルー/グリーンデプロイ →](06-blue-green.md)

## この章のゴール

- CodePipeline の 3 つのステージ（Source → Build → Deploy）が、それぞれ何をするかを説明できる
- `buildspec.yml` を読んで、**テスト → ビルド → push → `imagedefinitions.json`** の流れを説明できる
- CodeCommit のリポジトリを clone し、コードを直して **git push** で本番に出せる
- **テストに落ちたら、デプロイされない** ことを体験する
- ECR の **イメージスキャン** と **ライフサイクルポリシー** を確かめる

---

## 1. パイプラインの全体

![CI/CD パイプライン](../images/pipeline.svg)

| ステージ | アクション | 入力 → 出力 | すること |
|---|---|---|---|
| **Source** | CodeCommit | `main` ブランチ → 成果物 `Source`（コードの zip） | push を **EventBridge** で受けて始まり、その時点のコードを取り出す |
| **Build** | CodeBuild（`TestAndBuild`） | `Source` → 成果物 `Build`（`imagedefinitions.json`） | テスト → イメージのビルド → ECR へ push |
| **Deploy** | Amazon ECS（`BlueGreenDeploy`） | `Build` → なし | 今のタスク定義をコピーして **イメージだけ差し替えた新しいリビジョン** を作り、サービスを更新する（ブルー/グリーンは 06 章） |

ステージの間は、**成果物（アーティファクト）** を S3 バケットに置いて受け渡します。

> [!NOTE]
> このパイプラインは **V2** タイプで、実行モードは **QUEUED** です。続けて 2 回 push すると、2 回目は 1 回目が終わるまで **待ってから** 順番に動きます。V2 は、アクションが動いた時間で課金されます（無料枠あり）。

## 2. 最初の実行を見る

CodePipeline は、**作られた直後に 1 回自動で動きます**。03 章の `cdk deploy` が終わったころに始まった実行を見てみましょう。

`tools` フォルダ（venv を有効にして）で、次を実行します。

```bash
python status.py pipeline
```

```text
===== 10:42:05 =====
■ パイプライン（container-cicd-pipeline）
  ステージ: Source=Succeeded → Build=Succeeded → Deploy=InProgress
  10:31:40  InProgress  1a2b3c4  Initial commit by AWS CodeCommit
```

コンソールの **CodePipeline** → `container-cicd-pipeline` でも、ステージが順に緑になっていく様子が見えます。**Deploy** は、06 章のブルー/グリーンのため 10〜15 分かかります。終わると、画面の帯の `version` が `1a2b3c4-b2` のように **ビルド番号だけ違う版** になります（同じコミットから、もう一度ビルドしたため）。

> [!TIP]
> Deploy の終わりを待つ間に、3〜4 節（clone と buildspec を読む）を進めておきましょう。

## 3. リポジトリを clone する

教材フォルダ（`container-cicd`）に戻り、**venv を有効にしたターミナル** で、CodeCommit のリポジトリを `work/app` に clone します。

```bash
cd ..
git clone codecommit::ap-northeast-1://container-cicd-app work/app
cd work/app
```

> [!NOTE]
> `codecommit::ap-northeast-1://...` という URL は、02 章で入れた **git-remote-codecommit** が理解します。認証には、AWS CLI と同じ認証情報（`AWS_PROFILE` など）が使われます。`git: 'remote-codecommit' is not a git command` と表示されたら、venv が有効になっていません。
> `work/` は `.gitignore` で教材のフォルダの管理から外してあります。

clone したフォルダの中身は、教材の `app/` と同じです。

```bash
git log --oneline
```

```text
1a2b3c4 (HEAD -> main, origin/main, origin/HEAD) Initial commit by AWS CodeCommit
```

> [!IMPORTANT]
> ここから先、アプリを直すときは **`work/app` の中のファイル** を直してください。教材の `app/` を直しても、パイプラインには届きません（`app/` は、03 章でリポジトリを作るときの「最初のコミット」に使っただけです）。

## 4. buildspec.yml を読む

`work/app/buildspec.yml` を開いてください。CodeBuild は、このファイルの手順どおりに動きます。

| 部分 | 中身 |
|---|---|
| `env.shell: bash` | コマンドを bash で動かす（`${COMMIT:0:7}` のような書き方を使うため） |
| `env.exported-variables` | `IMAGE_TAG`・`IMAGE_URI` を、ビルドの外から読めるようにする（03 章の初回のイメージで使う） |
| `pre_build` | ECR に **ログイン**、**イメージのタグ** を決める |
| `build` | ① テスト → ② 本番のイメージをビルド → ③ ECR に push → ④ `imagedefinitions.json` を作る |
| `artifacts.files` | `imagedefinitions.json` を、次のステージ（Deploy）に渡す |

### イメージのタグ

```bash
COMMIT="${CODEBUILD_RESOLVED_SOURCE_VERSION:-manual}"
export IMAGE_TAG="${COMMIT:0:7}-b${CODEBUILD_BUILD_NUMBER}"
```

タグは **コミット ID の先頭 7 文字 + ビルド番号**（例：`1a2b3c4-b3`）です。

- **コミット ID** が入っているので、画面の `version` から「どのコミットのコードが動いているか」をたどれます（`git log` で探せる）。
- **ビルド番号** は、ビルドのたびに 1 つずつ増えます。同じコミットをもう一度ビルドしても、タグが重なりません。ECR のリポジトリは **タグの上書きを禁止**（`IMMUTABLE`）しているので、同じタグで push すると失敗します。

> [!TIP]
> `latest` のような **同じタグを使い回す** 方法は、手軽ですが、「いま `latest` の中身はどれ？」が分からなくなり、ロールバックもしにくくなります。タグは **1 つのビルドに 1 つ** が基本です。

### テストとビルド

```bash
docker build --target test -t app-test .
docker build --target runtime --build-arg APP_VERSION="$IMAGE_TAG" -t "$IMAGE_URI" .
docker push "$IMAGE_URI"
```

04 章の Dockerfile の `test` ステージをビルドすると、その中で `pytest` が動きます。テストが 1 つでも失敗すると、`docker build` が失敗し、**ビルド全体が失敗** します。そのあとの push も、Deploy ステージも動きません。

### imagedefinitions.json

```json
[{"name":"app","imageUri":"xxxxxxxxxxxx.dkr.ecr.ap-northeast-1.amazonaws.com/container-cicd-app:1a2b3c4-b3"}]
```

Deploy ステージ（Amazon ECS のアクション）への **指示書** です。「`app` という名前のコンテナのイメージを、これに差し替えて」という意味です。

## 5. コードを直して push する（成功する変更）

リリース名と色を変えて、本番に出してみましょう。`work/app/app/release.py` を開き、次の 2 行を書き換えます。

```python
RELEASE_NAME = "v2 やきそば増量中"
BADGE_COLOR = "#16A34A"
```

コミットして push します。

```bash
git add app/release.py
git commit -m "リリース名と色を変える（v2）"
git push
```

push すると、**EventBridge** が CodeCommit の変更を受け取り、パイプラインが始まります。様子を見ましょう。

**ターミナル 1**（`tools` フォルダ、venv を有効に）

```bash
python status.py --watch
```

**ターミナル 2**（`tools` フォルダ、venv を有効に）

```bash
python traffic.py
```

```text
見張ります: http://container-cicd-alb-xxxxxxxxxx.ap-northeast-1.elb.amazonaws.com  （Ctrl + C で止める）
時刻      | 返事をしたバージョン（回数）                     | 状態コード
10:58:12  | 1a2b3c4-b2（v1 はじめての開店）×8               | 200×8
...
11:06:40  | 5e6f7a8-b3（v2 やきそば増量中）×8               | 200×8
```

1. **Source**：数秒で終わります。
2. **Build**：3〜5 分。コンソールの **CodeBuild** → **ビルド履歴** → 一番上のビルド → **ビルドログ** で、`① テストを動かします` → `9 passed` → `③ ECR に push します` が見えます。
3. **Deploy**：10〜15 分。途中で、`traffic.py` の表示が **v1 から v2 に一気に切り替わる** 瞬間があります（06 章でくわしく見ます）。

ブラウザで `AppUrl` を開き直すと、帯が **緑の「v2 やきそば増量中」** になっています。

> [!NOTE]
> 切り替わったあとも、しばらく（ベイク時間の 5 分）は Deploy ステージが **進行中** のままです。古い版（ブルー）のタスクを、すぐには止めずに残しているからです（06 章）。

### 新しいタスク定義のリビジョン

コンソールの **Elastic Container Service** → **タスク定義** → `container-cicd-app` を開くと、**リビジョン** が増えています（例：`:1` は CDK が作ったもの、`:2` 以降はパイプラインが作ったもの）。新しいリビジョンを開いて、**イメージ** が新しいタグに変わっていて、ほかの設定（環境変数・シークレット・ログ）は **そのまま** であることを確かめましょう。

## 6. テストに落ちたらデプロイされない

次は、**うっかりバグを入れてしまった** 場合を体験します。`work/app/app/menu.py` の焼きそばの値段を、間違えて 0 円にしてしまいましょう。

```python
MenuItem("yakisoba", "ひだまり焼きそば", 0),
```

```bash
git add app/menu.py
git commit -m "焼きそばの値段を変える（バグ入り）"
git push
```

数分待って、`status.py` を見ます。

```text
■ パイプライン（container-cicd-pipeline）
  ステージ: Source=Succeeded → Build=Failed → Deploy=Succeeded
  11:20:03  Failed      9b0c1d2  焼きそばの値段を変える（バグ入り）
```

**Build** が失敗し、**Deploy は前回の結果（Succeeded）のまま** 動いていません。コンソールの CodeBuild のビルドログを開くと、原因が分かります。

```text
FAILED tests/test_app.py::test_menu_prices_are_positive - AssertionError: ひだまり焼きそば の値段が 0 円以下です
1 failed, 8 passed in 0.12s
...
[Container] Command did not exit successfully docker build --target test -t app-test . exit status 1
```

ブラウザの画面は、**v2 のまま** です。テストが「本番に出してはいけないもの」を止めてくれました。

直して、もう一度 push しましょう。**直前のコミットを打ち消すコミット** を作るのが安全です。

```bash
git revert --no-edit HEAD
git push
```

`git revert` は、指定したコミットの変更を **逆向きにした新しいコミット** を作ります（履歴は消えません）。今度は Build が成功し、Deploy まで進みます（値段は 400 円に戻るだけなので、画面の帯は v2 のままです）。

> [!TIP]
> テストは「**本番に出す前の最後の関所**」です。テストがないコードは、どんなに壊れていても、そのままパイプラインを通って本番に出てしまいます。バグを見つけたら、**同じバグを見つけるテストを足す** 習慣をつけましょう。

## 7. ECR のイメージスキャンとライフサイクル

コンソールの **Elastic Container Registry** → **リポジトリ** → `container-cicd-app` を開きます。

### イメージの一覧

| 列 | 見るところ |
|---|---|
| イメージタグ | `1a2b3c4-b1`・`1a2b3c4-b2`・`5e6f7a8-b3` … のように、ビルドごとに 1 つ |
| プッシュされた日時 | ビルドの順番 |
| サイズ | 数十 MB 程度（`slim` とマルチステージビルドの効果） |
| 脆弱性のスキャン | push のときに自動でスキャンした結果（**ベーシックスキャン**） |

> [!NOTE]
> 6 節で失敗したビルドのイメージは、テストのステージで止まったので **push されていません**（一覧にない）。

### スキャンの結果

イメージのタグを開き、**脆弱性** の欄を見てみましょう。ベースイメージ（Debian と Python）に含まれるソフトの、既知の脆弱性（CVE）が **重要度（CRITICAL・HIGH・MEDIUM…）** ごとに表示されます。

- 0 件とは限りません。多くは、ベースイメージの更新（`python:3.12-slim` の新しい版）で直ります。
- 本番では、「CRITICAL があったら Build を失敗させる」などのルールを buildspec に足すことがあります（09 章の課題 4）。
- **拡張スキャン**（Amazon Inspector）を使うと、Python のライブラリも含めて継続的にスキャンできます（追加の費用がかかります）。

### ライフサイクルポリシー

リポジトリの **ライフサイクルポリシー** を開くと、CDK で設定した 2 つのルールが見えます。

| 優先度 | ルール | 意味 |
|---|---|---|
| 1 | タグのないイメージは、push から 1 日で消す | タグを付け替えたあとに残った、名前のないイメージを掃除する |
| 2 | 全体で新しい 10 個だけ残す | 古いイメージを自動で消し、保存の費用と、古い脆弱なイメージを減らす |

> [!WARNING]
> 「新しい 10 個だけ」にしていると、**今動いているタスクのイメージ** や、**ロールバック先のイメージ** が消えてしまうことがあります（短い時間にたくさんビルドしたとき）。本番では、「本番で使っているタグは消さない」ように、タグの付け方とルールを工夫します。

---

## ✅ チェックリスト

- [ ] パイプラインの 3 つのステージと、受け渡す成果物を説明できる
- [ ] `buildspec.yml` の流れと、イメージのタグの決め方を説明できる
- [ ] `release.py` を直して push し、画面が v2（緑）になった
- [ ] 値段を 0 円にしたコミットで **Build が失敗し、画面が変わらない** ことを確かめた
- [ ] `git revert` で直して、パイプラインが成功した
- [ ] ECR で、イメージのタグ・スキャンの結果・ライフサイクルポリシーを確かめた

## 💡 考えてみよう

- テストを buildspec の中で `pytest` として直接動かすのではなく、Dockerfile の `test` ステージの中で動かしています。どんな良い点があるでしょうか？
- 2 人が同じリポジトリの `main` に、ほぼ同時に push しました。パイプラインはどう動くでしょうか？ 実行モードが **SUPERSEDED**（V1 の既定）だったら、どう違うでしょうか？

<details>
<summary>解答例</summary>

- テストが、**本番のイメージと同じベースイメージ・同じ Python・同じライブラリ** の中で動きます。CodeBuild の環境の Python の版を気にしなくてよく、「CodeBuild ではテストに合格したのに、本番のコンテナでは動かない」ことが起きにくくなります。自分の PC でも `docker build --target test .` で同じテストを動かせます。一方で、テストのたびにイメージのビルドが必要なので、ライブラリのレイヤーのキャッシュが効かないと少し時間がかかります。
- **QUEUED** では、2 つの実行が **順番に** 動きます。1 人目の版がデプロイされ、そのあとで 2 人目の版（1 人目の変更も含む最新の `main`）がデプロイされます。**SUPERSEDED** では、あとから来た実行が、先の実行を **追い越して置き換える** ことがあります（先の実行はそのステージで止められる）。最新の版だけが出ればよいなら SUPERSEDED のほうが速いですが、「どの版がいつ出たか」を 1 つずつ確かめたい場合は QUEUED が分かりやすいです。デプロイ（ブルー/グリーン）が 10 分以上かかるこの教材では、途中で止められると混乱するので QUEUED にしています。

</details>

[← 04 アプリをコンテナにする](04-containerize.md) ｜ [目次](../README.md) ｜ [次へ：06 ブルー/グリーンデプロイ →](06-blue-green.md)
