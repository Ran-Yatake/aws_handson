# 06 SageMaker で異常検知モデルを作ろう

[← 05 SiteWise でモデル化](05-sitewise.md) ｜ [目次](../README.md) ｜ [次へ：07 異常を見つける →](07-detect.md)

## この章のゴール

- **Random Cut Forest (RCF)** が「珍しさ」を点数にするしくみを、図を使って説明できる
- 学習データを作り、SageMaker AI の **学習ジョブ** でモデルを学習できる
- モデルを **サーバーレス推論** のエンドポイントとして公開できる
- スコアの分布を見て、**しきい値** を決められる

> [!IMPORTANT]
> 学習ジョブを起動するには、02 章の手順 5 で確認した **SageMaker のクォータ** が必要です。この章は、04 章のシミュレーターを **動かしたまま** 進めます。

---

## 1. Random Cut Forest のしくみ

![Random Cut Forest のアイデア](../images/rcf-concept.svg)

**Random Cut Forest (RCF)** は、SageMaker AI に組み込まれている **異常検知のアルゴリズム** です。

1. データの散らばり（今回は 温度・振動・電流 の 3 次元）を、**ランダムな線で何度も切って** いきます。
2. 平常のデータは集まっているので、1 つだけを切り離すには **何回も** 切る必要があります。
3. いつもと違うデータは離れた場所にあるので、**少ない回数で** 切り離せます。
4. 切り方を変えた「木」を何本も作り（**森 = Forest**）、平均して **異常スコア** を出します。

スコアは「平常なら 1 前後、珍しいほど大きい」数になります。

| 用語 | 意味 | この教材の値 |
|---|---|---|
| `feature_dim` | 特徴量（1 件のデータの数の個数） | 3（温度・振動・電流） |
| `num_trees` | 木の本数。多いほどスコアが安定するが、計算が重くなる | 50 |
| `num_samples_per_tree` | 1 本の木を作るのに使うデータの件数 | 256 |

> [!NOTE]
> RCF は **教師なし学習** です。学習データに「これは異常」という正解ラベルは要りません。平常データだけを集めれば始められるので、「壊れたデータ」がなかなか集まらない工場に向いています。

## 2. 学習データを作る

![学習からエンドポイントまで](../images/sagemaker-deploy.svg)

本物の工場なら、過去のセンサーの記録を使います。今回は、シミュレーターと **同じモデル**（`device/factory_model.py`）で、平常運転のデータを 6 時間分作ります。

仮想環境を有効化したターミナルで、`tools` フォルダに移動して実行します。

```bash
cd tools
python make_training_data.py
```

```text
学習データ: 12960 行 → tools/data/train.csv
評価データ: 1404 行 → tools/data/eval.csv
学習データの先頭 3 行（標準化した 温度, 振動, 電流）:
  -0.17, -1.40, -0.37
  -1.00, -0.64, +1.33
  +0.18, +0.34, +0.54
アップロードしました: s3://factorytwinstack-mlbucketxxxx/rcf/train/train.csv
次は: python train_model.py
```

- `train.csv`：学習用。**標準化** した温度・振動・電流だけ（正解ラベルなし）。S3 にアップロードされます。
- `eval.csv`：評価用。先頭の列に正解ラベル（`normal` / `drift` / `spike`）が付いています。この章の 5. で使います。

### 標準化とは

`make_training_data.py` と Lambda (scorer) は、どちらも次の計算でセンサー値をそろえています。

```python
# device/factory_model.py の to_features（scorer.py にも同じ計算がある）
(reading[name] - spec["nominal"][name]) / spec["sigma"][name]
```

（値 − 平常時の平均）÷ 平常時のばらつき（標準偏差）を計算すると、どの設備のどのセンサーでも「平常ならだいたい −2〜+2 の範囲」にそろいます。これで、**1 つのモデルで 3 台をまとめて** 判定できます。

> [!IMPORTANT]
> 学習と推論で **同じ計算** をすることが大切です。学習のときと違う方法でそろえたデータを推論に送ると、モデルは正しく判定できません。

## 3. 学習ジョブを起動する

```bash
python train_model.py
```

```text
学習ジョブ factory-twin-rcf-20261208-140512 を起動しました（ml.m5.large）。完了まで 5〜10 分ほど待ちます...
  [   0 秒] InProgress / Starting
  [  30 秒] InProgress / Starting
  [ 150 秒] InProgress / Downloading
  [ 210 秒] InProgress / Training
  [ 270 秒] InProgress / Uploading
  [ 300 秒] Completed / Completed

学習が完了しました！
  モデル     : s3://factorytwinstack-mlbucketxxxx/rcf/output/factory-twin-rcf-20261208-140512/output/model.tar.gz
  課金対象の秒数: 92 秒
次は: python deploy_endpoint.py
```

