# 07 SQL で分析して可視化しよう

[← 06 Redshift Serverless](06-redshift.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)

## この章のゴール

- **DAU**・**コホート別リテンション率**・**離脱ポイント** を SQL で求められる
- **クエリエディタ v2 のグラフ機能** で、SQL の結果をグラフにできる
- （任意）**Amazon Quick Sight** で Redshift のデータを可視化する手順と、費用の注意点を説明できる

---

## 1. ゲーム分析の定番指標

| 指標 | 意味 | 何が分かるか |
|---|---|---|
| **DAU**（Daily Active Users） | 1 日に遊んだ人数 | ゲームの「にぎわい」 |
| **新規プレイヤー数** | その日に初めて遊んだ人数 | 宣伝・口コミの効果 |
| **リテンション率**（継続率） | 始めた人のうち、N 日後にも遊んだ人の割合 | ゲームが「続けたくなる」か |
| **離脱ポイント** | やめた人が最後に何をしていたか | どこでつまずいているか |
| **ARPPU** など課金の指標 | 課金した人 1 人あたりの売上 など | 売上の伸ばし方 |

運営チームは、これらの数字を見て「どこを直すと、続けて遊んでもらえるか」を考えます。

## 2. 分析クエリを実行しよう（`sql/05_analysis.sql`）

`sql/05_analysis.sql` の (A)〜(G) を、**1 つずつ選択して実行** していきましょう。

### (A) DAU と新規プレイヤー数

```sql
SELECT
    d.full_date,
    COUNT(DISTINCT f.player_id) AS dau,
    COUNT(DISTINCT CASE WHEN p.first_login_date = d.full_date THEN f.player_id END) AS new_players
FROM game.fact_events f
JOIN game.dim_date   d ON f.date_key  = d.date_key
JOIN game.dim_player p ON f.player_id = p.player_id
WHERE f.event_type = 'login'
GROUP BY d.full_date
ORDER BY d.full_date;
```

ファクトに **日付** と **プレイヤー** のディメンションを JOIN して数えています。土日は新規プレイヤーが多いことに気づくでしょうか？

### (B) コホート別リテンション率

![リテンション率と離脱ポイント](../images/retention-cohort.svg)

**コホート** とは「同じ時期に始めた人のグループ」のことです。始めた日ごとに、1 日後（D1）・3 日後（D3）・7 日後（D7）にもログインした人の割合を出します。

```sql
ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.play_date = p.first_login_date + 1 THEN p.player_id END)
      / COUNT(DISTINCT p.player_id), 1) AS d1_pct,
```

- `p.first_login_date + 1`：Redshift では、**日付 + 整数** で「その日数後の日付」になります。
- `WHERE p.first_login_date <= last_day.max_date - 7`：7 日後をまだ迎えていないコホート（最近始めた人）は、D7 を正しく計算できないので除いています。

### (C) リテンションカーブ

始めてから 0〜13 日後に、何 % の人が遊んだかを並べます。**1 日目で大きく減り、その後はゆるやかに減る** 形になるのが一般的です。

### (D)(E) 離脱ポイント

この教材では「**最後のログインから 3 日以上ログインしていない人**」を **離脱した人** とみなします。

```sql
WITH churned AS (
    SELECT player_id
    FROM game.dim_player
    WHERE last_login_date <= (SELECT MAX(full_date) FROM game.dim_date) - 3
),
last_death AS (
    SELECT f.player_id, f.area_id,
           ROW_NUMBER() OVER (PARTITION BY f.player_id ORDER BY f.event_ts DESC) AS rn
    FROM game.fact_events f
    JOIN churned c ON f.player_id = c.player_id
    WHERE f.event_type = 'death'
)
SELECT a.area_id, a.area_name, a.recommended_level, COUNT(*) AS churned_players
FROM last_death ld
JOIN game.dim_area a ON ld.area_id = a.area_id
WHERE ld.rn = 1
GROUP BY a.area_id, a.area_name, a.recommended_level
ORDER BY churned_players DESC;
```

