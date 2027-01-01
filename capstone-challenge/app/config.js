// API の場所だけを、ここで変えます（/events の手前まで。最後の / は付けない）
//   同じドメインの /api の下に API があるとき : "/api"
//   別のドメインにあるとき                   : "https://xxxx.example.com"（API 側に CORS の設定が必要）
//   手元の練習用（tools/local_api.py）        : 自動で切り替わるので、変えなくてよい
window.APP_CONFIG = {
  apiBaseUrl: "/api",
  // 追加の依頼 2（二重送信への対応）を API に入れたら true にする
  useIdempotencyKey: false,
};