`train_model.py` を開いて、`create_training_job` に渡しているものを確認しましょう。

| 引数 | 意味 |
|---|---|
| `AlgorithmSpecification.TrainingImage` | RCF の **コンテナイメージ**（AWS が用意している学習プログラム） |
| `HyperParameters` | `feature_dim`・`num_trees` など、学習のやり方の設定 |
| `InputDataConfig` | 学習データの場所（S3）と形式（`text/csv;label_size=0` = ラベルの列なし） |
| `OutputDataConfig` | 学習済みモデルの保存先（S3） |
| `ResourceConfig` | 学習に使うインスタンスの種類と台数 |
| `StoppingCondition` | 最大 30 分で強制終了（もしものときの料金の上限） |

> [!NOTE]
> 学習ジョブは、学習が終わると **インスタンスが自動で止まり**、課金も止まります。課金されるのは、実際にインスタンスが動いていた秒数（`課金対象の秒数`）だけです。

コンソールの **Amazon SageMaker AI → トレーニング → トレーニングジョブ** でも、ジョブの状態やログ（CloudWatch Logs）を確認できます。

> [!WARNING]
> `ResourceLimitExceeded` というエラーが出た場合は、学習用インスタンスのクォータが足りません。02 章の手順 5 を確認し、講師に相談してください。

## 4. サーバーレス推論のエンドポイントを作る

学習済みモデルを、Lambda から呼び出せる **エンドポイント**（呼び出し口）として公開します。

```bash
python deploy_endpoint.py
```

```text
1/3 モデル factory-twin-rcf-model-20261208-141201 を作成しています（学習ジョブ: factory-twin-rcf-20261208-140512）
2/3 エンドポイント設定 factory-twin-rcf-config-20261208-141201 を作成しています（サーバーレス: 2048 MB）
3/3 エンドポイント factory-twin-rcf を作成しています...
    InService になるまで数分待ちます...

エンドポイント factory-twin-rcf が使えるようになりました！
次は: python evaluate_endpoint.py
```

SageMaker で推論を公開するには、**3 つ** のリソースを順番に作ります。

| リソース | 中身 | たとえ |
|---|---|---|
| **モデル** | 学習済みの重み (S3) + 推論用のコンテナ + 実行ロール | 料理のレシピと材料 |
| **エンドポイント設定** | どのモデルを、どんな形（サーバーレス / インスタンス）で動かすか | お店の営業スタイル |
| **エンドポイント** | 実際の呼び出し口。名前は `factory-twin-rcf` で固定 | お店の受付窓口 |

エンドポイント設定で `ServerlessConfig` を指定しているのがポイントです。

```python
"ServerlessConfig": {"MemorySizeInMB": args.memory, "MaxConcurrency": args.max_concurrency},
```

| 方式 | 料金のかかり方 | 向いている使い方 |
|---|---|---|
| **サーバーレス推論**（この教材） | 呼ばれて処理した時間とデータ量だけ。待機中のインスタンス料金はなし | 呼ばれる回数が少ない・ばらつきがある。学習・検証 |
| インスタンス型（リアルタイム推論） | **起動している間、1 時間ごと** に課金（使っていなくても） | 常に大量に呼ばれる。応答の速さが重要 |

> [!NOTE]
> サーバーレス推論は、しばらく呼ばれないとコンテナが片付けられ、次の 1 回目の応答に時間がかかります（**コールドスタート**）。scorer のタイムアウトを 30 秒と長めにしているのはこのためです。

## 5. スコアの分布を見て、しきい値を決める

![しきい値の決め方](../images/threshold.svg)

RCF が出すのは「珍しさ」の **スコア** だけです。「何点を超えたら異常とみなすか」（**しきい値**）は、人が決めます。評価データをエンドポイントに送って、スコアの分布を調べましょう。

```bash
python evaluate_endpoint.py
```

