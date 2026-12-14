-- 購入までのファネル（セッション単位）
-- 商品ページ → カート → 購入手続き → 購入完了 の各段階まで進んだセッション数
WITH s AS (
  SELECT
    session_id,
    max(IF(page_type = 'product',  1, 0)) AS product,
    max(IF(page_type = 'cart',     1, 0)) AS cart,
    max(IF(page_type = 'checkout', 1, 0)) AS checkout,
    max(IF(page_type = 'complete', 1, 0)) AS complete
  FROM access_logs_parquet
  WHERE device <> 'bot'
    AND status = 200
  GROUP BY session_id
)
SELECT
  count(*)       AS sessions,
  sum(product)   AS step1_product,
  sum(cart)      AS step2_cart,
  sum(checkout)  AS step3_checkout,
  sum(complete)  AS step4_complete,
  round(100.0 * sum(complete) / count(*), 2) AS cvr_pct   -- コンバージョン率
FROM s;