- **`ROW_NUMBER() OVER (PARTITION BY player_id ORDER BY event_ts DESC)`**：プレイヤーごとに、新しい順に 1, 2, 3… と番号を付けます。`rn = 1` が「**最後に倒された**」イベントです。
- 結果の 1 位が **竜の谷 (D3)** になれば、「竜の谷のボスで心が折れてやめている」という **仮説** が立ちます。

(E) では、**最高レベル別** に「離脱した人」と「続けている人」の数を比べます。Lv 8〜10 あたりで離脱が増えていれば、仮説を裏付ける材料になります。

> [!TIP]
> データ分析では、1 つのグラフだけで結論を出さず、**別の角度から同じ仮説を確かめる** ことが大切です。(D) は「場所」、(E) は「レベル」という別の切り口で、同じ仮説を確かめています。

### (F)(G) エリアの死亡数と課金

- (F)：エリアごとの死亡数と「1 人あたりの死亡回数」。05 章のリアルタイムの結果（直近 1 分）と違い、**全期間** の傾向が分かります。
- (G)：アイテム別の売上と、課金した人・しない人の **平均継続日数** の比較。

## 3. クエリエディタ v2 でグラフにする

クエリエディタ v2 には、SQL の結果をそのままグラフにする機能があります。**追加料金はかかりません**（クエリの RPU の料金だけです）。

1. (A) の DAU の SQL を実行します。
2. 結果の右上にある **グラフ (Chart)** のトグルをオンにします。
3. グラフの種類で **折れ線 (Line)** を選び、X 軸に `full_date`、Y 軸に `dau` と `new_players` を設定します。
4. 同じように、(B) を **棒グラフ (Bar)**、(D) を **棒グラフ**（X 軸 `area_name`、Y 軸 `churned_players`）、(E) を **積み上げ棒グラフ**、(G) を **円グラフ (Pie)** にしてみましょう。

> [!TIP]
> グラフの右上のメニューから、**画像 (PNG など) として保存** できます。08 章で全部削除する前に、気に入ったグラフは保存しておきましょう。SQL は **保存 (Save)** でクエリエディタ v2 にも保存できますが、教材フォルダの `sql/` にあるので、手元にも残っています。

> [!NOTE]
> 画面のボタン名や配置は、クエリエディタ v2 の更新で変わることがあります。見つからないときは、結果の表の上にあるアイコンを順番に確認してください。

## 4. （任意）Amazon Quick Sight でダッシュボードを作る

**Amazon Quick Sight**（旧称 Amazon QuickSight）は、AWS の BI（ビジネスインテリジェンス）ツールです。現在は **Amazon Quick** というサービスの中の、ダッシュボード・分析の機能という位置づけになっています。

> [!CAUTION]
> **Quick Sight は、サインアップした時点から料金の対象になります。**
> - 2026 年 12 月時点では、Amazon Quick の Professional / Enterprise プランは **ユーザーごとの月額料金** に加えて、**アカウントごとの月額の基本料金** がかかるプランがあります。
> - **30 日間の無料試用** がありますが、**試用期間が終わると自動で課金が始まります**。
> - 料金やプランはよく変わるので、必ず Amazon Quick の公式料金ページで確認してください。
>
> 授業では、**講師の指示がない限りサインアップしないでください**。講師のアカウントでデモを見るだけでも、流れは十分に理解できます。使った場合は、08 章の手順で **必ず解約** してください。

> [!NOTE]
> Amazon Quick には、AWS アカウントなしで個人のメールアドレスなどで始められる **Free / Plus プラン** もあります。ただし、自分の AWS アカウントの Redshift に VPC 経由で接続する用途には向かないため、この教材では扱いません。

手順の概要は次のとおりです（画面の名前は変わることがあります）。

### 4-1. サインアップ

1. コンソールの検索で **Quick** と入力し、**Amazon Quick** を開いて、講師の指示に従ってサインアップします。
2. リージョンは **東京** を選びます。

### 4-2. VPC 接続を作る

Redshift Serverless は VPC の中にあり、インターネットからは接続できません（`publiclyAccessible: false`）。そこで Quick Sight に **VPC 接続** を作ってもらいます。CDK の ⑧ で必要なものを用意してあります。

1. Quick Sight の右上のメニュー → **管理**（アカウントの管理）→ **VPC 接続の管理** → **VPC 接続を追加** を開きます。
2. 次のように入力して作成します。