```text
1404 行を factory-twin-rcf で採点します（1 回目はコールドスタートで数十秒かかることがあります）
  1404 / 1404 行を採点しました

ラベル    件数    平均     最小     最大
normal    1200   1.010   0.780   1.950
drift      144   3.120   1.640   4.210
spike       60   3.870   3.020   4.600

平常データの 平均 + 3σ = 1.720
しきい値 1.72 で判定すると:
  normal  :   0.3 % … 誤報（平常なのに異常と判定）
  drift   :  95.1 % … 検知できた割合
  spike   : 100.0 % … 検知できた割合

このしきい値を使う場合は:
  1. infra/cdk.json の "anomalyThreshold" を 1.72 に書き換える
  2. infra フォルダで npx cdk deploy（アラームと 3D ビューのしきい値が変わる）
  3. tools フォルダで python set_threshold.py（SiteWise の属性が変わる）
```

> [!NOTE]
> 上の数字は一例です。RCF の学習にはランダムな要素があるので、**自分の結果は少し違います**。自分の画面に表示された値を使ってください。

- **平均 + 3σ**（σ は標準偏差）は、「平常データのほとんど（約 99.7%）がこれより下に収まる」という目安です。
- `--threshold` で、別のしきい値を試せます。たとえば `python evaluate_endpoint.py --threshold 2.0` で、誤報と見逃しの割合がどう変わるかを比べてみましょう。

### しきい値を反映する

表示された手順どおりに、3 か所に反映します。

1. `infra/cdk.json` の `anomalyThreshold` を、決めた値に書き換えます。
2. `infra` フォルダでデプロイします（CloudWatch アラームのしきい値と、3D ビュー用 API が返すしきい値が変わります）。
   ```bash
   cd ../infra
   npx cdk deploy
   ```
3. `tools` フォルダで、SiteWise の設備アセットの属性 `anomaly_threshold` を書き換えます（変換 `anomaly_flag` がこの値を使います）。
   ```bash
   cd ../tools
   python set_threshold.py
   ```
   ```text
     conveyor-01: anomaly_threshold = 1.72
     press-01: anomaly_threshold = 1.72
     motor-01: anomaly_threshold = 1.72
   SiteWise の属性を書き換えました。変換 anomaly_flag は、これ以降のデータからこの値で計算されます。
   ```

## 6. 異常スコアが流れ始めたことを確認する

エンドポイントができたので、scorer が自動で異常スコアの計算を始めています（最大 60 秒ほど遅れて始まります）。

```bash
aws logs tail /aws/lambda/factory-twin-scorer --since 2m
```

```text
press-01: score=0.982 features=[0.25, -0.41, 0.12] injected=none
motor-01: score=1.054 features=[-0.63, 0.22, 0.48] injected=none
conveyor-01: score=0.917 features=[0.11, 0.35, -0.2] injected=none
```

SiteWise のコンソールで **press-01 → 測定値** を開くと、`anomaly_score` にも値が入り始めています。

---

## ✅ チェックリスト

- [ ] `make_training_data.py` で学習データを作り、S3 にアップロードした
- [ ] `train_model.py` の学習ジョブが `Completed` になった
- [ ] `deploy_endpoint.py` でエンドポイント `factory-twin-rcf` が `InService` になった
- [ ] `evaluate_endpoint.py` でスコアの分布を見て、しきい値を決めた
- [ ] しきい値を `cdk.json`・`cdk deploy`・`set_threshold.py` の 3 か所に反映した
- [ ] scorer のログに `score=...` が出ていることを確認した

## 💡 考えてみよう

- 「誤報（平常なのに異常と判定）」と「見逃し（異常なのに平常と判定）」は、工場ではそれぞれどんな困りごとにつながるでしょうか？ どちらを減らすべきかは、どんなことで変わるでしょうか？
- 学習データに、うっかり異常のデータ（drift の最中のデータ）がたくさん混ざっていたら、モデルはどうなるでしょうか？

<details>
<summary>解答例</summary>

- 誤報が多いと、そのたびに担当者が見に行く手間がかかり、やがて「どうせまた誤報だ」と通知を無視するようになります（オオカミ少年）。見逃しが多いと、設備が突然止まって生産が止まったり、事故につながったりします。止まったときの損害が大きい設備・安全に関わる設備ほど、多少の誤報を我慢してでも見逃しを減らす（しきい値を下げる）べきです。
- 異常のデータも「いつものこと」として覚えてしまうので、同じような異常が起きてもスコアが上がりにくくなります（見逃しが増える）。学習データは、メンテナンス直後など「確実に平常」の期間から選ぶのが大切です。

</details>

[← 05 SiteWise でモデル化](05-sitewise.md) ｜ [目次](../README.md) ｜ [次へ：07 異常を見つける →](07-detect.md)
