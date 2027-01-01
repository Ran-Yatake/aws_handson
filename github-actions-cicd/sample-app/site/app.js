// メニューを API から読んで、画面に出す
const yen = (price) => `${price.toLocaleString('ja-JP')} 円`;

function render(doc, data) {
  doc.getElementById('today').textContent = `${data.today.name}（${yen(data.today.price)}）`;

  const list = doc.getElementById('menu');
  list.replaceChildren(
    ...data.flavors.map((flavor) => {
      const item = doc.createElement('li');
      // textContent なので、名前に HTML が入っていても、ただの文字として出る
      item.textContent = `${flavor.name} … ${yen(flavor.price)}　${flavor.description}`;
      return item;
    }),
  );

  // 環境の名前は API が返す。サイトのファイルは、検証環境も本番環境も同じ
  doc.getElementById('env-banner').hidden = data.environment === 'production';
  doc.getElementById('version').textContent = `版: ${data.version.slice(0, 7)}`;
}

async function main() {
  try {
    const response = await fetch('/api/flavors');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    render(document, await response.json());
  } catch (error) {
    console.error(error);
    document.getElementById('today').textContent = 'メニューを読み込めませんでした。';
  }
}

if (typeof document !== 'undefined') main();
if (typeof module !== 'undefined') module.exports = { yen, render };
