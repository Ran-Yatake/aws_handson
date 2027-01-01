// API（Lambda の関数）のテスト。AWS にはつながない
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { beforeEach, test } from 'node:test';
import { handler, todaysPick } from '../lambda/menu/index.mjs';

const flavors = JSON.parse(readFileSync(new URL('../lambda/menu/flavors.json', import.meta.url), 'utf8'));
const call = async (rawPath) => {
  const response = await handler({ rawPath });
  return { status: response.statusCode, body: JSON.parse(response.body) };
};

beforeEach(() => {
  process.env.APP_ENV = 'test';
  process.env.APP_VERSION = 'abc1234';
});

test('値段は、すべて 1 円以上の整数', () => {
  for (const flavor of flavors) {
    assert.ok(Number.isInteger(flavor.price) && flavor.price > 0, `${flavor.name} の値段が正しくありません: ${flavor.price}`);
  }
});

test('商品の id は重ならない', () => {
  assert.equal(new Set(flavors.map((f) => f.id)).size, flavors.length);
});

test('/api/health は、環境と版を返す', async () => {
  assert.deepEqual(await call('/api/health'), {
    status: 200,
    body: { status: 'ok', environment: 'test', version: 'abc1234' },
  });
});

test('/api/flavors は、おすすめと全商品を返す', async () => {
  const { status, body } = await call('/api/flavors');
  assert.equal(status, 200);
  assert.equal(body.flavors.length, flavors.length);
  assert.ok(flavors.some((f) => f.id === body.today.id));
});

test('知らないパスは 404', async () => {
  assert.equal((await call('/api/unknown')).status, 404);
});

test('おすすめは、日本時間の 0 時に変わる', () => {
  const beforeMidnight = todaysPick(new Date('2026-07-01T14:59:59Z')); // 日本時間 23:59:59
  const afterMidnight = todaysPick(new Date('2026-07-01T15:00:00Z')); // 日本時間 0:00:00
  assert.notEqual(beforeMidnight.id, afterMidnight.id);
  assert.equal(todaysPick(new Date('2026-07-02T03:00:00Z')).id, afterMidnight.id); // 同じ日の正午
});