| 項目 | 値 |
|---|---|
| VPC 接続名 | `game-log-vpc` |
| VPC | `game-log-vpc` |
| 実行ロール | Outputs の `QuickSightVpcRoleArn` のロール |
| サブネット | Outputs の `QuickSightSubnetIds` のうち 2 つ以上 |
| セキュリティグループ | Outputs の `QuickSightSecurityGroupId` |

3. 状態が **利用可能 (Available)** になるまで数分待ちます。

### 4-3. データソースとデータセットを作る

1. Redshift の接続先（ホスト名）を確認します。Redshift のコンソール → **サーバーレスダッシュボード** → ワークグループ `game-log-wg` の **エンドポイント**（`game-log-wg.123456789012.ap-northeast-1.redshift-serverless.amazonaws.com:5439/dev` のような値）の、`:5439` より前の部分です。
2. 管理者 `admin` のパスワードを確認します。**Secrets Manager** のコンソールで `redshift!` で始まるシークレット（名前空間 `game-log-ns` のもの）を開き、**シークレットの値を取得する** をクリックします。
3. Quick Sight で **データセット** → **新しいデータセット** → **Redshift（手動接続）** を選び、ホスト名・ポート `5439`・データベース `dev`・ユーザー名 `admin`・パスワードを入力し、接続タイプに **`game-log-vpc`** を選びます。
4. **カスタム SQL を使用** を選び、`05_analysis.sql` の (D) の SQL を貼り付けます。
5. **データを直接クエリ** を選ぶと、SPICE（Quick Sight の高速なメモリ領域。容量に応じて課金）を使いません。
6. 分析画面で **棒グラフ** を選び、X 軸に `area_name`、値に `churned_players` を設定します。

> [!CAUTION]
> `admin` のパスワードは **管理者のパスワード** です。チャットやスクリーンショットで共有しないでください。本番では、閲覧用の権限の小さいデータベースユーザーを作って接続します。

---

## ✅ チェックリスト

- [ ] (A) DAU と新規プレイヤー数を求めた
- [ ] (B) コホート別の D1 / D3 / D7 のリテンション率を求めた
- [ ] (D)(E) 離脱ポイントを求め、「竜の谷 (D3)・Lv 8〜10 で離脱が多い」ことを確認した
- [ ] クエリエディタ v2 で、少なくとも 2 つのグラフを作った
- [ ] （Quick Sight を使った人）08 章で解約することをメモした

## 💡 考えてみよう

1. 「竜の谷で離脱が多い」という結果から、運営チームとしてどんな改善案が考えられるでしょうか？ 改善したことを、次のアップデートの後に **どのデータで確かめれば** よいでしょうか？
2. 「課金した人の方が長く続けている」という結果が出ました。これは「課金すると長く続ける」という意味でしょうか？
3. 離脱の定義を「3 日以上ログインしていない」から「7 日以上」に変えると、(D) の結果はどう変わりそうでしょうか？

<details>
<summary>解答例</summary>

1. 例：竜の谷の手前に修行用のエリアを作る、ボスを少し弱くする、「復活の羽」を初回だけ無料で配る、Lv 12 未満で竜の谷に入るときに警告を出す、など。アップデートの後に始めたコホートの **D7 リテンション率** が上がったか、竜の谷での離脱人数（(D) の結果）が減ったかを、アップデートの前のコホートと比べて確かめます。
2. そうとは限りません。「もともと気に入って長く遊んでいる人ほど、課金もしやすい」という **逆の因果** や、別の原因（ゲームの好み、時間の余裕など）が両方に影響している可能性もあります。**相関と因果は別** です。確かめるには、ランダムに選んだ人にだけアイテムを配る **A/B テスト** などを行います。
3. 「離脱した人」の条件が厳しくなるので、人数は減ります。また、データの期間が 14 日しかないので、最近始めた人は「7 日以上ログインしていない」状態になりようがなく、比較的早い時期に始めた人ばかりが離脱者として数えられるようになります。定義を変えるときは、データの期間とのバランスにも注意が必要です。

</details>

[← 06 Redshift Serverless](06-redshift.md) ｜ [目次](../README.md) ｜ [次へ：08 後片付け →](08-cleanup.md)
