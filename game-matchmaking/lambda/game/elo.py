"""Elo レーティングの計算（チェスなどで使われる、強さを数字で表すしくみ）"""

K_FACTOR = 32  # 1 試合で動く最大の幅


def expected_score(rating_a, rating_b):
    """A が B に勝つ見込み（0〜1）。差が 400 あると、強い方の見込みは約 0.91"""
    return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))


def update(rating_a, rating_b, score_a, k=K_FACTOR):
    """試合後の新しいレーティング (A, B) を返す。score_a は A の結果（勝ち 1・引き分け 0.5・負け 0）"""
    exp_a = expected_score(rating_a, rating_b)
    delta = round(k * (score_a - exp_a))
    # A が増えた分だけ B が減る（合計は変わらない）
    return rating_a + delta, rating_b - delta
