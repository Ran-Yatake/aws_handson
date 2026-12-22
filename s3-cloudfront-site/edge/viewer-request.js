// ひだまり写真部：viewer request（ビューワーリクエスト）で動く CloudFront Functions
// ランタイム：cloudfront-js-2.0
// 役割：
//   ① 古い URL を新しい URL へ 301 でリダイレクトする
//   ② /gallery/ のように「/」で終わる URL に index.html を補う
//      （デフォルトルートオブジェクトは「/」にしか効かないため）
//   ③ /gallery のように拡張子のない URL は /gallery/ へリダイレクトする

// 古い URL → 新しい URL の対応表
const REDIRECTS = {
  '/old-gallery.html': '/gallery/',
  '/2025-exhibition.html': '/gallery/',
};

function redirect(location) {
  return {
    statusCode: 301,
    statusDescription: 'Moved Permanently',
    headers: { location: { value: location } },
  };
}

function handler(event) {
  const request = event.request;
  const uri = request.uri;

  // ① 対応表にある古い URL はリダイレクト
  if (REDIRECTS[uri]) {
    return redirect(REDIRECTS[uri]);
  }

  // ② 「/」で終わる → index.html を補って S3 に取りに行く（ブラウザの URL は変わらない）
  if (uri.endsWith('/')) {
    request.uri = uri + 'index.html';
    return request;
  }

  // ③ 最後の部分に「.」がない（拡張子がない）→ 末尾に「/」を付けてリダイレクト
  const last = uri.split('/').pop();
  if (!last.includes('.')) {
    return redirect(uri + '/');
  }

  return request;
}
