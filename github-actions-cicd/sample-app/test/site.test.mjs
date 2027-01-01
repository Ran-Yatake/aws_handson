// サイトのファイルのテスト
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { test } from 'node:test';

const siteUrl = new URL('../site/', import.meta.url);
const html = readFileSync(new URL('index.html', siteUrl), 'utf8');
const { yen, render } = createRequire(import.meta.url)('../site/app.js');

test('店の名前が入っている', () => {
  assert.match(html, /<title>くじら坂ジェラート<\/title>/);
});

test('HTML から読むファイルが、すべてある', () => {
  for (const [, file] of html.matchAll(/(?:src|href)="([^":]+)"/g)) {
    assert.ok(existsSync(new URL(file, siteUrl)), `${file} がありません`);
  }
});

test('値段は、3 けたごとに区切る', () => {
  assert.equal(yen(1200), '1,200 円');
});

/** ブラウザの代わりをする、最小限のまね */
function fakeDocument() {
  const elements = new Map();
  const element = () => ({ textContent: '', hidden: true, children: [], replaceChildren(...items) { this.children = items; } });
  return {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, element());
      return elements.get(id);
    },
    createElement: element,
  };
}

for (const [environment, hidden] of [['staging', false], ['production', true]]) {
  test(`${environment} では、検証環境の帯を${hidden ? '出さない' : '出す'}`, () => {
    const doc = fakeDocument();
    const flavor = { name: 'ゆず', description: 'さっぱり', price: 450 };
    render(doc, { environment, version: '1a2b3c4d5e', today: flavor, flavors: [flavor] });
    assert.equal(doc.getElementById('env-banner').hidden, hidden);
    assert.equal(doc.getElementById('version').textContent, '版: 1a2b3c4');
    assert.equal(doc.getElementById('menu').children.length, 1);
  });
}
